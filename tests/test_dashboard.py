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
    assert (long["display"], long["level"]) == ("6 h contre 4 h le 10 mars", "red")
    assert long["reference"] == {"value": 4, "display": "4 h", "label": "max 30 j"}
    assert body["status"] == "stop"


@pytest.fixture
def spring_2026():
    """The real runs behind the control case: the 29 March trail, 4 h 25 on 13 April, 5 h on 4 May."""
    runs = [(date(2026, 3, 29), 6 + 16 / 60), (date(2026, 4, 7), 1), (date(2026, 4, 13), 4 + 25 / 60),
            (date(2026, 4, 20), 2), (date(2026, 4, 27), 2), (date(2026, 5, 4), 5)]
    db.activities_collection.insert_many([_run(k, day, hours) for k, (day, hours) in enumerate(runs)])


@pytest.mark.parametrize("monday", [date(2026, 4, 6), date(2026, 4, 13), date(2026, 4, 20), date(2026, 4, 27)])
def whenWeekDashboard_thenAprilRunsAreNotTooLongAfterTheTrail(spring_2026, monday):
    # Given
    today = date(2026, 6, 1)

    # When
    body = dashboard.week_dashboard(monday, today=today)

    # Then
    assert _by_id(body)["long"]["level"] == "ok"


def whenWeekDashboard_thenRunOf4MayIsTooLongAgainst13April(spring_2026):
    # Given
    monday = date(2026, 5, 4)

    # When
    body = dashboard.week_dashboard(monday, today=date(2026, 6, 1))

    # Then
    long = _by_id(body)["long"]
    assert (long["display"], long["level"]) == ("5 h contre 4 h 25 le 13 avril", "orange")
    assert long["value"] == pytest.approx(13.2, abs=0.1)
    assert [(line["display"], line["level"]) for line in long["thresholds"]] == [("+10 %", "orange"), ("+30 %", "red")]
    assert long["series"][0]["level"] == "orange"


def whenSeasonDashboard_thenLongPlotsEachWeeksWorstRun(spring_2026):
    # Given
    first, last = date(2026, 4, 27), date(2026, 5, 4)

    # When
    body = dashboard.season_dashboard(first, last, today=date(2026, 6, 1))

    # Then
    long = _by_id(body)["long"]
    assert [point["level"] for point in long["series"]] == ["ok", "orange"]
    assert long["series"][1]["display"] == "+13 %"
    assert long["display"] == "5 h contre 4 h 25 le 13 avril"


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
