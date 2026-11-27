"""Tests for dashboard and analytics data builders."""
import pytest
from app.services import finance_service
from app.services.finance_service import build_dashboard_data, _category_breakdown


@pytest.mark.asyncio
async def test_build_dashboard_with_budget_alerts(tmp_path, monkeypatch):
    for name in ("INCOMES_FILE", "EXPENSES_FILE", "BUDGETS_FILE", "DEBTS_FILE"):
        path = tmp_path / f"{name.lower()}.json"
        path.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(finance_service, name, str(path))
    user = {"_id": "test_id", "email": "test@example.com"}
    dashboard = await build_dashboard_data(user, month="2099-01")

    assert "total_income" in dashboard
    assert "alerts" in dashboard
    assert "recommendations" in dashboard
    assert "categoryBreakdown" in dashboard
    assert "savings_goal_progress" in dashboard
    assert dashboard["total_income"] == 0
    assert dashboard["total_expenses"] == 0
    assert dashboard["balance"] == 0
    assert dashboard["savings_rate"] == 0


@pytest.mark.asyncio
async def test_dashboard_filters_month_and_marks_null_source_income(tmp_path, monkeypatch):
    paths = {}
    for name in ("INCOMES_FILE", "EXPENSES_FILE", "BUDGETS_FILE", "DEBTS_FILE"):
        path = tmp_path / f"{name.lower()}.json"
        path.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(finance_service, name, str(path))
        paths[name] = path
    user = {"_id": "synthetic", "email": "synthetic@example.test"}
    finance_service.save_data(str(paths["INCOMES_FILE"]), {user["email"]: [
        {"_id": "current-income", "amount": 1000, "date": "2026-05-04", "source": None},
        {"_id": "historical-income", "amount": 5000, "date": "2026-04-30", "source": "Salary"},
    ]})
    finance_service.save_data(str(paths["EXPENSES_FILE"]), {user["email"]: [
        {"_id": "current-expense", "amount": 1200, "date": "2026-05-05", "category": "Rent"},
        {"_id": "historical-expense", "amount": 100, "date": "2026-04-30", "category": "Food"},
    ]})
    finance_service.save_data(str(paths["BUDGETS_FILE"]), {user["email"]: [
        {"_id": "current-budget", "month": "2026-05", "category": "Rent", "limit": 1000},
        {"_id": "old-budget", "month": "2026-04", "category": "Food", "limit": 500},
    ]})

    dashboard = await build_dashboard_data(user, month="2026-05")

    assert dashboard["total_income"] == 1000
    assert dashboard["total_expenses"] == 1200
    assert dashboard["balance"] == dashboard["net_income"] == -200
    assert dashboard["savings_rate"] == -20
    assert [item["category"] for item in dashboard["budgets"]] == ["Rent"]
    assert {item["_id"]: item["type"] for item in dashboard["recent_transactions"]} == {
        "current-income": "income",
        "current-expense": "expense",
    }


def test_category_breakdown():
    expenses = [
        {"category": "Food", "amount": 100},
        {"category": "Food", "amount": 50},
        {"category": "Transportation", "amount": 30},
    ]
    breakdown = _category_breakdown(expenses)
    assert breakdown["Food"] == 150
    assert breakdown["Transportation"] == 30


@pytest.mark.asyncio
@pytest.mark.parametrize(("currency", "marker"), [("EUR", "€"), ("PLN", "PLN\u00a0")])
async def test_dashboard_financial_messages_use_saved_currency_without_conversion(
    tmp_path, monkeypatch, currency, marker
):
    paths = {}
    for name in ("INCOMES_FILE", "EXPENSES_FILE", "BUDGETS_FILE", "DEBTS_FILE"):
        path = tmp_path / f"{name.lower()}.json"
        path.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(finance_service, name, str(path))
        paths[name] = path

    user = {"_id": "currency-user", "email": "currency@example.test", "currency": currency}
    finance_service.save_data(str(paths["INCOMES_FILE"]), {user["email"]: [
        {"_id": "income", "amount": 100, "date": "2026-05-01"},
    ]})
    finance_service.save_data(str(paths["EXPENSES_FILE"]), {user["email"]: [
        {"_id": "expense", "amount": 150, "date": "2026-05-02", "category": "Food"},
    ]})
    finance_service.save_data(str(paths["BUDGETS_FILE"]), {user["email"]: [
        {"_id": "budget", "month": "2026-05", "category": "Food", "limit": 100},
    ]})

    dashboard = await build_dashboard_data(user, month="2026-05")

    assert dashboard["total_income"] == 100
    assert dashboard["total_expenses"] == 150
    assert dashboard["balance"] == -50
    assert any(f"{marker}150.00" in alert["reason"] for alert in dashboard["alerts"])
    assert any(f"{marker}50.00" in alert["impact"] for alert in dashboard["alerts"])
    assert any(f"{marker}50.00" in recommendation["description"] for recommendation in dashboard["recommendations"])
