import pytest
from pydantic import ValidationError

from app.core.config import SARVAM_MODEL, SARVAM_URL, Settings

VALUES = {
    "PROD_DATABASE_URL": "postgresql://neon.example/live",
    "SARVAM_API_KEY": "sarvam-secret",
    "DATABASE_URL": "postgresql://localhost/twiggy",
    "GENIE_MODEL_URL": "http://localhost:8090/v1",
    "GENIE_MODEL_NAME": "local-model",
    "GENIE_MODEL_KEY": "local-key",
    "GENIE_MODEL_EFFORT": "",
}


def load(monkeypatch: pytest.MonkeyPatch, **changes: str) -> Settings:
    monkeypatch.delenv("PROD", raising=False)
    for name, value in (VALUES | changes).items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)


@pytest.mark.parametrize("changes", [{}, {"PROD": "false"}])
def test_local_services_unless_prod_is_on(monkeypatch, changes):
    settings = load(monkeypatch, **changes)

    assert settings.database_url == "postgresql+psycopg://localhost/twiggy"
    assert settings.genie_model_url == "http://localhost:8090/v1"
    assert settings.genie_model_name == "local-model"
    assert settings.genie_model_key.get_secret_value() == "local-key"


def test_local_needs_no_live_settings(monkeypatch):
    settings = load(monkeypatch, PROD_DATABASE_URL="", SARVAM_API_KEY="")

    assert settings.genie_model_name == "local-model"


def test_prod_uses_neon_and_sarvam(monkeypatch):
    settings = load(monkeypatch, PROD="true")

    assert settings.database_url == "postgresql+psycopg://neon.example/live"
    assert settings.genie_model_url == SARVAM_URL
    assert settings.genie_model_name == SARVAM_MODEL
    assert settings.genie_model_key.get_secret_value() == "sarvam-secret"
    assert settings.genie_model_effort == "low"


def test_prod_needs_no_local_settings(monkeypatch):
    settings = load(monkeypatch, PROD="true", DATABASE_URL="", GENIE_MODEL_URL="")

    assert settings.database_url == "postgresql+psycopg://neon.example/live"


@pytest.mark.parametrize(
    ("changes", "missing"),
    [
        ({"PROD": "true", "PROD_DATABASE_URL": ""}, "PROD_DATABASE_URL"),
        ({"PROD": "true", "SARVAM_API_KEY": ""}, "SARVAM_API_KEY"),
        ({"DATABASE_URL": ""}, "DATABASE_URL"),
    ],
)
def test_a_missing_setting_stops_the_app_without_showing_secrets(monkeypatch, changes, missing):
    with pytest.raises(ValidationError, match=f"set {missing}|Set {missing}") as error:
        load(monkeypatch, **changes)

    assert "sarvam-secret" not in str(error.value)
    assert "neon.example" not in str(error.value)
