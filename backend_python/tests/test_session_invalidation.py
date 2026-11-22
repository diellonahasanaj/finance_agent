"""Tests for per-user JWT session invalidation after password changes."""
import json
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.api import auth as auth_api
from app.schemas.user import ChangePassword, PasswordResetConfirm, UserCreate, UserLogin
from app.services import user_service
from app.utils import auth as auth_utils
from app.utils import email as email_service
from app.utils.jwt import create_access_token, decode_access_token
from app.utils.password import hash_password


@pytest.fixture
def user_store(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    monkeypatch.setattr(auth_utils, "USERS_FILE", str(users_file))
    users_file.write_text("{}", encoding="utf-8")
    return users_file


def _read_users(users_file):
    return json.loads(users_file.read_text(encoding="utf-8"))


def _write_users(users_file, users):
    users_file.write_text(json.dumps(users, default=str), encoding="utf-8")


async def _add_user(users_file, email, password, *, token_version=0, include_version=True):
    user_data = {
        "_id": f"id-{email}",
        "name": "Session User",
        "email": email,
        "hashed_password": await hash_password(password),
        "is_active": True,
        "is_verified": True,
        "login_attempts": 0,
        "locked_until": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_login": None,
        "monthly_income": None,
        "savings_goal": None,
        "currency": "USD",
        "password_reset_token": None,
        "password_reset_expires": None,
    }
    if include_version:
        user_data["token_version"] = token_version
    users = _read_users(users_file)
    users[email] = user_data
    _write_users(users_file, users)
    return user_data


async def _login(email, password, request):
    return await auth_api.login(
        UserLogin(email=email, password=password), request
    )


async def _assert_token_rejected(token):
    with pytest.raises(HTTPException) as error:
        await auth_utils.get_current_user(token)
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_new_jwt_works_and_legacy_user_record_defaults_to_version_zero(
    user_store, make_request
):
    user = await _add_user(
        user_store,
        "legacy@example.com",
        "Legacy!Password123",
        include_version=False,
    )

    legacy_claim_token = create_access_token(
        {"sub": user["_id"], "token_version": 0}
    )
    authenticated = await auth_utils.get_current_user(legacy_claim_token)
    assert authenticated["_id"] == user["_id"]

    missing_version_token = create_access_token({"sub": user["_id"]})
    await _assert_token_rejected(missing_version_token)

    login_response = await _login(
        "legacy@example.com", "Legacy!Password123", make_request()
    )
    claims = decode_access_token(login_response.access_token)
    assert claims["token_version"] == 0
    assert (await auth_utils.get_current_user(login_response.access_token))["_id"] == user["_id"]
    assert _read_users(user_store)["legacy@example.com"]["token_version"] == 0


@pytest.mark.asyncio
async def test_password_reset_invalidates_previous_jwt_and_new_login_works(
    user_store, monkeypatch, make_request
):
    await _add_user(user_store, "reset@example.com", "Original!Password123")
    old_login = await _login(
        "reset@example.com", "Original!Password123", make_request()
    )
    issued_tokens = []

    async def capture_delivery(email, token):
        issued_tokens.append(token)
        return True

    monkeypatch.setattr(email_service, "send_password_reset_email", capture_delivery)
    await user_service.request_password_reset("reset@example.com")
    await auth_api.reset_password_endpoint(
        PasswordResetConfirm(
            token=issued_tokens[0],
            new_password="Reset!Password456",
        )
    )

    assert _read_users(user_store)["reset@example.com"]["token_version"] == 1
    await _assert_token_rejected(old_login.access_token)

    new_login = await _login(
        "reset@example.com", "Reset!Password456", make_request()
    )
    assert decode_access_token(new_login.access_token)["token_version"] == 1
    assert (await auth_utils.get_current_user(new_login.access_token))["_id"] == "id-reset@example.com"


@pytest.mark.asyncio
async def test_authenticated_password_change_invalidates_only_that_users_tokens(
    user_store, make_request
):
    await _add_user(user_store, "alice@example.com", "Alice!Password123")
    await _add_user(user_store, "bob@example.com", "Bobby!Password123")
    alice_login = await _login(
        "alice@example.com", "Alice!Password123", make_request()
    )
    bob_login = await _login(
        "bob@example.com", "Bobby!Password123", make_request()
    )
    alice = await auth_utils.get_current_user(alice_login.access_token)

    result = await auth_api.change_password(
        ChangePassword(
            current_password="Alice!Password123",
            new_password="Alice!Password456",
        ),
        current_user=alice,
    )

    assert result.success is True
    assert _read_users(user_store)["alice@example.com"]["token_version"] == 1
    await _assert_token_rejected(alice_login.access_token)
    assert (await auth_utils.get_current_user(bob_login.access_token))["_id"] == "id-bob@example.com"

    new_alice_login = await _login(
        "alice@example.com", "Alice!Password456", make_request()
    )
    assert decode_access_token(new_alice_login.access_token)["token_version"] == 1
    assert (await auth_utils.get_current_user(new_alice_login.access_token))["_id"] == alice["_id"]


@pytest.mark.asyncio
async def test_failed_password_change_does_not_invalidate_sessions(user_store, make_request):
    await _add_user(user_store, "failed@example.com", "Current!Password123")
    login_response = await _login(
        "failed@example.com", "Current!Password123", make_request()
    )
    current_user = await auth_utils.get_current_user(login_response.access_token)

    with pytest.raises(HTTPException) as error:
        await auth_api.change_password(
            ChangePassword(
                current_password="Wrong!Password123",
                new_password="New!Password456",
            ),
            current_user=current_user,
        )

    assert error.value.status_code == 400
    assert (await auth_utils.get_current_user(login_response.access_token))["_id"] == current_user["_id"]
    assert _read_users(user_store)["failed@example.com"]["token_version"] == 0


@pytest.mark.asyncio
async def test_registered_user_starts_at_token_version_zero(user_store):
    result = await user_service.register_user(
        UserCreate(
            name="New Session User",
            email="new@example.com",
            password="Strong!Password123",
        )
    )

    assert result.success is True
    assert _read_users(user_store)["new@example.com"]["token_version"] == 0
