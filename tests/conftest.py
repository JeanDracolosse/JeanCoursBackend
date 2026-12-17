"""Shared test setup.

jean_cours/db.py connects on import. The client is swapped for mongomock first.
"""
from datetime import datetime

import mongomock
import pymongo
import pytest

_in_memory_client = mongomock.MongoClient()
pymongo.MongoClient = lambda *args, **kwargs: _in_memory_client

from jean_cours import db  # noqa: E402  Must come after the client patch.


@pytest.fixture(autouse=True)
def empty_database():
    for collection_name in db.database.list_collection_names():
        db.database[collection_name].delete_many({})
    yield


@pytest.fixture(autouse=True)
def garmin_syncs(monkeypatch):
    """Dashboard routes sync Garmin first: the sync is faked and its calls recorded.

    Like the real one, a successful fake sync stores the last sync time.
    Set `garmin_syncs.error` to make the fake sync raise.
    """
    from jean_cours.api import auto_sync

    calls = []

    def fake_update_fit(interactive=False, since=None, until=None, delay=0):
        calls.append({"interactive": interactive, "since": since, "until": until})
        if fake_update_fit.error:
            raise fake_update_fit.error
        db.set_last_date()

    fake_update_fit.error = None
    fake_update_fit.calls = calls
    monkeypatch.setattr(auto_sync, "update_fit", fake_update_fit)
    return fake_update_fit


def _activity(activity_id, start, type_id=1, **fields):
    return {
        "activityId": activity_id,
        "activityType": {"typeId": type_id},
        "startTimeLocal": start,
        **fields,
    }


@pytest.fixture
def two_weeks_of_runs():
    """Runs in ISO weeks 10 and 11 of 2025, plus one non-run.

    Inserted out of order to test sorting.
    """
    db.activities_collection.insert_many([
        _activity(3, datetime(2025, 3, 10, 8), type_id=1,
                  distance=8000, elevationGain=20, averageHR=160, duration=3000,
                  hrTimeInZone_1=1, hrTimeInZone_2=2, hrTimeInZone_3=3, hrTimeInZone_4=4, hrTimeInZone_5=5),
        _activity(2, datetime(2025, 3, 5, 18), type_id=6,
                  distance=5000, elevationGain=0, averageHR=140, duration=900,
                  hrTimeInZone_1=10, hrTimeInZone_2=20, hrTimeInZone_3=30, hrTimeInZone_4=40, hrTimeInZone_5=50),
        _activity(1, datetime(2025, 3, 3, 8), type_id=1,
                  distance=10000, elevationGain=100, averageHR=150, duration=2700,
                  hrTimeInZone_1=60, hrTimeInZone_2=120, hrTimeInZone_3=180, hrTimeInZone_4=240, hrTimeInZone_5=300),
        _activity(4, datetime(2025, 3, 5, 12), type_id=2,
                  distance=40000, elevationGain=300, averageHR=130, duration=7200),
    ])
