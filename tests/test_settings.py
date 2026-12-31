import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from claude_monitor import i18n
from claude_monitor.__main__ import CLICK_NOISE, Controls
from claude_monitor.settings import Settings
from claude_monitor.ui import compose_settings


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "new/settings.json")

    def pick(self, settings, code):
        settings.toggle()
        settings.selected = [c for c, _ in settings.options].index(code)
        settings.choose()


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
        settings.toggle()
        self.pick(settings, "")
        self.assertEqual((settings.lang, Settings("es", self.path).lang), ("en", "es"))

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
        self.controls = Controls(self.feed, self.settings)

    def test_change_language_and_return(self):
        for now, name in enumerate(["fingerprint_down", "fingerprint_up", "swipe_down",
                                    "swipe_down", "a_down", "a_up", "fingerprint_down"]):
            self.controls.handle(name, now)
        self.assertEqual((self.settings.lang, self.settings.open), ("es", False))
        self.assertEqual(self.controls.scroll, 0)
        self.feed.refresh_usage.assert_not_called()

    def test_monitor_keeps_its_controls(self):
        self.controls.handle("swipe_up", 1)
        self.controls.handle("a_down", 2)
        self.assertEqual(self.controls.scroll, 1)
        self.feed.refresh_usage.assert_called_once()

    def test_swipe_right_after_a_click_is_noise(self):
        self.controls.handle("fingerprint_down", 10)
        self.controls.handle("swipe_down", 10 + CLICK_NOISE / 2)
        self.assertEqual(self.settings.selected, 0)
        self.controls.handle("swipe_down", 10 + CLICK_NOISE * 2)
        self.assertEqual(self.settings.selected, 1)


class Screen(Base):
    def test_long_lists_scroll_to_the_selection(self):
        settings = Settings("en", self.path)
        with mock.patch.object(i18n, "names", lambda: {f"x{i}": f"Name {i}" for i in range(20)}):
            settings.toggle()
        top = compose_settings(settings).rows
        settings.move(100)
        self.assertEqual(settings.selected, 20)
        bottom = compose_settings(settings).rows
        self.assertNotEqual(top, bottom)
        self.assertFalse(any(bottom[214:]))


if __name__ == "__main__":
    unittest.main()
