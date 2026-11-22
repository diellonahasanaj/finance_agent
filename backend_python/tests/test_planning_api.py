"""Planning API contract tests using synthetic data and direct endpoint calls."""
from datetime import datetime

import pytest
from fastapi import HTTPException

from app.api import planning as planning_api
from app.services.alerts_service import AlertsManager


@pytest.mark.asyncio
async def test_debt_planning_success_keeps_response_envelope_and_discloses_estimate(monkeypatch):
    async def synthetic_debts(_user):
        return [{"amount": 1000, "interest_rate": 0, "creditor": "Card", "monthly_payment": 200}]

    monkeypatch.setattr(planning_api, "get_user_debts", synthetic_debts)

    response = await planning_api.calculate_debt_repayment(
        {"monthly_payment": 300}, user={"_id": "synthetic-user"}
    )

    assert response["status"] == "success"
    assert response["data"]["status"] == "success"
    assert response["data"]["minimum_payment_assumptions"]["debts"][0]["source"] == "estimated_2_percent_of_initial_balance"
    assert response["disclaimer"]


@pytest.mark.asyncio
async def test_debt_planning_impossible_result_is_http_422_with_consistent_error_shape(monkeypatch):
    async def synthetic_debts(_user):
        return [{"amount": 1000, "interest_rate": 0, "minimum_payment": 100}]

    monkeypatch.setattr(planning_api, "get_user_debts", synthetic_debts)

    with pytest.raises(HTTPException) as raised:
        await planning_api.calculate_debt_repayment(
            {"monthly_payment": 50}, user={"_id": "synthetic-user"}
        )

    assert raised.value.status_code == 422
    assert set(raised.value.detail) == {"code", "message"}
    assert raised.value.detail["code"] == "invalid_debt_plan"


@pytest.mark.asyncio
async def test_savings_goal_success_and_failure_api_contract():
    success = await planning_api.calculate_savings_goal(
        {"goal_amount": 1200, "current_savings": 200, "monthly_contribution": 100, "target_months": 10},
        user={"_id": "synthetic-user"},
    )

    assert success["status"] == "success"
    assert success["data"]["required_monthly_contribution"] == 100
    assert success["data"]["meets_target"] is True

    with pytest.raises(HTTPException) as raised:
        await planning_api.calculate_savings_goal(
            {"goal_amount": 1200, "current_savings": -1, "monthly_contribution": 100},
            user={"_id": "synthetic-user"},
        )

    assert raised.value.status_code == 422
    assert set(raised.value.detail) == {"code", "message"}
    assert raised.value.detail["code"] == "invalid_savings_goal"


@pytest.mark.asyncio
async def test_planning_recommendations_expose_canonical_health_score(monkeypatch):
    period = datetime.now().strftime("%Y-%m")

    async def synthetic_incomes(_user):
        return [{"date": f"{period}-10", "amount": 5000}]

    async def synthetic_expenses(_user):
        return [{"date": f"{period}-11", "amount": 3000}]

    async def synthetic_budgets(_user):
        return []

    async def synthetic_debts(_user):
        return []

    async def canonical_health(_user, requested_period):
        assert requested_period == period
        return {"financial_health_score": {
            "total_score": 70,
            "health_status": "good",
            "components": {"synthetic": 70},
        }}

    monkeypatch.setattr(planning_api, "get_user_incomes", synthetic_incomes)
    monkeypatch.setattr(planning_api, "get_user_expenses", synthetic_expenses)
    monkeypatch.setattr(planning_api, "get_user_budgets", synthetic_budgets)
    monkeypatch.setattr(planning_api, "get_user_debts", synthetic_debts)
    monkeypatch.setattr(planning_api.canonical_expense_analyzer, "analyze_monthly_expenses", canonical_health)

    response = await planning_api.get_planning_recommendations(user={"_id": "synthetic-user"})

    assert response["health_score"] == 70
    assert response["health_status"] == "good"
    assert response["health_score_period"] == period
    assert response["health_score_basis"] == "canonical_monthly_financial_health"
    assert response["health_score_is_partial"] is False
    assert response["unavailable_health_metrics"] == []


@pytest.mark.asyncio
async def test_planning_recommendations_include_supported_debt_payment_rule(monkeypatch):
    period = datetime.now().strftime("%Y-%m")

    async def synthetic_incomes(_user):
        return [{"date": f"{period}-05", "amount": 1000}]

    async def synthetic_expenses(_user):
        return [{"date": f"{period}-06", "amount": 700}]

    async def synthetic_budgets(_user):
        return []

    async def synthetic_debts(_user):
        return [{"amount": 5000, "monthly_payment": 400, "is_paid_off": False}]

    async def canonical_health(_user, requested_period):
        assert requested_period == period
        return {"financial_health_score": {
            "total_score": 50,
            "health_status": "fair",
            "components": {"synthetic": 50},
        }}

    monkeypatch.setattr(planning_api, "get_user_incomes", synthetic_incomes)
    monkeypatch.setattr(planning_api, "get_user_expenses", synthetic_expenses)
    monkeypatch.setattr(planning_api, "get_user_budgets", synthetic_budgets)
    monkeypatch.setattr(planning_api, "get_user_debts", synthetic_debts)
    monkeypatch.setattr(planning_api.canonical_expense_analyzer, "analyze_monthly_expenses", canonical_health)

    response = await planning_api.get_planning_recommendations(user={"_id": "synthetic-user"})

    assert response["health_score"] == 50
    assert response["health_score_period"] == period
    assert any(item["category"] == "debt" for item in response["recommendations"])


@pytest.mark.asyncio
@pytest.mark.parametrize(("currency", "expected_marker"), [("EUR", "€"), (None, "$")])
async def test_alert_messages_use_user_currency_or_usd_fallback(monkeypatch, currency, expected_marker):
    period = datetime.now().strftime("%Y-%m")
    synthetic_user = {"_id": f"alerts-{currency or 'fallback'}"}
    if currency is not None:
        synthetic_user["currency"] = currency

    async def synthetic_incomes(_user):
        return [{"date": f"{period}-05", "amount": 100}]

    async def synthetic_expenses(_user):
        return [{"date": f"{period}-06", "amount": 120, "category": "Food"}]

    async def synthetic_budgets(_user):
        return [{"month": period, "category": "Food", "limit": 100}]

    monkeypatch.setattr(planning_api, "get_user_incomes", synthetic_incomes)
    monkeypatch.setattr(planning_api, "get_user_expenses", synthetic_expenses)
    monkeypatch.setattr(planning_api, "get_user_budgets", synthetic_budgets)
    monkeypatch.setattr(planning_api, "alerts_manager", AlertsManager())

    response = await planning_api.get_alerts(user=synthetic_user)
    alerts = response["alerts"]["alerts"]
    deficit = next(alert for alert in alerts if alert["type"] == "negative_balance")

    assert response["status"] == "success"
    assert f"{expected_marker}120.00" in deficit["message"]
    assert f"{expected_marker}100.00" in deficit["message"]
    if currency == "EUR":
        assert "$" not in deficit["message"]
    assert deficit["data"]["total_expenses"] == 120
    assert deficit["data"]["total_income"] == 100

    # The endpoint formats a response copy; the process-local history keeps
    # the original display string and numeric values.
    stored = planning_api.alerts_manager.get_active_alerts(synthetic_user["_id"])
    stored_deficit = next(alert for alert in stored if alert["type"] == "negative_balance")
    assert "$120.00" in stored_deficit["message"]
    assert stored_deficit["data"]["total_expenses"] == 120


@pytest.mark.asyncio
async def test_transparency_endpoint_describes_plaintext_json_storage():
    response = await planning_api.get_transparency_info(user={"_id": "synthetic-user"})

    privacy = response["data_handling"]["privacy"]
    assert "JSON files" in privacy
    assert "not encrypted at rest" in privacy
    assert "authentication and access controls" in privacy
