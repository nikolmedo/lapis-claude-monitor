"""Tech: a HUD, with the plan usage in a core on the left and session cards on the right."""

import math
import time
from datetime import datetime
from functools import lru_cache

from ..draw import Canvas
from ..hud import Dial, bar, digits, micro, micro_width, outline, panel, stamp
from ..sources import BUSY, CLOSED, NEW, WAITING
from .common import (CYCLE, ICONS, SMALL, STALE_AFTER, TITLE, ago, headline, place, reset_label,
                     start, state_label)

CARDS_X, CARDS_Y, CARD_W, CARD_H, CARD_STEP = 144, 36, 244, 41, 44
VISIBLE = 4  # down to y = 209; the system toolbar starts at 215
SIDE_X, SIDE_W = 6, 124
DIAL = Dial(68, 62, 57)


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
    label = state_label(t, session) + " " + ago(t, now - session.since)
    micro(c, right, y + 26, label, ink=ink, right=True)
    c.text(x, y + 33, SMALL.fit(place(t, session), right - x - micro_width(label) - 8), SMALL, ink)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    sessions = feed.sessions or []
    scene = start(c, feed)
    _side(c, t, feed, now)
    scene.trail_x = _plate(c, CARDS_X, t["headline." + headline(feed)])
    y = CARDS_Y
    for session in sessions[scroll:scroll + VISIBLE]:
        _card(c, t, y, session, now)
        scene.mark(session, y)
        y += CARD_STEP
    if not sessions and feed.sessions is not None:
        outline(c, CARDS_X, CARDS_Y, CARD_W, CARD_H, dotted=True)
        micro(c, CARDS_X + CARD_W // 2, CARDS_Y + 17, t["list.empty"], center=True)
    if len(sessions) > VISIBLE:  # scroll bar
        track = VISIBLE * CARD_STEP - 3
        size = track * VISIBLE // len(sessions)
        c.rect(393, CARDS_Y, 1, track)
        c.rect(392, CARDS_Y + (track - size) * scroll // (len(sessions) - VISIBLE), 3, size)
    if sessions:
        micro(c, 394, 9, t["list.count"].format(count=len(sessions)), right=True)
    if feed.remote_error:
        micro(c, 394, 21, t["list.no_remote"], right=True)
    return scene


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
        for x in range(scene.trail_x + 2 + offset, 346, 8):
            c.rect(x - dy // 2, 6 + dy, 3, 1)
    for y in scene.busy:
        for i in range(4):
            level = 3 + round(9 * (1 + math.sin(math.tau * (frame / 12 * (1 + i % 2) + i * 0.3))))
            c.rect(CARDS_X + 10 + i * 4, y + 31 - level, 3, level)
    if frame % 8 < 5:
        for y in scene.waiting:
            c.rect(CARDS_X + 14, y + 10, 4, 14, ink=False)
            c.rect(CARDS_X + 14, y + 27, 4, 4, ink=False)
    return c
