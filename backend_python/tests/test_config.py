"""Tests for JWT secret configuration and environment handling."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _production_settings(secret=None):
    return Settings(_env_file=None, ENV="production", JWT_SECRET=secret)


def _assert_rejected_without_echo(secret):
    with pytest.raises(ValidationError) as error:
        _production_settings(secret)

    message = str(error.value)
    if secret and secret in message:
        pytest.fail("JWT settings validation exposed its input value.")
    assert "JWT_SECRET" in message


def test_production_rejects_missing_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)

    _assert_rejected_without_echo(None)


@pytest.mark.parametrize(
    "secret",
    [
        "",
        "your_jwt_secret_here",
        "replace_with_a_long_random_secret",
        "A1!b" * 8,
        "Password123!" * 3,
        "too-short",
    ],
)
def test_production_rejects_empty_placeholder_and_weak_secrets(secret):
    _assert_rejected_without_echo(secret)


def test_production_accepts_strong_secret():
    secret = "K8!pR2#vM9@xT4$zQ7&nB5^cH1*eL6_w"

    settings = _production_settings(secret)

    assert settings.JWT_SECRET == secret
    assert settings.ENV == "production"


def test_production_loads_secret_from_environment(monkeypatch):
    secret = "Env8!pR2#vM9@xT4$zQ7&nB5^cH1*eL6_w"
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("JWT_SECRET", secret)

    settings = Settings(_env_file=None)

    assert settings.JWT_SECRET == secret
    assert settings.ENV == "production"


def test_development_accepts_configured_secret():
    secret = "Dev8!pR2#vM9@xT4$zQ7&nB5^cH1*eL6_w"

    settings = Settings(_env_file=None, ENV="development", JWT_SECRET=secret)

    assert settings.JWT_SECRET == secret


def test_development_generates_random_secret_when_unset(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)

    settings = Settings(_env_file=None, ENV="development")

    assert isinstance(settings.JWT_SECRET, str)
    assert len(settings.JWT_SECRET) >= 32
    assert settings.JWT_SECRET != "your_jwt_secret_here"


def test_development_env_file_path_is_relative_to_backend_config():
    expected_path = Path(__file__).resolve().parents[1] / ".env"

    assert Settings.model_config["env_file"] == expected_path
