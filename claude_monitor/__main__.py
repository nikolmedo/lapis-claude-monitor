"""Claude session monitor for the Lapis One built-in display."""

import argparse
import select
import signal
import sys
import time

from . import i18n
from .draw import write_png
from .settings import Settings
from .sources import BUSY, DONE, WAITING, Feed, read_sessions, read_usage
from .ui import CYCLE, FPS, VISIBLE_CARDS, animate, compose, compose_settings, overall

TITLE = "Claude Monitor"
CLICK_NOISE = 0.4  # a click on the fingerprint sensor can also read as a swipe
# (R, G, B) per state; the waiting color blinks.
LED_COLORS = {WAITING: (255, 90, 0), BUSY: (0, 40, 160), DONE: (0, 120, 20)}


def snapshot(path, dark, text):
    """Read everything once and save a PNG, without using the display."""
    class Once:
        sessions, sessions_error = read_sessions(), ""
        limits, limits_error, limits_at = read_usage(), "", time.time()
        remote_error = ""
    write_png(path, animate(compose(Once, text), 4).to_wire(dark), scale=2)


class Controls:
    """What each input does, on the monitor and on the settings screen."""

    def __init__(self, feed, settings):
        self._feed, self._settings = feed, settings
        self._ignore_swipes = 0.0
        self.scroll = 0

    def handle(self, name, now):
        settings = self._settings
        if name == "fingerprint_down":
            self._ignore_swipes = now + CLICK_NOISE
            settings.toggle()
        elif name.startswith("swipe") and now < self._ignore_swipes:
            pass
        elif settings.open:
            if name in ("swipe_up", "swipe_down"):  # the selection follows the finger
                settings.move(1 if name == "swipe_down" else -1)
            elif name == "a_down":
                settings.choose()
        elif name in ("swipe_up", "swipe_down"):  # the list follows the finger
            self.scroll += 1 if name == "swipe_up" else -1
        elif name == "a_down":
            self._feed.refresh_usage()


def run(dark, use_led, remote, settings):
    from .led import Led
    from .window import Window

    window = Window(TITLE, "monitor")
    led = Led(window) if use_led else None
    feed = Feed(remote)
    controls = Controls(feed, settings)

    def stop(*_):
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
        if not window.visible:
            feed.visible.clear()
            shown = None
            settings.open = False  # come back to the sessions
            if led:
                led.hidden()
            continue
        if not was_visible:
            shown = None
        feed.visible.set()
        sessions = feed.sessions
        scroll = controls.scroll = max(0, min(controls.scroll, len(sessions or ()) - VISIBLE_CARDS))
        # The clock slot refreshes the relative times on the cards.
        if settings.open:
            content = ("settings", settings.choice, settings.lang, settings.selected)
        else:
            content = (sessions, feed.sessions_error, feed.remote_error, feed.limits,
                       feed.limits_error, settings.lang, scroll, int(time.time() // 20))
        if content != composed:
            composed = content
            if settings.open:
                scene, frames = None, {0: compose_settings(settings).to_wire(dark)}
            else:
                scene, frames = compose(feed, settings.text, scroll), {}
        # Nothing to animate means no redraws.
        animated = scene is not None and scene.animated
        timeout = 1 / FPS if animated else 0.5
        frame = int(time.monotonic() * FPS) % CYCLE if animated else 0
        if window.ready and (force or (content, frame) != shown):
            if frame not in frames:  # the animation loops, so each frame is drawn once
                frames[frame] = animate(scene, frame).to_wire(dark)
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
    args = parser.parse_args()
    settings = Settings(args.lang or i18n.detect())
    if args.snapshot:
        return snapshot(args.snapshot, not args.light,
                        i18n.load(args.lang) if args.lang else settings.text)
    return run(not args.light, not args.no_led, args.remote, settings)


if __name__ == "__main__":
    sys.exit(main())
