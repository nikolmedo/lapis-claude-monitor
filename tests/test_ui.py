import time
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace

from claude_monitor import i18n, sources as s
from claude_monitor.themes import THEMES, tech
from claude_monitor.themes.common import CYCLE

STATES = (s.WAITING, s.BUSY, s.DONE, s.FAILED, s.NEW, s.CLOSED)


def make_feed(*states, **changes):
    now = time.time()
    resets = datetime.fromtimestamp(now).astimezone() + timedelta(days=2)
    limits = [s.Limit(name, percent, resets, "")
              for name, percent in (("session", 100), ("week", 7), ("Fable", 0))]
    title = "A long made-up session title that cannot fit on any screen"
    return SimpleNamespace(**dict(
        sessions=[s.Session(str(i), title, "a-long-project", st, now - 86340, origin="remote")
                  for i, st in enumerate(states)],
        sessions_error="", remote_error="", limits=limits, limits_error="", limits_at=now) | changes)


def frames(theme, feed, text=i18n.load("en"), scroll=0):
    scene = theme.compose(feed, text, scroll)
    return [theme.animate(scene, f).rows for f in range(CYCLE)]


def distinct(rows):
    return len({tuple(frame) for frame in rows})


class Every(unittest.TestCase):
    def each(self, check):
        for name, theme in THEMES.items():
            with self.subTest(theme=name):
                check(theme)

    def test_still_without_agents(self):
        def check(theme):
            for states in ((s.DONE, s.CLOSED), ()):
                self.assertEqual(distinct(frames(theme, make_feed(*states))), 1)
        self.each(check)

    def test_moves_with_any_agent_even_off_screen(self):
        def check(theme):
            waiting = [s.WAITING] * theme.VISIBLE
            alone = frames(theme, make_feed(*waiting))
            self.assertGreater(distinct(alone), 1)  # the "!" alert blinks
            self.assertGreater(distinct(frames(theme, make_feed(*waiting, s.BUSY))),
                               distinct(alone))
            self.assertGreater(distinct(frames(theme, make_feed(*[s.DONE] * 9, s.BUSY))), 1)
        self.each(check)

    def test_stays_inside_the_margins(self):
        feeds = [make_feed(*STATES), make_feed(*STATES * 5, remote_error="x"), make_feed(),
                 make_feed(s.DONE, sessions_error="x", limits_at=0),
                 make_feed(sessions=None, limits=[]),
                 make_feed(sessions=None, sessions_error="x", limits=[], limits_error="x")]
        edge = (1 << 400) - 1 ^ ((1 << 392) - 1 << 4)

        def check(theme):
            for code in i18n.available():
                for feed in feeds:
                    last = max(0, len(feed.sessions or ()) - theme.VISIBLE)
                    for scroll in {0, last}:
                        for rows in frames(theme, feed, i18n.load(code), scroll)[::5]:
                            self.assertFalse(any(rows[:4]) or any(rows[214:]))
                            self.assertFalse(any(row & edge for row in rows))
        self.each(check)


class Tech(unittest.TestCase):
    def core(self, *states):
        """Distinct frames of the left panel."""
        return distinct([[r >> (400 - tech.SIDE_W - 10) for r in rows]
                         for rows in frames(tech, make_feed(*states))])

    def test_core_spins_only_while_working(self):
        self.assertEqual(self.core(s.WAITING, s.DONE), 1)
        self.assertGreater(self.core(s.BUSY), 1)
        self.assertGreater(self.core(*[s.WAITING] * 5, s.BUSY), 1)


if __name__ == "__main__":
    unittest.main()
