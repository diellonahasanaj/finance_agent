"""Regression tests for auth input validation and safe validation logging."""
import logging

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request

from app.middleware.error_handler import add_error_handlers
from app.schemas.user import ChangePassword, PasswordResetConfirm, UserCreate


@pytest.mark.parametrize("name", ["  ", " . "])
def test_registration_rejects_names_that_normalize_to_blank(name):
    with pytest.raises(ValueError):
        UserCreate(name=name, email="safe@example.com", password="Strong!Pass123")


@pytest.mark.parametrize(
    "model,field",
    [
        (UserCreate, "password"),
        (PasswordResetConfirm, "new_password"),
        (ChangePassword, "new_password"),
    ],
)
def test_bcrypt_password_inputs_are_limited_by_utf8_byte_length(model, field):
    values = {"name": "Safe User", "email": "safe@example.com", "password": "Strong!Pass123"}
    if model is PasswordResetConfirm:
        values = {"token": "opaque", "new_password": "Strong!Pass123"}
    elif model is ChangePassword:
        values = {"current_password": "Existing!Pass123", "new_password": "Strong!Pass123"}
    values[field] = "Aa1!" + ("é" * 35)  # 74 UTF-8 bytes, within character limit

    with pytest.raises(ValueError, match="72 UTF-8 bytes"):
        model(**values)


@pytest.mark.asyncio
async def test_validation_error_log_does_not_contain_submitted_password(caplog):
    app = FastAPI()
    add_error_handlers(app)
    request = Request({
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": "POST", "scheme": "http", "path": "/auth/register",
        "raw_path": b"/auth/register", "query_string": b"", "headers": [],
        "client": ("127.0.0.1", 1), "server": ("testserver", 80),
    })
    secret = "Candidate!Secret123"
    error = RequestValidationError([{
        "type": "value_error", "loc": ("body", "password"), "msg": "invalid",
        "input": secret, "ctx": {"error": ValueError("invalid")},
    }])

    with caplog.at_level(logging.WARNING):
        await app.exception_handlers[RequestValidationError](request, error)

    assert secret not in caplog.text
