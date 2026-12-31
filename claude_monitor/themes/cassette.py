"""Cassette: the tape winds from one reel to the other as the session limit is used."""

import math
import time

from ..draw import Canvas, Font
from ..hud import rounded
from ..sources import BUSY, WAITING
from .common import (CYCLE, ICONS, SMALL, TITLE, ago, fit_place, headline, soft, start,
                     state_label, usage)

VISIBLE = 4
HEADING = Font("LiberationSans-Bold.ttf", 20)
BODY = 6, 6, 192, 118
REELS, REEL_Y = (54, 150), 74
HUB, FULL = 9, 25
LIST_X, LIST_W, LIST_Y, STEP = 206, 188, 6, 52


def _disc(c, cx, cy, radius, ink=True):
    for dy in range(-int(radius), int(radius) + 1):
        half = int(math.sqrt(radius ** 2 - dy ** 2))
        c.rect(cx - half, cy + dy, 2 * half + 1, 1, ink)


def _pack(part):
    """Radius of a reel with this part of the tape: the area is what grows."""
    return math.sqrt(HUB ** 2 + (FULL ** 2 - HUB ** 2) * part) if part else 0


def _cassette(c, t, feed, limit):
    name, percent, note = limit
    x, y, w, h = BODY
    rounded(c, x, y, w, h, 9)
    for sx, sy in ((x + 6, y + 6), (x + w - 9, y + 6), (x + 6, y + h - 9), (x + w - 9, y + h - 9)):
        c.rect(sx, sy, 3, 3, ink=False)  # screws
    rounded(c, x + 14, y + 6, w - 28, 34, 4, ink=False)  # label
    c.text(x + 20, y + 24, HEADING.fit(soft(t["headline." + headline(feed)]), w - 40), HEADING)
    notes = [t["list.count"].format(count=len(feed.sessions)).lower()] if feed.sessions else []
    if feed.remote_error:
        notes.append(soft(t["list.no_remote"]))
    c.text(x + 20, y + 37, " · ".join(notes), SMALL)
    rounded(c, x + 14, y + 42, w - 28, 53, 6, ink=False)  # window
    used = min(percent or 0, 100) / 100
    for cx, part in zip(REELS, (1 - used, used)):
        radius = _pack(part)
        _disc(c, cx, REEL_Y, radius)
        for ring in range(HUB + 4, int(radius) - 1, 4):  # turns of tape
            for step in range(64):
                angle = math.tau * step / 64
                if step % 8 < 3:
                    c.rect(cx + round(ring * math.cos(angle)),
                           REEL_Y + round(ring * math.sin(angle)), 1, 1, ink=False)
        _disc(c, cx, REEL_Y, HUB + 1, ink=False)
    shown = "--" if percent is None else f"{percent}%"
    # Halfway between the edges of the two packs
    middle = (REELS[0] + max(HUB, _pack(1 - used)) + REELS[1] - max(HUB, _pack(used))) / 2
    c.text(round(middle - TITLE.width(shown) / 2), REEL_Y + 5, shown, TITLE)
    text = SMALL.fit(f"{name} · {note}", w - 28)
    c.text(x + (w - SMALL.width(text)) // 2, y + h - 8, text, SMALL, ink=False)


def _track(c, t, y, session, now):
    urgent = session.state == WAITING
    if urgent:
        rounded(c, LIST_X, y, LIST_W, STEP - 4, 6)
    if session.state not in (BUSY, WAITING):  # animate() draws those two
        c.bitmap(LIST_X + 7, y + 8, ICONS[session.state])
    x, room = LIST_X + 26, LIST_W - 32
    c.text(x, y + 17, TITLE.fit(session.title or t["card.untitled"], room), TITLE, not urgent)
    label = soft(state_label(t, session)) + " · " + ago(t, now - session.since)
    c.text(x, y + 31, SMALL.fit(label, room), SMALL, not urgent)
    c.text(x, y + 44, fit_place(t, session, SMALL, room), SMALL, not urgent)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    scene = start(c, feed)
    sessions = feed.sessions or []
    limits = usage(t, feed, now)
    _cassette(c, t, feed, limits[0])
    for i, (name, percent, note) in enumerate(limits[1:]):  # level meters
        y = 130 + i * 42
        end = c.text(8, y + 13, f"{percent}%", TITLE)
        c.text(196, y + 13, SMALL.fit(name, 188 - end), SMALL, right=True)
        lit = round(27 * min(percent, 100) / 100)
        for cell in range(27):
            c.rect(8 + cell * 7, y + 17 if cell < lit else y + 21, 5, 8 if cell < lit else 1)
        c.text(8, y + 37, SMALL.fit(note, 188), SMALL)
    shown = sessions[scroll:scroll + VISIBLE]
    for i, session in enumerate(shown):
        y = LIST_Y + i * STEP
        if i and WAITING not in (session.state, shown[i - 1].state):
            c.rect(LIST_X + 26, y - 3, LIST_W - 32, 1)
        _track(c, t, y, session, now)
        scene.mark(session, y)
    if not sessions and feed.sessions is not None:
        c.text(LIST_X + 4, LIST_Y + 18, SMALL.fit(soft(t["list.empty"]), LIST_W - 8), SMALL)
    return scene


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    turn = math.tau * frame / CYCLE if scene.running else 0
    for cx in REELS:  # hubs, which spin while an agent works
        _disc(c, cx, REEL_Y, HUB)
        _disc(c, cx, REEL_Y, HUB - 2, ink=False)
        for tooth in range(3):
            angle = turn + math.tau * tooth / 3
            for r in range(3, HUB):
                c.rect(cx + round(r * math.cos(angle)) - 1, REEL_Y + round(r * math.sin(angle)) - 1,
                       2, 2)
    for y in scene.busy:  # an equalizer
        for i, (speed, phase) in enumerate(((2, 0), (3, 2), (1, 4), (4, 1))):
            size = 8 + round(5 * math.sin(math.tau * speed * frame / CYCLE + phase))
            c.rect(LIST_X + 5 + i * 4, y + 22 - size, 3, size)
    if frame % 8 < 5:
        for y in scene.waiting:
            c.bitmap(LIST_X + 7, y + 8, ICONS[WAITING], ink=False)
    return c
