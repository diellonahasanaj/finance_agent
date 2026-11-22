"""Tests for authentication rate limits, cooldowns, and trusted client IPs."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from starlette.background import BackgroundTasks

from app.api import auth as auth_api
from app.schemas.user import PasswordReset, UserLogin
from app.services.auth_rate_limiter import AuthRateLimiter, ResetRateDecision
from app.services import user_service
from app.utils.password import hash_password


def _limiter(**overrides):
    options = {
        "login_ip_limit": 100,
        "login_account_limit": 100,
        "login_window_seconds": 60,
        "reset_ip_limit": 100,
        "reset_account_limit": 100,
        "reset_window_seconds": 60,
        "reset_cooldown_seconds": 1,
        "max_tracked_keys": 100,
        "trusted_proxy_ips": (),
    }
    options.update(overrides)
    return AuthRateLimiter(**options)


def test_login_rate_limit_applies_by_ip_and_email_account():
    by_ip = _limiter(login_ip_limit=2, login_account_limit=10)
    assert by_ip.allow_login("192.0.2.1", "one@example.com") is True
    assert by_ip.allow_login("192.0.2.1", "two@example.com") is True
    assert by_ip.allow_login("192.0.2.1", "three@example.com") is False

    by_account = _limiter(login_ip_limit=10, login_account_limit=2)
    assert by_account.allow_login("192.0.2.1", "same@example.com") is True
    assert by_account.allow_login("192.0.2.2", "same@example.com") is True
    assert by_account.allow_login("192.0.2.3", "same@example.com") is False


def test_reset_request_limits_apply_by_ip_and_all_submitted_emails():
    by_ip = _limiter(reset_ip_limit=2, reset_account_limit=10)
    assert by_ip.check_password_reset("192.0.2.1", "known@example.com") is ResetRateDecision.ALLOWED
    assert by_ip.check_password_reset("192.0.2.1", "unknown@example.com") is ResetRateDecision.ALLOWED
    assert by_ip.check_password_reset("192.0.2.1", "another@example.com") is ResetRateDecision.IP_LIMITED

    by_account = _limiter(reset_ip_limit=10, reset_account_limit=2)
    assert by_account.check_password_reset("192.0.2.1", "unknown@example.com") is ResetRateDecision.ALLOWED
    assert by_account.check_password_reset("192.0.2.2", "UNKNOWN@example.com") is ResetRateDecision.ACCOUNT_LIMITED
    assert by_account.check_password_reset("192.0.2.3", "unknown@example.com") is ResetRateDecision.ACCOUNT_LIMITED


def test_reset_email_cooldown_is_shared_by_case_normalized_address():
    limiter = _limiter(reset_cooldown_seconds=30)

    assert limiter.check_password_reset("192.0.2.1", "user@example.com") is ResetRateDecision.ALLOWED
    assert limiter.check_password_reset("192.0.2.2", "USER@example.com") is ResetRateDecision.ACCOUNT_LIMITED


def test_development_verification_resend_has_separate_account_and_ip_limits():
    limiter = _limiter(reset_ip_limit=2, reset_account_limit=2, reset_cooldown_seconds=30)

    assert limiter.check_verification_resend("192.0.2.1", "user@example.com") is ResetRateDecision.ALLOWED
    assert limiter.check_verification_resend("192.0.2.2", "USER@example.com") is ResetRateDecision.ACCOUNT_LIMITED
    assert limiter.check_verification_resend("192.0.2.1", "other@example.com") is ResetRateDecision.ALLOWED
    assert limiter.check_verification_resend("192.0.2.1", "third@example.com") is ResetRateDecision.IP_LIMITED


def test_limiter_cleans_expired_keys_and_keeps_memory_bounded():
    current_time = [0.0]
    cleanup_limiter = _limiter(
        login_ip_limit=1,
        login_account_limit=1,
        login_window_seconds=5,
        clock=lambda: current_time[0],
    )
    assert cleanup_limiter.allow_login("192.0.2.1", "user0@example.com")
    current_time[0] = 10.0
    assert cleanup_limiter.allow_login("192.0.2.1", "user0@example.com") is True
    assert len(cleanup_limiter._buckets["login_ip"]["192.0.2.1"]) == 1

    bounded_limiter = _limiter(
        login_ip_limit=1,
        login_account_limit=1,
        login_window_seconds=5,
        max_tracked_keys=5,
        clock=lambda: current_time[0],
    )

    for index in range(20):
        bounded_limiter.allow_login(f"192.0.2.{index + 1}", f"user{index}@example.com")
    assert all(len(scope) <= 5 for scope in bounded_limiter._buckets.values())
    for index in range(64):
        bounded_limiter.allow_login(f"198.51.100.{index + 1}", f"fresh{index}@example.com")
    assert all(len(scope) <= 5 for scope in bounded_limiter._buckets.values())


def test_active_login_keys_are_not_evicted_under_high_cardinality_churn():
    limiter = _limiter(
        login_ip_limit=100,
        login_account_limit=1,
        max_tracked_keys=2,
    )
    assert limiter.allow_login("192.0.2.1", "target@example.com") is True
    assert limiter.allow_login("192.0.2.1", "fills-capacity@example.com") is True

    for index in range(50):
        assert limiter.allow_login("192.0.2.1", f"churn-{index}@example.com") is False

    assert limiter.allow_login("192.0.2.1", "target@example.com") is False
    assert limiter._email_key("target@example.com") in limiter._buckets["login_account"]
    assert all(len(scope) <= 2 for scope in limiter._buckets.values())


def test_active_reset_cooldown_survives_high_cardinality_email_churn():
    limiter = _limiter(
        reset_ip_limit=100,
        reset_account_limit=100,
        reset_cooldown_seconds=60,
        max_tracked_keys=2,
    )
    assert limiter.check_password_reset("192.0.2.1", "target@example.com") is ResetRateDecision.ALLOWED
    assert limiter.check_password_reset("192.0.2.1", "fills-capacity@example.com") is ResetRateDecision.ALLOWED

    for index in range(50):
        assert limiter.check_password_reset(
            "192.0.2.1", f"churn-{index}@example.com"
        ) is ResetRateDecision.ACCOUNT_LIMITED

    assert limiter.check_password_reset(
        "192.0.2.1", "TARGET@example.com"
    ) is ResetRateDecision.ACCOUNT_LIMITED
    target_key = limiter._email_key("target@example.com")
    assert target_key in limiter._buckets["reset_cooldown"]
    assert all(len(scope) <= 2 for scope in limiter._buckets.values())


def test_ip_protection_fails_closed_when_ip_key_capacity_is_full():
    limiter = _limiter(max_tracked_keys=1)
    assert limiter.allow_login("192.0.2.1", "one@example.com") is True
    assert limiter.allow_login("192.0.2.2", "two@example.com") is False

    reset_limiter = _limiter(max_tracked_keys=1)
    assert reset_limiter.check_password_reset(
        "192.0.2.1", "one@example.com"
    ) is ResetRateDecision.ALLOWED
    assert reset_limiter.check_password_reset(
        "192.0.2.2", "two@example.com"
    ) is ResetRateDecision.IP_LIMITED


def test_limiter_is_thread_safe_for_concurrent_requests():
    limiter = _limiter(login_ip_limit=10, login_account_limit=1000)
    with ThreadPoolExecutor(max_workers=20) as executor:
        outcomes = list(executor.map(
            lambda index: limiter.allow_login("192.0.2.1", f"u{index}@example.com"),
            range(100),
        ))
    assert sum(outcomes) == 10


def test_forwarded_ip_is_used_only_for_configured_trusted_proxies(make_request):
    request = make_request(
        "198.51.100.20", {"X-Forwarded-For": "203.0.113.9"}
    )
    untrusted = _limiter()
    assert untrusted.client_ip(request) == "198.51.100.20"

    trusted = _limiter(trusted_proxy_ips=("10.0.0.0/8",))
    trusted_request = make_request(
        "10.1.2.3", {"X-Forwarded-For": "203.0.113.9, 10.2.3.4"}
    )
    assert trusted.client_ip(trusted_request) == "203.0.113.9"


@pytest.mark.asyncio
async def test_login_route_enforces_ip_limit_without_reaching_authentication(
    monkeypatch, tmp_path, make_request, install_auth_rate_limiter
):
    users_file = tmp_path / "users.json"
    users_file.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    install_auth_rate_limiter(login_ip_limit=1)
    request = make_request()

    with pytest.raises(HTTPException) as first_error:
        await auth_api.login(UserLogin(email="missing@example.com", password="wrong"), request)
    assert first_error.value.status_code == 401

    with pytest.raises(HTTPException) as limited_error:
        await auth_api.login(UserLogin(email="other@example.com", password="wrong"), request)
    assert limited_error.value.status_code == 429
    assert limited_error.value.detail == "Too many login attempts. Please try again later."


@pytest.mark.asyncio
async def test_reset_routes_return_generic_response_and_apply_cooldown(
    install_auth_rate_limiter, make_request
):
    install_auth_rate_limiter(reset_cooldown_seconds=30)
    known_request = make_request("192.0.2.1")
    unknown_request = make_request("192.0.2.2")
    known_tasks = BackgroundTasks()
    unknown_tasks = BackgroundTasks()

    known_response = await auth_api.forgot_password(
        PasswordReset(email="known@example.com"), known_tasks, known_request
    )
    unknown_response = await auth_api.forgot_password(
        PasswordReset(email="unknown@example.com"), unknown_tasks, unknown_request
    )

    assert known_response == unknown_response
    assert set(known_response) == {"success", "message"}
    assert known_tasks.tasks
    assert unknown_tasks.tasks

    repeated_tasks = BackgroundTasks()
    repeated_response = await auth_api.request_password_reset_endpoint(
        PasswordReset(email="KNOWN@example.com"), repeated_tasks, make_request("192.0.2.3")
    )
    assert repeated_response == known_response
    assert repeated_tasks.tasks == []


@pytest.mark.asyncio
async def test_reset_ip_limit_has_same_status_for_known_or_unknown_addresses(
    install_auth_rate_limiter, make_request
):
    install_auth_rate_limiter(reset_ip_limit=1)
    request = make_request()

    first = await auth_api.forgot_password(
        PasswordReset(email="known@example.com"), BackgroundTasks(), request
    )
    assert first["success"] is True

    with pytest.raises(HTTPException) as limited:
        await auth_api.forgot_password(
            PasswordReset(email="unknown@example.com"), BackgroundTasks(), request
        )
    assert limited.value.status_code == 429
    assert limited.value.detail == "Too many requests. Please try again later."


@pytest.mark.asyncio
async def test_reset_capacity_exhaustion_has_generic_parity_for_known_and_unknown(
    install_auth_rate_limiter, make_request
):
    install_auth_rate_limiter(max_tracked_keys=1)
    request = make_request()

    first_tasks = BackgroundTasks()
    await auth_api.forgot_password(
        PasswordReset(email="known@example.com"), first_tasks, request
    )
    assert first_tasks.tasks

    known_tasks = BackgroundTasks()
    unknown_tasks = BackgroundTasks()
    known_response = await auth_api.forgot_password(
        PasswordReset(email="known@example.com"), known_tasks, request
    )
    unknown_response = await auth_api.forgot_password(
        PasswordReset(email="unknown@example.com"), unknown_tasks, request
    )

    assert known_response == unknown_response
    assert known_response["success"] is True
    assert known_tasks.tasks == unknown_tasks.tasks == []


@pytest.mark.asyncio
async def test_login_failures_do_not_enumerate_registered_addresses(
    monkeypatch, tmp_path, make_request, install_auth_rate_limiter
):
    users_file = tmp_path / "users.json"
    stored_user = {
        "_id": "registered-user",
        "name": "Registered User",
        "email": "known@example.com",
        "hashed_password": await hash_password("Correct!Password123"),
        "is_active": True,
        "is_verified": True,
        "login_attempts": 0,
        "locked_until": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_login": None,
        "token_version": 0,
    }
    users_file.write_text(json.dumps({"known@example.com": stored_user}), encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    install_auth_rate_limiter()

    failures = []
    for email in ("known@example.com", "missing@example.com"):
        with pytest.raises(HTTPException) as error:
            await auth_api.login(
                UserLogin(email=email, password="Incorrect!Password123"),
                make_request("192.0.2.10"),
            )
        failures.append((error.value.status_code, error.value.detail))

    assert failures[0] == failures[1] == (401, "Invalid email or password.")


@pytest.mark.asyncio
async def test_rate_limiter_does_not_replace_existing_account_lockout(
    monkeypatch, tmp_path, make_request, install_auth_rate_limiter
):
    users_file = tmp_path / "users.json"
    stored_user = {
        "_id": "lockout-user",
        "name": "Lockout User",
        "email": "lockout@example.com",
        "hashed_password": await hash_password("Correct!Password123"),
        "is_active": True,
        "is_verified": True,
        "login_attempts": 0,
        "locked_until": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_login": None,
        "token_version": 0,
    }
    users_file.write_text(json.dumps({"lockout@example.com": stored_user}), encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))
    install_auth_rate_limiter(login_ip_limit=100, login_account_limit=100)

    for _ in range(5):
        with pytest.raises(HTTPException) as error:
            await auth_api.login(
                UserLogin(email="lockout@example.com", password="Incorrect!Password123"),
                make_request(),
            )
        assert error.value.status_code == 401

    with pytest.raises(HTTPException) as locked_error:
        await auth_api.login(
            UserLogin(email="lockout@example.com", password="Incorrect!Password123"),
            make_request(),
        )
    assert locked_error.value.status_code == 401
    assert locked_error.value.detail == "Invalid email or password."
    persisted = json.loads(users_file.read_text(encoding="utf-8"))["lockout@example.com"]
    assert persisted["login_attempts"] == 5
    assert persisted["locked_until"]
