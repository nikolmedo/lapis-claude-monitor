"""Settings changed on the device, and the state of their screen."""

import json
import os
from pathlib import Path

from . import i18n

PATH = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config",
            "claude-monitor/settings.json")


class Settings:
    def __init__(self, default_lang, path=PATH):
        self._default, self._path = default_lang, path
        self._saved = self._read()
        self.open = False
        self.options = []  # (code, name); the first one, "", follows the default
        self.selected = 0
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

    def toggle(self):
        self.open = not self.open
        if self.open:
            names = i18n.names()
            self.options = [("", names.get(self._default, self._default)), *names.items()]
            self.selected = [code for code, _ in self.options].index(self.choice)

    def move(self, step):
        self.selected = max(0, min(self.selected + step, len(self.options) - 1))

    def choose(self):
        """Apply the selected language now and keep it for the next start."""
        self._saved["lang"] = self.options[self.selected][0]
        self.text = i18n.load(self.lang)
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            draft = self._path.with_suffix(".tmp")
            draft.write_text(json.dumps(self._saved, indent=2) + "\n")
            draft.replace(self._path)
        except OSError as e:  # still applies until the monitor closes
            print("settings:", e, flush=True)
