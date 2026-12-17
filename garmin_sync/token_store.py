"""Garmin tokens, stored in Mongo encrypted with Fernet. The key is GARMIN_TOKEN_KEY."""
import os

from cryptography.fernet import Fernet, InvalidToken

from jean_cours.db import get_garmin_tokens, set_garmin_tokens


class MissingTokenKey(Exception):
    """GARMIN_TOKEN_KEY is not set."""


def load_tokens() -> str | None:
    """Returns the decrypted Garmin tokens (JSON), or None if none are stored or the key doesn't match.

    Raises:
        MissingTokenKey: GARMIN_TOKEN_KEY is not set.
    """
    fernet = _fernet()
    stored = get_garmin_tokens()
    if stored is None:
        return None
    try:
        return fernet.decrypt(stored.encode()).decode()
    except InvalidToken:
        return None


def save_tokens(tokens: str) -> None:
    """Encrypts the Garmin tokens (JSON) and stores them.

    Raises:
        MissingTokenKey: GARMIN_TOKEN_KEY is not set.
    """
    set_garmin_tokens(_fernet().encrypt(tokens.encode()).decode())


def _fernet() -> Fernet:
    key = os.getenv("GARMIN_TOKEN_KEY")
    if not key:
        raise MissingTokenKey(
            "Set GARMIN_TOKEN_KEY. Generate one with: "
            ".venv/Scripts/python.exe -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"")
    return Fernet(key)
