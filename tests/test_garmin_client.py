import io
import zipfile
from datetime import datetime
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from garminconnect import Garmin, GarminConnectAuthenticationError, GarminConnectConnectionError

import garmin_sync.client as garmin
from garmin_sync import token_store


STORED_TOKENS = '{"di_token": "stored"}'
SESSION_TOKENS = '{"di_token": "session"}'


@pytest.fixture
def fake_garmin(monkeypatch, tmp_path):
    """Fakes the Garmin class and records logins in FakeGarmin.calls.

    Sets a test token key and an empty legacy token dir. Set token_login_errors and needs_mfa
    to pick a scenario. Every client's session tokens are SESSION_TOKENS.
    """
    monkeypatch.setenv("GARMIN_TOKEN_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(garmin, "LEGACY_TOKEN_DIR", str(tmp_path))
    calls = []

    class FakeGarmin:
        ActivityDownloadFormat = Garmin.ActivityDownloadFormat
        token_login_errors = []
        needs_mfa = False

        def __init__(self, email=None, password=None, return_on_mfa=False):
            self.client = SimpleNamespace(dumps=lambda: SESSION_TOKENS)

        def login(self, tokenstore=None):
            if tokenstore:
                calls.append(("token login", tokenstore))
                if FakeGarmin.token_login_errors:
                    raise FakeGarmin.token_login_errors.pop(0)
                return None, None
            calls.append("password login")
            return ("needs_mfa", "mfa-state") if FakeGarmin.needs_mfa else (None, None)

        def resume_login(self, client_state, mfa_code):
            calls.append(("resume login", client_state, mfa_code))

    FakeGarmin.calls = calls
    monkeypatch.setattr(garmin, "Garmin", FakeGarmin)
    return FakeGarmin


@pytest.fixture
def no_terminal(monkeypatch):
    def fail_if_prompted(prompt=""):
        raise AssertionError("input() must not be called")
    monkeypatch.setattr("builtins.input", fail_if_prompted)


def whenLogin_thenUsesTokensFromMongoWithoutPassword(fake_garmin):
    # Given
    token_store.save_tokens(STORED_TOKENS)

    # When
    client = garmin.login(interactive=False)

    # Then
    assert isinstance(client, fake_garmin)
    assert fake_garmin.calls == [("token login", STORED_TOKENS)]


def whenLogin_thenStoresTheSessionTokensInMongo(fake_garmin):
    # Given
    token_store.save_tokens(STORED_TOKENS)

    # When
    garmin.login(interactive=False)

    # Then
    assert token_store.load_tokens() == SESSION_TOKENS


def whenLogin_thenReadsTheLegacyTokenFileWhenMongoHasNone(fake_garmin, tmp_path):
    # Given
    (tmp_path / "garmin_tokens.json").write_text(STORED_TOKENS, encoding="utf-8")

    # When
    garmin.login(interactive=False)

    # Then
    assert fake_garmin.calls == [("token login", str(tmp_path))]
    assert token_store.load_tokens() == SESSION_TOKENS


def whenLogin_thenFallsBackToPasswordWhenNoTokensAreSaved(fake_garmin):
    # Given
    # When
    garmin.login(interactive=False)

    # Then
    assert fake_garmin.calls == ["password login", ("token login", SESSION_TOKENS)]
    assert token_store.load_tokens() == SESSION_TOKENS


def whenLogin_thenFallsBackToPasswordWhenTokensAreRejected(fake_garmin):
    # Given
    token_store.save_tokens(STORED_TOKENS)
    fake_garmin.token_login_errors = [GarminConnectAuthenticationError("token expired")]

    # When
    garmin.login(interactive=False)

    # Then
    assert fake_garmin.calls == [("token login", STORED_TOKENS), "password login", ("token login", SESSION_TOKENS)]


def whenLogin_thenDoesNotUsePasswordOnConnectionError(fake_garmin):
    # Given
    token_store.save_tokens(STORED_TOKENS)
    fake_garmin.token_login_errors = [GarminConnectConnectionError("network down")]

    # When
    with pytest.raises(GarminConnectConnectionError):
        garmin.login(interactive=False)

    # Then
    assert fake_garmin.calls == [("token login", STORED_TOKENS)]


def whenLogin_thenRaisesLoginRequiredWhenMfaNeededAndNotInteractive(fake_garmin, no_terminal):
    # Given
    fake_garmin.needs_mfa = True

    # When
    with pytest.raises(garmin.GarminLoginRequired, match="scripts.sync_garmin"):
        garmin.login(interactive=False)

    # Then
    assert fake_garmin.calls == ["password login"]


def whenLogin_thenPromptsForMfaWhenInteractive(fake_garmin, monkeypatch):
    # Given
    fake_garmin.needs_mfa = True
    monkeypatch.setattr("builtins.input", lambda prompt="": "123456")

    # When
    garmin.login(interactive=True)

    # Then
    assert fake_garmin.calls == [
        "password login",
        ("resume login", "mfa-state", "123456"),
        ("token login", SESSION_TOKENS),
    ]


def whenSaveSession_thenStoresTheClientsCurrentTokens(fake_garmin):
    # Given
    client = fake_garmin()

    # When
    garmin.save_session(client)

    # Then
    assert token_store.load_tokens() == SESSION_TOKENS


class _FakeClient:
    def __init__(self, fit_content=b""):
        self.fit_content = fit_content
        self.downloaded_ids = []

    def get_activities_by_date(self, startdate, enddate=None):
        return [{
            "activityId": 1,
            "startTimeLocal": "2025-03-03 08:00:00",
            "startTimeGMT": "2025-03-03 07:00:00",
            "endTimeGMT": "2025-03-03 08:00:00",
        }]

    def download_activity(self, activity_id, dl_fmt):
        self.downloaded_ids.append(activity_id)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zip_file:
            zip_file.writestr("activity.fit", self.fit_content)
        return buffer.getvalue()


class _FakeDecoder:
    def __init__(self, stream):
        pass

    def read(self):
        return {"session_mesgs": [{"workout_feel": 50, "workout_rpe": 30}]}, []


def whenFetchFromDate_thenParsesActivityTimesIntoDatetimes():
    # Given
    client = _FakeClient()

    # When
    result = garmin.fetch_from_date(client, datetime(2025, 3, 1).date())

    # Then
    assert result == [{
        "activityId": 1,
        "startTimeLocal": datetime(2025, 3, 3, 8),
        "startTimeGMT": datetime(2025, 3, 3, 7),
        "endTimeGMT": datetime(2025, 3, 3, 8),
    }]


def whenDownloadFitFromId_thenReturnsWorkoutFeelAndRpe(monkeypatch):
    # Given
    client = _FakeClient(fit_content=b"fit-bytes")
    monkeypatch.setattr(garmin, "Decoder", _FakeDecoder)

    # When
    result = garmin.download_fit_from_id(client, "42")

    # Then
    assert result == {"activityId": "42", "workoutFeel": 50, "workoutRpe": 30}
    assert client.downloaded_ids == ["42"]


class _FakeHrvClient:
    """Answers get_hrv_data like garminconnect 0.3: a dict with hrvSummary, or None without data."""

    def __init__(self, data):
        self.data = data
        self.requested = []

    def get_hrv_data(self, cdate):
        self.requested.append(cdate)
        return self.data


def whenFetchHrv_thenKeepsAveragesBaselineAndStatus():
    # Given
    client = _FakeHrvClient({"hrvSummary": {
        "calendarDate": "2027-03-10", "weeklyAvg": 47, "lastNightAvg": 44, "lastNight5MinHigh": 70,
        "status": "UNBALANCED", "feedbackPhrase": "HRV_UNBALANCED_2",
        "baseline": {"lowUpper": 41, "balancedLow": 48, "balancedUpper": 62, "markerValue": 0.3},
    }, "hrvReadings": []})

    # When
    result = garmin.fetch_hrv(client, datetime(2027, 3, 10).date())

    # Then
    assert client.requested == ["2027-03-10"]
    assert result == {"date": datetime(2027, 3, 10), "lastNightAvg": 44, "weeklyAvg": 47,
                      "baselineLow": 48, "baselineHigh": 62, "lowUpper": 41, "status": "UNBALANCED"}


@pytest.mark.parametrize("data", [None, {}, {"hrvSummary": None}])
def whenFetchHrv_thenReturnsNoneWithoutData(data):
    # Given
    client = _FakeHrvClient(data)

    # When
    result = garmin.fetch_hrv(client, datetime(2027, 3, 10).date())

    # Then
    assert result is None
