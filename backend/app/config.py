from functools import lru_cache
from typing import Annotated

from pydantic import Field, IPvAnyNetwork, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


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
    hardcover_api_token: SecretStr
    google_books_api_key: SecretStr

    # Daily limits. A full use is one /analyze and at least one /recommend request.
    daily_requests_per_person: int = Field(default=30, ge=1)
    daily_llm_requests: int = Field(default=400, ge=1)  # for all visitors together
    # Networks of the proxies in front of the app, separated by commas.
    trusted_proxy_networks: Annotated[tuple[IPvAnyNetwork, ...], NoDecode] = ()

    @field_validator("trusted_proxy_networks", mode="before")
    @classmethod
    def split_networks(cls, value: object) -> object:
        return value.replace(",", " ").split() if isinstance(value, str) else value


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused on later calls."""
    return Settings()
