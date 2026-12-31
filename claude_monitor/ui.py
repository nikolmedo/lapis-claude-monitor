"""400x240 HUD: core with the plan usage on the left, sessions on the right.

`compose` draws the static scene; `animate` adds the motion of each frame.

On-screen text comes from `languages/` as `t`, a dict made by `i18n.load`.
"""

import math
import time
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

from . import __version__
from .draw import Canvas, Font
from .hud import (Dial, bar, digits, key_cap, micro, micro_width, outline, panel, rounded,
                  stamp)
from .settings import ROWS
from .sources import BUSY, CLOSED, DONE, FAILED, NEW, WAITING
from .updates import READY

FPS = 8
CYCLE = 24  # frames until the whole animation repeats
CARDS_X, CARDS_Y, CARD_W, CARD_H, CARD_STEP = 144, 36, 244, 41, 44
VISIBLE_CARDS = 4  # down to y = 209; the system toolbar starts at 215
SIDE_X, SIDE_W = 6, 124
PROMPT = 144, 124, 244, 86  # x, y, width, height of the question about an update
STALE_AFTER = 900

HEADING = Font("LiberationSans-Bold.ttf", 24)
TITLE = Font("LiberationSans-Bold.ttf", 15)
SMALL = Font("LiberationSans-Regular.ttf", 12)
KEY = Font("LiberationSans-Bold.ttf", 13)
DIAL = Dial(68, 62, 57)

# What a waiting session asks for -> its text in the [state] section
WAITING_FOR = {"permission prompt": "approve", "input needed": "answer",
               "sandbox request": "approve", "worker request": "approve"}
ICONS = {
    WAITING: ["....##....", "....##....", "....##....", "....##....", "....##....",
              "....##....", "..........", "....##....", "....##...."],
    BUSY: ["##........", "####......", "######....", "########..", "##########",
           "########..", "######....", "####......", "##........"],
    DONE: ["..........", ".........#", "........##", ".......##.", "#.....##..",
           "##...##...", ".##.##....", "..###.....", "...#......"],
    FAILED: ["##......##", ".##....##.", "..##..##..", "...####...", "....##....",
             "...####...", "..##..##..", ".##....##.", "##......##"],
    NEW: ["....##....", "....##....", "....##....", "....##....", "##########",
          "....##....", "....##....", "....##....", "....##...."],
    CLOSED: ["..........", "..........", "..........", "##########", "##########",
             "..........", "..........", "..........", ".........."],
}

# Drawn by _arrows, because the font's own are unclear at this size
ARROWS = {
    "↑": ["...##...", "..####..", ".######.", "...##...", "...##...", "...##...", "...##...",
          "...##..."],
    "↓": ["...##...", "...##...", "...##...", "...##...", "...##...", ".######.", "..####..",
          "...##..."],
    "‹": ["....##", "...##.", "..##..", ".##...", ".##...", "..##..", "...##.", "....##"],
    "›": ["##....", ".##...", "..##..", "...##.", "...##.", "..##..", ".##...", "##...."],
}


def ago(t, seconds):
    minutes = max(0, int(seconds // 60))
    if minutes < 1:
        return t["time.now"]
    if minutes < 60:
        return t["time.minutes"].format(minutes=minutes)
    if minutes < 1440:
        return t["time.hours"].format(hours=minutes // 60, minutes=f"{minutes % 60:02d}")
    return t["time.days"].format(days=minutes // 1440)


def reset_label(t, limit, now, short=False):
    """When a limit resets. `short` is for the session limit, always hours away."""
    if not limit.resets:
        return limit.resets_text or t["time.no_reset"]
    when = limit.resets.astimezone()
    time_, weekday = f"{when:%H:%M}", t["days"][when.weekday()]
    if when.date() == now.date():
        return time_ if short else t["time.today"].format(time=time_)
    if short:
        return t["time.weekday"].format(weekday=weekday, time=time_)
    return t["time.date"].format(weekday=weekday, day=when.day,
                                 month=t["months"][when.month - 1], time=time_)


def overall(sessions):
    """Overall state for the LED: permission request > running > nothing running."""
    if sessions is None:
        return None  # no data yet: LED off
    states = {s.state for s in sessions}
    if WAITING in states:
        return WAITING
    if BUSY in states:
        return BUSY
    return DONE


@dataclass
class Scene:
    rows: list
    state: str | None
    busy_cards: list  # y of the cards with an equalizer
    waiting_cards: list
    hatch_x: int
    running: bool  # at least one agent is working, even if its card is off screen

    @property
    def animated(self):
        return self.running or bool(self.waiting_cards)


def _side(c, t, feed, now):
    """Core with the 5-hour session limit, and the weekly bars."""
    local = datetime.fromtimestamp(now).astimezone()
    main = feed.limits[0] if feed.limits else None
    stamp(c.rows, DIAL.gauge(main.percent if main else 0))
    micro(c, 68, 34, t["usage.session"], center=True)
    digits(c, 68, 46, str(main.percent) if main else "--")
    micro(c, 68, 84, t["usage.used" if main else "usage.quota"], center=True)
    if main and now - feed.limits_at > STALE_AFTER:
        text = t["usage.stale"].format(ago=ago(t, now - feed.limits_at))
    elif main:
        text = t["usage.resets"].format(when=reset_label(t, main, local, short=True))
    else:
        text = t["usage.unavailable" if feed.limits_error else "usage.loading"]
    micro(c, 68, 127, text, center=True)
    y = 146
    for limit in feed.limits[1:3]:
        name = (t["usage.week"] if limit.name == "week"
                else t["usage.week_model"].format(model=limit.name))
        micro(c, SIDE_X, y, name[:14])
        micro(c, SIDE_X + SIDE_W, y, f"{limit.percent}%", right=True)
        bar(c, SIDE_X, y + 10, SIDE_W + 2, 6, limit.percent)
        micro(c, SIDE_X, y + 20, reset_label(t, limit, local))
        y += 35


def _plate(c, x, text):
    """Slanted title plate. Returns its right end."""
    width = micro_width(text, 2) + 26
    for dy in range(24):
        c.rect(x, 6 + dy, width - dy // 2, 1)
    micro(c, x + 8, 12, text, 2, ink=False)
    return x + width


def _header(c, t, feed, state):
    """Plate with the overall state. Returns its right end."""
    headline = state if feed.sessions else "quiet"
    if feed.sessions_error:
        headline = "no_data" if feed.sessions is None else "disconnected"
    elif feed.sessions is None:
        headline = "loading"
    return _plate(c, CARDS_X, t["headline." + headline])


def _card(c, t, y, session, now):
    urgent = session.state == WAITING
    if urgent:
        panel(c, CARDS_X, y, CARD_W, CARD_H)
    else:
        outline(c, CARDS_X, y, CARD_W, CARD_H, dotted=session.state in (CLOSED, NEW))
    ink = not urgent
    if session.state not in (BUSY, WAITING):  # animate() draws those two
        c.bitmap(CARDS_X + 12, y + 16, ICONS[session.state], ink)
    x, right = CARDS_X + 34, CARDS_X + CARD_W - 10
    c.text(x, y + 17, TITLE.fit(session.title or t["card.untitled"], right - x), TITLE, ink)
    state = WAITING_FOR.get(session.detail, WAITING) if urgent else session.state
    label = t["state." + state] + " " + ago(t, now - session.since)
    origin = t["card." + session.origin] if session.origin else ""
    place = " · ".join(filter(None, (origin, session.project)))
    micro(c, right, y + 26, label, ink=ink, right=True)
    c.text(x, y + 33, SMALL.fit(place, right - x - micro_width(label) - 8), SMALL, ink)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    sessions = feed.sessions or []
    state = overall(feed.sessions)
    _side(c, t, feed, now)
    hatch_x = _header(c, t, feed, state)
    scene = Scene(c.rows, state, [], [], hatch_x, any(s.state == BUSY for s in sessions))
    y = CARDS_Y
    for session in sessions[scroll:scroll + VISIBLE_CARDS]:
        _card(c, t, y, session, now)
        if session.state == BUSY:
            scene.busy_cards.append(y)
        elif session.state == WAITING:
            scene.waiting_cards.append(y)
        y += CARD_STEP
    if not sessions and feed.sessions is not None:
        outline(c, CARDS_X, CARDS_Y, CARD_W, CARD_H, dotted=True)
        micro(c, CARDS_X + CARD_W // 2, CARDS_Y + 17, t["list.empty"], center=True)
    if len(sessions) > VISIBLE_CARDS:  # scroll bar
        track = VISIBLE_CARDS * CARD_STEP - 3
        size = track * VISIBLE_CARDS // len(sessions)
        c.rect(393, CARDS_Y, 1, track)
        c.rect(392, CARDS_Y + (track - size) * scroll // (len(sessions) - VISIBLE_CARDS), 3, size)
    if sessions:
        micro(c, 394, 9, t["list.count"].format(count=len(sessions)), right=True)
    if feed.remote_error:
        micro(c, 394, 21, t["list.no_remote"], right=True)
    return scene


def _arrows_width(text, font):
    return sum(len(ARROWS[ch][0]) if ch in ARROWS else font.width(ch) for ch in text)


def _arrows(c, x, baseline, text, font, ink=True):
    """Text that may contain the characters in ARROWS."""
    for char in text:
        if char in ARROWS:
            c.bitmap(x, baseline - 9, ARROWS[char], ink)
            x += len(ARROWS[char][0])
        else:
            x = c.text(x, baseline, char, font, ink)


def _keys(c, y, left, right, a_text, click_text, click):
    """What A and the fingerprint sensor do, between `left` and `right`."""
    c.text(key_cap(c, left, y, "A", KEY) + 6, y + 15, a_text, KEY)
    x = right - KEY.width(click_text)
    c.text(x, y + 15, click_text, KEY)
    key_cap(c, x - 6 - max(21, KEY.width(click) + 12), y, click, KEY)


def compose_settings(settings, updater):
    """The settings screen. It never moves, so it needs no `animate`."""
    c, t = Canvas(), settings.text
    for y, knob in ((20, 23), (28, 31), (36, 25)):  # sliders icon
        c.rect(16, y - 1, 21, 2)
        rounded(c, knob - 3, y - 4, 7, 7, 3)
    c.text(44, 37, t["settings.title"], HEADING)
    c.text(382, 34, "v" + __version__, TITLE, right=True)
    c.rect(16, 47, 368, 1)
    c.rect(16, 179, 368, 1)
    language = settings.lang_name
    if not settings.choice:
        language = t["settings.automatic"].format(language=language)
    values = {"language": f"‹ {language} ›",
              "updates": t["update." + updater.state].format(version=updater.version)}
    for i, row in enumerate(ROWS):
        y = 65 + i * 32
        active = i == settings.row
        if active:
            rounded(c, 10, y - 14, 380, 29, 8)
        end = c.text(21, y + 5, t["settings." + row], TITLE, not active)
        value = TITLE.fit(values[row], 376 - end - 12)
        _arrows(c, 376 - _arrows_width(value, TITLE), y + 5, value, TITLE, not active)
    if ROWS[settings.row] == "language":
        action = t["settings.change"]
    else:
        action = t["update.restart" if updater.state == READY else "update.check"]
    _keys(c, 188, 16, 383, action, t["settings.close"], t["settings.click"])
    hint = t["settings.select"]
    _arrows(c, 206 - _arrows_width(hint, SMALL) // 2, 202, hint, SMALL)
    return c


def draw_prompt(c, t, version):
    """Ask to restart, over the lower cards. The headline and the first cards stay visible."""
    x, y, w, h = PROMPT
    c.rect(x - 4, y - 3, w + 8, h + 6, ink=False)
    rounded(c, x, y, w, h, 10)
    rounded(c, x + 2, y + 2, w - 4, h - 4, 8, ink=False)
    c.text(x + 14, y + 25, t["update.title"].format(version=version), TITLE)
    c.text(x + 14, y + 44, t["update.question"], SMALL)
    _keys(c, y + 56, x + 12, x + w - 13, t["update.restart"], t["update.later"],
          t["settings.click"])


@lru_cache(maxsize=None)
def _core(state, running, frame):
    """Inner ring: spins only while an agent is working, otherwise still."""
    if running:  # two arcs in opposite directions
        turn = frame / CYCLE
        return DIAL.layer(lambda r, t: (43 <= r < 46 and (t - turn) % 0.5 < 0.17)
                          or (39.5 <= r < 41 and (t + turn) % 1 < 0.3))
    if state is None:
        return DIAL.layer(lambda r, t: 42 <= r < 43 and t * 36 % 1 < 0.4)
    return DIAL.layer(lambda r, t: 42 <= r < 44)


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    stamp(c.rows, _core(scene.state, scene.running, frame if scene.running else 0))
    # Header trail: moves only while an agent is working.
    offset = frame % 8 if scene.running else 0
    for dy in range(24):
        for x in range(scene.hatch_x + 2 + offset, 346, 8):
            c.rect(x - dy // 2, 6 + dy, 3, 1)
    for y in scene.busy_cards:
        for i in range(4):
            level = 3 + round(9 * (1 + math.sin(math.tau * (frame / 12 * (1 + i % 2) + i * 0.3))))
            c.rect(CARDS_X + 10 + i * 4, y + 31 - level, 3, level)
    if frame % 8 < 5:
        for y in scene.waiting_cards:
            c.rect(CARDS_X + 14, y + 10, 4, 14, ink=False)
            c.rect(CARDS_X + 14, y + 27, 4, 4, ink=False)
    return c
