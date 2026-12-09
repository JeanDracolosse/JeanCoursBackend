"""Daily training load over the activities, for the dashboard."""
from datetime import date

from pymongo import ASCENDING

from jean_cours.db import activities_collection, threshold_collection
from jean_cours.stats.pipelines import ActivityFilter, activity_match
from jean_cours.stats.training_load import Threshold, daily_load, hr_tss, threshold_on


class NoThresholds(Exception):
    """Training load needs at least one threshold in the thresholds collection."""


def get_thresholds() -> list[Threshold]:
    return [
        Threshold(date.fromisoformat(doc["date"]), doc["lthr"], doc["restingHr"], doc["maxHr"], doc["trimpA"], doc["trimpB"])
        for doc in threshold_collection.find().sort("date", ASCENDING)
    ]


def get_training_load_by_day(last_day: date, today: date) -> dict[str, list]:
    """Returns daily TSS, CTL, ATL and TSB from the first run to `last_day`, cut at `today`.

    Raises:
        NoThresholds: No threshold is stored.
    """
    thresholds = get_thresholds()
    if not thresholds:
        raise NoThresholds("No heart-rate threshold stored. Run scripts/set_thresholds.py first.")

    tss_by_day = {}
    runs = activities_collection.find(activity_match(ActivityFilter(end=last_day)),
                                      {"startTimeLocal": 1, "duration": 1, "averageHR": 1})
    for run in runs:
        day = run["startTimeLocal"].date()
        tss = hr_tss(run.get("duration"), run.get("averageHR"), threshold_on(day, thresholds))
        tss_by_day[day] = tss_by_day.get(day, 0.0) + tss

    last = min(last_day, today)
    if not tss_by_day or min(tss_by_day) > last:
        return {"date": [], "tss": [], "ctl": [], "atl": [], "tsb": []}
    return daily_load(tss_by_day, min(tss_by_day), last)
