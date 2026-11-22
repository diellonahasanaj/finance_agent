"""Tests for file-backed user persistence and datetime restoration."""
import json
from datetime import datetime

import pytest
import asyncio

from app.services import user_service
from app.schemas.user import UserCreate, UserProfileUpdate


def test_load_users_restores_datetime_fields(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    users_file.write_text(json.dumps({
        "test@example.com": {
            "_id": "1",
            "name": "Test User",
            "email": "test@example.com",
            "created_at": "2026-10-01T10:00:00",
            "last_login": "2026-10-02T10:00:00",
            "verification_expires": "2026-10-05T10:00:00",
            "locked_until": "2026-10-04T11:00:00",
            "password_reset_expires": "2026-10-04T12:00:00",
        }
    }), encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))

    users = user_service.load_users()
    user = users["test@example.com"]

    assert isinstance(user["created_at"], datetime)
    assert isinstance(user["last_login"], datetime)
    assert isinstance(user["verification_expires"], datetime)
    assert isinstance(user["locked_until"], datetime)
    assert isinstance(user["password_reset_expires"], datetime)


def test_load_users_returns_empty_when_file_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(user_service, "USERS_FILE", str(tmp_path / "missing.json"))
    assert user_service.load_users() == {}


def test_malformed_user_json_is_not_replaced(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    users_file.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    with pytest.raises(Exception, match="Invalid JSON"):
        user_service.load_users()
    assert users_file.read_text(encoding="utf-8") == "{broken"


@pytest.mark.asyncio
async def test_registration_is_atomic_unverified_and_has_no_dummy_token(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    result = await user_service.register_user(UserCreate(
        name="New User", email="new@example.com", password="ValidPass1!"
    ))
    stored = user_service.load_users()["new@example.com"]
    assert result.success is True
    assert result.access_token is None
    assert stored["is_verified"] is False
    assert stored["hashed_password"] != "ValidPass1!"


@pytest.mark.asyncio
async def test_profile_mutations_do_not_lose_concurrent_updates(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    users_file.write_text(json.dumps({"owner@example.com": {"_id": "u1", "name": "Owner"}}), encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))

    def increment(_):
        def mutate(users):
            account = users["owner@example.com"]
            account["counter"] = account.get("counter", 0) + 1
            return True, None
        return user_service._mutate_users(mutate)

    await asyncio.gather(*(asyncio.to_thread(increment, i) for i in range(100)))
    assert user_service.load_users()["owner@example.com"]["counter"] == 100


@pytest.mark.asyncio
async def test_password_change_increments_token_version_atomically(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    await user_service.register_user(UserCreate(
        name="Pass User", email="pass@example.com", password="ValidPass1!"
    ))
    def verify(users):
        users["pass@example.com"]["is_verified"] = True
        return True, None
    user_service._mutate_users(verify)
    changed = await user_service.change_user_password(
        "pass@example.com", "ValidPass1!", "OtherPass2!"
    )
    account = user_service.load_users()["pass@example.com"]
    assert changed.success is True
    assert account["token_version"] == 1
    assert await user_service.verify_password("OtherPass2!", account["hashed_password"])


@pytest.mark.asyncio
async def test_failed_reset_email_delivery_does_not_leave_usable_token(tmp_path, monkeypatch):
    from app.utils import email as email_service
    users_file = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    await user_service.register_user(UserCreate(
        name="Reset User", email="delivery@example.com", password="ValidPass1!"
    ))
    user_service._mutate_users(lambda users: (
        True, users["delivery@example.com"].update({"is_verified": True})
    ))

    async def unavailable(_email, _token):
        return False
    monkeypatch.setattr(email_service, "send_password_reset_email", unavailable)

    result = await user_service.request_password_reset("delivery@example.com")
    stored = user_service.load_users()["delivery@example.com"]
    assert result.success is True
    assert "has been sent" not in result.message
    assert stored["password_reset_token"] is None
    assert stored["password_reset_expires"] is None
