from pathlib import Path
from typing import Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

# Genie's model when PROD is on.
SARVAM_URL = "https://api.sarvam.ai/v2"
SARVAM_MODEL = "sarvam-105b"
SARVAM_EFFORT = "low"


class Settings(BaseSettings):
    # Errors must not show the values, which include passwords and keys.
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", extra="ignore", hide_input_in_errors=True
    )

    # On: Neon and Sarvam. Off: DATABASE_URL and GENIE_MODEL_*, which are local.
    prod: bool = False
    git_commit: str = "local"  # the Docker image sets it, for the root page
    prod_database_url: str | None = None
    sarvam_api_key: SecretStr | None = None

    database_url: str = ""
    test_database_url: str | None = None

    # Genie's model, and one to use when it fails. Any service with an OpenAI-compatible API works.
    genie_model_url: str | None = None
    genie_model_name: str | None = None
    genie_model_key: SecretStr | None = None
    genie_model_effort: str | None = None  # how much it thinks, if the service has the setting
    genie_fallback_url: str | None = None
    genie_fallback_name: str | None = None
    genie_fallback_key: SecretStr | None = None
    genie_fallback_effort: str | None = None

    @field_validator("database_url", "prod_database_url", "test_database_url")
    @classmethod
    def use_psycopg(cls, url: str | None) -> str | None:
        """Neon gives out postgresql:// URLs; SQLAlchemy needs the driver named."""
        if url and url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @model_validator(mode="after")
    def choose_services(self) -> Self:
        """Point the settings that the app reads at the live services when PROD is on."""
        if not self.prod:
            if not self.database_url:
                raise ValueError("Set DATABASE_URL")
            return self
        # Stop here instead of quietly using a local service on the live site.
        if not self.prod_database_url:
            raise ValueError("PROD is on, so set PROD_DATABASE_URL")
        if not self.sarvam_api_key or not self.sarvam_api_key.get_secret_value():
            raise ValueError("PROD is on, so set SARVAM_API_KEY")
        self.database_url = self.prod_database_url
        self.genie_model_url = SARVAM_URL
        self.genie_model_name = SARVAM_MODEL
        self.genie_model_key = self.sarvam_api_key
        self.genie_model_effort = SARVAM_EFFORT
        return self


settings = Settings()
