"""Garmin Connect client: login, activity list, FIT files. The web API reaches it only through jean_cours.api.auto_sync."""
import io
import os
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from garmin_fit_sdk import Decoder, Stream
from garminconnect import Garmin, GarminConnectAuthenticationError

from garmin_sync.token_store import load_tokens, save_tokens

load_dotenv()

# Tokens from before they moved to Mongo. Read once, never written.
LEGACY_TOKEN_DIR = str(Path(__file__).resolve().parents[1] / "ressources" / "token")


class GarminLoginRequired(Exception):
    """Garmin needs an MFA code, but no terminal can prompt for it."""


def login(interactive: bool) -> Garmin:
    """Logs in to Garmin Connect and stores the session's tokens, encrypted, in Mongo.

    Uses the tokens from Mongo, else the legacy token file. Falls back to email/password
    only if there are none or they are rejected.

    Args:
        interactive: Whether to prompt for an MFA code on stdin.

    Returns:
        A logged-in Garmin client.

    Raises:
        GarminLoginRequired: An MFA code is needed and interactive is False.
        MissingTokenKey: GARMIN_TOKEN_KEY is not set.
    """
    tokens = load_tokens() or __legacy_tokens()
    try:
        if tokens is None:
            raise GarminConnectAuthenticationError("No saved Garmin tokens")
        garmin = __login_with_tokens(tokens)
    except GarminConnectAuthenticationError:
        garmin = __login_with_password(interactive)
    save_session(garmin)
    return garmin


def save_session(garmin: Garmin) -> None:
    """Stores the client's current tokens, which Garmin may have refreshed since login."""
    save_tokens(garmin.client.dumps())


def __legacy_tokens() -> str | None:
    return LEGACY_TOKEN_DIR if (Path(LEGACY_TOKEN_DIR) / "garmin_tokens.json").exists() else None


def __login_with_password(interactive: bool) -> Garmin:
    garmin = Garmin(email=os.getenv("GARMIN_MAIL"), password=os.getenv(
        "GARMIN_PASSWORD"), return_on_mfa=True)
    result1, result2 = garmin.login()
    if result1 == "needs_mfa":
        if not interactive:
            raise GarminLoginRequired(
                "Garmin needs an MFA code. Run in a terminal: .venv/Scripts/python.exe -m scripts.sync_garmin")
        mfa_code = input("MFA one-time code (via email or SMS): ")
        garmin.resume_login(result2, mfa_code)
    # The MFA login path skips loading the profile, so reload from the tokens.
    return __login_with_tokens(garmin.client.dumps())


def __login_with_tokens(tokens: str) -> Garmin:
    """Logs in from inline token JSON or a token directory."""
    garmin = Garmin()
    garmin.login(tokens)
    return garmin


def download_fit_from_id(client: Garmin, activity_id: str) -> dict[str, Any]:
    """Downloads an activity's FIT file and reads its workout feel and RPE."""
    with zipfile.ZipFile(io.BytesIO(__fetch_fit_from_id(client, activity_id)), 'r') as zip_ref:
        filenames = zip_ref.namelist()
        file_data = zip_ref.read(filenames[0])

    bytearray_data = bytearray(file_data)

    stream = Stream.from_byte_array(byte_array=bytearray_data)
    return __read_running_fit_data_stream(activity_id, stream)


def fetch_from_date(client: Garmin, date: date, until: date | None = None) -> list[dict]:
    """Fetches activities from a date, up to `until` if given. Parses their times to datetimes."""
    activity_list = client.get_activities_by_date(
        startdate=date.isoformat(), enddate=until.isoformat() if until else None)
    for activity in activity_list:
        activity['startTimeLocal'] = datetime.strptime(
            activity['startTimeLocal'], "%Y-%m-%d %H:%M:%S")
        activity['startTimeGMT'] = datetime.strptime(
            activity['startTimeGMT'], "%Y-%m-%d %H:%M:%S")
        activity['endTimeGMT'] = datetime.strptime(
            activity['endTimeGMT'], "%Y-%m-%d %H:%M:%S")
    return activity_list


def fetch_hrv(client: Garmin, day: date) -> dict | None:
    """Fetches the HRV status of the night ending on `day`.

    Returns:
        The night's average, the 7-night average, the usual range (baseline) and Garmin's status,
        or None when Garmin has no HRV for that day.
    """
    data = client.get_hrv_data(day.isoformat())
    summary = (data or {}).get("hrvSummary")
    if not summary:
        return None
    baseline = summary.get("baseline") or {}
    return {
        "date": datetime.combine(day, datetime.min.time()),
        "lastNightAvg": summary.get("lastNightAvg"),
        "weeklyAvg": summary.get("weeklyAvg"),
        "baselineLow": baseline.get("balancedLow"),
        "baselineHigh": baseline.get("balancedUpper"),
        "lowUpper": baseline.get("lowUpper"),
        "status": summary.get("status"),
    }


def __fetch_fit_from_id(client: Garmin, id: str) -> bytes:
    return client.download_activity(activity_id=id, dl_fmt=Garmin.ActivityDownloadFormat.ORIGINAL)


def __read_running_fit_data_stream(activity_id: str, fit_stream: Stream) -> dict[str, Any]:
    decoder = Decoder(fit_stream)
    messages, _ = decoder.read()

    session_mesgs = [entry for entry in messages['session_mesgs']][0]

    workout_feel = session_mesgs.get('workout_feel')
    workout_rpe = session_mesgs.get('workout_rpe')

    return {
        'activityId': activity_id,
        'workoutFeel': workout_feel,
        'workoutRpe': workout_rpe,
    }
