"""Terminal: a text console, with room for more sessions than any other theme."""

import time

from ..draw import Canvas, Font
from ..sources import BUSY, CLOSED, DONE, FAILED, NEW, WAITING
from .common import CYCLE, ago, fit_place, headline, start, state_label, usage

VISIBLE = 8
MONO = Font("LiberationMono-Regular.ttf", 12)
BOLD = Font("LiberationMono-Bold.ttf", 12)
COLUMN = MONO.width("0")
LEFT, RIGHT, TOP, STEP = 8, 391, 80, 16
BAR = 14  # characters
MARKS = {DONE: "+", FAILED: "x", NEW: "*", CLOSED: "-"}


def _row(c, t, y, session, now):
    urgent = session.state == WAITING
    if urgent:
        c.rect(LEFT - 4, y, RIGHT - LEFT + 5, STEP)
    ink, font = not urgent, BOLD if urgent else MONO
    if session.state in MARKS:  # animate() draws the others
        c.text(LEFT, y + 12, MARKS[session.state], font, ink)
    c.text(LEFT + 2 * COLUMN, y + 12, state_label(t, session).lower(), font, ink)
    age = ago(t, now - session.since)
    c.text(RIGHT - 4, y + 12, age, font, ink, right=True)
    x, room = LEFT + 13 * COLUMN, RIGHT - 4 - font.width(age) - COLUMN
    x = c.text(x, y + 12, font.fit(session.title or t["card.untitled"], room - x), font, ink)
    if room - x > 6 * COLUMN:
        where = fit_place(t, session, MONO, room - x - 3 * COLUMN)
        c.text(x + COLUMN, y + 12, f"({where})", MONO, ink)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    scene = start(c, feed)
    sessions = feed.sessions or []
    scene.trail_x = c.text(LEFT, 17, "$ " + t["headline." + headline(feed)].lower(), BOLD) + 3
    notes = [t["list.no_remote"].lower()] if feed.remote_error else []
    if len(sessions) > VISIBLE:
        notes.append(f"{scroll + 1}-{scroll + VISIBLE}/{len(sessions)}")
    elif sessions:
        notes.append(t["list.count"].format(count=len(sessions)).lower())
    c.text(RIGHT - 4, 17, "  ".join(notes), MONO, right=True)
    for i, (name, percent, note) in enumerate(usage(t, feed, now)):
        y = 34 + i * 15
        c.text(LEFT, y, MONO.fit(name.lower(), 11 * COLUMN), MONO)
        lit = round(BAR * min(percent or 0, 100) / 100)
        x = c.text(LEFT + 12 * COLUMN, y, "[" + "|" * lit, BOLD)
        c.text(x, y, "." * (BAR - lit) + "]", MONO)
        shown = "--" if percent is None else f"{percent}%"
        x = c.text(LEFT + (BAR + 19) * COLUMN, y, shown, BOLD, right=True) + 2 * COLUMN
        c.text(x, y, MONO.fit(note.lower(), RIGHT - x), MONO)
    for x in range(LEFT - 4, RIGHT, 6):
        c.rect(x, 74, 3, 1)
    for i, session in enumerate(sessions[scroll:scroll + VISIBLE]):
        _row(c, t, TOP + i * STEP, session, now)
        scene.mark(session, TOP + i * STEP)
    if not sessions and feed.sessions is not None:
        c.text(LEFT, TOP + 12, t["list.empty"].lower(), MONO)
    return scene


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    if not scene.running or frame % 8 < 4:  # the cursor blinks while an agent works
        c.rect(scene.trail_x, 7, COLUMN, 12)
    for y in scene.busy:
        c.text(LEFT, y + 12, "|/-\\"[frame // 2 % 4], BOLD)
    if frame % 8 < 5:
        for y in scene.waiting:
            c.text(LEFT, y + 12, "!", BOLD, ink=False)
    return c
