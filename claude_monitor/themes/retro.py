"""Retro: windows on the gray desktop of an early black and white computer."""

import math
import time

from ..draw import Canvas
from ..sources import BUSY, WAITING
from .common import (CYCLE, ICONS, SMALL, TITLE, ago, fit_place, headline, soft, start,
                     state_label, usage)

VISIBLE = 4
TOP, BOTTOM = 26, 210
USAGE_X, USAGE_W, LIST_X, LIST_W = 8, 124, 138, 254
ROWS_Y, STEP = TOP + 18, 41
WATCH = 20, 13  # center of the clock in the menu bar


def _gray(c, x, y, w, h):
    for dy in range(h if w > 1 else 0):
        c.bitmap(x, y + dy, [("#." if (y + dy) % 2 else ".#") * (w // 2)])


def _window(c, x, w, title):
    c.rect(x + 2, TOP + 2, w, BOTTOM - TOP, ink=False)  # shadow
    c.rect(x, TOP, w, BOTTOM - TOP, ink=False)
    c.rect(x + 1, TOP + 1, w - 2, BOTTOM - TOP - 2)
    for y in range(TOP + 4, TOP + 15, 2):
        c.rect(x + 4, y, w - 8, 1, ink=False)
    c.rect(x + 10, TOP + 3, 13, 13)  # close box
    c.rect(x + 11, TOP + 4, 11, 11, ink=False)
    c.rect(x + 12, TOP + 5, 9, 9)
    width = SMALL.width(title)
    middle = x + w // 2 + 8
    c.rect(middle - width // 2 - 6, TOP + 3, width + 12, 13)
    c.text(middle - width // 2, TOP + 14, title, SMALL, ink=False)
    c.rect(x, TOP + 17, w, 1, ink=False)


def _row(c, t, y, session, now):
    urgent = session.state == WAITING
    if urgent:
        c.rect(LIST_X + 3, y + 2, LIST_W - 14, STEP - 3, ink=False)
    if session.state not in (BUSY, WAITING):  # animate() draws those two
        c.bitmap(LIST_X + 10, y + 16, ICONS[session.state], ink=False)
    x, right = LIST_X + 30, LIST_X + LIST_W - 16
    title = TITLE.fit(session.title or t["card.untitled"], right - x)
    c.text(x, y + 18, title, TITLE, urgent)
    label = soft(state_label(t, session)) + ", " + ago(t, now - session.since)
    c.text(right, y + 34, label, SMALL, urgent, right=True)
    room = right - x - SMALL.width(label) - 8
    c.text(x, y + 34, fit_place(t, session, SMALL, room), SMALL, urgent)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    scene = start(c, feed)
    sessions = feed.sessions or []
    _gray(c, 4, 4, 392, 210)
    c.rect(4, 4, 392, 18)  # menu bar
    c.rect(4, 22, 392, 1, ink=False)
    c.text(36, 18, soft(t["headline." + headline(feed)]), TITLE, ink=False)
    notes = [soft(t["list.no_remote"])] if feed.remote_error else []
    if sessions:
        notes.append(t["list.count"].format(count=len(sessions)).lower())
    c.text(386, 17, "   ".join(notes), SMALL, ink=False, right=True)

    _window(c, USAGE_X, USAGE_W, t["retro.usage"])
    for i, (name, percent, note) in enumerate(usage(t, feed, now)):
        x, w, y = USAGE_X + 8, USAGE_W - 16, ROWS_Y + 2 + i * 54
        shown = "--" if percent is None else f"{percent}%"
        c.text(x + w, y + 15, shown, TITLE, ink=False, right=True)
        c.text(x, y + 15, SMALL.fit(name, w - TITLE.width(shown) - 4), SMALL, ink=False)
        c.rect(x, y + 20, w, 11, ink=False)
        c.rect(x + 1, y + 21, w - 2, 9)
        lit = round((w - 2) * min(percent or 0, 100) / 100)
        c.rect(x + 1, y + 21, lit, 9, ink=False)
        _gray(c, x + 1, y + 22, max(0, lit - 1), 7)
        c.text(x, y + 44, SMALL.fit(note, w + 4), SMALL, ink=False)

    _window(c, LIST_X, LIST_W, t["retro.sessions"])
    bar_x, bar_h = LIST_X + LIST_W - 11, BOTTOM - TOP - 18
    c.rect(bar_x, TOP + 18, 1, bar_h, ink=False)
    if len(sessions) > VISIBLE:  # scroll bar
        _gray(c, bar_x + 1, TOP + 18, 8, bar_h - 1)
        size = bar_h * VISIBLE // len(sessions)
        top = TOP + 18 + (bar_h - 1 - size) * scroll // (len(sessions) - VISIBLE)
        c.rect(bar_x + 1, top, 9, size, ink=False)
        c.rect(bar_x + 1, top + 1, 9, size - 2)
    for i, session in enumerate(sessions[scroll:scroll + VISIBLE]):
        y = ROWS_Y + i * STEP
        if i:
            for x in range(LIST_X + 4, bar_x - 2, 3):
                c.rect(x, y, 1, 1, ink=False)
        _row(c, t, y, session, now)
        scene.mark(session, y)
    if not sessions and feed.sessions is not None:
        c.text(LIST_X + 10, ROWS_Y + 20, SMALL.fit(soft(t["list.empty"]), LIST_W - 28), SMALL,
               ink=False)
    return scene


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    cx, cy = WATCH
    for dy in range(-6, 7):  # a clock, whose hand turns while an agent works
        for dx in range(-6, 7):
            if 5.2 <= math.hypot(dx, dy) < 6.4:
                c.rect(cx + dx, cy + dy, 1, 1, ink=False)
    angle = math.tau * frame / CYCLE if scene.running else 0
    for r in range(5):
        c.rect(cx + round(r * math.sin(angle)), cy - round(r * math.cos(angle)), 1, 1, ink=False)
    c.rect(cx, cy, 3, 1, ink=False)
    for y in scene.busy:  # a barber pole
        x, top = LIST_X + 9, y + 13
        c.rect(x, top, 14, 16, ink=False)
        for dy in range(14):
            for dx in range(12):
                if (dx + dy + frame) % 8 < 4:
                    c.rect(x + 1 + dx, top + 1 + dy, 1, 1)
    if frame % 8 < 5:
        for y in scene.waiting:
            c.bitmap(LIST_X + 10, y + 16, ICONS[WAITING])
    return c
