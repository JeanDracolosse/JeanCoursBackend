"""Dashboard pages: every metric of a week or a season, computed, judged and formatted for display.

Alerts read the whole history up to the last requested week (a few thousand runs at most),
so streaks, light weeks and CTL are the same whatever range is asked.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from jean_cours.db import activities_collection, wellness_collection
from jean_cours.stats import formatting as fmt
from jean_cours.stats.alerts import (Alert, SessionCheck, Thresholds, WeekAlerts, WeekFacts, alerts_by_week,
                                     check_sessions, hrv_level, read_thresholds, week_status, worst_session)
from jean_cours.stats.pipelines import ActivityFilter, activity_match, week_monday
from jean_cours.stats.weekly import NoThresholds, get_training_load_by_day

AVERAGED = ("averageSpeed", "averageHR", "workoutRpe")
ZONES = tuple(f"hrTimeInZone_{zone}" for zone in range(1, 6))
SERIES_WEEKS = 8
# Garmin stores the RPE × 10 (30 = 3/10).
RPE_SCALE = 10

AVERAGE_4 = "vs moy. 4 sem."
# id: (group, label, subtitle). Order is the display order.
DEFINITIONS = {
    "hours": ("Charge", "Heures", AVERAGE_4),
    "dplus": ("Charge", "D+", AVERAGE_4),
    "long": ("Charge", "Sortie trop longue", "vs max 30 j"),
    "streak": ("Charge", "Progression continue", AVERAGE_4),
    "distance": ("Charge", "Distance", None),
    "tss": ("Charge", "Charge (TSS)", None),
    "tsb": ("Fatigue", "Fraîcheur (TSB)", None),
    "ramp": ("Fatigue", "Montée de forme", "vs sem. précédente"),
    "drop": ("Fatigue", "Baisse de forme", None),
    "vfc": ("Fatigue", "VFC", "moy. 7 nuits"),
    "light": ("Semaine", "Semaine légère", None),
    "mono": ("Semaine", "Monotonie", None),
    "rest": ("Semaine", "Repos", None),
    "zones": ("Intensité", "Zones FC", None),
    "pace": ("Intensité", "Allure", None),
    "hr": ("Intensité", "FC moyenne", None),
    "rpe": ("Intensité", "RPE", None),
}


@dataclass
class Runs:
    """Sums over the runs of a day or a week."""
    duration: float = 0.0
    elevation: float = 0.0
    distance: float = 0.0
    longest: float = 0.0
    count: int = 0
    zones: list[float] = field(default_factory=lambda: [0.0] * 5)
    # Metric -> [sum of value × duration, sum of duration], for duration-weighted averages.
    weighted: dict[str, list[float]] = field(default_factory=lambda: {metric: [0.0, 0.0] for metric in AVERAGED})

    def add(self, other: "Runs") -> "Runs":
        self.duration += other.duration
        self.elevation += other.elevation
        self.distance += other.distance
        self.longest = max(self.longest, other.longest)
        self.count += other.count
        self.zones = [mine + theirs for mine, theirs in zip(self.zones, other.zones)]
        for metric, (value, weight) in other.weighted.items():
            self.weighted[metric][0] += value
            self.weighted[metric][1] += weight
        return self

    def average(self, metric: str) -> float | None:
        value, weight = self.weighted[metric]
        return value / weight if weight else None


def _number(value) -> float:
    return value if isinstance(value, (int, float)) else 0.0


def _run(doc: dict) -> Runs:
    duration = _number(doc.get("duration"))
    runs = Runs(duration=duration, elevation=_number(doc.get("elevationGain")), distance=_number(doc.get("distance")),
                longest=duration, count=1, zones=[_number(doc.get(zone)) for zone in ZONES])
    for metric in AVERAGED:
        value = doc.get(metric)
        if isinstance(value, (int, float)) and duration:
            runs.weighted[metric] = [value * duration, duration]
    return runs


@dataclass(frozen=True)
class Load:
    tss: float
    ctl: float
    atl: float


@dataclass
class History:
    """Everything known up to the last requested week, with the alerts of every week."""
    today: date
    thresholds: Thresholds
    runs: dict[date, Runs]
    # None without a stored HR threshold.
    load: dict[date, Load] | None
    wellness: dict[date, dict]
    mondays: list[date]
    facts: list[WeekFacts]
    alerts: list[WeekAlerts]
    # Every run against the longest of the window before it, oldest first.
    sessions: list[SessionCheck] = field(default_factory=list)
    sessions_by_day: dict[date, list[SessionCheck]] = field(init=False)

    def __post_init__(self):
        self.sessions_by_day = {}
        for check in self.sessions:
            self.sessions_by_day.setdefault(check.start.date(), []).append(check)

    def day_sessions(self, days: list[date]) -> list[SessionCheck]:
        return [check for day in days for check in self.sessions_by_day.get(day, [])]

    def week_runs(self, monday: date) -> Runs:
        total = Runs()
        for day in _days(monday):
            if day in self.runs:
                total.add(self.runs[day])
        return total

    def known_load(self, day: date) -> Load | None:
        return self.load.get(day) if self.load is not None and day <= self.today else None

    def index(self, monday: date) -> int:
        return self.mondays.index(monday)


def _days(monday: date) -> list[date]:
    return [monday + timedelta(days=offset) for offset in range(7)]


def _mondays(first: date, last: date) -> list[date]:
    return [first + timedelta(weeks=offset) for offset in range((last - first).days // 7 + 1)]


def _load_runs(last_day: date) -> tuple[dict[date, Runs], list[tuple[datetime, float]]]:
    """Runs summed by day, and each run alone as (start, hours) for the per-run alert."""
    projection = {name: 1 for name in ("startTimeLocal", "duration", "elevationGain", "distance", *AVERAGED, *ZONES)}
    by_day: dict[date, Runs] = {}
    each: list[tuple[datetime, float]] = []
    for doc in activities_collection.find(activity_match(ActivityFilter(end=last_day)), projection):
        run = _run(doc)
        by_day.setdefault(doc["startTimeLocal"].date(), Runs()).add(run)
        each.append((doc["startTimeLocal"], run.duration / 3600))
    return by_day, each


def _load_training_load(last_day: date, today: date) -> dict[date, Load] | None:
    try:
        daily = get_training_load_by_day(last_day, today)
    except NoThresholds:
        return None
    return {day: Load(tss, ctl, atl) for day, tss, ctl, atl in zip(daily["date"], daily["tss"], daily["ctl"], daily["atl"])}


def _load_wellness(last_day: date) -> dict[date, dict]:
    docs = wellness_collection.find({"date": {"$lte": _midnight(last_day)}}, {"_id": 0})
    return {doc["date"].date(): doc for doc in docs}


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min)


def _seconds_as_hours(seconds: float | None) -> str | None:
    return None if seconds is None else fmt.hours(seconds / 3600)


def load_history(first_monday: date, last_monday: date, today: date | None = None) -> History:
    """Loads the history from the first run (or `first_monday` if earlier) to the end of `last_monday`'s week."""
    today = today or date.today()
    last_day = last_monday + timedelta(days=6)
    runs, each_run = _load_runs(last_day)
    load = _load_training_load(last_day, today)
    wellness = _load_wellness(last_day)
    first = min([first_monday, *(week_monday(day) for day in runs)])
    mondays = _mondays(first, last_monday)
    thresholds = read_thresholds()
    history = History(today, thresholds, runs, load, wellness, mondays, [], [], check_sessions(each_run, thresholds))
    history.facts = [_week_facts(history, monday) for monday in mondays]
    history.alerts = alerts_by_week(history.facts, history.thresholds)
    return history


def _last_known(history: History, days: list[date]) -> date | None:
    known = [day for day in days if history.known_load(day) is not None]
    return known[-1] if known else None


def _week_facts(history: History, monday: date) -> WeekFacts:
    days = _days(monday)
    week = history.week_runs(monday)
    last = _last_known(history, days)
    before = _last_known(history, _days(monday - timedelta(days=7)))
    loads7 = [] if last is None else [history.load[day].tss for day in _days(last - timedelta(days=6))
                                      if history.known_load(day) is not None]
    nights = [history.wellness[day] for day in days if day in history.wellness and day <= history.today]
    return WeekFacts(
        monday=monday,
        hours=week.duration / 3600,
        elevation=week.elevation,
        session=worst_session(history.day_sessions(days)),
        ctl=None if last is None else history.load[last].ctl,
        atl=None if last is None else history.load[last].atl,
        ctl_before=None if before is None else history.load[before].ctl,
        loads7=loads7,
        rest_days=sum(1 for day in days if day not in history.runs),
        finished=days[-1] < history.today,
        hrv=nights[-1] if nights else None,
    )


# --- Shapes -----------------------------------------------------------------------------------------------------------

def _short(value: float | None) -> str | None:
    """A number with one decimal, without a trailing ",0": "2", "1,6"."""
    if value is None:
        return None
    rounded = fmt.round_half_up(value, 1)
    return fmt.number(rounded, 0 if rounded == int(rounded) else 1)


def _line(value: float, display: str, level: str) -> dict:
    return {"value": value, "display": display, "level": level}


def _point(x: date, value: float | None, display: str | None, level: str | None = None,
           parts: list[dict] | None = None) -> dict:
    point = {"x": x, "value": value, "display": None if value is None else display, "level": None if value is None else level}
    if parts is not None:
        point["parts"] = parts
    return point


def _reference(value: float | None = None, display: str | None = None, label: str | None = None) -> dict:
    return {"value": value, "display": display if value is not None else None, "label": label if value is not None else None}


def _metric(id: str, value: float | None, display: str | None, level: str | None = None, thresholds=(),
            reference: dict | None = None, series=()) -> dict:
    group, label, subtitle = DEFINITIONS[id]
    return {
        "id": id, "group": group, "label": label, "subtitle": subtitle,
        "value": value,
        "display": None if value is None else display,
        "level": None if value is None else level,
        "thresholds": list(thresholds),
        "reference": reference or _reference(),
        "series": list(series),
    }


def _alert_metric(alert: Alert, display: str | None, **kwargs) -> dict:
    return _metric(alert.id, alert.value, display, alert.level, **kwargs)


def _count_lines(id: str, t: Thresholds) -> list[dict]:
    """Threshold lines of the alerts counted in weeks or days, between two bars."""
    if id == "streak":
        return [_line(t.streak_weeks - 0.5, fmt.weeks(t.streak_weeks), "red")]
    if id == "drop":
        return [_line(t.ctl_drop_weeks - 0.5, fmt.weeks(t.ctl_drop_weeks), "orange")]
    if id == "light":
        return [_line(t.light_week_max_gap - 0.5, fmt.weeks(t.light_week_max_gap), "orange")]
    return [_line(t.rest_days_min - 0.5, f"< {fmt.days(t.rest_days_min)}", "orange")]


def _tsb_lines(t: Thresholds) -> list[dict]:
    return [_line(t.tsb_orange_below, fmt.number(t.tsb_orange_below), "orange"),
            _line(t.tsb_red_below, fmt.number(t.tsb_red_below), "red")]


def _session_lines(t: Thresholds, reference: float | None = None) -> list[dict]:
    """Too-long-run lines: in hours over the reference run (week page), in % without a reference (season page)."""
    ratios = [(t.session_orange, "orange"), (t.session_red, "red")]
    return [_line(ratio * 100 if reference is None else reference * (1 + ratio), fmt.percent(ratio * 100), level)
            for ratio, level in ratios]


def _mono_lines(t: Thresholds) -> list[dict]:
    return [_line(t.monotony_orange, _short(t.monotony_orange), "orange")]


def _hrv_lines(hrv: dict | None) -> list[dict]:
    if not hrv:
        return []
    lines = []
    if hrv.get("baselineLow") is not None:
        lines.append(_line(hrv["baselineLow"], fmt.number(hrv["baselineLow"]), "orange"))
    if hrv.get("lowUpper") is not None:
        lines.append(_line(hrv["lowUpper"], fmt.number(hrv["lowUpper"]), "red"))
    return lines


def _hrv_metric(hrv: dict | None, series: list[dict], lines: list[dict]) -> dict:
    value = hrv.get("weeklyAvg") if hrv else None
    return _metric("vfc", value, fmt.unit(value, "ms"), hrv_level(hrv), lines, series=series)


def _pace(speed: float | None) -> float | None:
    """Seconds per kilometer."""
    return 1000 / speed if speed else None


def _rpe(runs: Runs) -> float | None:
    rpe = runs.average("workoutRpe")
    return None if rpe is None else rpe / RPE_SCALE


def _zone_parts(runs: Runs, display) -> list[dict]:
    return [{"value": seconds / 3600, "display": display(seconds)} for seconds in runs.zones]


def _intensity_metrics(runs: Runs, series_by_id: dict[str, list[dict]]) -> list[dict]:
    speed = runs.average("averageSpeed")
    hr = runs.average("averageHR")
    rpe = _rpe(runs)
    zone_hours = sum(runs.zones) / 3600 if runs.count else None
    return [
        _metric("zones", zone_hours, fmt.hours(zone_hours), series=series_by_id["zones"]),
        _metric("pace", _pace(speed), fmt.pace(speed), series=series_by_id["pace"]),
        _metric("hr", hr, fmt.unit(hr, "bpm"), series=series_by_id["hr"]),
        _metric("rpe", rpe, _short(rpe), series=series_by_id["rpe"]),
    ]


def _intensity_point(x: date, runs: Runs | None, zone_display) -> dict[str, dict]:
    runs = runs if runs and runs.count else None
    speed = runs.average("averageSpeed") if runs else None
    hr = runs.average("averageHR") if runs else None
    rpe = _rpe(runs) if runs else None
    zone_seconds = sum(runs.zones) if runs else None
    return {
        "zones": _point(x, None if runs is None else zone_seconds / 3600, zone_display(zone_seconds),
                        parts=_zone_parts(runs, zone_display) if runs else None),
        "pace": _point(x, _pace(speed), fmt.pace(speed, unit=False)),
        "hr": _point(x, hr, fmt.number(hr)),
        "rpe": _point(x, rpe, _short(rpe)),
    }


def _peak_display(alert: Alert, amount_display) -> str | None:
    amount = amount_display(alert.amount)
    return amount if alert.value is None else f"{amount} · {fmt.percent(alert.value)}"


def _status(alerts: WeekAlerts, hrv: dict | None) -> str:
    levels = [alert.level for alert in alerts.alerts if alert.value is not None]
    return week_status([*levels, hrv_level(hrv)])


# --- Week page --------------------------------------------------------------------------------------------------------

def week_dashboard(monday: date, today: date | None = None) -> dict:
    """Every metric of the week starting on `monday`: daily series, and 8 weeks for weekly alerts."""
    history = load_history(monday, monday, today)
    t = history.thresholds
    i = history.index(monday)
    facts, alerts = history.facts[i], history.alerts[i].by_id()
    days = _days(monday)
    week = history.week_runs(monday)
    known = [day <= history.today for day in days]

    def daily(value_of, display, level_of=lambda day: None) -> list[dict]:
        points = []
        for day, is_known in zip(days, known):
            value = value_of(day) if is_known else None
            points.append(_point(day, value, display(value), level_of(day)))
        return points

    def worst_of(day: date) -> str | None:
        worst = worst_session(history.day_sessions([day]))
        return worst and worst.level

    def cumulative(field_name: str, scale: float, display) -> list[dict]:
        total, points = 0.0, []
        for day, is_known in zip(days, known):
            total += getattr(history.runs[day], field_name) / scale if day in history.runs else 0
            points.append(_point(day, total if is_known else None, display(total)))
        return points

    def ran(day: date) -> Runs | None:
        return history.runs.get(day)

    def peak_lines(reference: float | None) -> list[dict]:
        if reference is None:
            return []
        return [_line(reference * (1 + t.peak_orange), fmt.percent(t.peak_orange * 100), "orange"),
                _line(reference * (1 + t.peak_red), fmt.percent(t.peak_red * 100), "red")]

    def weekly(id: str, display) -> list[dict]:
        points = []
        for k in range(max(0, i - SERIES_WEEKS + 1), i + 1):
            alert = history.alerts[k].by_id()[id]
            value = alert.value if history.facts[k].finished else None
            points.append(_point(history.mondays[k], value, display(value), alert.level))
        return points

    def load_of(day: date) -> Load | None:
        return history.known_load(day)

    tss_days = [load_of(day).tss for day in days if load_of(day) is not None]
    week_tss = sum(tss_days) if history.load is not None and tss_days else None
    hours, dplus, long = alerts["hours"], alerts["dplus"], alerts["long"]
    ctl_before = facts.ctl_before
    ramp_lines = [] if ctl_before is None else [
        _line(ctl_before + t.ctl_ramp_orange, fmt.number(t.ctl_ramp_orange, sign=True), "orange"),
        _line(ctl_before + t.ctl_ramp_red, fmt.number(t.ctl_ramp_red, sign=True), "red")]
    intensity_points = [_intensity_point(day, ran(day) if is_known else None, fmt.minutes)
                        for day, is_known in zip(days, known)]

    metrics = [
        _alert_metric(hours, _peak_display(hours, fmt.hours), thresholds=peak_lines(hours.reference),
                      reference=_reference(hours.reference, fmt.hours(hours.reference), "moy."),
                      series=cumulative("duration", 3600, fmt.hours)),
        _alert_metric(dplus, _peak_display(dplus, fmt.meters), thresholds=peak_lines(dplus.reference),
                      reference=_reference(dplus.reference, fmt.number(dplus.reference), "moy."),
                      series=cumulative("elevation", 1, fmt.number)),
        _alert_metric(long, fmt.session(long.amount, long.reference, long.reference_day),
                      thresholds=[] if long.reference is None else _session_lines(t, long.reference),
                      reference=_reference(long.reference, fmt.hours(long.reference), "max 30 j"),
                      series=daily(lambda day: ran(day).longest / 3600 if ran(day) else None, fmt.hours, worst_of)),
        _alert_metric(alerts["streak"], fmt.weeks(alerts["streak"].value), thresholds=_count_lines("streak", t),
                      series=weekly("streak", fmt.number)),
        _metric("distance", week.distance / 1000, fmt.km(week.distance),
                series=daily(lambda day: ran(day).distance / 1000 if ran(day) else None, fmt.number)),
        _metric("tss", week_tss, fmt.number(week_tss),
                series=daily(lambda day: load_of(day).tss if ran(day) and load_of(day) else None, fmt.number)),
        _alert_metric(alerts["tsb"], fmt.number(alerts["tsb"].value), thresholds=_tsb_lines(t),
                      series=daily(lambda day: load_of(day).ctl - load_of(day).atl if load_of(day) else None,
                                   fmt.number)),
        _alert_metric(alerts["ramp"], fmt.number(alerts["ramp"].value, 1, sign=True), thresholds=ramp_lines,
                      reference=_reference(ctl_before, fmt.number(ctl_before, 1), "lun."),
                      series=daily(lambda day: load_of(day).ctl if load_of(day) else None,
                                   lambda value: fmt.number(value, 1))),
        _alert_metric(alerts["drop"], fmt.weeks(alerts["drop"].value), thresholds=_count_lines("drop", t),
                      series=weekly("drop", fmt.number)),
        _hrv_metric(facts.hrv, daily(lambda day: history.wellness.get(day, {}).get("weeklyAvg"), fmt.number),
                    _hrv_lines(facts.hrv)),
        _alert_metric(alerts["light"], fmt.weeks(alerts["light"].value), thresholds=_count_lines("light", t),
                      series=weekly("light", fmt.number)),
        _alert_metric(alerts["mono"], _short(alerts["mono"].value), thresholds=_mono_lines(t),
                      series=weekly("mono", _short)),
        _alert_metric(alerts["rest"], fmt.days(alerts["rest"].value), thresholds=_count_lines("rest", t),
                      series=weekly("rest", fmt.number)),
        *_intensity_metrics(week, {id: [point[id] for point in intensity_points] for id in ("zones", "pace", "hr", "rpe")}),
    ]
    return {
        "monday": monday,
        "days": days,
        "status": _status(history.alerts[i], facts.hrv),
        "totals": {"hours": _total(facts.hours, fmt.hours), "dplus": _total(facts.elevation, fmt.meters)},
        "metrics": metrics,
    }


def _total(value: float, display) -> dict:
    return {"value": value, "display": display(value)}


# --- Season page ------------------------------------------------------------------------------------------------------

def season_dashboard(start: date, end: date, today: date | None = None) -> dict:
    """Every metric with one value per ISO week from `start` to `end`. Cards show the last week up to today."""
    first, last = week_monday(start), week_monday(end)
    history = load_history(first, last, today)
    t = history.thresholds
    indexes = list(range(history.index(first), history.index(last) + 1))
    shown = max([k for k in indexes if history.mondays[k] <= history.today] or indexes[:1])
    runs_by_week = {k: history.week_runs(history.mondays[k]) for k in indexes}

    def series(id: str, display) -> list[dict]:
        return [_point(history.mondays[k], history.alerts[k].by_id()[id].value,
                       display(history.alerts[k].by_id()[id].value), history.alerts[k].by_id()[id].level)
                for k in indexes]

    def plain(value_of, display) -> list[dict]:
        return [_point(history.mondays[k], value_of(k), display(value_of(k))) for k in indexes]

    def week_tss(k: int) -> float | None:
        loads = [history.known_load(day) for day in _days(history.mondays[k])]
        loads = [load.tss for load in loads if load is not None]
        return sum(loads) if loads else None

    def hrv(k: int) -> dict | None:
        return history.facts[k].hrv

    peak_lines = [_line(t.peak_orange * 100, fmt.percent(t.peak_orange * 100), "orange"),
                  _line(t.peak_red * 100, fmt.percent(t.peak_red * 100), "red")]
    ramp_lines = [_line(t.ctl_ramp_orange, fmt.number(t.ctl_ramp_orange, sign=True), "orange"),
                  _line(t.ctl_ramp_red, fmt.number(t.ctl_ramp_red, sign=True), "red")]
    alerts = history.alerts[shown].by_id()
    latest_hrv = next((hrv(k) for k in reversed(indexes) if hrv(k)), None)
    intensity_points = [_intensity_point(history.mondays[k], runs_by_week[k], _seconds_as_hours) for k in indexes]
    shown_runs = runs_by_week[shown]

    metrics = [
        *[_alert_metric(alerts[id], fmt.percent(alerts[id].value), thresholds=peak_lines, series=series(id, fmt.percent))
          for id in ("hours", "dplus")],
        _alert_metric(alerts["long"], fmt.session(alerts["long"].amount, alerts["long"].reference,
                                                  alerts["long"].reference_day),
                      thresholds=_session_lines(t), series=series("long", fmt.percent)),
        _alert_metric(alerts["streak"], fmt.weeks(alerts["streak"].value), thresholds=_count_lines("streak", t),
                      series=series("streak", fmt.number)),
        _metric("distance", shown_runs.distance / 1000, fmt.km(shown_runs.distance),
                series=plain(lambda k: runs_by_week[k].distance / 1000, fmt.number)),
        _metric("tss", week_tss(shown), fmt.number(week_tss(shown)), series=plain(week_tss, fmt.number)),
        _alert_metric(alerts["tsb"], fmt.number(alerts["tsb"].value), thresholds=_tsb_lines(t),
                      series=series("tsb", fmt.number)),
        _alert_metric(alerts["ramp"], fmt.number(alerts["ramp"].value, 1, sign=True), thresholds=ramp_lines,
                      series=series("ramp", lambda value: fmt.number(value, 1, sign=True))),
        _alert_metric(alerts["drop"], fmt.weeks(alerts["drop"].value), thresholds=_count_lines("drop", t),
                      series=series("drop", fmt.number)),
        _hrv_metric(hrv(shown), [_point(history.mondays[k], (hrv(k) or {}).get("weeklyAvg"),
                                        fmt.number((hrv(k) or {}).get("weeklyAvg")), hrv_level(hrv(k)))
                                 for k in indexes], _hrv_lines(latest_hrv)),
        _alert_metric(alerts["light"], fmt.weeks(alerts["light"].value), thresholds=_count_lines("light", t),
                      series=series("light", fmt.number)),
        _alert_metric(alerts["mono"], _short(alerts["mono"].value), thresholds=_mono_lines(t),
                      series=series("mono", _short)),
        _alert_metric(alerts["rest"], fmt.days(alerts["rest"].value), thresholds=_count_lines("rest", t),
                      series=series("rest", fmt.number)),
        *_intensity_metrics(shown_runs, {id: [point[id] for point in intensity_points]
                                         for id in ("zones", "pace", "hr", "rpe")}),
    ]
    return {
        "weeks": [history.mondays[k] for k in indexes],
        "hours": [_total(history.facts[k].hours, fmt.hours) for k in indexes],
        "dplus": [_total(history.facts[k].elevation, fmt.meters) for k in indexes],
        "metrics": metrics,
    }
