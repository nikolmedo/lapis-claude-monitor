"""HUD building blocks: pixel font, segment digits, rings and card plates."""

import math
import unicodedata

from .draw import WIDTH

# 5x7 techno font; each number is one 5-bit row.
_GLYPHS = {
    "A": "31 17 17 31 17 17 17", "B": "30 17 17 30 17 17 30", "C": "31 16 16 16 16 16 31",
    "D": "30 17 17 17 17 17 30", "E": "31 16 16 30 16 16 31", "F": "31 16 16 30 16 16 16",
    "G": "31 16 16 23 17 17 31", "H": "17 17 17 31 17 17 17", "I": "14 4 4 4 4 4 14",
    "J": "1 1 1 1 17 17 31", "K": "17 18 20 24 20 18 17", "L": "16 16 16 16 16 16 31",
    "M": "17 27 21 21 17 17 17", "N": "17 25 21 19 17 17 17", "O": "31 17 17 17 17 17 31",
    "P": "31 17 17 31 16 16 16", "Q": "31 17 17 17 21 18 29", "R": "31 17 17 31 20 18 17",
    "S": "31 16 16 31 1 1 31", "T": "31 4 4 4 4 4 4", "U": "17 17 17 17 17 17 31",
    "V": "17 17 17 17 17 10 4", "W": "17 17 17 21 21 27 17", "X": "17 17 10 4 10 17 17",
    "Y": "17 17 10 4 4 4 4", "Z": "31 1 2 4 8 16 31", "0": "31 17 19 21 25 17 31",
    "1": "4 12 4 4 4 4 14", "2": "31 1 1 31 16 16 31", "3": "31 1 1 15 1 1 31",
    "4": "17 17 17 31 1 1 1", "5": "31 16 16 31 1 1 31", "6": "31 16 16 31 17 17 31",
    "7": "31 1 2 4 4 4 4", "8": "31 17 17 31 17 17 31", "9": "31 17 17 31 1 1 31",
    "%": "25 25 2 4 8 19 19", ":": "0 4 4 0 4 4 0", "-": "0 0 0 31 0 0 0",
    "/": "1 1 2 4 8 16 16", ".": "0 0 0 0 0 12 12", "?": "31 1 1 7 4 0 4", " ": "0 0 0 0 0 0 0",
}
_GLYPHS = {k: [int(n) for n in v.split()] for k, v in _GLYPHS.items()}


def micro_width(text, scale=1):
    return max(0, len(unicodedata.normalize("NFC", text.upper())) * 6 - 1) * scale


def micro(c, x, y, text, scale=1, ink=True, right=False, center=False):
    """Uppercase text; `y` is the top row of the letters."""
    if right or center:
        x -= micro_width(text, scale) // (2 if center else 1)
    for char in unicodedata.normalize("NFC", text.upper()):
        base, *marks = unicodedata.normalize("NFD", char)
        for dy, bits in enumerate(_GLYPHS.get(base, _GLYPHS["?"])):
            for dx in range(5):
                if bits >> (4 - dx) & 1:
                    c.rect(x + dx * scale, y + dy * scale, scale, scale, ink)
        for mark in marks:
            if mark == "\u0301":  # acute accent
                c.rect(x + 2 * scale, y - 2 * scale, 2 * scale, scale, ink)
            elif mark == "\u0300":  # grave accent
                c.rect(x + scale, y - 2 * scale, 2 * scale, scale, ink)
            elif mark == "\u0303":  # tilde, as in Ñ
                c.rect(x + scale, y - 2 * scale, 3 * scale, scale, ink)
            elif mark == "\u0302":  # circumflex
                c.rect(x + 2 * scale, y - 3 * scale, scale, scale, ink)
                c.rect(x + scale, y - 2 * scale, scale, scale, ink)
                c.rect(x + 3 * scale, y - 2 * scale, scale, scale, ink)
            elif mark == "\u0308":  # diaeresis, as in Ü
                c.rect(x + scale, y - 2 * scale, scale, scale, ink)
                c.rect(x + 3 * scale, y - 2 * scale, scale, scale, ink)
            elif mark == "\u0327":  # cedilla, as in Ç
                c.rect(x + 2 * scale, y + 7 * scale, scale, scale, ink)
        x += 6 * scale


_SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
             "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g"}


def digits(c, cx, y, text, w=18, h=32, t=5, gap=5):
    """Beveled segment digits, centered on `cx`."""
    x = cx - (len(text) * (w + gap) - gap) // 2
    half = h // 2
    for char in text:
        for seg in _SEGMENTS[char]:
            for i in range(t):
                cut = abs(i - t // 2) + 1
                if seg in "agd":
                    top = {"a": y, "g": y + half - t // 2, "d": y + h - t}[seg]
                    c.rect(x + cut + 1, top + i, w - 2 * cut - 2, 1)
                else:
                    left = x if seg in "fe" else x + w - t
                    c.rect(left + i, y + cut + 1 + (half if seg in "ec" else 0),
                           1, half - 2 * cut - 1)
        x += w + gap


def panel(c, x, y, w, h, cut=8, ink=True):
    """Filled plate with two cut corners (top left, bottom right)."""
    for dy in range(h):
        left, right = max(0, cut - dy), max(0, cut - (h - 1 - dy))
        c.rect(x + left, y + dy, w - left - right, 1, ink)


def outline(c, x, y, w, h, cut=8, dotted=False):
    panel(c, x, y, w, h, cut)
    panel(c, x + 1, y + 1, w - 2, h - 2, cut, ink=False)
    if dotted:
        for dx in range(cut + 3, w - cut - 3, 6):
            c.rect(x + dx, y, 3, 1, ink=False)
            c.rect(x + dx, y + h - 1, 3, 1, ink=False)
        for dy in range(cut + 3, h - cut - 3, 6):
            c.rect(x, y + dy, 1, 3, ink=False)
            c.rect(x + w - 1, y + dy, 1, 3, ink=False)


def rounded(c, x, y, w, h, radius, ink=True):
    """Filled box with round corners."""
    for dy in range(h):
        depth = radius - min(dy, h - 1 - dy) - 0.5
        inset = round(radius - math.sqrt(radius ** 2 - depth ** 2)) if depth > 0 else 0
        c.rect(x + inset, y + dy, w - 2 * inset, 1, ink)


def key_cap(c, x, y, text, font):
    """A key's name in a round outline. Returns its right end."""
    width = max(21, font.width(text) + 12)
    rounded(c, x, y, width, 21, 6)
    rounded(c, x + 1, y + 1, width - 2, 19, 5, ink=False)
    c.text(x + (width - font.width(text)) // 2, y + 15, text, font)
    return x + width


def bar(c, x, y, w, h, percent, cells=20):
    """Bar made of cells; empty cells show a single dot."""
    step = w / cells
    lit = 0 if percent <= 0 else max(1, round(cells * min(percent, 100) / 100))
    for i in range(cells):
        left = x + round(i * step)
        if i < lit:
            c.rect(left, y, round(step) - 2, h)
        else:
            c.rect(left + 1, y + h // 2, 1, 1)


class Dial:
    """Rings around a center, from a precomputed polar table."""

    def __init__(self, cx, cy, radius):
        self.cy, self.radius = cy, radius
        self._pixels = []
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                r = math.hypot(dx, dy)
                if r <= radius:
                    turn = (math.atan2(dx, -dy) / math.tau) % 1  # 0 = top, clockwise
                    self._pixels.append((dy, 1 << (WIDTH - 1 - cx - dx), r, turn))

    def layer(self, test):
        """{row: bits} of the pixels where test(radius, turn) holds."""
        rows = {}
        for dy, bit, r, turn in self._pixels:
            if test(r, turn):
                rows[self.cy + dy] = rows.get(self.cy + dy, 0) | bit
        return rows

    def gauge(self, percent, ticks=48):
        """Usage ticks: long when used, a short outer mark when free."""
        lit = 0 if percent <= 0 else max(1, round(ticks * min(percent, 100) / 100))
        edge = self.radius

        def test(r, turn):
            tick, within = divmod(turn * ticks, 1)
            if within > 0.55:
                return False
            return r > edge - 9 if tick < lit else edge - 3 < r <= edge - 1
        return self.layer(test)


def stamp(rows, layer):
    for y, bits in layer.items():
        rows[y] |= bits
