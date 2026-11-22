"""SMTP behavior and registration verification using mocked delivery only."""
import hashlib
import json

import pytest

from app.api import auth as auth_api
from app.core.config import settings
from app.schemas.user import UserCreate
from app.services import user_service
from app.utils import email as email_service


def _smtp_config(monkeypatch, *, port=587):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.test")
    monkeypatch.setattr(settings, "SMTP_PORT", port)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "test-user")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "test-password")
    monkeypatch.setattr(settings, "SMTP_SENDER", "finance@example.test")
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://finance.example.test")


class _SMTPMock:
    sent_messages = []
    logins = []

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def ehlo(self):
        pass

    def starttls(self, **_):
        pass

    def login(self, username, password):
        self.logins.append((username, password))

    def send_message(self, message):
        self.sent_messages.append(message)


@pytest.mark.asyncio
@pytest.mark.parametrize("port,client_name", [(587, "SMTP"), (465, "SMTP_SSL")])
async def test_smtp_delivery_builds_verification_and_reset_links_securely(monkeypatch, port, client_name):
    _smtp_config(monkeypatch, port=port)
    _SMTPMock.sent_messages.clear()
    _SMTPMock.logins.clear()
    monkeypatch.setattr(email_service.smtplib, client_name, _SMTPMock)

    verification_token = "verification-token+safe"
    reset_token = "reset-token/safe"
    assert await email_service.send_verification_email("user@example.test", verification_token)
    assert await email_service.send_password_reset_email("user@example.test", reset_token)

    verification, reset = _SMTPMock.sent_messages
    verification_body = verification.as_string()
    reset_body = reset.as_string()
    assert "https://finance.example.test/verify-email?token=verification-token%2Bsafe" in verification_body
    assert "https://finance.example.test/reset-password?token=reset-token%2Fsafe" in reset_body
    assert verification["To"] == reset["To"] == "user@example.test"
    assert len(_SMTPMock.logins) == 2


@pytest.mark.asyncio
async def test_missing_smtp_configuration_returns_false_without_connecting(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_SENDER", "")

    def unexpected_connection(*_, **__):
        raise AssertionError("SMTP must not be contacted without configuration")

    monkeypatch.setattr(email_service.smtplib, "SMTP", unexpected_connection)
    assert email_service.is_configured() is False
    assert await email_service.send_verification_email("user@example.test", "opaque") is False


@pytest.mark.asyncio
async def test_smtp_failure_does_not_log_credentials_or_token(monkeypatch, caplog):
    _smtp_config(monkeypatch)
    secret_token = "private-token-value"
    secret_password = "smtp-private-password"

    class FailingSMTP(_SMTPMock):
        def send_message(self, _message):
            raise RuntimeError(f"failed {secret_token} {secret_password}")

    monkeypatch.setattr(email_service.smtplib, "SMTP", FailingSMTP)
    monkeypatch.setattr(settings, "SMTP_PASSWORD", secret_password)
    assert await email_service.send_password_reset_email("user@example.test", secret_token) is False
    assert secret_token not in caplog.text
    assert secret_password not in caplog.text


@pytest.mark.asyncio
async def test_register_sends_verification_and_stores_only_token_digest(tmp_path, monkeypatch, make_request):
    users_file = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    monkeypatch.setattr(email_service, "is_configured", lambda: True)
    sent = []

    async def capture_email(email, token):
        sent.append((email, token))
        return True

    monkeypatch.setattr(email_service, "send_verification_email", capture_email)
    result = await auth_api.register(UserCreate(
        name="Email User", email="email@example.com", password="ValidPass1!"
    ), make_request())

    stored = user_service.load_users()["email@example.com"]
    assert result.success is True
    assert "verification email was sent" in result.message
    assert len(sent) == 1
    raw_token = sent[0][1]
    assert stored["verification_token"] == hashlib.sha256(raw_token.encode()).hexdigest()
    assert raw_token not in users_file.read_text(encoding="utf-8")
    assert raw_token not in result.model_dump_json()
    assert stored["is_verified"] is False

    blocked = await user_service.authenticate_user("email@example.com", "ValidPass1!")
    assert blocked.success is False
    verified = await user_service.verify_email(raw_token)
    assert verified.success is True
    assert user_service.load_users()["email@example.com"]["verification_token"] is None
    allowed = await user_service.authenticate_user("email@example.com", "ValidPass1!")
    assert allowed.success is True


@pytest.mark.asyncio
async def test_register_reports_unavailable_or_failed_delivery_without_exposing_token(tmp_path, monkeypatch, make_request):
    monkeypatch.setattr(user_service, "USERS_FILE", str(tmp_path / "users.json"))
    monkeypatch.setattr(email_service, "is_configured", lambda: False)

    async def no_delivery(*_):
        return False

    monkeypatch.setattr(email_service, "send_verification_email", no_delivery)
    result = await auth_api.register(UserCreate(
        name="Offline User", email="offline@example.com", password="ValidPass1!"
    ), make_request())
    assert result.success is True
    assert "email delivery is unavailable" in result.message
    assert "verification_token" not in result.model_dump_json().lower()


@pytest.mark.asyncio
async def test_expired_and_reused_hashed_verification_tokens_are_rejected(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    path = tmp_path / "users.json"
    raw = "expired-verification-token"
    path.write_text(json.dumps({"expired@example.com": {
        "_id": "expired-user", "name": "Expired User", "email": "expired@example.com",
        "hashed_password": "unused", "is_active": True, "is_verified": False,
        "verification_token": hashlib.sha256(raw.encode()).hexdigest(),
        "verification_expires": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }}), encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(path))
    assert (await user_service.verify_email(raw)).success is False

    account = user_service.load_users()["expired@example.com"]
    account["verification_expires"] = (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat()
    user_service.save_users({"expired@example.com": account})
    assert (await user_service.verify_email(raw)).success is True
    assert (await user_service.verify_email(raw)).success is False
