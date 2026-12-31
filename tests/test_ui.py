import time
import unittest
from types import SimpleNamespace

from claude_monitor import i18n, sources as s
from claude_monitor.ui import CYCLE, SIDE_W, animate, compose


def frames(*states):
    """Count distinct frames of the left panel (the core) and of the whole screen."""
    now = time.time()
    feed = SimpleNamespace(
        sessions=[s.Session(str(i), "t", "p", st, now) for i, st in enumerate(states)],
        sessions_error="", remote_error="", limits=[], limits_error="", limits_at=now)
    scene = compose(feed, i18n.load("en"), now=now)
    rows = [animate(scene, f).rows for f in range(CYCLE)]
    side = {tuple(r >> (400 - SIDE_W - 10) for r in frame) for frame in rows}
    return len(side), len({tuple(frame) for frame in rows})


class Motion(unittest.TestCase):
    def test_everything_still_without_agents(self):
        self.assertEqual(frames(s.DONE, s.CLOSED), (1, 1))
        self.assertEqual(frames(), (1, 1))

    def test_core_still_while_only_waiting(self):
        core, screen = frames(s.WAITING, s.DONE)
        self.assertEqual(core, 1)
        self.assertGreater(screen, 1)  # the "!" alert does blink

    def test_core_spins_with_any_agent_even_off_screen(self):
        self.assertGreater(frames(s.BUSY)[0], 1)
        self.assertGreater(frames(*[s.WAITING] * 5, s.BUSY)[0], 1)


if __name__ == "__main__":
    unittest.main()
