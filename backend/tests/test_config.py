from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

FAKE_ENV = {
    "GEMINI_API_KEY": "fake-gemini-key",
    "GEMINI_MODEL": "fake-model",
    "TMDB_READ_ACCESS_TOKEN": "fake-tmdb-token",
    "HARDCOVER_API_TOKEN": "fake-hardcover-token",
    "GOOGLE_BOOKS_API_KEY": "fake-google-key",
}


@pytest.fixture
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set all required settings to fake values for the duration of one test."""
    for name, value in FAKE_ENV.items():
        monkeypatch.setenv(name, value)


def load_settings() -> Settings:
    # _env_file=None: tests must never read the developer's real .env file.
    return Settings(_env_file=None)


def test_settings_are_read_from_environment(fake_env: None) -> None:
    settings = load_settings()

    assert settings.gemini_model == "fake-model"
    assert settings.gemini_api_key.get_secret_value() == "fake-gemini-key"
    assert settings.tmdb_read_access_token.get_secret_value() == "fake-tmdb-token"


def test_secrets_are_hidden_when_printed(fake_env: None) -> None:
    settings = load_settings()

    assert str(settings.gemini_api_key) == "**********"
    assert "fake-gemini-key" not in repr(settings)


def test_missing_setting_raises_error(
    fake_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TMDB_READ_ACCESS_TOKEN")

    with pytest.raises(ValidationError):
        load_settings()


def test_empty_setting_is_treated_as_missing(
    fake_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GEMINI_MODEL", "")

    with pytest.raises(ValidationError):
        load_settings()


def test_error_message_does_not_leak_input(
    fake_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TMDB_READ_ACCESS_TOKEN")

    with pytest.raises(ValidationError) as exc_info:
        load_settings()

    # Pydantic shortens long values, so a leaked key may appear only partially.
    # Check that the raw input is not shown at all.
    message = str(exc_info.value)
    assert "tmdb_read_access_token" in message
    assert "input_value" not in message


def test_unknown_key_in_env_file_is_ignored(fake_env: None, tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("LASTFM_API_KEY=old-key", encoding="utf-8")

    assert Settings(_env_file=env_file).gemini_model == "fake-model"
