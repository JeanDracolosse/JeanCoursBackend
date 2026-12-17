"""Syncs Garmin activities and nightly HRV into Mongo."""
import time
from datetime import date, timedelta

from garmin_sync.client import download_fit_from_id, fetch_from_date, fetch_hrv, login, save_session
from jean_cours.db import ensure_indexes, get_last_date, set_last_date, upsert_activity, upsert_wellness


def update_fit(interactive: bool = False, since: date | None = None, until: date | None = None,
               delay: float = 0) -> None:
    """Syncs activities, then the HRV of each day, from Garmin, then stores the refreshed tokens.

    Args:
        interactive: Whether a terminal can prompt for an MFA code and show progress.
        since: Fetch from this date instead of the last sync. Used to backfill history.
        until: Fetch up to this date. A run with `until` doesn't move the last sync date.
        delay: Seconds to wait between Garmin downloads (FIT files, HRV days), to avoid rate limits.
    """
    ensure_indexes()
    client = login(interactive)
    start = since or get_last_date()
    activity_list = fetch_from_date(client, start, until)
    for count, activity in enumerate(activity_list, start=1):
        upsert_activity(activity)
        fit_activity = download_fit_from_id(client, activity['activityId'])
        upsert_activity(fit_activity)
        if interactive:
            print(f"{count}/{len(activity_list)} activities synced", flush=True)
        if delay and count < len(activity_list):
            time.sleep(delay)
    _sync_hrv(client, start, until or date.today(), interactive, delay)
    save_session(client)
    if until is None:
        set_last_date()


def _sync_hrv(client, first: date, last: date, interactive: bool, delay: float) -> None:
    """Stores the HRV of each day from `first` to `last`. Days without HRV are skipped."""
    days = [first + timedelta(days=offset) for offset in range((last - first).days + 1)]
    for count, day in enumerate(days, start=1):
        hrv = fetch_hrv(client, day)
        if hrv is not None:
            upsert_wellness(hrv)
        if interactive:
            print(f"{count}/{len(days)} HRV days synced", flush=True)
        if delay and count < len(days):
            time.sleep(delay)
