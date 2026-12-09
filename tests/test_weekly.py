from datetime import date

import pytest

from jean_cours import db
from jean_cours.stats import weekly

THRESHOLD = {"date": "2025-01-01", "lthr": 170, "restingHr": 50, "maxHr": 190, "trimpA": 0.64, "trimpB": 1.92}


def whenGetTrainingLoadByDay_thenStartsAtTheFirstRunAndEndsAtLastDay(two_weeks_of_runs):
    # Given
    db.upsert_threshold(THRESHOLD)

    # When
    result = weekly.get_training_load_by_day(date(2025, 3, 16), today=date(2026, 1, 1))

    # Then
    assert result["date"][0] == date(2025, 3, 3)
    assert result["date"][-1] == date(2025, 3, 16)
    assert result["ctl"][result["date"].index(date(2025, 3, 10))] > 0


def whenGetTrainingLoadByDay_thenStopsAtToday(two_weeks_of_runs):
    # Given
    db.upsert_threshold(THRESHOLD)

    # When
    result = weekly.get_training_load_by_day(date(2025, 3, 16), today=date(2025, 3, 12))

    # Then
    assert result["date"][-1] == date(2025, 3, 12)


def whenGetTrainingLoadByDay_thenIsEmptyWithoutRuns():
    # Given
    db.upsert_threshold(THRESHOLD)

    # When
    result = weekly.get_training_load_by_day(date(2025, 3, 16), today=date(2026, 1, 1))

    # Then
    assert result == {"date": [], "tss": [], "ctl": [], "atl": [], "tsb": []}


def whenGetTrainingLoadByDay_thenCountsRunsOnly(two_weeks_of_runs):
    # Given
    db.upsert_threshold(THRESHOLD)
    with_bike = weekly.get_training_load_by_day(date(2025, 3, 16), today=date(2026, 1, 1))
    db.activities_collection.delete_one({"activityId": 4})

    # When
    without_bike = weekly.get_training_load_by_day(date(2025, 3, 16), today=date(2026, 1, 1))

    # Then
    assert with_bike == without_bike


def whenGetTrainingLoadByDay_thenRaisesWithoutThresholds(two_weeks_of_runs):
    # Given
    # When
    with pytest.raises(weekly.NoThresholds):
        weekly.get_training_load_by_day(date(2025, 3, 16), today=date(2026, 1, 1))

    # Then
