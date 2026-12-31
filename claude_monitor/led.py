"""LED through LedControl: a temporary grant tied to the window on display."""

import time

from gi.repository import Gio, GLib

_TTL_MS = 5000
_COUNT = 8


class Led:
    def __init__(self, window):
        self._window = window
        self._bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self._last_error = ""
        self.hidden()

    def _call(self, method, signature, *args):
        return self._bus.call_sync(
            "ai.pamir.Lapis1", "/ai/pamir/Lapis1/LedControl", "ai.pamir.Lapis1.LedControl",
            method, GLib.Variant(signature, args), None,
            Gio.DBusCallFlags.NONE, 1000, None).unpack()

    def forget(self):
        self._token = None
        self._color = None
        self._renew_at = 0.0

    def hidden(self):
        """The system revokes the grant when it hides the window."""
        self.forget()
        self._retry_at = None

    def show(self, color):
        now = time.monotonic()
        if self._retry_at is None:
            # The grant only becomes available shortly after the first frame.
            self._retry_at = now + 1
        if now < self._retry_at:
            return
        try:
            if self._token is None:
                window_id, generation = self._window.identity
                self._token = self._call("Acquire", "(uuu)", window_id, generation, _TTL_MS)[0]
                self._renew_at = now + _TTL_MS / 2000
            elif now >= self._renew_at:
                self._call("Renew", "(tu)", self._token, _TTL_MS)
                self._renew_at = now + _TTL_MS / 2000
            if color != self._color:
                self._call("SetPixels", "(ta(yyy))", self._token, [color] * _COUNT)
                self._color = color
            self._last_error = ""
        except GLib.Error as e:
            if e.message != self._last_error:
                print("led:", e.message, flush=True)
                self._last_error = e.message
            self.forget()
            self._retry_at = now + 5

    def release(self):
        if self._token is not None:
            try:
                self._call("Release", "(t)", self._token)
            except GLib.Error:
                pass
            self.forget()
