from datetime import date, datetime, timedelta

from jean_cours import db


def whenUpsertActivity_thenMergesFieldsIntoTheExistingActivity():
    # Given
    db.upsert_activity({"activityId": 1, "distance": 10000})

    # When
    db.upsert_activity({"activityId": 1, "workoutRpe": 30})

    # Then
    activities = list(db.activities_collection.find({}, {"_id": 0}))
    assert activities == [{"activityId": 1, "distance": 10000, "workoutRpe": 30}]


def whenGetLastDate_thenReturnsTodayWhenNothingIsStored():
    # Given
    before = date.today()

    # When
    result = db.get_last_date()

    # Then
    assert before <= result <= date.today()


def whenGetLastDate_thenReturnsTheStoredDate():
    # Given
    db.configuration_collection.insert_one({"lastDate": "2025-03-01"})

    # When
    result = db.get_last_date()

    # Then
    assert result == date(2025, 3, 1)


def whenSetLastDate_thenStoresTodayAsIsoString():
    # Given
    db.configuration_collection.insert_one({"lastDate": "2025-03-01"})
    before = date.today()

    # When
    db.set_last_date()

    # Then
    configurations = list(db.configuration_collection.find({}, {"_id": 0, "lastSyncAt": 0}))
    assert configurations in ([{"lastDate": before.isoformat()}], [{"lastDate": date.today().isoformat()}])


SLOT = datetime(2027, 3, 10, 12)
NOW = datetime(2027, 3, 10, 14)
STALE_BEFORE = NOW - timedelta(minutes=5)


def whenClaimSync_thenClaimsWhenNoConfigurationIsStored():
    # Given
    # When
    claimed = db.claim_sync(SLOT, NOW, STALE_BEFORE)

    # Then
    assert claimed
    assert list(db.configuration_collection.find({}, {"_id": 0})) == [{"syncStartedAt": NOW}]


def whenClaimSync_thenClaimsWhenLastSyncIsBeforeTheSlot():
    # Given
    db.configuration_collection.insert_one({"lastDate": "2027-03-10", "lastSyncAt": SLOT - timedelta(minutes=1)})

    # When
    claimed = db.claim_sync(SLOT, NOW, STALE_BEFORE)

    # Then
    assert claimed
    assert db.configuration_collection.find_one()["syncStartedAt"] == NOW


def whenClaimSync_thenClaimsWhenNeverSyncedBefore():
    # Given
    db.configuration_collection.insert_one({"lastDate": "2027-03-10"})

    # When
    claimed = db.claim_sync(SLOT, NOW, STALE_BEFORE)

    # Then
    assert claimed


def whenClaimSync_thenRefusesWhenAlreadySyncedSinceTheSlot():
    # Given
    db.configuration_collection.insert_one({"lastSyncAt": SLOT})

    # When
    claimed = db.claim_sync(SLOT, NOW, STALE_BEFORE)

    # Then
    assert not claimed
    assert "syncStartedAt" not in db.configuration_collection.find_one()


def whenClaimSync_thenRefusesWhileAnotherClaimIsRecent():
    # Given
    db.configuration_collection.insert_one({"lastSyncAt": SLOT - timedelta(hours=1), "syncStartedAt": STALE_BEFORE})

    # When
    claimed = db.claim_sync(SLOT, NOW, STALE_BEFORE)

    # Then
    assert not claimed


def whenClaimSync_thenTakesOverAStaleClaim():
    # Given
    db.configuration_collection.insert_one(
        {"lastSyncAt": SLOT - timedelta(hours=1), "syncStartedAt": STALE_BEFORE - timedelta(seconds=1)})

    # When
    claimed = db.claim_sync(SLOT, NOW, STALE_BEFORE)

    # Then
    assert claimed
    assert db.configuration_collection.find_one()["syncStartedAt"] == NOW


def whenClaimSync_thenOnlyTheFirstOfTwoCallersWins():
    # Given
    db.configuration_collection.insert_one({"lastSyncAt": SLOT - timedelta(hours=1)})

    # When
    results = [db.claim_sync(SLOT, NOW, STALE_BEFORE), db.claim_sync(SLOT, NOW, STALE_BEFORE)]

    # Then
    assert results == [True, False]


def whenGetGarminTokens_thenReturnsNoneWhenNothingIsStored():
    # Given
    # When
    result = db.get_garmin_tokens()

    # Then
    assert result is None


def whenSetGarminTokens_thenReplacesTheStoredTokens():
    # Given
    db.set_garmin_tokens("old")

    # When
    db.set_garmin_tokens("new")

    # Then
    assert db.get_garmin_tokens() == "new"
    assert db.garmin_tokens_collection.count_documents({}) == 1
