"""Canonical JSON analysis tests using isolated synthetic financial records."""
from datetime import datetime as RealDateTime

import pytest

from app.api import analysis as analysis_api
from app.api import finance as finance_api
from app.api import planning as planning_api
from app.services import expense_analysis, finance_service
from app.services.expense_analysis import CanonicalExpenseAnalyzer
from app.services.json_store import JSONStorageError


@pytest.fixture
def isolated_finance_files(tmp_path, monkeypatch):
    paths = {
        "INCOMES_FILE": tmp_path / "incomes.json",
        "EXPENSES_FILE": tmp_path / "expenses.json",
        "BUDGETS_FILE": tmp_path / "budgets.json",
        "DEBTS_FILE": tmp_path / "debts.json",
    }
    for name, path in paths.items():
        monkeypatch.setattr(finance_service, name, str(path))
        path.write_text("{}", encoding="utf-8")
    return paths


def put_records(filename, user_key, records):
    current = finance_service.load_data(filename)
    current[user_key] = records
    finance_service.save_data(filename, current)


@pytest.fixture
def fixed_clock(monkeypatch):
    class FixedDateTime(RealDateTime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 15)

    monkeypatch.setattr(expense_analysis, "datetime", FixedDateTime)
    return FixedDateTime


@pytest.mark.asyncio
async def test_monthly_summary_uses_current_users_calendar_month_and_keeps_contract(isolated_finance_files):
    user = {"_id": "user-1", "email": "one@example.test"}
    put_records(finance_service.INCOMES_FILE, user["email"], [
        {"date": "2026-01-03", "amount": 3000},
        {"date": "2025-12-31", "amount": 9000},
    ])
    put_records(finance_service.EXPENSES_FILE, user["email"], [
        {"date": "2026-01-04", "amount": 900, "category": "Food"},
        {"date": "2026-01-05", "amount": 1000, "category": "Housing"},
        {"date": "2025-12-31", "amount": 5000, "category": "Food"},
    ])
    put_records(finance_service.BUDGETS_FILE, user["email"], [
        {"month": "2026-01", "category": "Food", "limit": 1000},
        {"month": "2025-12", "category": "Food", "limit": 20000},
    ])
    put_records(finance_service.DEBTS_FILE, user["email"], [
        {"amount": 20000, "monthly_payment": 1000, "is_paid_off": False},
        {"amount": 50000, "monthly_payment": 9000, "is_paid_off": True},
    ])

    result = await analysis_api.monthly_summary("2026-01", user)

    assert result["totalIncome"] == 3000
    assert result["totalExpenses"] == 1900


@pytest.mark.asyncio
async def test_missing_json_storage_uses_existing_empty_file_contract(isolated_finance_files):
    user = {"_id": "user-1", "email": "one@example.test"}
    isolated_finance_files["EXPENSES_FILE"].unlink()

    result = await analysis_api.monthly_summary("2026-01", user)

    assert set(result) == {
        "totalIncome", "totalExpenses", "savingsRate", "categoryBreakdown",
        "budgetViolations", "recommendations",
    }
    assert result["totalIncome"] == 3000
    assert result["totalExpenses"] == 1900
    assert result["savingsRate"] == pytest.approx(36.7)
    assert result["categoryBreakdown"] == {"Food": 900, "Housing": 1000}
    assert result["budgetViolations"][0]["category"] == "Food"
    assert not any("debt" in item.get("reasoning", "").lower() for item in result["recommendations"])


@pytest.mark.asyncio
async def test_monthly_summary_scopes_records_to_authenticated_user(isolated_finance_files):
    user = {"_id": "user-1", "email": "one@example.test"}
    put_records(finance_service.INCOMES_FILE, "one@example.test", [{"date": "2026-01-01", "amount": 100}])
    put_records(finance_service.INCOMES_FILE, "two@example.test", [{"date": "2026-01-01", "amount": 99999}])

    result = await analysis_api.monthly_summary("2026-01", user)

    assert result["totalIncome"] == 100


@pytest.mark.asyncio
async def test_monthly_expense_analysis_handles_empty_data_and_optional_fields(isolated_finance_files):
    analyzer = CanonicalExpenseAnalyzer()
    user = {"_id": "user-1", "email": "one@example.test"}
    empty = await analyzer.analyze_monthly_expenses(user, "2026-01")
    assert empty["summary"] == {
        "total_income": 0, "total_expenses": 0, "net_savings": 0, "savings_rate": 0,
    }
    assert empty["financial_health_score"]["total_score"] == 40
    assert empty["average_daily_spending"] == 0

    put_records(finance_service.EXPENSES_FILE, user["email"], [
        {"date": "2026-01-10", "amount": 25, "category": "Food"},
    ])
    result = await analyzer.analyze_monthly_expenses(user, "2026-01")
    assert result["expense_count"] == 1
    assert result["spending_patterns"]["essential_vs_discretionary"] == {
        "essential": 0, "discretionary": 25,
    }
    put_records(finance_service.BUDGETS_FILE, user["email"], [
        {"month": "2026-01", "category": "Food", "limit": 20},
    ])
    budgeted = await analyzer.analyze_monthly_expenses(user, "2026-01")
    assert budgeted["budget_analysis"]["total_budget"] == 20
    assert budgeted["budget_analysis"]["total_spent"] == 25


@pytest.mark.asyncio
async def test_trends_use_calendar_month_rollover_and_include_inactive_months(
    isolated_finance_files, fixed_clock
):
    user = {"_id": "user-1", "email": "one@example.test"}
    put_records(finance_service.INCOMES_FILE, user["email"], [
        {"date": "2025-12-01", "amount": 1000},
        {"date": "2026-01-01", "amount": 2000},
    ])
    put_records(finance_service.EXPENSES_FILE, user["email"], [
        {"date": "2025-12-31", "amount": 400, "category": "Food"},
        {"date": "2026-01-01", "amount": 500, "category": "Food"},
    ])

    result = await CanonicalExpenseAnalyzer().analyze_spending_trends(user, months=3)

    assert [entry["month"] for entry in result["trends"]] == ["2026-01", "2025-12", "2025-11"]
    assert result["trends"][0]["summary"]["total_expenses"] == 500
    assert result["trends"][1]["summary"]["total_expenses"] == 400
    assert result["trends"][2]["summary"]["total_expenses"] == 0
    assert result["trend_analysis"]["expense_trend"] == "increasing"


@pytest.mark.asyncio
async def test_anomaly_and_budget_recommendations_use_canonical_records(isolated_finance_files, fixed_clock):
    user = {"_id": "user-1", "email": "one@example.test"}
    put_records(finance_service.INCOMES_FILE, user["email"], [
        {"date": "2025-11-01", "amount": 1000},
        {"date": "2025-12-01", "amount": 1000},
        {"date": "2026-01-01", "amount": 1000},
    ])
    put_records(finance_service.EXPENSES_FILE, user["email"], [
        {"date": "2025-11-10", "amount": 100, "category": "Food", "description": "Market"},
        {"date": "2025-12-10", "amount": 110, "category": "Food", "description": "Market"},
        {"date": "2026-01-10", "amount": 1000, "category": "Food", "description": "Market"},
    ])

    analyzer = CanonicalExpenseAnalyzer()
    anomalies = await analyzer.detect_anomalies(user, "2026-01")
    recommendations = await analyzer.generate_budget_recommendations(user)

    assert any(item["type"] == "high_amount" for item in anomalies)
    assert any(item["category"] == "Food" for item in recommendations)


@pytest.mark.asyncio
async def test_finance_health_routes_use_canonical_analyzer_and_keep_response_shapes(
    isolated_finance_files, fixed_clock, monkeypatch
):
    monkeypatch.setattr(finance_api, "datetime", fixed_clock)
    monkeypatch.setattr(planning_api, "datetime", fixed_clock)
    user = {"_id": "user-1", "email": "one@example.test"}
    put_records(finance_service.INCOMES_FILE, user["email"], [{"date": "2026-01-01", "amount": 5000}])
    put_records(finance_service.EXPENSES_FILE, user["email"], [{
        "date": "2026-01-02", "amount": 3000, "category": "Food",
    }])
    put_records(finance_service.BUDGETS_FILE, user["email"], [{
        "month": "2026-01", "category": "Food", "limit": 2500,
    }])

    score = await finance_api.get_financial_health_score("2026-01", user)
    dashboard = await finance_api.get_health_dashboard(3, user)
    planning = await planning_api.analyze_financial_health(user)

    assert set(score) == {"health_score", "month", "summary"}
    assert score["health_score"]["total_score"] == 55
    assert dashboard["health_score"] == dashboard["latest_analysis"]["financial_health_score"]
    assert planning["data"]["score"] == score["health_score"]["total_score"]
    assert planning["data"]["period"] == score["month"]
    assert planning["data"]["score_basis"] == "canonical_monthly_financial_health"
    assert len(dashboard["trends"]["trends"]) == 3
    assert isinstance(dashboard["recommendations"], list)
    assert not hasattr(finance_api.canonical_expense_analyzer, "db")


@pytest.mark.asyncio
async def test_planning_health_score_matches_canonical_with_zero_income_and_negative_balance(
    isolated_finance_files, fixed_clock, monkeypatch
):
    monkeypatch.setattr(planning_api, "datetime", fixed_clock)
    user = {"_id": "user-1", "email": "one@example.test"}
    put_records(finance_service.EXPENSES_FILE, user["email"], [{
        "date": "2026-01-10", "amount": 250, "category": "Food",
    }])

    canonical = await finance_api.canonical_expense_analyzer.analyze_monthly_expenses(user, "2026-01")
    planning = await planning_api.analyze_financial_health(user)

    assert canonical["summary"]["total_income"] == 0
    assert canonical["summary"]["net_savings"] == -250
    assert planning["data"]["score"] == canonical["financial_health_score"]["total_score"]
    assert planning["data"]["period"] == "2026-01"
    assert planning["data"]["score_is_partial"] is False


@pytest.mark.asyncio
async def test_malformed_json_storage_is_not_treated_as_empty(isolated_finance_files):
    user = {"_id": "user-1", "email": "one@example.test"}
    with open(finance_service.EXPENSES_FILE, "w", encoding="utf-8") as destination:
        destination.write("{malformed")

    with pytest.raises(JSONStorageError):
        await CanonicalExpenseAnalyzer().analyze_monthly_expenses(user, "2026-01")


@pytest.mark.asyncio
async def test_missing_json_storage_uses_existing_empty_file_contract(isolated_finance_files):
    user = {"_id": "user-1", "email": "one@example.test"}
    isolated_finance_files["EXPENSES_FILE"].unlink()

    result = await CanonicalExpenseAnalyzer().analyze_monthly_expenses(user, "2026-01")

    assert result["expense_count"] == 0
    assert result["summary"]["total_expenses"] == 0


def test_canonical_analyzer_does_not_construct_a_mongo_client(monkeypatch):
    monkeypatch.setattr(
        expense_analysis,
        "AsyncIOMotorClient",
        lambda *_args, **_kwargs: pytest.fail("canonical analyzer attempted MongoDB initialization"),
    )
    analyzer = CanonicalExpenseAnalyzer()
    assert not hasattr(analyzer, "db")
