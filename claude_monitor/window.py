"""Client for the lapis-hwserviced app-window protocol, version 1.

Reference: /usr/share/lapis-hwserviced/app-window/{protocol.json,sdk-rust/README.md}
"""

import socket
import struct

from gi.repository import Gio, GLib

_SERVICE = "ai.pamir.Lapis1"
_PATH = "/ai/pamir/Lapis1/AppWindowManager"
_IFACE = "ai.pamir.Lapis1.AppWindowManager"

_HEADER = struct.Struct("<4sHHHHIIIQQQII")
_FRAME_BYTES = 12000

# Packet kinds
_CLIENT_FRAME, _VISIBILITY, _REQUESTED, _PRESENTED, _DROPPED, _CLOSING, _BACK, _INPUT = range(1, 9)

INPUT_NAMES = {1: "a_down", 2: "a_up", 3: "fingerprint_down", 4: "fingerprint_up",
               5: "swipe_up", 6: "swipe_down", 7: "swipe_left", 8: "swipe_right",
               9: "tap", 10: "tap_hold"}
CLOSING_REASONS = {1: "client_requested", 2: "process_exited", 3: "socket_closed",
                   4: "protocol_violation", 5: "service_shutdown", 6: "user_closed"}


class Window:
    def __init__(self, title, icon):
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

        def call(method, args=None, fds=None):
            return bus.call_with_unix_fd_list_sync(
                _SERVICE, _PATH, _IFACE, method, args, None,
                Gio.DBusCallFlags.NONE, 10000, fds, None)[0].unpack()

        caps = call("GetCapabilities")
        if caps[:5] != (1, 400, 240, 50, "MONO_1BPP_MSB_FIRST"):
            raise RuntimeError(f"incompatible display: {caps}")
        try:
            input_caps = call("GetInputCapabilities")[0]
        except GLib.Error:
            input_caps = 0
        # Full frame + B is left to the system + the app gets A and the gestures.
        self._flags = 1 | (2 | 4 if input_caps & 1 else 0) | (8 if input_caps & 2 else 0)

        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        ours.setblocking(False)
        theirs.setblocking(False)
        fds = Gio.UnixFDList.new()
        handle = fds.append(theirs.fileno())  # duplicates the descriptor
        theirs.close()
        self.path = call("CreateWindow", GLib.Variant("(ssh)", (title, icon, handle)), fds)[0]
        self._bus = bus  # the window lives as long as this connection
        self.sock = ours
        self.visible = False
        self.closed = None
        self.presented = 0
        self._ids = None
        self._token = 0
        self._requested = False
        self._sequence = 1

    @property
    def ready(self):
        return self.visible and self._requested

    @property
    def identity(self):
        return self._ids[:2]

    def read_events(self):
        """Handle pending packets and return the names of the inputs received."""
        inputs = []
        while self.closed is None:
            try:
                packet = self.sock.recv(65536)
            except BlockingIOError:
                break
            except OSError:
                packet = b""
            if not packet:
                self.closed = "socket_closed"
                break
            (magic, version, kind, _, flags, win, win_gen, vis_gen, _, token, _, _, _) = \
                _HEADER.unpack_from(packet)
            if magic != b"LPFW" or version != 1:
                raise RuntimeError("unknown packet from lapis-hwserviced")
            if kind == _VISIBILITY:
                self.visible = bool(flags & 1)
                self._ids, self._token = (win, win_gen, vis_gen), token
                self._requested, self._sequence = False, 1
            elif kind == _REQUESTED:
                self._requested = True
            elif kind == _PRESENTED:
                self.presented += 1
            elif kind == _CLOSING:
                self.closed = CLOSING_REASONS.get(flags, f"reason {flags}")
            elif kind == _INPUT and not flags & 0x100:
                inputs.append(INPUT_NAMES.get(flags & 0xFF, "?"))
        return inputs

    def submit(self, wire):
        """Send one frame. Only valid while `ready`."""
        assert self.ready and len(wire) == _FRAME_BYTES
        header = _HEADER.pack(b"LPFW", 1, _CLIENT_FRAME, _HEADER.size, self._flags, *self._ids,
                              self._sequence, self._token, 0, _FRAME_BYTES, 0)
        try:
            self.sock.send(header + wire, socket.MSG_NOSIGNAL)
        except BlockingIOError:
            return False
        except OSError:
            self.closed = "socket_closed"
            return False
        self._requested = False
        self._sequence += 1
        return True
