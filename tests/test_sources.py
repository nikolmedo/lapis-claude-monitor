import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from claude_monitor import i18n, sources as s
from claude_monitor.themes.common import overall, reset_label

LA = ZoneInfo("America/Los_Angeles")
USAGE = """You are currently using your subscription to power your Claude Code usage

Current session: 12% used · 2h 46m of 5h · resets Dec 30, 1:40pm (America/Los_Angeles)
Current week (all models): 26% used · day 6 of 7 · resets Jan 1, 2027, 8am (America/Los_Angeles)
Current week (Fable): 34% used · resets Jan 1, 2027, 8am (America/Los_Angeles)
"""


class Usage(unittest.TestCase):
    def test_parse(self):
        limits = s.parse_usage(USAGE, datetime(2026, 12, 30, 11, tzinfo=LA))
        self.assertEqual([(l.name, l.percent) for l in limits],
                         [("session", 12), ("week", 26), ("Fable", 34)])
        self.assertEqual(limits[0].resets, datetime(2026, 12, 30, 13, 40, tzinfo=LA))
        self.assertEqual(limits[1].resets, datetime(2027, 1, 1, 8, tzinfo=LA))

    def test_window_without_reset(self):
        limit, = s.parse_usage("Current session: 0% used")
        self.assertEqual((limit.percent, limit.resets), (0, None))
        self.assertEqual(reset_label(i18n.load("en"), limit, datetime.now().astimezone()),
                         "no reset")

    def test_midnight_noon_and_unknown(self):
        now = datetime(2026, 12, 30, tzinfo=LA)
        self.assertEqual(s.parse_reset("Dec 31, 12am (America/Los_Angeles)", now).hour, 0)
        self.assertEqual(s.parse_reset("Dec 31, 12pm (America/Los_Angeles)", now).hour, 12)
        self.assertIsNone(s.parse_reset("tomorrow", now))


class Sessions(unittest.TestCase):
    def test_states(self):
        for entry, transcript, expected in [
            ({"status": "waiting", "pid": 1}, True, s.WAITING),
            ({"status": "busy", "pid": 1}, True, s.BUSY),
            ({"status": "idle", "pid": 1}, True, s.DONE),
            ({"status": "idle", "pid": 1}, False, s.NEW),
            ({"state": "blocked", "status": "waiting", "pid": 1}, True, s.WAITING),
            ({"state": "done"}, True, s.CLOSED),
            ({"state": "failed"}, True, s.FAILED),
        ]:
            self.assertEqual(s.live_state(entry, transcript), expected, entry)

    def test_merge_keeps_live_and_last_hour_only(self):
        now = 1_000_000.0
        with tempfile.TemporaryDirectory() as tmp:
            transcripts = {}
            for sid, age in [("live", 9000), ("recent", 600), ("old", 9000)]:
                path = Path(tmp, sid + ".jsonl")
                path.write_text(json.dumps({"cwd": "/x/proj", "aiTitle": sid}) + "\n{truncated")
                transcripts[sid] = (path, now - age)
            entries = [{"pid": -1, "sessionId": "live", "cwd": "/x/proj", "status": "idle"},
                       {"pid": -2, "sessionId": "probe", "cwd": str(s.PROBE_DIR), "status": "busy"}]
            result = s.merge_sessions(entries, transcripts, now)
        self.assertEqual([(x.id, x.state, x.title) for x in result],
                         [("live", s.DONE, "live"), ("recent", s.CLOSED, "recent")])

    def test_remote_rows(self):
        now = 1_800_000_000.0
        def row(sid, minutes, **extra):
            when = datetime.fromtimestamp(now - minutes * 60, LA).isoformat()
            return {"id": "session_" + sid, "title": sid, "last_event_at": when, **extra}
        rows = s.parse_remote({"status": "ok", "sessions": [
            row("a", 1, worker_status="requires_action", environment_kind="bridge"),
            row("b", 200, status="running"), row("c", 5, status="idle"),
            row("d", 200, status="idle"), row("e", 5, status="running", worker_status="offline"),
        ]}, now)
        self.assertEqual([(r.title, r.state, r.origin) for r in rows],
                         [("a", s.WAITING, "remote"), ("b", s.BUSY, "cloud"),
                          ("c", s.DONE, "cloud"), ("e", s.CLOSED, "cloud")])
        local = [s.Session("x", "local", "p", s.BUSY, now, remote_id="cse_b")]
        self.assertEqual([r.title for r in s.combine(local, rows)], ["a", "local", "c", "e"])

    def test_remote_refusal_is_reported(self):
        with self.assertRaisesRegex(RuntimeError, "outside"):
            s.parse_remote({"status": "unavailable", "message": "Start it outside"}, 0)

    def test_led_priority(self):
        def made(*states):
            return [s.Session("", "", "", state, 0) for state in states]
        self.assertEqual(overall(made(s.DONE, s.BUSY, s.WAITING)), s.WAITING)
        self.assertEqual(overall(made(s.DONE, s.BUSY)), s.BUSY)
        self.assertEqual(overall(made(s.DONE, s.CLOSED)), s.DONE)
        self.assertEqual(overall([]), s.DONE)
        self.assertIsNone(overall(None))

    def test_remote_permission_beats_running_sessions(self):
        rows = s.parse_remote({"sessions": [
            {"id": "session_1", "status": "running", "worker_status": "running"},
            {"id": "session_2", "status": "running", "worker_status": "requires_action"}]}, 0)
        local = [s.Session("x", "local", "p", s.BUSY, 0)]
        self.assertEqual(overall(s.combine(local, rows)), s.WAITING)



class Polling(unittest.TestCase):
    def test_remote_waits_longer_after_a_failure(self):
        class Stop(Exception):
            pass

        feed = s.Feed.__new__(s.Feed)  # without its threads
        feed.visible, feed.remote_error = mock.Mock(), ""
        with mock.patch.object(s, "read_remote", side_effect=[[], RuntimeError("busy"), []]), \
                mock.patch("time.sleep", side_effect=[None, None, Stop]) as sleep, \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(Stop):
            feed._watch_remote()
        self.assertEqual([c.args[0] for c in sleep.call_args_list],
                         [s.REMOTE_EVERY, s.REMOTE_RETRY, s.REMOTE_EVERY])


if __name__ == "__main__":
    unittest.main()
