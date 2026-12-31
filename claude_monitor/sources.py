"""Data: Claude Code sessions and plan usage.

Everything comes from the `claude` CLI and the files it writes. This module never
reads credentials and never calls the API itself.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
CLAUDE = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
PROBE_DIR = Path.home() / ".cache/claude-monitor"  # cwd of our own queries, used to filter them out

RECENT_SECONDS = 3600
SESSIONS_MAX_AGE = 15  # seconds between reads when nothing seems to change
USAGE_EVERY = 300
REMOTE_EVERY = 10
REMOTE_RETRY = 30  # after a failure, to go easy on the service

WAITING, BUSY, DONE, FAILED, NEW, CLOSED = "waiting", "busy", "done", "failed", "new", "closed"
_ORDER = {WAITING: 0, FAILED: 1, BUSY: 2, DONE: 3, NEW: 4, CLOSED: 5}


@dataclass
class Session:
    id: str
    title: str
    project: str
    state: str
    since: float  # epoch seconds
    detail: str = ""
    origin: str = ""  # "" = this computer, "remote" or "cloud"
    raw: str = ""  # a remote session's original status words, for the log
    remote_id: str = ""  # its claude.ai/code id, when it has Remote Control


@dataclass
class Limit:
    name: str  # "session", "week" or, for a per-model weekly limit, the model
    percent: int
    resets: datetime | None
    resets_text: str


def _run(*args, timeout):
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([CLAUDE, *args], cwd=PROBE_DIR, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout)
    if done.returncode:
        raise RuntimeError((done.stderr or done.stdout).strip()[:200] or "claude failed")
    return json.loads(done.stdout)


# --- Local sessions -------------------------------------------------------

def _records(path, tail=256 * 1024):
    """JSON records from the end of a transcript."""
    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(max(0, size - tail))
        lines = f.read().split(b"\n")
    for line in lines[1:] if size > tail else lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            yield record


def describe_transcript(path):
    """(title, cwd, remote id) of a session, from its transcript."""
    custom = ai = prompt = cwd = remote = ""
    for r in _records(path):
        custom = r.get("customTitle") or custom
        ai = r.get("aiTitle") or ai
        prompt = r.get("lastPrompt") or prompt
        cwd = r.get("cwd") or cwd
        remote = r.get("bridgeSessionId") or remote
    return " ".join((custom or ai or prompt).split()), cwd, remote


def live_state(entry, has_transcript):
    """State of one `claude agents --json` entry."""
    status, state = entry.get("status"), entry.get("state")
    if status == "waiting" or state == "blocked":
        return WAITING
    if state == "failed":
        return FAILED
    if status == "busy" or (state == "working" and status is None):
        return BUSY
    if state == "stopped" or (state == "done" and "pid" not in entry):
        return CLOSED
    return DONE if has_transcript or state == "done" else NEW


def _internals(entry):
    """Extra data from the CLI's internal session file, which may not exist."""
    try:
        data = json.loads((CLAUDE_DIR / "sessions" / f"{entry['pid']}.json").read_text())
        return data if isinstance(data, dict) else {}
    except (KeyError, OSError, ValueError):
        return {}


def merge_sessions(entries, transcripts, now):
    """Merge live sessions with transcripts, given as {id: (path, mtime)}."""
    sessions, seen = [], set()
    for e in entries:
        if e.get("cwd") == str(PROBE_DIR):
            continue  # one of our own queries
        sid = e.get("sessionId") or e.get("id") or str(e.get("pid"))
        seen.add(sid)
        path, mtime = transcripts.get(sid, (None, None))
        state = live_state(e, path is not None)
        extra = _internals(e)
        since = (extra.get("statusUpdatedAt", 0) / 1000 or mtime
                 or e.get("startedAt", now * 1000) / 1000)
        if "pid" not in e and now - since > RECENT_SECONDS:
            continue
        title = e.get("name") or (describe_transcript(path)[0] if path else "")
        sessions.append(Session(sid, title, Path(e.get("cwd") or "?").name,
                                state, since, e.get("waitingFor") or "",
                                remote_id=extra.get("bridgeSessionId") or ""))
    for sid, (path, mtime) in transcripts.items():
        if sid in seen or now - mtime > RECENT_SECONDS:
            continue
        title, cwd, remote = describe_transcript(path)
        if cwd and cwd != str(PROBE_DIR):
            sessions.append(Session(sid, title, Path(cwd).name, CLOSED, mtime,
                                    remote_id=remote))
    return by_priority(sessions)


def by_priority(sessions):
    return sorted(sessions, key=lambda s: (_ORDER[s.state], -s.since))


def find_transcripts():
    found = {}
    for path in (CLAUDE_DIR / "projects").glob("*/*.jsonl"):
        try:
            found[path.stem] = (path, path.stat().st_mtime)
        except OSError:
            pass
    return found


def read_sessions():
    entries = _run("agents", "--json", "--all", timeout=20)
    return merge_sessions(entries, find_transcripts(), time.time())


def _sessions_signature():
    try:
        return tuple(sorted((e.name, e.stat().st_mtime_ns)
                            for e in os.scandir(CLAUDE_DIR / "sessions")
                            if e.name.endswith(".json")))
    except OSError:
        return ()


# --- Remote sessions ------------------------------------------------------
#
# `list_cloud_sessions` is an internal, undocumented CLI query. The CLI answers it
# with its own sign-in and without calling a model. It refuses programs started
# from inside a Claude Code session. Do not work around that refusal.

# Broad on purpose: a missed permission request is worse than a false alert.
_WAITING_WORD = re.compile(r"action|wait|approv|permission|input|blocked")
_STATUS_KEYS = ("status", "worker_status", "lifecycle_status", "connection_status")
_BUSY_WORDS = {"running", "busy", "working"}
_GONE_WORDS = {"offline", "disconnected", "archived", "terminated", "expired", "stopped"}


def remote_state(row):
    words = {str(row.get(k) or "").lower() for k in _STATUS_KEYS}
    if words & _GONE_WORDS:
        return CLOSED
    if any(_WAITING_WORD.search(w) for w in words):
        return WAITING
    if words & _BUSY_WORDS:
        return BUSY
    return FAILED if "failed" in words else DONE


def _epoch(value):
    if isinstance(value, (int, float)):
        return value / 1000 if value > 1e11 else float(value)
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return 0.0


def parse_remote(answer, now):
    """Sessions that are active now or had activity within the last hour."""
    rows = next((v for v in answer.values() if isinstance(v, list)), None)
    if rows is None:
        raise RuntimeError(answer.get("message") or f"unknown answer: {sorted(answer)}")
    sessions = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        state = remote_state(row)
        since = _epoch(row.get("last_event_at")) or _epoch(row.get("updated_at"))
        if state not in (WAITING, BUSY) and now - since > RECENT_SECONDS:
            continue
        origin = "remote" if row.get("environment_kind") == "bridge" else "cloud"
        repo = row.get("repo") or row.get("repository")
        project = repo.removesuffix(".git").split("/")[-1] if isinstance(repo, str) else ""
        title = " ".join(str(row.get("title") or "").split())
        raw = "/".join(str(row.get(k) or "-") for k in _STATUS_KEYS)
        sessions.append(Session(row["id"], title, project, state, since or now,
                                raw=raw, origin=origin, remote_id=row["id"]))
    return sessions


def read_remote(timeout=30):
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        [CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json",
         "--verbose", "--no-session-persistence", "--strict-mcp-config", "--setting-sources", ""],
        cwd=PROBE_DIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True)
    watchdog = threading.Timer(timeout, process.kill)
    watchdog.start()
    try:
        request = {"type": "control_request", "request_id": "list",
                   "request": {"subtype": "list_cloud_sessions"}}
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.flush()
        for line in process.stdout:
            message = json.loads(line)
            if message.get("type") == "control_response":
                response = message["response"]
                if response.get("subtype") != "success":
                    raise RuntimeError(response.get("error") or "query refused")
                return parse_remote(response.get("response") or {}, time.time())
        raise RuntimeError("the CLI did not answer the remote sessions query")
    finally:
        # Closing its stdin lets the CLI exit by itself and remove its session file.
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
        watchdog.cancel()


def combine(local, remote):
    """Join both lists; a local session with Remote Control appears only once."""
    def key(remote_id):
        return remote_id.split("_", 1)[-1]  # session_X and cse_X are the same session
    known = {key(s.remote_id) for s in local if s.remote_id}
    return by_priority(local + [s for s in remote if key(s.remote_id) not in known])


# --- Plan usage -----------------------------------------------------------

_LIMIT = re.compile(r"^Current (session|week)(?: \((.+?)\))?: (\d+)% used(?:.*? · resets (.+))?$",
                    re.M)
_RESET = re.compile(r"(\w{3}) (\d+)(?:, (\d{4}))?(?:,| at) (\d+)(?::(\d+))?(am|pm)(?: \((.+)\))?")
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def parse_reset(text, now=None):
    m = _RESET.fullmatch(text.strip())
    if not m or m[1] not in _MONTHS:
        return None
    try:
        zone = ZoneInfo(m[7]) if m[7] else datetime.now().astimezone().tzinfo
        now = now or datetime.now(zone)
        when = datetime(int(m[3] or now.astimezone(zone).year), _MONTHS.index(m[1]) + 1, int(m[2]),
                        int(m[4]) % 12 + (12 if m[6] == "pm" else 0), int(m[5] or 0), tzinfo=zone)
        if not m[3] and (now - when).days > 180:
            when = when.replace(year=when.year + 1)
        return when
    except (ValueError, KeyError):  # includes ZoneInfoNotFoundError
        return None


def parse_usage(text, now=None):
    limits = []
    for kind, scope, percent, resets in _LIMIT.findall(text):
        if kind == "session":
            name = "session"
        else:
            name = "week" if scope in ("", "all models") else scope
        limits.append(Limit(name, int(percent), parse_reset(resets, now), resets))
    return limits


def read_usage():
    # /usage is a local command: no model turn, no tokens. Skipping MCP servers and
    # settings makes it start fast and keeps the user's hooks from firing.
    out = _run("-p", "/usage", "--output-format", "json", "--no-session-persistence",
               "--strict-mcp-config", "--setting-sources", "", timeout=60)
    limits = parse_usage(out.get("result", ""))
    if not limits:
        raise RuntimeError("could not parse the /usage output")
    return limits


# --- Background updates ---------------------------------------------------

class Feed:
    """Polls from threads, and only while the window is on display."""

    def __init__(self, remote=False):
        self._local = None  # None = no data yet
        self._remote = []
        self.remote_error = ""
        self.sessions_error = ""
        self.limits = []
        self.limits_at = 0.0
        self.limits_error = ""
        self.visible = threading.Event()
        self._usage_now = threading.Event()
        targets = [self._watch_sessions, self._watch_usage]
        if remote:
            targets.append(self._watch_remote)
        for target in targets:
            threading.Thread(target=target, daemon=True).start()

    @property
    def sessions(self):
        if self._local is None and not self._remote:
            return None
        return combine(self._local or [], self._remote)

    def refresh_usage(self):
        self._usage_now.set()

    def _watch_sessions(self):
        last_signature, last_read = None, 0.0
        while True:
            self.visible.wait()
            signature = _sessions_signature()
            if signature != last_signature or time.monotonic() - last_read > SESSIONS_MAX_AGE:
                try:
                    self._local, self.sessions_error = read_sessions(), ""
                except Exception as e:  # the monitor must stay alive
                    self.sessions_error = str(e) or type(e).__name__
                    print("sessions:", self.sessions_error, flush=True)
                last_signature, last_read = signature, time.monotonic()
            time.sleep(1)

    def _watch_remote(self):
        logged = None
        while True:
            self.visible.wait()
            try:
                found = read_remote()
                states = [f"{r.state}<{r.raw}>" for r in found]
                if states != logged:
                    print(f"remote: {len(found)}", *states, flush=True)
                    logged = states
                self._remote, self.remote_error = found, ""
            except Exception as e:
                error = str(e) or type(e).__name__
                if error != self.remote_error:
                    print("remote:", error, flush=True)
                self._remote, self.remote_error = [], error
            time.sleep(REMOTE_RETRY if self.remote_error else REMOTE_EVERY)

    def _watch_usage(self):
        while True:
            self.visible.wait()
            now = time.time()
            reset_passed = any(l.resets and self.limits_at < l.resets.timestamp() <= now
                               for l in self.limits)
            if self._usage_now.is_set() or reset_passed or now - self.limits_at > USAGE_EVERY:
                try:
                    self.limits, self.limits_error = read_usage(), ""
                    self.limits_at = time.time()
                except Exception as e:
                    self.limits_error = str(e) or type(e).__name__
                    print("usage:", self.limits_error, flush=True)
                    time.sleep(30)
                self._usage_now.clear()
            time.sleep(1)
