import pytest
from cryptography.fernet import Fernet

from garmin_sync import token_store
from jean_cours import db

TOKENS = '{"di_token": "abc", "di_refresh_token": "refresh"}'


@pytest.fixture
def token_key(monkeypatch):
    monkeypatch.setenv("GARMIN_TOKEN_KEY", Fernet.generate_key().decode())


def whenSaveTokens_thenLoadTokensReturnsThem(token_key):
    # Given
    token_store.save_tokens(TOKENS)

    # When
    result = token_store.load_tokens()

    # Then
    assert result == TOKENS


def whenSaveTokens_thenMongoNeverHoldsThePlainTokens(token_key):
    # Given
    # When
    token_store.save_tokens(TOKENS)

    # Then
    stored = db.get_garmin_tokens()
    assert "refresh" not in stored
    assert stored != TOKENS


def whenLoadTokens_thenReturnsNoneWhenNothingIsStored(token_key):
    # Given
    # When
    result = token_store.load_tokens()

    # Then
    assert result is None


def whenLoadTokens_thenReturnsNoneWhenTheKeyChanged(token_key, monkeypatch):
    # Given
    token_store.save_tokens(TOKENS)
    monkeypatch.setenv("GARMIN_TOKEN_KEY", Fernet.generate_key().decode())

    # When
    result = token_store.load_tokens()

    # Then
    assert result is None


@pytest.mark.parametrize("action", [token_store.load_tokens, lambda: token_store.save_tokens(TOKENS)])
def whenTheKeyIsMissing_thenRaisesMissingTokenKey(monkeypatch, action):
    # Given
    monkeypatch.delenv("GARMIN_TOKEN_KEY", raising=False)

    # When
    with pytest.raises(token_store.MissingTokenKey, match="GARMIN_TOKEN_KEY"):
        action()

    # Then
