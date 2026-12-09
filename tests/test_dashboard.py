from datetime import date, datetime, timedelta

import pytest

from jean_cours import db
from jean_cours.stats import dashboard

FIRST_MONDAY = date(2025, 1, 6)


def _run(activity_id, day, hours, elevation=0):
    return {"activityId": activity_id, "activityType": {"typeId": 1}, "startTimeLocal": datetime.combine(day, datetime.min.time()),
            "duration": hours * 3600, "elevationGain": elevation, "distance": hours * 10000, "averageHR": 150}


@pytest.fixture
def ten_weeks_then_a_big_one():
    """Ten weeks with one 4 h run on Monday (100 m D+), then a week with 6 h on Monday and 1 h on Tuesday."""
    runs = [_run(k, FIRST_MONDAY + timedelta(weeks=k), 4, 100) for k in range(10)]
    big_monday = FIRST_MONDAY + timedelta(weeks=10)
    runs += [_run(100, big_monday, 6, 200), _run(101, big_monday + timedelta(days=1), 1)]
    db.activities_collection.insert_many(runs)
    return big_monday


def _by_id(body):
    return {metric["id"]: metric for metric in body["metrics"]}


def whenWeekDashboard_thenComparesPeaksWithTheFourWeeksBefore(ten_weeks_then_a_big_one):
    # Given
    monday = ten_weeks_then_a_big_one

    # When
    body = dashboard.week_dashboard(monday, today=date(2026, 1, 1))

    # Then
    hours = _by_id(body)["hours"]
    assert hours["value"] == pytest.approx(75)
    assert (hours["display"], hours["level"]) == ("7 h · +75 %", "red")
    assert hours["reference"] == {"value": 4, "display": "4 h", "label": "moy."}
    assert [(line["value"], line["display"], line["level"]) for line in hours["thresholds"]] == [
        (pytest.approx(4.8), "+20 %", "orange"), (pytest.approx(5.6), "+40 %", "red")]
    long = _by_id(body)["long"]
    assert (long["display"], long["reference"]["label"]) == ("6 h · +50 %", "max")
    assert body["status"] == "stop"


def whenWeekDashboard_thenDaysStillToComeAreNull(ten_weeks_then_a_big_one):
    # Given
    monday = ten_weeks_then_a_big_one

    # When
    body = dashboard.week_dashboard(monday, today=monday + timedelta(days=1))

    # Then
    metric = _by_id(body)
    assert [point["value"] for point in metric["hours"]["series"]] == [6, 7, None, None, None, None, None]
    assert [point["value"] for point in metric["distance"]["series"]] == [60, 10, None, None, None, None, None]


def whenWeekDashboard_thenWeeklySeriesCoverEightWeeksAndSkipTheUnfinishedOne(ten_weeks_then_a_big_one):
    # Given
    monday = ten_weeks_then_a_big_one

    # When
    body = dashboard.week_dashboard(monday, today=monday + timedelta(days=1))

    # Then
    rest = _by_id(body)["rest"]["series"]
    assert [point["x"] for point in rest] == [monday - timedelta(weeks=7 - k) for k in range(8)]
    assert [point["value"] for point in rest] == [6] * 7 + [None]
    assert rest[0]["level"] == "ok"


def whenSeasonDashboard_thenPlotsPeaksAsPercentWithTheLevelOfEachWeek(ten_weeks_then_a_big_one):
    # Given
    monday = ten_weeks_then_a_big_one

    # When
    body = dashboard.season_dashboard(monday - timedelta(weeks=1), monday, today=date(2026, 1, 1))

    # Then
    hours = _by_id(body)["hours"]
    assert [(point["value"], point["display"], point["level"]) for point in hours["series"]] == [
        (0, "0 %", "ok"), (pytest.approx(75), "+75 %", "red")]
    assert hours["display"] == "+75 %"
