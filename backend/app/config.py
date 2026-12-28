from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings read from environment variables and the .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # treat empty values (e.g. GEMINI_MODEL=) as missing
        extra="ignore",  # old or unknown keys in .env are not an error
        hide_input_in_errors=True,  # never print raw (secret) values in error messages
    )

    gemini_api_key: SecretStr
    gemini_model: str
    tmdb_read_access_token: SecretStr

    # Daily limits. A full use is one /analyze and at least one /recommend request.
    daily_requests_per_person: int = Field(default=30, ge=1)
    daily_llm_requests: int = Field(default=400, ge=1)  # for all visitors together
    # How many of our own proxies are in front of the app; 0 means none.
    trusted_proxies: int = Field(default=0, ge=0)


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused on later calls."""
    return Settings()
