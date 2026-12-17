"""MongoDB connection, collections and writes.

Importing this module only resolves the cluster's DNS record (mongodb+srv).
pymongo connects on the first query. Nothing is written at import.
"""
import os
from datetime import UTC, date, datetime

from dotenv import load_dotenv
from pymongo import ASCENDING, MongoClient
from pymongo.database import Database
from pymongo.server_api import ServerApi

load_dotenv()


def _get_database() -> Database:
    uri = (f"mongodb+srv://{os.getenv('MONGO_USERNAME')}:{os.getenv('MONGO_PASSWORD')}@{os.getenv('MONGO_URL')}"
           f"/?retryWrites=true&w=majority&appName={os.getenv('MONGO_APP_NAME')}")
    return MongoClient(uri, server_api=ServerApi("1")).jeanCours


database = _get_database()
activities_collection = database.get_collection("activities")
configuration_collection = database.get_collection("configuration")
threshold_collection = database.get_collection("thresholds")
wellness_collection = database.get_collection("wellness")
garmin_tokens_collection = database.get_collection("garminTokens")

UNIQUE_INDEXES = {
    activities_collection: "activityId",
    threshold_collection: "date",
    wellness_collection: "date",
}


def ensure_indexes() -> None:
    """Creates the unique indexes. Needs write access, so the read-only web API never calls it.

    Idempotent: existing indexes are left as they are.
    """
    for collection, field in UNIQUE_INDEXES.items():
        collection.create_index([(field, ASCENDING)], unique=True)


def upsert_activity(activity: dict) -> None:
    activities_collection.update_one({"activityId": activity["activityId"]}, {"$set": activity}, upsert=True)


def upsert_threshold(threshold: dict) -> None:
    threshold_collection.update_one({"date": threshold["date"]}, {"$set": threshold}, upsert=True)


def upsert_wellness(wellness: dict) -> None:
    """Stores one day of wellness data (HRV), keyed on its `date` (a datetime at midnight)."""
    wellness_collection.update_one({"date": wellness["date"]}, {"$set": wellness}, upsert=True)


def get_last_date() -> date:
    """Returns the date of the last sync, or today if none."""
    configuration = configuration_collection.find_one()
    if configuration is None:
        return date.today()
    return date.fromisoformat(configuration["lastDate"])


def set_last_date() -> None:
    """Stores today as the last sync date, and now (naive UTC) as the last sync time."""
    configuration_collection.update_many(
        {}, {"$set": {"lastDate": date.today().isoformat(), "lastSyncAt": utc_now()}}, upsert=True)


def utc_now() -> datetime:
    """Returns now as a naive UTC datetime, the form Mongo gives back."""
    return datetime.now(UTC).replace(tzinfo=None)


def claim_sync(slot: datetime, now: datetime, stale_before: datetime) -> bool:
    """Claims the right to sync, atomically, so concurrent requests don't all sync.

    Args:
        slot: Naive UTC start of the current sync slot. Already synced since then means no claim.
        now: Naive UTC time stored as the claim's start.
        stale_before: A claim started before this is treated as abandoned.

    Returns:
        Whether this caller won the claim and must sync.
    """
    if configuration_collection.find_one() is None:
        configuration_collection.insert_one({"syncStartedAt": now})
        return True
    claimed = configuration_collection.find_one_and_update(
        {"$and": [
            {"$or": [{"lastSyncAt": {"$exists": False}}, {"lastSyncAt": {"$lt": slot}}]},
            {"$or": [{"syncStartedAt": {"$exists": False}}, {"syncStartedAt": {"$lt": stale_before}}]},
        ]},
        {"$set": {"syncStartedAt": now}},
    )
    return claimed is not None


def get_garmin_tokens() -> str | None:
    """Returns the stored Garmin tokens (encrypted by the sync), or None."""
    document = garmin_tokens_collection.find_one()
    return document["tokens"] if document else None


def set_garmin_tokens(tokens: str) -> None:
    garmin_tokens_collection.update_many({}, {"$set": {"tokens": tokens}}, upsert=True)
