"""Load alerts of a week: pure functions, no Mongo. Thresholds come from the environment, with defaults."""
import math
import os
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta
from typing import Literal

Level = Literal["ok", "orange", "red"]


@dataclass(frozen=True)
class Thresholds:
    """Alert thresholds. Ratios are fractions (0.2 = +20 %)."""
    peak_orange: float = 0.2
    peak_red: float = 0.4
    peak_min_hours: float = 3
    streak_above: float = 0.15
    streak_weeks: float = 3
    light_week_below: float = -0.25
    light_week_max_gap: float = 6
    tsb_orange_below: float = -25
    tsb_red_below: float = -35
    ctl_ramp_orange: float = 5
    ctl_ramp_red: float = 8
    ctl_drop_weeks: float = 3
    monotony_orange: float = 2
    rest_days_min: float = 2
    session_orange: float = 0.1
    session_red: float = 0.3
    session_window_days: float = 30


ENV_NAMES = {
    "peak_orange": "ALERT_PEAK_ORANGE",
    "peak_red": "ALERT_PEAK_RED",
    "peak_min_hours": "ALERT_PEAK_MIN_HOURS",
    "streak_above": "ALERT_STREAK_ABOVE",
    "streak_weeks": "ALERT_STREAK_WEEKS",
    "light_week_below": "LIGHT_WEEK_BELOW",
    "light_week_max_gap": "LIGHT_WEEK_MAX_GAP",
    "tsb_orange_below": "TSB_ORANGE_BELOW",
    "tsb_red_below": "TSB_RED_BELOW",
    "ctl_ramp_orange": "CTL_RAMP_ORANGE",
    "ctl_ramp_red": "CTL_RAMP_RED",
    "ctl_drop_weeks": "CTL_DROP_WEEKS",
    "monotony_orange": "MONOTONY_ORANGE",
    "rest_days_min": "REST_DAYS_MIN",
    "session_orange": "ALERT_SESSION_ORANGE",
    "session_red": "ALERT_SESSION_RED",
    "session_window_days": "ALERT_SESSION_WINDOW_DAYS",
}


def read_thresholds(env=None) -> Thresholds:
    """Reads the thresholds from the environment.

    Args:
        env: Variables by name, `os.environ` by default. A missing, empty or non-numeric one keeps its default.
    """
    env = os.environ if env is None else env
    values = {}
    for threshold in fields(Thresholds):
        try:
            value = float(env.get(ENV_NAMES[threshold.name], ""))
        except ValueError:
            continue
        if not math.isnan(value):
            values[threshold.name] = value
    return Thresholds(**values)


@dataclass(frozen=True)
class SessionCheck:
    """One run against the longest run of the days before it."""
    start: datetime
    hours: float
    # Longest run of the window before, in hours; None when the window has no run.
    reference: float | None
    reference_start: datetime | None
    # % change vs the reference.
    change: float | None
    level: Level


def check_sessions(runs: list[tuple[datetime, float]], t: Thresholds = Thresholds()) -> list[SessionCheck]:
    """Compares every run with the longest run that started in the window before it.

    Args:
        runs: (start, hours) of each run, in any order. Runs of the same day stay apart: a second run of the day is
            compared with the first.
        t: Thresholds.

    Returns:
        One check per run, oldest first. Between equal references, the most recent one is named.
    """
    ordered = sorted(runs)
    window = timedelta(days=t.session_window_days)
    checks = []
    first = 0
    for i, (start, hours) in enumerate(ordered):
        while ordered[first][0] < start - window:
            first += 1
        reference = None
        # Only the window is read: runs are sorted. A run starting at the same time is not before.
        for before_start, before_hours in ordered[first:i]:
            if before_start < start and (reference is None or before_hours >= reference[1]):
                reference = (before_start, before_hours)
        change = None if reference is None else change_percent(hours, reference[1])
        level = "ok" if change is None else _above(change, t.session_orange * 100, t.session_red * 100)
        checks.append(SessionCheck(start, hours, reference and reference[1], reference and reference[0], change, level))
    return checks


_LEVEL_RANK = {"ok": 0, "orange": 1, "red": 2}


def worst_session(checks: list[SessionCheck]) -> SessionCheck | None:
    """The run a week is judged on: worst level, then biggest change, then the longest. None without runs."""
    if not checks:
        return None
    return max(checks, key=lambda check: (_LEVEL_RANK[check.level],
                                          -math.inf if check.change is None else check.change, check.hours))


@dataclass
class WeekFacts:
    """What the alerts need to know about one ISO week."""
    monday: date
    hours: float
    elevation: float
    # The week's worst run (worst_session), None without runs.
    session: SessionCheck | None = None
    # CTL and ATL on the week's last known day, CTL at the end of the week before.
    ctl: float | None = None
    atl: float | None = None
    ctl_before: float | None = None
    # Daily TSS of the 7 days ending on the week's last known day.
    loads7: list[float] = field(default_factory=list)
    # Days without a run start; days still to come count as rest.
    rest_days: int | None = None
    finished: bool = True
    # Last known wellness document of the week (weeklyAvg, baselineLow, status...).
    hrv: dict | None = None


@dataclass(frozen=True)
class Alert:
    id: str
    # % for peaks, weeks, days, CTL points or a ratio. None without data.
    value: float | None
    level: Level
    # Peak alert asleep: the 4-week average is under the minimum hours.
    asleep: bool = False
    # Peaks only: the amount compared (hours, or meters for D+).
    amount: float | None = None
    # What the amount is compared with: 4-week average, or for long the longest run of the window before.
    reference: float | None = None
    # Long only: the day of the reference run.
    reference_day: date | None = None


@dataclass(frozen=True)
class WeekAlerts:
    alerts: list[Alert]
    light: bool

    def by_id(self) -> dict[str, Alert]:
        return {alert.id: alert for alert in self.alerts}


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def change_percent(value: float, reference: float | None) -> float | None:
    """Relative change in %, or None without a positive reference."""
    return None if reference is None or reference <= 0 else (value / reference - 1) * 100


def _above(value: float, orange: float, red: float) -> Level:
    return "red" if value > red else "orange" if value > orange else "ok"


def _alert(id: str, value: float | None, level: Level) -> Alert:
    return Alert(id, value, "ok" if value is None else level)


def _peak(id: str, value: float, reference: float | None, average_hours: float | None, t: Thresholds) -> Alert:
    change = change_percent(value, reference)
    asleep = average_hours is not None and average_hours < t.peak_min_hours
    level = "ok" if change is None or asleep else _above(change, t.peak_orange * 100, t.peak_red * 100)
    return Alert(id, change, level, asleep=asleep, amount=value, reference=reference)


def _peak_alerts(week: WeekFacts, before: list[WeekFacts] | None, t: Thresholds) -> list[Alert]:
    average_hours = _mean([entry.hours for entry in before]) if before else None
    average_elevation = _mean([entry.elevation for entry in before]) if before else None
    return [
        _peak("hours", week.hours, average_hours, average_hours, t),
        _peak("dplus", week.elevation, average_elevation, average_hours, t),
        _long_alert(week.session),
    ]


def _long_alert(session: SessionCheck | None) -> Alert:
    if session is None:
        return Alert("long", None, "ok")
    return Alert("long", session.change, session.level, amount=session.hours, reference=session.reference,
                 reference_day=session.reference_start and session.reference_start.date())


def ctl_change(week: WeekFacts) -> float | None:
    return None if week.ctl is None or week.ctl_before is None else week.ctl - week.ctl_before


def monotony(loads: list[float]) -> float | None:
    """Mean of the last 7 daily loads divided by their standard deviation.

    Returns:
        None under 7 days or when every day has the same load.
    """
    if len(loads) < 7:
        return None
    days = loads[-7:]
    average = _mean(days)
    deviation = math.sqrt(_mean([(value - average) ** 2 for value in days]))
    return None if deviation == 0 else average / deviation


def hrv_level(hrv: dict | None) -> Level | None:
    """Red when Garmin rates the HRV status LOW, orange when the 7-night average is under the usual range."""
    if not hrv or hrv.get("weeklyAvg") is None:
        return None
    if hrv.get("status") == "LOW":
        return "red"
    low = hrv.get("baselineLow")
    return "orange" if low is not None and hrv["weeklyAvg"] < low else "ok"


def alerts_by_week(facts: list[WeekFacts], t: Thresholds = Thresholds()) -> list[WeekAlerts]:
    """Computes the 10 alerts of every week of a history, in one pass.

    Args:
        facts: Weekly history, oldest first, with no gap. A week's alerts read up to ~12 weeks before it.
        t: Thresholds.
    """
    streak = drop = 0
    last_light = -1
    result = []
    for i, week in enumerate(facts):
        before = facts[i - 4:i] if i >= 4 else None
        change = change_percent(week.hours, _mean([entry.hours for entry in before])) if before else None
        light = week.finished and change is not None and change < t.light_week_below * 100
        if light:
            last_light = i
        streak = streak + 1 if change is not None and change > t.streak_above * 100 else 0
        ramp = ctl_change(week)
        # Light weeks neither count in nor break a drop.
        if not light:
            drop = drop + 1 if ramp is not None and ramp < 0 else 0
        # Weeks before the 5th can't be judged light. Without a light week among the judged ones,
        # the gap is only known to be at least their number: kept when that already reaches the threshold.
        judged = i - 3
        since_light = i - last_light if last_light >= 0 else judged if judged >= t.light_week_max_gap else None
        result.append(WeekAlerts(_alerts_of(week, before, streak, ramp, drop, since_light, t), light))
    return result


def _alerts_of(week: WeekFacts, before: list[WeekFacts] | None, streak: int, ramp: float | None, drop: int,
               since_light: int | None, t: Thresholds) -> list[Alert]:
    tsb = None if week.ctl is None or week.atl is None else week.ctl - week.atl
    mono = monotony(week.loads7)
    return [
        *_peak_alerts(week, before, t),
        _alert("streak", streak, "red" if streak >= t.streak_weeks else "ok"),
        _alert("tsb", tsb, "ok" if tsb is None else "red" if tsb < t.tsb_red_below
               else "orange" if tsb < t.tsb_orange_below else "ok"),
        _alert("ramp", ramp, "ok" if ramp is None else _above(ramp, t.ctl_ramp_orange, t.ctl_ramp_red)),
        # No load data (no HR threshold): no drop either.
        _alert("drop", None if ramp is None else drop, "orange" if drop >= t.ctl_drop_weeks else "ok"),
        _alert("light", since_light,
               "orange" if since_light is not None and since_light >= t.light_week_max_gap else "ok"),
        _alert("mono", mono, "orange" if mono is not None and mono > t.monotony_orange else "ok"),
        _alert("rest", week.rest_days,
               "orange" if week.rest_days is not None and week.rest_days < t.rest_days_min else "ok"),
    ]


def week_status(levels: list[Level | None]) -> Literal["ok", "vigilance", "stop"]:
    """Stop with any red, vigilance with any orange, else ok."""
    if "red" in levels:
        return "stop"
    return "vigilance" if "orange" in levels else "ok"
