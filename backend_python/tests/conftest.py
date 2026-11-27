import sys
from pathlib import Path

# Ensure backend_python is on the path when running pytest from project root
backend_root = Path(__file__).resolve().parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))


import pytest
from starlette.requests import Request
from app.api import auth as auth_api
from app.services.auth_rate_limiter import AuthRateLimiter


@pytest.fixture
def make_request():
    def build(client_ip="203.0.113.10", headers=None):
        raw_headers = [
            (key.lower().encode("latin-1"), value.encode("latin-1"))
            for key, value in (headers or {}).items()
        ]
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": raw_headers,
            "client": (client_ip, 12345),
            "server": ("testserver", 80),
        }
        return Request(scope)

    return build


@pytest.fixture
def install_auth_rate_limiter(monkeypatch):
    defaults = {
        "login_ip_limit": 1000,
        "login_account_limit": 1000,
        "login_window_seconds": 900,
        "reset_ip_limit": 1000,
        "reset_account_limit": 1000,
        "reset_window_seconds": 3600,
        "reset_cooldown_seconds": 1,
        "max_tracked_keys": 1000,
        "trusted_proxy_ips": (),
    }

    def install(**overrides):
        limiter = AuthRateLimiter(**{**defaults, **overrides})
        monkeypatch.setattr(auth_api, "auth_rate_limiter", limiter)
        return limiter

    return install


@pytest.fixture
def run_background_tasks():
    async def run(background_tasks):
        for task in background_tasks.tasks:
            result = task.func(*task.args, **task.kwargs)
            if hasattr(result, "__await__"):
                await result

    return run
