from datetime import date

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
    configurations = list(db.configuration_collection.find({}, {"_id": 0}))
    assert configurations in ([{"lastDate": before.isoformat()}], [{"lastDate": date.today().isoformat()}])
