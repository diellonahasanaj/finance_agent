"""Security tests for password-reset token handling and exposure."""
import hashlib
import json
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from starlette.background import BackgroundTasks

from app.api import auth as auth_api
from app.core.config import Settings
from app.schemas.user import PasswordReset, PasswordResetConfirm
from app.services import user_service
from app.utils import email as email_service


GENERIC_RESPONSE = {
    "success": True,
    "message": "If an account exists, the reset request can be processed. Email instructions are sent only when delivery is configured.",
}


def _account(email="reset@example.com"):
    return {
        "_id": "reset-user-id",
        "name": "Reset User",
        "email": email,
        "hashed_password": "existing-password-hash",
        "is_active": True,
        "is_verified": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_login": None,
        "monthly_income": None,
        "savings_goal": None,
        "currency": "USD",
        "password_reset_token": None,
        "password_reset_expires": None,
    }


def _write_users(path, users):
    path.write_text(json.dumps(users, default=str), encoding="utf-8")


def _reset_token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@pytest.fixture
def reset_store(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    _write_users(users_file, {"reset@example.com": _account()})
    return users_file


@pytest.mark.asyncio
async def test_valid_reset_flow_hashes_stores_consumes_and_rejects_reuse(
    reset_store, monkeypatch, make_request, install_auth_rate_limiter, run_background_tasks
):
    install_auth_rate_limiter()
    issued_tokens = []

    async def capture_delivery(email, token):
        issued_tokens.append(token)
        return True

    monkeypatch.setattr(email_service, "send_password_reset_email", capture_delivery)

    background_tasks = BackgroundTasks()
    request_response = await auth_api.forgot_password(
        PasswordReset(email="reset@example.com"), background_tasks, make_request()
    )
    await run_background_tasks(background_tasks)
    token = issued_tokens[0]
    stored_user = user_service.load_users()["reset@example.com"]
    stored_json = reset_store.read_text(encoding="utf-8")

    assert request_response == GENERIC_RESPONSE
    assert stored_user["password_reset_token"] == _reset_token_hash(token)
    if token in stored_json or token in json.dumps(request_response):
        pytest.fail("A raw reset token was persisted or returned by the API.")

    validation = await auth_api.validate_reset_token({"token": token})
    assert validation == {"valid": True}

    completion = await auth_api.reset_password_endpoint(
        PasswordResetConfirm(token=token, new_password="Strong!Reset123")
    )
    assert completion.success is True
    completed_user = user_service.load_users()["reset@example.com"]
    assert completed_user["password_reset_token"] is None
    assert completed_user["password_reset_expires"] is None

    with pytest.raises(HTTPException) as error:
        await auth_api.reset_password_endpoint(
            PasswordResetConfirm(token=token, new_password="Another!Reset123")
        )
    assert error.value.status_code == 400


@pytest.mark.asyncio
async def test_concurrent_reset_attempts_consume_token_exactly_once(
    reset_store, monkeypatch
):
    token = "synthetic-concurrent-reset-token"
    user = _account()
    user["password_reset_token"] = _reset_token_hash(token)
    user["password_reset_expires"] = datetime.now(timezone.utc) + timedelta(minutes=10)
    _write_users(reset_store, {"reset@example.com": user})

    hashes_entered = 0
    both_hashes_ready = asyncio.Event()

    async def synchronized_hash(password):
        nonlocal hashes_entered
        hashes_entered += 1
        if hashes_entered == 2:
            both_hashes_ready.set()
        await both_hashes_ready.wait()
        return f"test-hash-{password}"

    monkeypatch.setattr(user_service, "hash_password", synchronized_hash)
    results = await asyncio.gather(
        user_service.reset_password(token, "First!Password123"),
        user_service.reset_password(token, "Second!Password123"),
    )

    assert sum(result.success for result in results) == 1
    persisted = user_service.load_users()["reset@example.com"]
    assert persisted["password_reset_token"] is None
    assert persisted["password_reset_expires"] is None
    assert persisted["token_version"] == 1
    assert persisted["hashed_password"] in {
        "test-hash-First!Password123",
        "test-hash-Second!Password123",
    }


@pytest.mark.asyncio
async def test_invalid_token_is_rejected(reset_store):
    assert await auth_api.validate_reset_token({"token": "not-the-reset-token"}) == {"valid": False}
    result = await user_service.reset_password("not-the-reset-token", "Strong!Reset123")
    assert result.success is False


@pytest.mark.parametrize(
    "expiration",
    [
        datetime.now(timezone.utc) - timedelta(seconds=1),
        None,
        "not-a-date",
    ],
    ids=["expired", "missing", "malformed"],
)
@pytest.mark.asyncio
async def test_expired_missing_or_malformed_expiration_is_rejected(
    tmp_path, monkeypatch, expiration
):
    users_file = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    token = "test-reset-token-with-sufficient-entropy"
    user = _account()
    user["password_reset_token"] = _reset_token_hash(token)
    if expiration is not None:
        user["password_reset_expires"] = expiration
    else:
        user.pop("password_reset_expires")
    _write_users(users_file, {"reset@example.com": user})

    assert await auth_api.validate_reset_token({"token": token}) == {"valid": False}
    result = await user_service.reset_password(token, "Strong!Reset123")
    assert result.success is False


@pytest.mark.asyncio
async def test_known_and_unknown_email_responses_match_and_demo_link_is_absent(
    reset_store, monkeypatch, make_request, install_auth_rate_limiter, run_background_tasks
):
    install_auth_rate_limiter()
    issued_tokens = []

    async def capture_delivery(email, token):
        issued_tokens.append(token)
        return True

    monkeypatch.setattr(email_service, "send_password_reset_email", capture_delivery)
    monkeypatch.setattr(auth_api.settings, "SHOW_DEMO_RESET_LINK", True)

    known_tasks = BackgroundTasks()
    unknown_tasks = BackgroundTasks()
    known = await auth_api.forgot_password(
        PasswordReset(email="reset@example.com"), known_tasks, make_request()
    )
    unknown = await auth_api.forgot_password(
        PasswordReset(email="unknown@example.com"), unknown_tasks, make_request()
    )
    await run_background_tasks(known_tasks)
    await run_background_tasks(unknown_tasks)

    assert known == unknown == GENERIC_RESPONSE
    assert "demo_reset_link" not in known
    if issued_tokens[0] in json.dumps(known):
        pytest.fail("The API response exposed a raw reset token.")

    known_model = await auth_api.request_password_reset_endpoint(
        PasswordReset(email="reset@example.com"), BackgroundTasks(), make_request()
    )
    unknown_model = await auth_api.request_password_reset_endpoint(
        PasswordReset(email="unknown@example.com"), BackgroundTasks(), make_request()
    )
    assert known_model == unknown_model


@pytest.mark.asyncio
async def test_email_adapter_does_not_log_reset_token_or_url(caplog, monkeypatch):
    token = "synthetic-reset-token-for-log-check"
    from app.core.config import settings
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_SENDER", "")

    delivered = await email_service.send_password_reset_email(
        "reset@example.com", token
    )

    assert delivered is False
    if token in caplog.text or "/reset-password?token=" in caplog.text:
        pytest.fail("Password reset token data appeared in application logs.")


def test_demo_reset_link_exposure_is_disabled_by_default():
    settings = Settings(
        _env_file=None,
        ENV="development",
        JWT_SECRET="Dev8!pR2#vM9@xT4$zQ7&nB5^cH1*eL6_w",
    )

    assert settings.SHOW_DEMO_RESET_LINK is False
