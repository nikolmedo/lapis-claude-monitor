"""Clean: plain type and thin lines, one row per session and the usage below."""

import time

from ..draw import Canvas, Font
from ..hud import rounded
from ..sources import BUSY, WAITING
from .common import (CYCLE, ICONS, SMALL, TITLE, ago, fit_place, headline, soft, start,
                     state_label, usage)

VISIBLE = 4
HEADING = Font("LiberationSans-Bold.ttf", 24)
LEFT, RIGHT, TOP, STEP = 16, 383, 46, 30


def _row(c, t, y, session, now):
    urgent = session.state == WAITING
    if urgent:
        rounded(c, 8, y + 1, 384, STEP - 2, 8)
    if session.state not in (BUSY, WAITING):  # animate() draws those two
        c.bitmap(LEFT + 2, y + 11, ICONS[session.state], True)
    label = soft(state_label(t, session)) + " · " + ago(t, now - session.since)
    c.text(RIGHT - 4, y + 20, label, SMALL, not urgent, right=True)
    room = RIGHT - 4 - SMALL.width(label) - 12
    x = c.text(38, y + 20, TITLE.fit(session.title or t["card.untitled"], room - 38), TITLE,
               not urgent)
    if room - x - 8 > 40:
        c.text(x + 8, y + 20, fit_place(t, session, SMALL, room - x - 8), SMALL, not urgent)


def _usage(c, t, feed, now):
    for i, (name, percent, note) in enumerate(usage(t, feed, now)):
        x, w = LEFT + i * 127, 114
        shown = "--" if percent is None else f"{percent}%"
        c.text(x + w, 185, shown, TITLE, right=True)
        c.text(x, 185, SMALL.fit(name, w - TITLE.width(shown) - 6), SMALL)
        c.rect(x, 192, w, 1)
        c.rect(x, 190, round(w * min(percent or 0, 100) / 100), 5)
        c.text(x, 209, SMALL.fit(note, w + 8), SMALL)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    scene = start(c, feed)
    sessions = feed.sessions or []
    c.text(LEFT, 33, soft(t["headline." + headline(feed)]), HEADING)
    notes = [soft(t["list.no_remote"])] if feed.remote_error else []
    if sessions:
        notes.append(t["list.count"].format(count=len(sessions)).lower())
    c.text(RIGHT, 32, " · ".join(notes), SMALL, right=True)
    c.rect(LEFT, 42, RIGHT - LEFT + 1, 1)
    c.rect(LEFT, 169, RIGHT - LEFT + 1, 1)
    for i, session in enumerate(sessions[scroll:scroll + VISIBLE]):
        _row(c, t, TOP + i * STEP, session, now)
        scene.mark(session, TOP + i * STEP)
    if not sessions and feed.sessions is not None:
        c.text(LEFT, TOP + 20, soft(t["list.empty"]), SMALL)
    if len(sessions) > VISIBLE:  # scroll bar
        size = VISIBLE * STEP * VISIBLE // len(sessions)
        top = (VISIBLE * STEP - size) * scroll // (len(sessions) - VISIBLE)
        c.rect(393, TOP + top, 2, size)
    _usage(c, t, feed, now)
    return scene


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    if scene.running:  # a mark runs along the line below the headline
        width = RIGHT - LEFT + 1
        x = LEFT + frame * (width + 60) // CYCLE - 60
        left, right = max(LEFT, x), min(RIGHT + 1, x + 60)
        c.rect(left, 41, right - left, 3)
    for y in scene.busy:
        for i in range(3):
            size = 5 if frame // 2 % 4 == i else 2
            c.rect(LEFT + 3 + i * 5 - size // 2, y + 16 - size // 2, size, size)
    if frame % 8 < 5:
        for y in scene.waiting:
            c.bitmap(LEFT + 2, y + 11, ICONS[WAITING], ink=False)
    return c
