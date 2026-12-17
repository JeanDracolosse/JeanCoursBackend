from datetime import date, datetime, timedelta

import pytest

from garmin_sync import sync as activity
from jean_cours import db


@pytest.fixture(autouse=True)
def no_hrv(monkeypatch):
    """Garmin is never called: HRV is faked as missing unless a test says otherwise."""
    monkeypatch.setattr(activity, "fetch_hrv", lambda client, day: None)


@pytest.fixture(autouse=True)
def saved_sessions(monkeypatch):
    """Records the clients whose tokens update_fit saves, instead of encrypting them."""
    saved = []
    monkeypatch.setattr(activity, "save_session", saved.append)
    return saved


def whenUpdateFit_thenSavesTheRefreshedTokensAtTheEnd(monkeypatch, saved_sessions):
    # Given
    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", lambda client, start_date, until=None: [])

    # When
    activity.update_fit(since=date(2025, 3, 1), until=date(2025, 3, 1))

    # Then
    assert saved_sessions == ["client"]


def whenUpdateFit_thenStoresTheLastSyncTime(monkeypatch):
    # Given
    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", lambda client, start_date, until=None: [])
    # Mongo keeps milliseconds only.
    before = db.utc_now() - timedelta(milliseconds=1)

    # When
    activity.update_fit()

    # Then
    last_sync = db.configuration_collection.find_one()["lastSyncAt"]
    assert before <= last_sync <= db.utc_now()


def whenUpdateFit_thenStoresHrvOfEachDayWithData(monkeypatch):
    # Given
    requested_days = []

    def fake_fetch_hrv(client, day):
        requested_days.append(day)
        if day == date(2025, 3, 2):
            return None
        return {"date": datetime.combine(day, datetime.min.time()), "weeklyAvg": 50, "status": "BALANCED"}

    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", lambda client, start_date, until=None: [])
    monkeypatch.setattr(activity, "fetch_hrv", fake_fetch_hrv)

    # When
    activity.update_fit(since=date(2025, 3, 1), until=date(2025, 3, 3))

    # Then
    assert requested_days == [date(2025, 3, 1), date(2025, 3, 2), date(2025, 3, 3)]
    stored = [doc["date"] for doc in db.wellness_collection.find().sort("date")]
    assert stored == [datetime(2025, 3, 1), datetime(2025, 3, 3)]


def whenUpdateFit_thenUpsertsHrvOfADayAlreadyStored(monkeypatch):
    # Given
    db.wellness_collection.insert_one({"date": datetime(2025, 3, 1), "weeklyAvg": 40})
    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", lambda client, start_date, until=None: [])
    monkeypatch.setattr(activity, "fetch_hrv",
                        lambda client, day: {"date": datetime(2025, 3, 1), "weeklyAvg": 52})

    # When
    activity.update_fit(since=date(2025, 3, 1), until=date(2025, 3, 1))

    # Then
    assert list(db.wellness_collection.find({}, {"_id": 0})) == [{"date": datetime(2025, 3, 1), "weeklyAvg": 52}]


def whenUpdateFit_thenWaitsBetweenHrvDaysButNotAfterTheLast(monkeypatch):
    # Given
    sleeps = []
    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", lambda client, start_date, until=None: [])
    monkeypatch.setattr(activity.time, "sleep", sleeps.append)

    # When
    activity.update_fit(since=date(2025, 3, 1), until=date(2025, 3, 3), delay=2)

    # Then
    assert sleeps == [2, 2]


def whenUpdateFit_thenStoresActivitiesWithFitDataAndMovesLastDateToToday(monkeypatch):
    # Given
    db.configuration_collection.insert_one({"lastDate": "2025-03-01"})
    requested_dates = []

    def fake_fetch_from_date(client, start_date, until=None):
        requested_dates.append(start_date)
        return [{"activityId": 1, "distance": 10000}]

    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", fake_fetch_from_date)
    monkeypatch.setattr(activity, "download_fit_from_id",
                        lambda client, activity_id: {"activityId": activity_id, "workoutFeel": 50, "workoutRpe": 30})

    # When
    activity.update_fit()

    # Then
    assert requested_dates == [date(2025, 3, 1)]
    activities = list(db.activities_collection.find({}, {"_id": 0}))
    assert activities == [{"activityId": 1, "distance": 10000, "workoutFeel": 50, "workoutRpe": 30}]
    assert db.get_last_date() == date.today()


def whenUpdateFit_thenFetchesFromSinceWhenGiven(monkeypatch):
    # Given
    db.configuration_collection.insert_one({"lastDate": "2025-03-01"})
    requested_dates = []

    def fake_fetch_from_date(client, start_date, until=None):
        requested_dates.append(start_date)
        return []

    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", fake_fetch_from_date)

    # When
    activity.update_fit(since=date(2015, 1, 1))

    # Then
    assert requested_dates == [date(2015, 1, 1)]


def whenUpdateFit_thenKeepsLastDateWhenUntilIsGiven(monkeypatch):
    # Given
    db.configuration_collection.insert_one({"lastDate": "2026-11-20"})
    requested_ranges = []

    def fake_fetch_from_date(client, start_date, until=None):
        requested_ranges.append((start_date, until))
        return []

    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", fake_fetch_from_date)

    # When
    activity.update_fit(since=date(2015, 1, 1), until=date(2025, 12, 31))

    # Then
    assert requested_ranges == [(date(2015, 1, 1), date(2025, 12, 31))]
    assert db.get_last_date() == date(2026, 11, 20)


def whenUpdateFit_thenWaitsBetweenDownloadsButNotAfterTheLast(monkeypatch):
    # Given
    sleeps = []
    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date",
                        lambda client, start_date, until=None: [{"activityId": 1}, {"activityId": 2}, {"activityId": 3}])
    monkeypatch.setattr(activity, "download_fit_from_id", lambda client, activity_id: {"activityId": activity_id})
    monkeypatch.setattr(activity.time, "sleep", sleeps.append)

    # When
    activity.update_fit(delay=1.5)

    # Then
    assert sleeps == [1.5, 1.5]


def whenUpdateFit_thenEnsuresUniqueIndexes(monkeypatch):
    # Given
    db.activities_collection.drop_indexes()
    monkeypatch.setattr(activity, "login", lambda interactive: "client")
    monkeypatch.setattr(activity, "fetch_from_date", lambda client, start_date, until=None: [])

    # When
    activity.update_fit()

    # Then
    unique_keys = {key for info in db.activities_collection.index_information().values()
                   if info.get("unique") for key, _ in info["key"]}
    assert unique_keys == {"activityId"}
    wellness_keys = {key for info in db.wellness_collection.index_information().values()
                     if info.get("unique") for key, _ in info["key"]}
    assert wellness_keys == {"date"}


def whenUpdateFit_thenLogsInOnceForAllActivities(monkeypatch):
    # Given
    logins = []
    clients_used = []
    client = object()

    def fake_login(interactive):
        logins.append(interactive)
        return client

    def fake_download_fit_from_id(used_client, activity_id):
        clients_used.append(used_client)
        return {"activityId": activity_id}

    monkeypatch.setattr(activity, "login", fake_login)
    monkeypatch.setattr(activity, "fetch_from_date",
                        lambda used_client, start_date, until=None: [{"activityId": 1}, {"activityId": 2}, {"activityId": 3}])
    monkeypatch.setattr(activity, "download_fit_from_id", fake_download_fit_from_id)

    # When
    activity.update_fit()

    # Then
    assert logins == [False]
    assert clients_used == [client, client, client]
