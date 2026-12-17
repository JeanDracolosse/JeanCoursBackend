from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from jean_cours import db
from jean_cours.api import app as main
from jean_cours.api import auto_sync

METRIC_IDS = ["hours", "dplus", "long", "streak", "distance", "tss", "tsb", "ramp", "drop", "vfc",
              "light", "mono", "rest", "zones", "pace", "hr", "rpe"]
LOAD_IDS = ["tss", "tsb", "ramp", "drop", "mono"]


def _store_threshold():
    db.upsert_threshold({"date": "2025-01-01", "lthr": 170, "restingHr": 50, "maxHr": 190, "trimpA": 0.64, "trimpB": 1.92})


def _by_id(body):
    return {metric["id"]: metric for metric in body["metrics"]}


@pytest.fixture
def client():
    return TestClient(main.app)


def whenGetOpenApi_thenDocumentsOnlyTheDashboardRoutes(client):
    # Given
    # When
    response = client.get("/openapi.json")

    # Then
    assert response.status_code == 200
    spec = response.json()
    assert set(spec["paths"]) == {"/dashboard/week", "/dashboard/season"}
    assert {"WeekDashboard", "SeasonDashboard", "Metric"} <= set(spec["components"]["schemas"])


def whenGetGarminRoute_thenIsNotExposed(client):
    # Given
    # When
    response = client.get("/garmin")

    # Then
    assert response.status_code == 404


def whenGetDashboardWeekRoute_thenSyncsGarminBeforeComputing(client, monkeypatch):
    # Given
    def sync_one_run(**kwargs):
        db.upsert_activity({"activityId": 9, "activityType": {"typeId": 1}, "startTimeLocal": datetime(2025, 3, 4, 8),
                            "distance": 12000, "duration": 3600})

    monkeypatch.setattr(auto_sync, "update_fit", sync_one_run)

    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-03"})

    # Then
    assert response.status_code == 200
    assert _by_id(response.json())["distance"]["value"] == 12


@pytest.mark.parametrize("path, params", [("/dashboard/week", {"monday": "2025-03-03"}),
                                          ("/dashboard/season", {"from": "2025-03-03", "to": "2025-03-16"})])
def whenGetDashboardRoute_thenSyncsOncePerSlot(client, garmin_syncs, path, params):
    # Given
    # When
    client.get(path, params=params)
    client.get(path, params=params)

    # Then
    assert len(garmin_syncs.calls) == 1


def whenGetDashboardWeekRoute_thenAnswersWithStoredDataWhenSyncFails(client, two_weeks_of_runs, garmin_syncs):
    # Given
    garmin_syncs.error = RuntimeError("Garmin down")

    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-03"})

    # Then
    assert response.status_code == 200
    assert len(garmin_syncs.calls) == 1


def whenGetDashboardWeekRoute_thenReturnsEveryMetricInOrderReadyToDisplay(client, two_weeks_of_runs):
    # Given
    _store_threshold()

    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-03"})

    # Then
    assert response.status_code == 200
    body = response.json()
    assert body["days"] == [f"2025-03-0{day}" for day in range(3, 10)]
    assert body["totals"] == {"hours": {"value": 1.0, "display": "1 h"}, "dplus": {"value": 100, "display": "100 m"}}
    assert [metric["id"] for metric in body["metrics"]] == METRIC_IDS
    metric = _by_id(body)
    assert [metric[id]["group"] for id in ("hours", "tsb", "light", "zones")] == ["Charge", "Fatigue", "Semaine", "Intensité"]
    assert (metric["distance"]["value"], metric["distance"]["display"], metric["distance"]["level"]) == (15, "15 km", None)
    assert [point["display"] for point in metric["hours"]["series"]] == ["0 h 45", "0 h 45", "1 h", "1 h", "1 h", "1 h", "1 h"]
    assert [point["value"] for point in metric["long"]["series"]] == [0.75, None, 0.25, None, None, None, None]
    assert metric["hr"]["display"] == "148 bpm"
    assert metric["pace"]["series"][1] == {"x": "2025-03-04", "value": None, "display": None, "level": None, "parts": None}
    assert [part["display"] for part in metric["zones"]["series"][0]["parts"]] == ["1 min", "2 min", "3 min", "4 min", "5 min"]
    assert metric["tss"]["value"] > 0
    assert metric["rest"]["value"] == 5 and metric["rest"]["level"] == "ok"


def whenGetDashboardWeekRoute_thenFirstWeekHasNoPeakReference(client, two_weeks_of_runs):
    # Given
    _store_threshold()

    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-03"})

    # Then
    hours = _by_id(response.json())["hours"]
    assert (hours["value"], hours["display"], hours["level"], hours["thresholds"]) == (None, None, None, [])
    assert hours["reference"] == {"value": None, "display": None, "label": None}


def whenGetDashboardWeekRoute_thenJudgesHrvAgainstItsUsualRange(client, two_weeks_of_runs):
    # Given
    _store_threshold()
    db.upsert_wellness({"date": datetime(2025, 3, 4), "weeklyAvg": 50, "baselineLow": 48, "lowUpper": 41, "status": "BALANCED"})
    db.upsert_wellness({"date": datetime(2025, 3, 5), "weeklyAvg": 46.6, "baselineLow": 48, "lowUpper": 41,
                        "status": "UNBALANCED"})

    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-03"})

    # Then
    body = response.json()
    vfc = _by_id(body)["vfc"]
    assert (vfc["value"], vfc["display"], vfc["level"], vfc["subtitle"]) == (46.6, "47 ms", "orange", "moy. 7 nuits")
    assert vfc["thresholds"] == [{"value": 48, "display": "48", "level": "orange"},
                                 {"value": 41, "display": "41", "level": "red"}]
    assert [point["value"] for point in vfc["series"][:3]] == [None, 50, 46.6]
    assert body["status"] == "vigilance"


def whenGetDashboardWeekRoute_thenHrvRatedLowIsRed(client, two_weeks_of_runs):
    # Given
    db.upsert_wellness({"date": datetime(2025, 3, 4), "weeklyAvg": 38, "baselineLow": 48, "lowUpper": 41, "status": "LOW"})

    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-03"})

    # Then
    assert _by_id(response.json())["vfc"]["level"] == "red"
    assert response.json()["status"] == "stop"


def whenGetDashboardWeekRoute_thenLoadMetricsAreNullWithoutThreshold(client, two_weeks_of_runs):
    # Given
    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-10"})

    # Then
    assert response.status_code == 200
    metric = _by_id(response.json())
    assert [(metric[id]["value"], metric[id]["level"]) for id in LOAD_IDS] == [(None, None)] * len(LOAD_IDS)
    assert metric["hours"]["value"] is None
    assert metric["distance"]["value"] == 8


def whenGetDashboardWeekRoute_thenReadsAlertThresholdsFromEnvironment(client, two_weeks_of_runs, monkeypatch):
    # Given
    monkeypatch.setenv("REST_DAYS_MIN", "6")

    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-03"})

    # Then
    rest = _by_id(response.json())["rest"]
    assert (rest["value"], rest["display"], rest["level"]) == (5, "5 j", "orange")
    assert rest["thresholds"] == [{"value": 5.5, "display": "< 6 j", "level": "orange"}]


def whenGetDashboardWeekRoute_thenRejectsADayThatIsNotAMonday(client):
    # Given
    # When
    response = client.get("/dashboard/week", params={"monday": "2025-03-04"})

    # Then
    assert response.status_code == 422


def whenGetDashboardSeasonRoute_thenReturnsOneValuePerWeekAlignedWithWeeks(client, two_weeks_of_runs):
    # Given
    _store_threshold()

    # When
    response = client.get("/dashboard/season", params={"from": "2025-03-05", "to": "2025-03-20"})

    # Then
    assert response.status_code == 200
    body = response.json()
    assert body["weeks"] == ["2025-03-03", "2025-03-10", "2025-03-17"]
    assert [total["display"] for total in body["hours"]] == ["1 h", "0 h 50", "0 h"]
    assert [total["value"] for total in body["dplus"]] == [100, 20, 0]
    assert [metric["id"] for metric in body["metrics"]] == METRIC_IDS
    metric = _by_id(body)
    assert all(len(metric[id]["series"]) == 3 for id in METRIC_IDS)
    assert [point["value"] for point in metric["distance"]["series"]] == [15, 8, 0]
    assert [point["value"] for point in metric["pace"]["series"]][2] is None
    assert metric["hours"]["thresholds"] == [{"value": 20, "display": "+20 %", "level": "orange"},
                                             {"value": 40, "display": "+40 %", "level": "red"}]
    assert metric["rest"]["value"] == 7


def whenGetDashboardSeasonRoute_thenRejectsFromAfterTo(client):
    # Given
    # When
    response = client.get("/dashboard/season", params={"from": "2025-03-20", "to": "2025-03-05"})

    # Then
    assert response.status_code == 422
