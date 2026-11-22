"""Tests for the account email-verification routes."""
import json
from datetime import datetime, timedelta

import pytest

from app.api.auth import verify_email_endpoint
from app.core.app import create_app
from app.schemas.user import EmailVerification
from app.services import user_service


def test_manual_verification_endpoint_is_not_exposed():
    paths = create_app().openapi()["paths"]

    assert "/auth/verify-user-manually" not in paths


@pytest.mark.asyncio
async def test_email_verification_endpoint_still_verifies_with_token(tmp_path, monkeypatch):
    users_file = tmp_path / "users.json"
    users_file.write_text(
        json.dumps(
            {
                "verified@example.com": {
                    "_id": "user-1",
                    "name": "Verified User",
                    "email": "verified@example.com",
                    "hashed_password": "unused-in-this-test",
                    "is_active": True,
                    "is_verified": False,
                    "verification_token": "valid-verification-token",
                    "verification_expires": (datetime.utcnow() + timedelta(hours=1)).isoformat(),
                    "created_at": datetime.utcnow().isoformat(),
                    "last_login": None,
                    "monthly_income": None,
                    "savings_goal": None,
                    "currency": "USD",
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(user_service, "USERS_FILE", str(users_file))

    response = await verify_email_endpoint(
        EmailVerification(token="valid-verification-token")
    )

    assert response.success is True
    assert response.user.email == "verified@example.com"
    saved_user = user_service.load_users()["verified@example.com"]
    assert saved_user["is_verified"] is True
    assert saved_user["verification_token"] is None
    assert saved_user["verification_expires"] is None
