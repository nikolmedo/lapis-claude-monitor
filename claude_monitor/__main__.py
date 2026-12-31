"""Claude session monitor for the Lapis One built-in display."""

import argparse
import select
import signal
import sys
import time

from . import __version__, i18n, updates
from .draw import write_png
from .settings import ROWS, Settings
from .sources import BUSY, DONE, WAITING, Feed, read_sessions, read_usage
from .themes import DEFAULT, THEMES
from .themes.common import CYCLE, FPS, overall
from .ui import compose_settings, draw_prompt

TITLE = "Claude Monitor"
CLICK_NOISE = 0.4  # a click on the fingerprint sensor can also read as a swipe
PROMPT_GUARD = 1.0  # a press this soon after a question was meant for something else
# (R, G, B) per state; the waiting color blinks.
LED_COLORS = {WAITING: (255, 90, 0), BUSY: (0, 40, 160), DONE: (0, 120, 20)}


def snapshot(path, dark, text, theme):
    """Read everything once and save a PNG, without using the display."""
    class Once:
        sessions, sessions_error = read_sessions(), ""
        limits, limits_error, limits_at = read_usage(), "", time.time()
        remote_error = ""
    write_png(path, theme.animate(theme.compose(Once, text), 4).to_wire(dark), scale=2)


class Controls:
    """What each input does, on the monitor and on the settings screen."""

    def __init__(self, feed, settings, updater):
        self._feed, self._settings, self._updater = feed, settings, updater
        self._ignore_swipes = 0.0
        self.asked_at = None
        self.scroll = 0
        self.restart = False  # the user accepted to open the new version

    def asking(self, now):
        """Whether to show the question about an update. Call it when drawing."""
        if not self._updater.prompt or self._settings.open:
            self.asked_at = None
        elif self.asked_at is None:
            self.asked_at = now
        return self.asked_at is not None

    def handle(self, name, now):
        settings, updater = self._settings, self._updater
        if self.asked_at is not None and name in ("a_down", "fingerprint_down"):
            if name == "fingerprint_down":
                self._ignore_swipes = now + CLICK_NOISE
            if now - self.asked_at >= PROMPT_GUARD:
                self.restart = name == "a_down"
                updater.prompt = False
        elif name == "fingerprint_down":
            self._ignore_swipes = now + CLICK_NOISE
            settings.toggle()
        elif name.startswith("swipe") and now < self._ignore_swipes:
            pass
        elif settings.open:
            if name in ("swipe_up", "swipe_down"):  # the selection follows the finger
                settings.move(1 if name == "swipe_down" else -1)
            elif name in ("a_down", "swipe_left", "swipe_right"):
                if ROWS[settings.row] != "updates":
                    settings.change(-1 if name == "swipe_right" else 1)
                elif name == "a_down" and updater.state == updates.READY:
                    self.restart = True
                elif name == "a_down":
                    updater.check()
        elif name in ("swipe_up", "swipe_down"):  # the list follows the finger
            self.scroll += 1 if name == "swipe_up" else -1
        elif name == "a_down":
            self._feed.refresh_usage()


def run(dark, use_led, remote, settings, check_updates):
    from gi.repository import GLib

    from .led import Led
    from .window import Window

    try:
        window = Window(TITLE, "monitor")
    except GLib.Error:  # the display service is not available: not this version's fault
        updates.confirm()
        raise
    led = Led(window) if use_led else None
    feed = Feed(remote)
    updater = updates.Updater(feed.visible, check_updates)
    controls = Controls(feed, settings, updater)
    confirmed = False

    def stop(*_):
        updates.confirm()
        if led:
            led.release()
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    shown, force, last_state = None, False, None
    scene, composed, frames = None, None, {}
    timeout = 0.5
    while window.closed is None:
        select.select([window.sock], [], [], timeout if window.visible else None)
        was_visible = window.visible
        for name in window.read_events():
            force = True  # answering with a frame keeps inputs coming
            controls.handle(name, time.monotonic())
        if controls.restart:
            controls.restart = False
            if led:
                led.release()
            updates.launch()
        if not window.visible:
            feed.visible.clear()
            shown = None
            settings.open = False  # come back to the sessions
            controls.asked_at = None
            if led:
                led.hidden()
            continue
        if not was_visible:
            shown = None
        feed.visible.set()
        sessions = feed.sessions
        theme = THEMES[settings.theme]
        last = len(sessions or ()) - theme.VISIBLE
        scroll = controls.scroll = max(0, min(controls.scroll, last))
        asking = controls.asking(time.monotonic())
        if window.presented and not confirmed:
            updates.confirm()
            confirmed = True
        # The clock slot refreshes the relative times on the cards.
        if settings.open:
            content = ("settings", settings.choice, settings.lang, settings.row,
                       settings.theme, updater.state, updater.version)
        else:
            content = (sessions, feed.sessions_error, feed.remote_error, feed.limits,
                       feed.limits_error, settings.lang, settings.theme, scroll,
                       asking and updater.version, int(time.time() // 20))
        if content != composed:
            composed = content
            if settings.open:
                scene, frames = None, {0: compose_settings(settings, updater).to_wire(dark)}
            else:
                scene, frames = theme.compose(feed, settings.text, scroll), {}
        # Nothing to animate means no redraws.
        animated = scene is not None and scene.animated
        timeout = 1 / FPS if animated else 0.5
        frame = int(time.monotonic() * FPS) % CYCLE if animated else 0
        if window.ready and (force or (content, frame) != shown):
            if frame not in frames:  # the animation loops, so each frame is drawn once
                canvas = theme.animate(scene, frame)
                if asking:
                    draw_prompt(canvas, settings.text, updater.version)
                frames[frame] = canvas.to_wire(dark)
            if window.submit(frames[frame]):
                shown, force = (content, frame), False
        state = overall(sessions)
        if state != last_state:
            print("overall state:", state, flush=True)
            last_state = state
        if led and window.presented:
            color = LED_COLORS.get(state, (0, 0, 0))
            if state == WAITING and int(time.monotonic() * 2) % 2:
                color = (0, 0, 0)
            led.show(color)

    print("window closed:", window.closed, flush=True)
    if window.closed == "user_closed":
        return 0
    # If the user closed it, SIGTERM follows shortly; otherwise systemd restarts us.
    time.sleep(3)
    return 1


def main():
    parser = argparse.ArgumentParser(prog="claude_monitor", description=__doc__)
    parser.add_argument("--snapshot", metavar="PNG", help="save one frame and exit")
    parser.add_argument("--light", action="store_true", help="invert: black on white")
    parser.add_argument("--no-led", action="store_true", help="leave the LED alone")
    parser.add_argument("--remote", action="store_true",
                        help="include sessions from other computers and the cloud")
    parser.add_argument("--lang", choices=i18n.available(),
                        help="on-screen language until one is chosen on the device "
                             f"(default: the system's, here {i18n.detect()})")
    parser.add_argument("--theme", choices=THEMES,
                        help=f"look until one is chosen on the device (default: {DEFAULT})")
    parser.add_argument("--no-update", action="store_true",
                        help="run this copy of the code and never look for updates")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    if not args.snapshot and not args.no_update:
        updates.launch()
    settings = Settings(args.lang or i18n.detect(), default_theme=args.theme or DEFAULT)
    if args.snapshot:
        return snapshot(args.snapshot, not args.light,
                        i18n.load(args.lang) if args.lang else settings.text,
                        THEMES[args.theme or settings.theme])
    return run(not args.light, not args.no_led, args.remote, settings, not args.no_update)


if __name__ == "__main__":
    sys.exit(main())
