"""Aquarium: every session is a fish, and the plants grow with the usage."""

import math
import time

from ..draw import Canvas, Font
from ..hud import rounded
from ..sources import BUSY, CLOSED, DONE, FAILED, NEW, WAITING
from .common import (CYCLE, SMALL, TITLE, ago, fit_place, headline, soft, start, state_label,
                     usage)

VISIBLE = 4
HEADING = Font("LiberationSans-Bold.ttf", 22)
SURFACE, SAND = 36, 171
ZONE_X, ZONE_W, ZONE_Y, ZONE_H = (10, 206), 184, 47, 62
FISH_W, FISH_H = 36, 19
SWIM = 33  # pixels a working fish swims each way
BOAT = ["........#.........", "........##........", "........###.......", "........####......",
        "........#####.....", "........######....", "........#.........", "##################",
        ".################.", "..##############..", "...############..."]


def _sprite(test, w=FISH_W, h=FISH_H):
    return ["".join(".#"[bool(test(x, y))] for x in range(w)) for y in range(h)]


def _fish(species, asleep=False):
    """A fish that looks right. Each species has its own pattern."""
    def ink(x, y):
        dx, dy = (x - 21.5) / 14, (y - 9) / 8.6
        body = math.hypot(dx, dy)
        if body > 1:  # tail, a triangle with a notch
            depth = 9 - x
            return 0 <= depth and abs(y - 9) <= depth + 1 and x >= 3 - abs(y - 9) // 2
        if body > 0.86:
            return True
        if asleep and y == 8 and 27 <= x <= 31:
            return True
        if not asleep and 28 <= x <= 30 and 6 <= y <= 8:
            return True
        if x > 25:
            return x == 26 and abs(y - 9) < 6  # gill
        return ((x // 3) % 2, (x % 4 == 1 and y % 4 == 1) or (x % 4 == 3 and y % 4 == 3),
                y > 9 or (x + y) % 2)[species]
    return _sprite(ink)


def _bones(x, y):
    if x >= 26:  # head
        r = math.hypot(x - 27, y - 9)
        return r < 7.5 and not (28 <= x <= 30 and 6 <= y <= 8)
    if x <= 6:  # tail
        return abs(y - 9) <= 7 - x
    return 8 <= y <= 9 or (x % 5 < 2 and abs(y - 9) <= 2 + x // 5)


def _egg(x, y):
    r = math.hypot(x - 18, y - 9)
    return 7.6 < r < 9.2 or (abs(x - 18) < 4 and abs(y - 9) < 1) or (x == 18 and abs(y - 9) < 4)


def _shell(x, y):
    r, turn = math.hypot(x - 18, y - 17), math.atan2(17 - y, x - 18)
    return y <= 17 and (13.4 < r < 15 or y == 17 and r < 15
                        or r < 14 and (turn / math.pi * 7) % 1 < 0.22)


FISH = [_fish(i) for i in range(3)]
FISH_LEFT = [[row[::-1] for row in fish] for fish in FISH]
STILL = {DONE: [_fish(i, asleep=True) for i in range(3)], FAILED: [_sprite(_bones)] * 3,
         NEW: [_sprite(_egg)] * 3, CLOSED: [_sprite(_shell)] * 3}


def _species(session):
    return sum(str(session.id).encode()) % 3


def _plant(c, x, height):
    """A ribbon of seaweed, thinner at the tip."""
    for i in range(height):
        c.rect(x + round(2.6 * math.sin(i / 3.2)), SAND + 39 - i, min(4, 1 + (height - i) // 2), 1)


def _zone(c, t, x, y, session, now, scene):
    species, urgent = _species(session), session.state == WAITING
    if session.state == BUSY:
        scene.busy.append((x, y, species))
    elif urgent:
        scene.waiting.append((x, y))
        c.bitmap(x + 2, y + 5, FISH[species])
    else:
        c.bitmap(x + 14, y + 7, STILL[session.state][species])
        if session.state == DONE:  # asleep
            for zx, zy, size in ((54, 7, 4), (61, 0, 6)):
                c.rect(x + zx, y + zy, size, 1)
                c.rect(x + zx, y + zy + size - 1, size, 1)
                for d in range(size):
                    c.rect(x + zx + size - 1 - d, y + zy + d, 1, 1)
    label = soft(state_label(t, session))
    left = x + 82
    if urgent:
        rounded(c, left - 5, y, min(SMALL.width(label) + 10, ZONE_W - 77), 16, 5)
    c.text(left, y + 12, SMALL.fit(label, ZONE_W - 82), SMALL, not urgent)
    c.text(left, y + 27, ago(t, now - session.since), SMALL)
    c.text(x, y + 43, TITLE.fit(session.title or t["card.untitled"], ZONE_W), TITLE)
    c.text(x, y + 57, fit_place(t, session, SMALL, ZONE_W), SMALL)


def compose(feed, t, scroll=0, now=None):
    now = now or time.time()
    c = Canvas()
    scene = start(c, feed)
    sessions = feed.sessions or []
    c.text(10, 28, HEADING.fit(soft(t["headline." + headline(feed)]), 220), HEADING)
    notes = [soft(t["list.no_remote"])] if feed.remote_error else []
    if sessions:
        notes.append(t["list.count"].format(count=len(sessions)).lower())
    c.text(388, 24, "   ".join(notes), SMALL, right=True)

    for i, session in enumerate(sessions[scroll:scroll + VISIBLE]):
        _zone(c, t, ZONE_X[i % 2], ZONE_Y + i // 2 * ZONE_H, session, now, scene)
    if not sessions and feed.sessions is not None:
        text = SMALL.fit(soft(t["list.empty"]), 380)
        c.text(200 - SMALL.width(text) // 2, 104, text, SMALL)

    for x in range(4, 396):  # sand
        c.rect(x, SAND + round(1.5 * math.sin(x / 19)), 1, 1)
        if x % 7 == 3:
            c.rect(x, SAND + 4 + x * 5 % 3, 1, 1)
    for i, (name, percent, note) in enumerate(usage(t, feed, now)):
        x = 10 + i * 129
        for y in range(SAND + 8, SAND + 40, 4):  # a stake as tall as the full limit
            c.rect(x, y, 1, 2)
        if percent:
            _plant(c, x + 6, max(2, round(32 * min(percent, 100) / 100)))
        shown = "--" if percent is None else f"{percent}%"
        end = c.text(x + 18, 195, shown, TITLE)
        c.text(end + 5, 195, SMALL.fit(name, x + 124 - end - 5), SMALL)
        c.text(x + 18, 209, SMALL.fit(note, 107), SMALL)
    return scene


def animate(scene, frame=0):
    frame %= CYCLE
    c = Canvas()
    c.rows = list(scene.rows)
    drift = frame if scene.running else 0
    for x in range(4, 396):  # waves, which move while an agent works
        c.rect(x, SURFACE + round(1.6 * math.sin(math.tau * (x - drift) / 24)), 1, 2)
    bob = round(math.sin(math.tau * drift / CYCLE))
    c.bitmap(246, SURFACE - 11 + bob, BOAT)
    for x, y, species in scene.busy:
        half = CYCLE // 2
        right = frame < half
        step = frame if right else CYCLE - frame
        left = x + step * SWIM // half
        c.bitmap(left, y + 6, (FISH if right else FISH_LEFT)[species])
        rise = frame % half  # a bubble leaves the mouth
        bubble = left + FISH_W + 1 if right else left - 4
        if x <= bubble and rise < 7:
            c.rect(bubble + 1, y + 11 - rise, 1, 3)
            c.rect(bubble, y + 12 - rise, 3, 1)
    if frame % 8 < 5:
        for x, y in scene.waiting:  # it calls you
            rounded(c, x + 46, y - 1, 21, 20, 6)
            for d in range(6):
                c.rect(x + 41 + d, y + 13, 1, d // 2 + 1)
            c.rect(x + 55, y + 3, 3, 8, ink=False)
            c.rect(x + 55, y + 13, 3, 3, ink=False)
    return c
