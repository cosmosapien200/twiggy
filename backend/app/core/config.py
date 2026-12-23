from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str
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

    @field_validator("database_url", "test_database_url")
    @classmethod
    def use_psycopg(cls, url: str | None) -> str | None:
        """Neon gives out postgresql:// URLs; SQLAlchemy needs the driver named."""
        if url and url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url


settings = Settings()
