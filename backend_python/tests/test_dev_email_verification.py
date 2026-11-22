"""Development-only email verification coverage with synthetic temporary accounts."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import auth as auth_api
from app.core.config import Settings, settings
from app.schemas.user import EmailVerification, PasswordReset, UserCreate, UserLogin
from app.services import finance_service, user_service
from app.services.auth_rate_limiter import AuthRateLimiter
from app.utils import email as email_service
from app.utils.password import hash_password


DEV_SECRET = "Dev8!pR2#vM9@xT4$zQ7&nB5^cH1*eL6_w"


def _config(**values):
    return Settings(
        _env_file=None,
        JWT_SECRET=DEV_SECRET,
        **values,
    )


def _local_request(make_request, *, client_ip="127.0.0.1", host="localhost:8000", headers=None):
    return make_request(client_ip, {"host": host, **(headers or {})})


def _install_fast_limiter(monkeypatch):
    monkeypatch.setattr(
        auth_api,
        "auth_rate_limiter",
        AuthRateLimiter(
            login_ip_limit=100,
            login_account_limit=100,
            login_window_seconds=60,
            reset_ip_limit=100,
            reset_account_limit=100,
            reset_window_seconds=3600,
            reset_cooldown_seconds=1,
            max_tracked_keys=100,
        ),
    )


def test_demo_verification_is_disabled_by_default_and_dev_requires_loopback():
    assert Settings(_env_file=None, ENV="development", JWT_SECRET=DEV_SECRET).SHOW_DEMO_VERIFICATION_LINK is False
    enabled = _config(
        ENV="development",
        SHOW_DEMO_VERIFICATION_LINK=True,
        FRONTEND_URL="http://localhost:5173",
    )
    assert enabled.SHOW_DEMO_VERIFICATION_LINK is True

    with pytest.raises(ValidationError, match="only allowed in development"):
        _config(
            ENV="production",
            SHOW_DEMO_VERIFICATION_LINK=True,
            FRONTEND_URL="http://localhost:5173",
        )
    with pytest.raises(ValidationError, match="loopback FRONTEND_URL"):
        _config(
            ENV="development",
            SHOW_DEMO_VERIFICATION_LINK=True,
            FRONTEND_URL="https://public.example.test",
        )


@pytest.mark.asyncio
async def test_registration_returns_link_only_for_explicit_loopback_development(
    tmp_path, monkeypatch, make_request, caplog
):
    monkeypatch.setattr(user_service, "USERS_FILE", str(tmp_path / "users.json"))
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "SHOW_DEMO_VERIFICATION_LINK", True)
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:5173")
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_SENDER", "")
    monkeypatch.setattr(email_service, "send_verification_email", _no_delivery)

    result = await auth_api.register(
        UserCreate(name="Demo User", email="demo@example.com", password="ValidPass1!"),
        _local_request(make_request),
    )
    link = result.development_verification_url
    assert result.success is True
    assert "cannot log in until the account is verified" in result.message
    assert link.startswith("http://localhost:5173/verify-email?token=")
    raw_token = parse_qs(urlsplit(link).query)["token"][0]
    stored = user_service.load_users()["demo@example.com"]
    assert stored["is_verified"] is False
    assert stored["verification_token"] == hashlib.sha256(raw_token.encode()).hexdigest()
    assert raw_token not in json.dumps(stored, default=str)
    assert raw_token not in caplog.text

    unverified = await user_service.authenticate_user("demo@example.com", "ValidPass1!")
    assert unverified.success is False
    verified = await auth_api.verify_email_endpoint(EmailVerification(token=raw_token))
    assert verified.success is True
    assert user_service.load_users()["demo@example.com"]["is_verified"] is True
    login = await auth_api.login(
        UserLogin(email="demo@example.com", password="ValidPass1!"),
        _local_request(make_request),
    )
    assert login.success is True


@pytest.mark.asyncio
async def test_development_resend_rotates_existing_token_and_preserves_account_data(
    tmp_path, monkeypatch, make_request
):
    users_file = tmp_path / "users.json"
    expenses_file = tmp_path / "expenses.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    monkeypatch.setattr(finance_service, "EXPENSES_FILE", str(expenses_file))
    financial_records = {"demo@example.com": [{"_id": "expense-1", "amount": 12.5, "category": "Food"}]}
    expenses_file.write_text(json.dumps(financial_records), encoding="utf-8")
    password_hash = await hash_password("ValidPass1!")
    old_token = "old-pending-verification-token"
    account = {
        "_id": "synthetic-user",
        "name": "Existing Demo User",
        "email": "demo@example.com",
        "created_at": datetime.now(timezone.utc),
        "hashed_password": password_hash,
        "is_active": True,
        "is_verified": False,
        "verification_token": hashlib.sha256(old_token.encode()).hexdigest(),
        "verification_expires": datetime.now(timezone.utc) + timedelta(hours=1),
        "password_reset_token": None,
        "password_reset_expires": None,
        "token_version": 4,
        "currency": "EUR",
        "monthly_income": 2200,
    }
    user_service.save_users({"demo@example.com": account})
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "SHOW_DEMO_VERIFICATION_LINK", True)
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:5173")
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_SENDER", "")
    monkeypatch.setattr(email_service, "send_verification_email", _no_delivery)
    _install_fast_limiter(monkeypatch)

    result = await auth_api.resend_verification_development(
        PasswordReset(email="demo@example.com"), _local_request(make_request)
    )
    new_token = parse_qs(urlsplit(result.development_verification_url).query)["token"][0]
    updated = user_service.load_users()["demo@example.com"]
    assert new_token != old_token
    assert updated["verification_token"] == hashlib.sha256(new_token.encode()).hexdigest()
    assert updated["verification_expires"] > datetime.utcnow()
    for unchanged_field in (
        "_id", "name", "email", "hashed_password", "password_reset_token",
        "password_reset_expires", "token_version", "currency", "monthly_income",
    ):
        assert updated[unchanged_field] == account[unchanged_field]
    assert json.loads(expenses_file.read_text(encoding="utf-8")) == financial_records

    with pytest.raises(HTTPException) as old_token_error:
        await auth_api.verify_email_endpoint(EmailVerification(token=old_token))
    assert old_token_error.value.status_code == 400
    assert (await auth_api.verify_email_endpoint(EmailVerification(token=new_token))).success is True
    with pytest.raises(HTTPException) as reused_error:
        await auth_api.verify_email_endpoint(EmailVerification(token=new_token))
    assert reused_error.value.status_code == 400
    assert json.loads(expenses_file.read_text(encoding="utf-8")) == financial_records


@pytest.mark.asyncio
async def test_resend_is_unavailable_when_disabled_or_from_non_loopback(
    tmp_path, monkeypatch, make_request
):
    monkeypatch.setattr(user_service, "USERS_FILE", str(tmp_path / "users.json"))
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "SHOW_DEMO_VERIFICATION_LINK", False)
    data = PasswordReset(email="unknown@example.com")
    with pytest.raises(HTTPException) as disabled:
        await auth_api.resend_verification_development(data, _local_request(make_request))
    assert disabled.value.status_code == 404

    monkeypatch.setattr(settings, "SHOW_DEMO_VERIFICATION_LINK", True)
    with pytest.raises(HTTPException) as remote:
        await auth_api.resend_verification_development(
            data, _local_request(make_request, client_ip="203.0.113.10", host="public.example.test")
        )
    assert remote.value.status_code == 404

    with pytest.raises(HTTPException) as forwarded:
        await auth_api.resend_verification_development(
            data,
            _local_request(make_request, headers={"x-forwarded-for": "203.0.113.10"}),
        )
    assert forwarded.value.status_code == 404


@pytest.mark.asyncio
async def test_production_registration_never_returns_local_verification_link(
    tmp_path, monkeypatch, make_request, caplog
):
    monkeypatch.setattr(user_service, "USERS_FILE", str(tmp_path / "users.json"))
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "SHOW_DEMO_VERIFICATION_LINK", False)
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_SENDER", "")
    monkeypatch.setattr(email_service, "send_verification_email", _no_delivery)

    result = await auth_api.register(
        UserCreate(name="Production User", email="production@example.com", password="ValidPass1!"),
        _local_request(make_request),
    )
    response = result.model_dump_json()
    assert result.development_verification_url is None
    assert "development_verification_url" not in result.model_dump_json(exclude_none=True)
    assert "token=" not in response
    assert "token=" not in caplog.text
    assert user_service.load_users()["production@example.com"]["is_verified"] is False


async def _no_delivery(*_args, **_kwargs):
    return False
