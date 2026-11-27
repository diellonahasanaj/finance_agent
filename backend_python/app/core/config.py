import secrets
import ipaddress
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_DIR = Path(__file__).resolve().parents[2]
_DEVELOPMENT_ENV_FILE = _BACKEND_DIR / ".env"
_JWT_SECRET_PLACEHOLDERS = {
    "your_jwt_secret_here",
    "replace_with_a_long_random_secret",
    "changeme",
    "change_me",
    "your-secret-key",
    "your_secret_key",
    "secret",
}


def _is_strong_jwt_secret(value: str) -> bool:
    """Apply minimum safeguards; generated secrets should use a CSPRNG."""
    normalized = value.strip()
    if len(normalized.encode("utf-8")) < 32:
        return False
    if len(normalized) > 4096:
        return False
    if normalized.casefold() in _JWT_SECRET_PLACEHOLDERS:
        return False
    if len(set(normalized)) < 12:
        return False

    # Reject simple repeated strings such as a repeated passphrase or pattern.
    prefix_lengths = [0] * len(normalized)
    for index in range(1, len(normalized)):
        prefix_length = prefix_lengths[index - 1]
        while prefix_length and normalized[index] != normalized[prefix_length]:
            prefix_length = prefix_lengths[prefix_length - 1]
        if normalized[index] == normalized[prefix_length]:
            prefix_length += 1
        prefix_lengths[index] = prefix_length
    period = len(normalized) - prefix_lengths[-1]
    if period < len(normalized) and len(normalized) % period == 0:
        return False

    character_classes = sum(
        (
            any(char.islower() for char in normalized),
            any(char.isupper() for char in normalized),
            any(char.isdigit() for char in normalized),
            any(not char.isalnum() for char in normalized),
        )
    )
    return character_classes >= 3


def _is_loopback_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return False
        if parsed.hostname.casefold() == "localhost":
            return True
        return ipaddress.ip_address(parsed.hostname).is_loopback
    except (TypeError, ValueError):
        return False

class Settings(BaseSettings):
    MONGO_URI: str = "mongodb://localhost:27017/personal_finance_advisor"
    JWT_SECRET: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    ENV: str = "development"
    FRONTEND_URL: str = "http://localhost:5173"
    FRONTEND_URLS: List[str] = ["http://localhost:5173", "http://localhost:5174", "http://localhost:5175", "http://localhost:5176"]
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_SENDER: str = ""
    SHOW_DEMO_RESET_LINK: bool = False
    SHOW_DEMO_VERIFICATION_LINK: bool = False
    LOGIN_RATE_LIMIT_IP_REQUESTS: int = 30
    LOGIN_RATE_LIMIT_ACCOUNT_REQUESTS: int = 30
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 900
    PASSWORD_RESET_RATE_LIMIT_IP_REQUESTS: int = 10
    PASSWORD_RESET_RATE_LIMIT_ACCOUNT_REQUESTS: int = 3
    PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS: int = 3600
    PASSWORD_RESET_RESEND_COOLDOWN_SECONDS: int = 60
    AUTH_RATE_LIMIT_MAX_TRACKED_KEYS: int = 10000
    TRUSTED_PROXY_IPS: List[str] = []
    FINANCIAL_IMPORT_MAX_BYTES: int = 5 * 1024 * 1024
    FINANCIAL_IMPORT_MAX_RECORDS: int = 5000
    FINANCIAL_IMPORT_MAX_JSON_DEPTH: int = 20

    model_config = SettingsConfigDict(
        env_file=_DEVELOPMENT_ENV_FILE,
        hide_input_in_errors=True,
    )

    @model_validator(mode="after")
    def configure_jwt_secret(self):
        secret = self.JWT_SECRET
        environment = self.ENV.strip().casefold()

        if self.SHOW_DEMO_VERIFICATION_LINK:
            if environment != "development":
                raise ValueError("SHOW_DEMO_VERIFICATION_LINK is only allowed in development.")
            if not _is_loopback_url(self.FRONTEND_URL):
                raise ValueError("SHOW_DEMO_VERIFICATION_LINK requires a loopback FRONTEND_URL.")

        if secret is None or not secret.strip():
            if environment != "development":
                raise ValueError("JWT_SECRET must be configured with a strong random value outside development.")
            # Keep a no-setup local development path without a shared hard-coded key.
            self.JWT_SECRET = secrets.token_urlsafe(48)
            return self

        if not _is_strong_jwt_secret(secret):
            raise ValueError("JWT_SECRET must be a strong random value of at least 32 bytes.")

        return self

settings = Settings()
