import contextlib
import io
import tempfile
import unicodedata
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from claude_monitor import i18n, ui
from claude_monitor.themes import THEMES, common
from claude_monitor.hud import _GLYPHS, micro_width
from claude_monitor.sources import Limit

# Widest result allowed for each text, in pixels, and the font scale
LIMITS = {"headline": (176, 2), "state": (70, 1), "list.empty": (230, 1),
          "list.count": (47, 1), "list.no_remote": (47, 1),
          "usage.session": (54, 1), "usage.used": (54, 1), "usage.quota": (54, 1),
          "usage": (134, 1), "time": (128, 1)}
SAMPLE = {"count": 12, "model": "Fable", "minutes": "59", "hours": 23, "days": 6, "time": "23:59",
          "day": 31}


class Languages(unittest.TestCase):
    def each(self, check):
        for code in i18n.available():
            with self.subTest(language=code):
                check(i18n.read(code))

    def test_complete_and_consistent(self):
        def check(t):
            self.assertEqual(i18n.problems(t, i18n.read("en")), {})
        self.each(check)

    def test_texts_fit(self):
        def check(t):
            widest = SAMPLE | {"weekday": max(t["days"], key=len),
                               "month": max(t["months"], key=len),
                               "ago": common.ago(t, 23 * 3600 + 59 * 60)}
            widest["when"] = t["time.weekday"].format(**widest)
            for key, value in t.items():
                section = key.split(".")[0]
                if key in LIMITS or section in LIMITS:
                    limit, scale = LIMITS.get(key) or LIMITS[section]
                    text = value.format(**widest)
                    self.assertLessEqual(micro_width(text, scale), limit, f"{key}: {text}")
        self.each(check)

    def test_settings_and_question_fit(self):
        def check(t):
            def keys(action, click_text):
                return (max(21, ui.KEY.width("A") + 12) + 6 + ui.KEY.width(t[action])
                        + max(21, ui.KEY.width(t["settings.click"]) + 12) + 6
                        + ui.KEY.width(t[click_text]))
            hint = ui._arrows_width(t["settings.select"], ui.SMALL) / 2
            for action in ("settings.change", "update.check", "update.restart"):
                self.assertLess(16 + 27 + ui.KEY.width(t[action]) + 6, 206 - hint, action)
            change = 27 + ui.KEY.width(t["settings.change"])
            right = keys("settings.change", "settings.close") - change
            self.assertLess(206 + hint + 6, 383 - right)
            self.assertLessEqual(ui.HEADING.width(t["settings.title"]), 260)
            row = ui.TITLE.width
            for state in ("idle", "checking", "downloading", "current", "ready", "failed", "off"):
                text = t["update." + state].format(version="10.20.30")
                self.assertLessEqual(row(t["settings.updates"]) + row(text), 340, state)
            for name in i18n.names().values():
                text = "‹ " + t["settings.automatic"].format(language=name) + " ›"
                self.assertLessEqual(row(t["settings.language"]) + row(text), 340, name)
            for name in THEMES:
                text = f"‹ {t['theme.' + name]} ›"
                self.assertLessEqual(row(t["settings.theme"]) + row(text), 340)
            for key, width in (("usage", 60), ("sessions", 170)):
                self.assertLessEqual(ui.SMALL.width(t["retro." + key]), width, key)
            width = ui.PROMPT[2] - 28
            self.assertLessEqual(row(t["update.title"].format(version="10.20.30")), width)
            self.assertLessEqual(ui.SMALL.width(t["update.question"]), width)
            self.assertLessEqual(keys("update.restart", "update.later") + 6, width)
        self.each(check)

    def test_pixel_font_has_every_letter(self):
        def check(t):
            for key, value in t.items():
                if key.startswith(("card.", "retro.", "theme.", "settings.", "update.")) or key == "name":
                    continue  # drawn with a regular font
                text = "".join(value) if isinstance(value, list) else value.format_map(
                    dict.fromkeys([*SAMPLE, "weekday", "month", "ago", "when"], ""))
                letters = {unicodedata.normalize("NFD", c)[0] for c in text.upper()}
                self.assertLessEqual(letters, _GLYPHS.keys(), key)
        self.each(check)


class Loading(unittest.TestCase):
    def test_detects_the_system_language(self):
        for env, code in (({"LANG": "es_MX.UTF-8"}, "es"), ({"LANG": "en_US.UTF-8"}, "en"),
                          ({"LANG": "es_ES", "LC_ALL": "en_GB"}, "en"), ({"LANG": "C"}, "en"),
                          ({"LANG": "xx_XX"}, "en"), ({}, "en")):
            self.assertEqual(i18n.detect(env), code, env)

    def load(self, content):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "en.toml").write_bytes((i18n._DIR / "en.toml").read_bytes())
            Path(folder, "xx.toml").write_text(content)
            with mock.patch.object(i18n, "_DIR", Path(folder)), \
                    contextlib.redirect_stdout(io.StringIO()) as log:
                return i18n.load("xx"), log.getvalue()

    def test_bad_texts_fall_back_to_english(self):
        t, log = self.load('days = ["a"]\n[headline]\nbusy = "XX"\ndone = 3\n'
                           '[time]\nminutes = "{minutes.x}"\ndays = "{"\n')
        english = i18n.read("en")
        self.assertEqual(t, english | {"headline.busy": "XX"})
        self.assertIn("time.minutes", log)

    def test_unreadable_file_falls_back_to_english(self):
        t, log = self.load("not toml")
        self.assertEqual(t, i18n.read("en"))
        self.assertIn("language xx", log)


class Dates(unittest.TestCase):
    def test_reset_label(self):
        now = datetime(2027, 1, 1, 22, 0).astimezone()
        later = Limit("session", 1, datetime(2027, 1, 2, 1, 40).astimezone(), "")
        en, es = i18n.load("en"), i18n.load("es")
        self.assertEqual(common.reset_label(en, later, now), "sat jan 2 01:40")
        self.assertEqual(common.reset_label(es, later, now), "sáb 2 ene 01:40")
        self.assertEqual(common.reset_label(es, later, now, short=True), "sáb 01:40")
        self.assertEqual(common.reset_label(es, later, later.resets), "hoy 01:40")


if __name__ == "__main__":
    unittest.main()
