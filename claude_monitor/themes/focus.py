"""Focus: one session at a time in large type, to read from across the room."""

import time

from ..draw import Canvas, Font
from ..hud import rounded
from ..sources import BUSY, CLOSED, DONE, FAILED, NEW, WAITING
from .common import (CYCLE, ICONS, SMALL, TITLE, ago, headline, place, soft, start, state_label,
                     usage)

VISIBLE = 1  # swiping goes through the sessions
HUGE = Font("LiberationSans-Bold.ttf", 38)
LARGE = Font("LiberationSans-Bold.ttf", 22)
META = Font("LiberationSans-Regular.ttf", 16)
NUMBER = Font("LiberationSans-Bold.ttf", 22)
BOX = 4, 4, 392, 114
ICON_X, ICON_Y = 344, 18


def _zoom(rows, scale):
    return ["".join(ch * scale for ch in row) for row in rows for _ in range(scale)]


BIG_ICONS = {state: _zoom(rows, 3) for state, rows in ICONS.items()}


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    scene = start(c, feed)
    sessions = feed.sessions or []
    urgent = scene.state == WAITING
    rounded(c, *BOX, 12)
    if urgent:
        scene.waiting.append(ICON_Y)
    else:
        x, y, w, h = BOX
        rounded(c, x + 2, y + 2, w - 4, h - 4, 10, ink=False)
        if sessions and scene.state != BUSY:  # animate() draws the moving ones
            c.bitmap(ICON_X, ICON_Y, BIG_ICONS[scene.state])
    ink = not urgent
    c.text(18, 46, HUGE.fit(soft(t["headline." + headline(feed)]), 316), HUGE, ink)
    if sessions:
        session = sessions[scroll]
        c.text(18, 80, LARGE.fit(session.title or t["card.untitled"], 362), LARGE, ink)
        position = f"{scroll + 1}/{len(sessions)}"
        c.text(380, 104, position, META, ink, right=True)
        meta = " · ".join(filter(None, (soft(state_label(t, session)),
                                        ago(t, now - session.since), place(t, session))))
        c.text(18, 104, META.fit(meta, 350 - META.width(position)), META, ink)
    elif feed.sessions is not None:
        c.text(18, 80, META.fit(soft(t["list.empty"]), 362), META, ink)

    x = 18  # how many sessions there are in each state
    for state in (WAITING, BUSY, DONE, FAILED, NEW, CLOSED):
        if count := sum(s.state == state for s in sessions):
            c.bitmap(x, 133, ICONS[state])
            x = c.text(x + 15, 143, str(count), TITLE) + 18
    if feed.remote_error:
        c.text(383, 142, soft(t["list.no_remote"]), SMALL, right=True)

    for i, (name, percent, note) in enumerate(usage(t, feed, now)):
        x, w = 16 + i * 127, 114
        end = c.text(x, 180, "--" if percent is None else f"{percent}%", NUMBER)
        c.text(x + w, 180, SMALL.fit(name, x + w - end - 5), SMALL, right=True)
        c.rect(x, 189, w, 1)
        c.rect(x, 187, round(w * min(percent or 0, 100) / 100), 5)
        c.text(x, 208, SMALL.fit(note, w + 8), SMALL)
    return scene


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    if scene.running:  # a mark runs below the box
        x = 16 + frame * 428 // CYCLE - 60
        left, right = max(16, x), min(384, x + 60)
        c.rect(left, 122, right - left, 3)
        if scene.state == BUSY:
            for i in range(3):
                size = 11 if frame // 2 % 4 == i else 5
                c.rect(ICON_X + 5 + i * 12 - size // 2, ICON_Y + 14 - size // 2, size, size)
    if frame % 8 < 5:
        for y in scene.waiting:
            c.bitmap(ICON_X, y, BIG_ICONS[WAITING], ink=False)
    return c
