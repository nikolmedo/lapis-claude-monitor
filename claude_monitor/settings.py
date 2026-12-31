"""Settings changed on the device, and the state of their screen."""

import json
import os
from pathlib import Path

from . import i18n
from .themes import DEFAULT, THEMES

PATH = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config",
            "claude-monitor/settings.json")
ROWS = ("language", "theme", "updates")


class Settings:
    def __init__(self, default_lang, path=PATH, default_theme=DEFAULT):
        self._default, self._path, self._default_theme = default_lang, path, default_theme
        self._saved = self._read()
        self.open = False
        self.row = 0  # index in ROWS
        self.text = i18n.load(self.lang)

    def _read(self):
        try:
            data = json.loads(self._path.read_text())
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            print("settings:", e, flush=True)
            return {}

    @property
    def choice(self):
        """The language chosen on the device, or "" for the default one."""
        code = self._saved.get("lang")
        return code if code in i18n.available() else ""

    @property
    def lang(self):
        return self.choice or self._default

    @property
    def lang_name(self):
        """The name of the language on screen."""
        return self.text["name"]

    @property
    def theme(self):
        name = self._saved.get("theme")
        return name if isinstance(name, str) and name in THEMES else self._default_theme

    def toggle(self):
        self.open, self.row = not self.open, 0

    def move(self, step):
        self.row = max(0, min(self.row + step, len(ROWS) - 1))

    def change(self, step):
        """Apply the next or previous value of the selected row, and keep it."""
        if ROWS[self.row] == "language":
            self.change_language(step)
        elif ROWS[self.row] == "theme":
            names = list(THEMES)
            self._saved["theme"] = names[(names.index(self.theme) + step) % len(names)]
            self._save()

    def change_language(self, step):
        codes = ["", *i18n.available()]  # "" follows the default
        self._saved["lang"] = codes[(codes.index(self.choice) + step) % len(codes)]
        self.text = i18n.load(self.lang)
        self._save()

    def _save(self):
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            draft = self._path.with_suffix(".tmp")
            draft.write_text(json.dumps(self._saved, indent=2) + "\n")
            draft.replace(self._path)
        except OSError as e:  # still applies until the monitor closes
            print("settings:", e, flush=True)
