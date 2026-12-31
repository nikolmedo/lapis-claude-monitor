"""The settings screen and the question about updates, the same in every theme.

The monitor itself is drawn by `themes/`. On-screen text comes from `languages/` as `t`,
a dict made by `i18n.load`.
"""

from . import __version__
from .draw import Canvas, Font
from .hud import key_cap, rounded
from .settings import ROWS
from .themes.common import SMALL, TITLE
from .updates import READY

PROMPT = 144, 124, 244, 86  # x, y, width, height of the question about an update
HEADING = Font("LiberationSans-Bold.ttf", 24)
KEY = Font("LiberationSans-Bold.ttf", 13)

# Drawn by _arrows, because the font's own are unclear at this size
ARROWS = {
    "↑": ["...##...", "..####..", ".######.", "...##...", "...##...", "...##...", "...##...",
          "...##..."],
    "↓": ["...##...", "...##...", "...##...", "...##...", "...##...", ".######.", "..####..",
          "...##..."],
    "‹": ["....##", "...##.", "..##..", ".##...", ".##...", "..##..", "...##.", "....##"],
    "›": ["##....", ".##...", "..##..", "...##.", "...##.", "..##..", ".##...", "##...."],
}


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
              "theme": f"‹ {t['theme.' + settings.theme]} ›",
              "updates": t["update." + updater.state].format(version=updater.version)}
    for i, row in enumerate(ROWS):
        y = 65 + i * 32
        active = i == settings.row
        if active:
            rounded(c, 10, y - 14, 380, 29, 8)
        end = c.text(21, y + 5, t["settings." + row], TITLE, not active)
        value = TITLE.fit(values[row], 376 - end - 12)
        _arrows(c, 376 - _arrows_width(value, TITLE), y + 5, value, TITLE, not active)
    if ROWS[settings.row] != "updates":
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
