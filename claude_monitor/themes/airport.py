"""Airport: a departures board, with a letter on each flap."""

import time

from ..draw import Canvas, Font
from ..sources import WAITING
from .common import (CYCLE, ICONS, SMALL, TITLE, ago, headline, place, soft, start, state_label,
                     usage)

VISIBLE = 4
BIG = Font("LiberationMono-Bold.ttf", 22)
FLAP = Font("LiberationMono-Bold.ttf", 14)
SPLIT = 9, 18  # width and height of a flap, with its gap
LARGE = 16, 27
TITLE_X, TITLE_CELLS = 26, 28
STATE_X, STATE_CELLS = 286, 11
ROWS_Y, STEP = 48, 33
ROUTE = 38
PLANE = ["...##......", "....##.....", "#...###....", "##..####...", "##########.",
         "###########", "##########.", "##..####...", "#...###....", "....##.....",
         "...##......"]


def _flaps(c, x, y, text, cells, font, size, baseline, solid=False):
    """Text on flaps. `solid` fills the ones that have a letter."""
    text = text.upper()
    if len(text) > cells:
        text = text[:cells - 1].rstrip() + "…"
    w, h = size[0] - 1, size[1] - 1
    for i, char in enumerate(text.ljust(cells)):
        left, filled = x + i * size[0], solid and char != " "
        if filled:
            c.rect(left, y, w, h)
        else:  # the edges, and the hinge between two flaps
            c.rect(left + 1, y, w - 2, 1)
            c.rect(left + 1, y + h - 1, w - 2, 1)
            if i:
                c.rect(left - 1, y + h // 2, 1, 1)
        c.text(left + (w - font.width(char) + 1) // 2, y + baseline, char, font, not filled)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    scene = start(c, feed)
    sessions = feed.sessions or []
    _flaps(c, 8, 6, t["headline." + headline(feed)], 14, BIG, LARGE, 20,
           solid=True)
    if sessions:
        c.text(390, 17, t["list.count"].format(count=len(sessions)).lower(), TITLE, right=True)
    if feed.remote_error:
        c.text(390, 31, soft(t["list.no_remote"]), SMALL, right=True)

    for i, session in enumerate(sessions[scroll:scroll + VISIBLE]):
        y = ROWS_Y + i * STEP
        if session.state != WAITING:  # animate() makes this one blink
            c.bitmap(10, y + 4, ICONS[session.state])
        _flaps(c, TITLE_X, y, session.title or t["card.untitled"], TITLE_CELLS, FLAP, SPLIT, 13)
        _flaps(c, STATE_X, y, state_label(t, session), STATE_CELLS, FLAP, SPLIT, 13)
        c.text(TITLE_X, y + 28, SMALL.fit(place(t, session), 250), SMALL)
        c.text(STATE_X, y + 28, ago(t, now - session.since), SMALL)
        scene.mark(session, y)
    if not sessions and feed.sessions is not None:
        for i in range(VISIBLE):
            for x, cells in ((TITLE_X, TITLE_CELLS), (STATE_X, STATE_CELLS)):
                _flaps(c, x, ROWS_Y + i * STEP, "", cells, FLAP, SPLIT, 13)
        c.text(TITLE_X, ROWS_Y + 29, SMALL.fit(soft(t["list.empty"]), 340), SMALL)

    for i, (name, percent, note) in enumerate(usage(t, feed, now)):
        x = 8 + i * 130
        c.rect(x, 180, 122, 1)
        c.rect(x, 179, round(122 * min(percent or 0, 100) / 100), 3)
        _flaps(c, x, 184, ("--" if percent is None else f"{percent}%").rjust(4), 4, FLAP, SPLIT, 13)
        c.text(x + 41, 197, SMALL.fit(name, 81), SMALL)
        c.text(x, 212, SMALL.fit(note, 122), SMALL)
    return scene


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    plane = 8 + (frame * 373 // (CYCLE - 1) if scene.running else 0)
    for x in range(plane + 16, 392, 6):  # the route still ahead
        c.rect(x, ROUTE + 2, 2, 1)
    c.bitmap(plane, ROUTE - 3, PLANE)
    for y in scene.busy:  # flaps turn one after another
        cell = frame // 2
        if cell < STATE_CELLS:
            x = STATE_X + cell * SPLIT[0]
            c.rect(x, y + 1, 8, 15, ink=False)
            c.rect(x, y + (9 if frame % 2 else 3), 8, 5)
    if frame % 8 < 5:
        for y in scene.waiting:
            c.bitmap(10, y + 4, ICONS[WAITING])
            width = STATE_CELLS * SPLIT[0] + 3
            mask = (1 << width) - 1 << 400 - STATE_X + 2 - width
            for row in range(y, y + 17):  # its state is lit
                c.rows[row] ^= mask
    return c
