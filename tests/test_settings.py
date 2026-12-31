import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from claude_monitor import i18n, updates
from claude_monitor.__main__ import CLICK_NOISE, PROMPT_GUARD, Controls
from claude_monitor.settings import ROWS, Settings
from claude_monitor.themes import THEMES
from claude_monitor.ui import compose_settings


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "new/settings.json")

    def pick(self, settings, code):
        while settings.choice != code:
            settings.change_language(1)


class Saving(Base):
    def test_choice_applies_now_and_after_a_restart(self):
        settings = Settings("en", self.path)
        self.assertEqual(settings.text["name"], "English")
        self.pick(settings, "es")
        self.assertEqual(settings.text["name"], "Español")
        self.assertEqual(Settings("en", self.path).lang, "es")

    def test_automatic_goes_back_to_the_default(self):
        settings = Settings("en", self.path)
        self.pick(settings, "es")
        self.pick(settings, "")
        self.assertEqual((settings.lang, Settings("es", self.path).lang), ("en", "es"))

    def test_theme_is_kept(self):
        settings = Settings("en", self.path)
        self.assertEqual(settings.theme, "tech")
        settings.row = ROWS.index("theme")
        settings.change(-1)
        self.assertEqual(settings.theme, list(THEMES)[-1])
        self.assertEqual((Settings("en", self.path).theme, settings.choice), (settings.theme, ""))

    def test_unknown_themes_are_ignored(self):
        self.path.parent.mkdir()
        for content in ('{"theme": "zz"}', '{"theme": ["retro"]}'):
            self.path.write_text(content)
            self.assertEqual(Settings("en", self.path).theme, "tech")

    def test_bad_files_are_ignored(self):
        self.path.parent.mkdir()
        for content in ("{", "[]", '{"lang": "zz"}', '{"lang": ["es"]}'):
            self.path.write_text(content)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(Settings("en", self.path).lang, "en", content)

    def test_applies_even_if_it_cannot_be_saved(self):
        self.path.parent.write_text("a file where the folder should be")
        with contextlib.redirect_stdout(io.StringIO()) as log:
            settings = Settings("en", self.path)
            self.pick(settings, "es")
        self.assertEqual(settings.lang, "es")
        self.assertIn("settings:", log.getvalue())


class Inputs(Base):
    def setUp(self):
        super().setUp()
        self.feed, self.settings = mock.Mock(), Settings("en", self.path)
        self.updater = mock.Mock(state=updates.IDLE, prompt=False, version="9.0.0")
        self.controls = Controls(self.feed, self.settings, self.updater)

    def press(self, *names, start=0):
        for now, name in enumerate(names, start):
            self.controls.handle(name, now)

    def test_change_language_and_return(self):
        self.press("fingerprint_down", "fingerprint_up", "a_down", "a_up", "swipe_left")
        self.assertEqual(self.settings.lang, "es")
        self.press("swipe_right", start=10)
        self.assertEqual(self.settings.choice, "en")
        self.press("fingerprint_down", start=20)
        self.assertFalse(self.settings.open)
        self.assertEqual(self.controls.scroll, 0)
        self.feed.refresh_usage.assert_not_called()

    def test_check_for_updates_and_restart(self):
        self.press("fingerprint_down", "swipe_down", "swipe_down", "swipe_left")
        self.updater.check.assert_not_called()
        self.press("a_down", start=10)
        self.updater.check.assert_called_once()
        self.updater.state = updates.READY
        self.assertFalse(self.controls.restart)
        self.press("a_down", start=20)
        self.assertTrue(self.controls.restart)
        self.assertEqual(self.settings.choice, "")

    def test_question_is_accepted_only_after_a_moment(self):
        self.updater.prompt = True
        self.assertTrue(self.controls.asking(10))
        self.controls.handle("a_down", 10 + PROMPT_GUARD / 2)
        self.assertEqual((self.controls.restart, self.updater.prompt), (False, True))
        self.controls.handle("a_down", 10 + PROMPT_GUARD)
        self.assertEqual((self.controls.restart, self.updater.prompt), (True, False))
        self.feed.refresh_usage.assert_not_called()

    def test_question_can_be_put_off(self):
        self.updater.prompt = True
        self.controls.asking(10)
        self.controls.handle("fingerprint_down", 12)
        self.assertFalse(self.controls.asking(12))
        self.assertFalse(self.controls.restart or self.settings.open)

    def test_monitor_keeps_its_controls(self):
        self.press("swipe_up", "a_down", start=1)
        self.assertEqual(self.controls.scroll, 1)
        self.feed.refresh_usage.assert_called_once()

    def test_swipe_right_after_a_click_is_noise(self):
        self.controls.handle("fingerprint_down", 10)
        self.controls.handle("swipe_down", 10 + CLICK_NOISE / 2)
        self.assertEqual(self.settings.row, 0)
        self.controls.handle("swipe_down", 10 + CLICK_NOISE * 2)
        self.assertEqual(self.settings.row, 1)


class Screen(Base):
    def test_every_state_stays_above_the_toolbar(self):
        for code in i18n.available():
            settings = Settings(code, self.path)
            for state in ("idle", "checking", "downloading", "current", "ready", "failed", "off"):
                updater = mock.Mock(state=state, version="9.0.0")
                for settings.row in range(len(ROWS)):
                    self.assertFalse(any(compose_settings(settings, updater).rows[214:]))


if __name__ == "__main__":
    unittest.main()
