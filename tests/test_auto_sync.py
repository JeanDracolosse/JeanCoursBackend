from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from jean_cours import db
from jean_cours.api import auto_sync

PARIS = ZoneInfo("Europe/Paris")


@pytest.fixture(autouse=True)
def paris_time(monkeypatch):
    monkeypatch.delenv("SYNC_TIMEZONE", raising=False)


def _paris(hour, minute=0, day=10):
    return datetime(2027, 3, day, hour, minute, tzinfo=PARIS)


def _naive_utc(moment):
    return moment.astimezone(UTC).replace(tzinfo=None)


@pytest.mark.parametrize("now, slot", [
    (_paris(15), _paris(13)),
    (_paris(8, 59), _paris(0)),
    (_paris(18), _paris(18)),
    (_paris(23, 59), _paris(18)),
    (_paris(0, 1), _paris(0)),
    (_paris(9), _paris(9)),
])
def whenLatestSlot_thenReturnsTheSlotAtOrBeforeNow(now, slot):
    # Given
    # When
    result = auto_sync.latest_slot(now)

    # Then
    assert result == slot


def whenLatestSlot_thenConvertsUtcToTheLocalTimezone():
    # Given
    # 12:30 UTC is 13:30 in Paris in winter.
    now = datetime(2027, 1, 10, 12, 30, tzinfo=UTC)

    # When
    result = auto_sync.latest_slot(now)

    # Then
    assert result == datetime(2027, 1, 10, 13, tzinfo=PARIS)


def whenLatestSlot_thenUsesTheSyncTimezoneVariable(monkeypatch):
    # Given
    monkeypatch.setenv("SYNC_TIMEZONE", "UTC")
    now = datetime(2027, 1, 10, 12, 30, tzinfo=UTC)

    # When
    result = auto_sync.latest_slot(now)

    # Then
    assert result == datetime(2027, 1, 10, 9, tzinfo=ZoneInfo("UTC"))


def whenSyncIfDue_thenSyncsWhenLastSyncIsBeforeTheSlot(garmin_syncs):
    # Given
    db.configuration_collection.insert_one({"lastDate": "2027-03-10", "lastSyncAt": _naive_utc(_paris(12, 40))})

    # When
    synced = auto_sync.sync_if_due(_paris(15))

    # Then
    assert synced
    assert garmin_syncs.calls == [{"interactive": False, "since": None, "until": None}]


def whenSyncIfDue_thenSkipsWhenAlreadySyncedSinceTheSlot(garmin_syncs):
    # Given
    db.configuration_collection.insert_one({"lastDate": "2027-03-10", "lastSyncAt": _naive_utc(_paris(13, 20))})

    # When
    synced = auto_sync.sync_if_due(_paris(15))

    # Then
    assert not synced
    assert garmin_syncs.calls == []


def whenSyncIfDue_thenSyncsTheFirstTime(garmin_syncs):
    # Given
    # When
    synced = auto_sync.sync_if_due(_paris(15))

    # Then
    assert synced
    assert len(garmin_syncs.calls) == 1


def whenSyncIfDue_thenSkipsWhileAnotherRequestIsSyncing(garmin_syncs):
    # Given
    db.configuration_collection.insert_one({"lastSyncAt": _naive_utc(_paris(12)),
                                            "syncStartedAt": _naive_utc(_paris(14, 58))})

    # When
    synced = auto_sync.sync_if_due(_paris(15))

    # Then
    assert not synced
    assert garmin_syncs.calls == []


def whenSyncIfDue_thenSwallowsGarminErrorsAndKeepsLastSync(garmin_syncs):
    # Given
    last_sync = _naive_utc(_paris(12))
    db.configuration_collection.insert_one({"lastSyncAt": last_sync})
    garmin_syncs.error = RuntimeError("Garmin down")

    # When
    synced = auto_sync.sync_if_due(_paris(15))

    # Then
    assert not synced
    assert db.configuration_collection.find_one()["lastSyncAt"] == last_sync


def whenSyncIfDue_thenWaitsBeforeRetryingAFailedSync(garmin_syncs):
    # Given
    db.configuration_collection.insert_one({"lastSyncAt": _naive_utc(_paris(12))})
    garmin_syncs.error = RuntimeError("Garmin down")
    auto_sync.sync_if_due(_paris(15))
    garmin_syncs.error = None

    # When
    soon = auto_sync.sync_if_due(_paris(15, 4))
    later = auto_sync.sync_if_due(_paris(15, 6))

    # Then
    assert (soon, later) == (False, True)
    assert len(garmin_syncs.calls) == 2


def whenSyncBeforeRequest_thenUsesTheCurrentTime(monkeypatch):
    # Given
    received = []
    monkeypatch.setattr(auto_sync, "sync_if_due", received.append)
    before = datetime.now(UTC)

    # When
    auto_sync.sync_before_request()

    # Then
    assert before <= received[0] <= datetime.now(UTC)
