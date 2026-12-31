"""What every theme shares: timing, wording and the state of the sessions."""

import time
from dataclasses import dataclass, field
from datetime import datetime

from ..draw import Font
from ..sources import BUSY, CLOSED, DONE, FAILED, NEW, WAITING

FPS = 8
CYCLE = 24  # frames until the whole animation repeats
STALE_AFTER = 900

TITLE = Font("LiberationSans-Bold.ttf", 15)
SMALL = Font("LiberationSans-Regular.ttf", 12)

# What a waiting session asks for -> its text in the [state] section
WAITING_FOR = {"permission prompt": "approve", "input needed": "answer",
               "sandbox request": "approve", "worker request": "approve"}
ICONS = {
    WAITING: ["....##....", "....##....", "....##....", "....##....", "....##....",
              "....##....", "..........", "....##....", "....##...."],
    BUSY: ["##........", "####......", "######....", "########..", "##########",
           "########..", "######....", "####......", "##........"],
    DONE: ["..........", ".........#", "........##", ".......##.", "#.....##..",
           "##...##...", ".##.##....", "..###.....", "...#......"],
    FAILED: ["##......##", ".##....##.", "..##..##..", "...####...", "....##....",
             "...####...", "..##..##..", ".##....##.", "##......##"],
    NEW: ["....##....", "....##....", "....##....", "....##....", "##########",
          "....##....", "....##....", "....##....", "....##...."],
    CLOSED: ["..........", "..........", "..........", "##########", "##########",
             "..........", "..........", "..........", ".........."],
}


def ago(t, seconds):
    minutes = max(0, int(seconds // 60))
    if minutes < 1:
        return t["time.now"]
    if minutes < 60:
        return t["time.minutes"].format(minutes=minutes)
    if minutes < 1440:
        return t["time.hours"].format(hours=minutes // 60, minutes=f"{minutes % 60:02d}")
    return t["time.days"].format(days=minutes // 1440)


def reset_label(t, limit, now, short=False):
    """When a limit resets. `short` is for the session limit, always hours away."""
    if not limit.resets:
        return limit.resets_text or t["time.no_reset"]
    when = limit.resets.astimezone()
    time_, weekday = f"{when:%H:%M}", t["days"][when.weekday()]
    if when.date() == now.date():
        return time_ if short else t["time.today"].format(time=time_)
    if short:
        return t["time.weekday"].format(weekday=weekday, time=time_)
    return t["time.date"].format(weekday=weekday, day=when.day,
                                 month=t["months"][when.month - 1], time=time_)


def overall(sessions):
    """Overall state for the LED: permission request > running > nothing running."""
    if sessions is None:
        return None  # no data yet: LED off
    states = {s.state for s in sessions}
    if WAITING in states:
        return WAITING
    if BUSY in states:
        return BUSY
    return DONE


def headline(feed):
    """Key in the [headline] section."""
    if feed.sessions_error:
        return "no_data" if feed.sessions is None else "disconnected"
    if feed.sessions is None:
        return "loading"
    return overall(feed.sessions) if feed.sessions else "quiet"


def state_label(t, session):
    state = session.state
    return t["state." + (WAITING_FOR.get(session.detail, WAITING) if state == WAITING else state)]


def place(t, session):
    """Where the session runs: its computer, if it is another one, and its project."""
    origin = t["card." + session.origin] if session.origin else ""
    return " · ".join(filter(None, (origin, session.project)))


def fit_place(t, session, font, width):
    """`place`, or only the project if there is no room for both."""
    text = place(t, session)
    return text if font.width(text) <= width else font.fit(session.project or text, width)


def soft(text):
    """Most texts are written in capitals. This is for themes with regular fonts."""
    return text[:1].upper() + text[1:].lower()


def usage(t, feed, now):
    """(name, percent or None, note) for up to three limits, in regular case."""
    if not feed.limits:
        note = t["usage.unavailable" if feed.limits_error else "usage.loading"]
        return [(soft(t["usage.session"]), None, soft(note))]
    local, found = datetime.fromtimestamp(now).astimezone(), []
    for limit in feed.limits[:3]:
        if limit is feed.limits[0]:
            name = soft(t["usage.session"])
        elif limit.name == "week":
            name = soft(t["usage.week"])
        else:  # soft() goes first: it must not change the model's name
            name = soft(t["usage.week_model"]).format(model=limit.name)
        note = reset_label(t, limit, local)
        if limit is feed.limits[0] and now - feed.limits_at > STALE_AFTER:
            note = soft(t["usage.stale"]).format(ago=ago(t, now - feed.limits_at))
        found.append((name, limit.percent, note))
    return found


@dataclass
class Scene:
    """A static drawing, and what `animate` needs to add its motion."""
    rows: list
    state: str | None
    running: bool  # at least one agent is working, even if its card is off screen
    busy: list = field(default_factory=list)  # y of the sessions with motion
    waiting: list = field(default_factory=list)
    trail_x: int = 0

    @property
    def animated(self):
        return self.running or bool(self.waiting)

    def mark(self, session, y):
        if session.state == BUSY:
            self.busy.append(y)
        elif session.state == WAITING:
            self.waiting.append(y)


def start(canvas, feed):
    sessions = feed.sessions or []
    return Scene(canvas.rows, overall(feed.sessions), any(s.state == BUSY for s in sessions))
