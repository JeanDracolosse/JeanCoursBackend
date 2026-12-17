"""Syncs Garmin before a dashboard request, at most once per slot (00:00, 09:00, 13:00, 18:00 local time).

The only module of the web package allowed to import Garmin code.
"""
import logging
import os
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from garmin_sync.sync import update_fit
from jean_cours import db

SYNC_HOURS = (0, 9, 13, 18)
DEFAULT_TIMEZONE = "Europe/Paris"
# A claim older than this counts as abandoned, and a failed sync is retried after it.
CLAIM_TIMEOUT = timedelta(minutes=5)

logger = logging.getLogger(__name__)


def latest_slot(now: datetime) -> datetime:
    """Returns the start of the latest sync slot at or before `now`.

    Args:
        now: An aware datetime.

    Returns:
        The slot, aware, in the SYNC_TIMEZONE timezone (default Europe/Paris).
    """
    local = now.astimezone(ZoneInfo(os.getenv("SYNC_TIMEZONE") or DEFAULT_TIMEZONE))
    hour = max(slot_hour for slot_hour in SYNC_HOURS if slot_hour <= local.hour)
    return local.replace(hour=hour, minute=0, second=0, microsecond=0)


def sync_if_due(now: datetime) -> bool:
    """Syncs Garmin if the last sync is before the latest slot and no other request is syncing.

    Errors are logged, never raised: the dashboard then answers with the stored data.

    Args:
        now: An aware datetime.

    Returns:
        Whether a sync ran and succeeded.
    """
    naive_now = now.astimezone(UTC).replace(tzinfo=None)
    slot = latest_slot(now).astimezone(UTC).replace(tzinfo=None)
    if not db.claim_sync(slot, naive_now, naive_now - CLAIM_TIMEOUT):
        return False
    try:
        update_fit(interactive=False)
    except Exception:
        logger.exception("Garmin sync failed; serving stored data")
        return False
    return True


def sync_before_request() -> None:
    """FastAPI dependency of the dashboard routes."""
    sync_if_due(datetime.now(UTC))
