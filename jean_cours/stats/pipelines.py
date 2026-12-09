from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

RUNNING_TYPES = (1, 6)


@dataclass(frozen=True)
class ActivityFilter:
    """Which activities the stats cover. A missing bound means no limit."""
    start: date | None = None
    end: date | None = None
    types: tuple[int, ...] = RUNNING_TYPES


def week_monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def activity_match(activity_filter: ActivityFilter) -> dict:
    """Builds the $match stage. Bounds are widened to whole weeks."""
    match = {"activityType.typeId": {"$in": list(activity_filter.types)}}
    bounds = {}
    if activity_filter.start:
        bounds["$gte"] = datetime.combine(week_monday(activity_filter.start), time.min)
    if activity_filter.end:
        bounds["$lt"] = datetime.combine(week_monday(activity_filter.end) + timedelta(days=7), time.min)
    if bounds:
        match["startTimeLocal"] = bounds
    return match
