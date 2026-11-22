"""Regression coverage for fixes from the final backend security audit."""
import json

import pytest
from fastapi import HTTPException

from app.api import testing as testing_api
from app.api.planning import dismiss_alert
from app.schemas.finance import BudgetCreate, DebtCreate, ExpenseCreate, IncomeCreate
from app.services.alerts_service import AlertsManager
from app.services import user_service
from app.utils import auth as auth_utils


@pytest.mark.parametrize("amount", [True, False, float("nan"), float("inf"), float("-inf")])
def test_financial_schemas_reject_boolean_and_nonfinite_amounts(amount):
    with pytest.raises(ValueError):
        IncomeCreate(amount=amount, date="2026-02-01")


def test_financial_schemas_validate_calendar_fields():
    with pytest.raises(ValueError):
        ExpenseCreate(amount=1, category="Food", date="2026-02-30")
    with pytest.raises(ValueError):
        BudgetCreate(category="Food", limit=1, month="2026-13")
    with pytest.raises(ValueError):
        DebtCreate(amount=1, interest_rate=float("nan"))


@pytest.mark.asyncio
async def test_unverified_or_inactive_accounts_cannot_authenticate(tmp_path, monkeypatch):
    path = tmp_path / "users.json"
    monkeypatch.setattr(user_service, "USERS_FILE", str(path))
    for email, active, verified in [
        ("inactive@example.com", False, True),
        ("unverified@example.com", True, False),
    ]:
        await user_service.register_user(user_service.UserCreate(
            name="Test User", email=email, password="ValidPass1!"
        ))
        def update(users, email=email, active=active, verified=verified):
            users[email]["is_active"] = active
            users[email]["is_verified"] = verified
            return True, None
        user_service._mutate_users(update)
        response = await user_service.authenticate_user(email, "ValidPass1!")
        assert response.success is False


@pytest.mark.asyncio
async def test_jwt_dependency_rejects_inactive_and_unverified_accounts(tmp_path, monkeypatch):
    path = tmp_path / "users.json"
    path.write_text(json.dumps({"u@example.com": {
        "_id": "u1", "email": "u@example.com", "is_active": False,
        "is_verified": True, "token_version": 0,
    }}), encoding="utf-8")
    monkeypatch.setattr(user_service, "USERS_FILE", str(path))
    monkeypatch.setattr(auth_utils, "decode_access_token", lambda _: {"sub": "u1", "token_version": 0})
    with pytest.raises(HTTPException) as error:
        await auth_utils.get_current_user("synthetic-token")
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_testing_routes_fail_closed_without_running_framework(monkeypatch):
    async def should_not_run():
        raise AssertionError("testing framework must not be invoked")
    monkeypatch.setattr(testing_api.testing_framework, "run_comprehensive_tests", should_not_run)
    for endpoint in (
        testing_api.run_comprehensive_tests,
        testing_api.generate_test_report,
        testing_api.run_performance_tests,
        testing_api.run_accuracy_tests,
    ):
        with pytest.raises(HTTPException) as error:
            await endpoint(user={"_id": "ordinary-user"})
        assert error.value.status_code == 404


def test_alert_history_and_dismissals_are_user_scoped():
    manager = AlertsManager()
    a_alerts = manager.generate_alerts(
        "user-a", {"totalIncome": 0, "totalExpenses": 100, "categoryBreakdown": {}}, {"budgets": []}
    )
    assert a_alerts
    alert_id = a_alerts[0]["id"]
    assert manager.get_active_alerts("user-a")
    assert manager.get_active_alerts("user-b") == []
    assert manager.dismiss_alert(alert_id, "user-b") is False
    assert manager.get_active_alerts("user-a")
    assert manager.dismiss_alert(alert_id, "user-a") is True
    assert manager.get_active_alerts("user-a") == []


@pytest.mark.asyncio
async def test_alert_api_rejects_dismissing_another_users_alert():
    manager = AlertsManager()
    alert = manager.generate_alerts(
        "owner", {"totalIncome": 0, "totalExpenses": 100, "categoryBreakdown": {}}, {"budgets": []}
    )[0]
    import app.api.planning as planning_api
    original = planning_api.alerts_manager
    planning_api.alerts_manager = manager
    try:
        with pytest.raises(HTTPException) as error:
            await dismiss_alert(alert["id"], user={"_id": "intruder"})
        assert error.value.status_code == 404
    finally:
        planning_api.alerts_manager = original
