"""Focused rule-based advisor tests using isolated synthetic JSON records."""
import json
from datetime import datetime as RealDateTime

import pytest
from fastapi.testclient import TestClient

from app.api import finance as finance_api
from app.core.app import create_app
from app.services import finance_service
from app.utils.auth import get_current_user


USER = {"_id": "advisor-test-user", "email": "advisor@example.test"}


@pytest.fixture
def advisor_client(tmp_path, monkeypatch):
    files = {
        "INCOMES_FILE": tmp_path / "incomes.json",
        "EXPENSES_FILE": tmp_path / "expenses.json",
        "BUDGETS_FILE": tmp_path / "budgets.json",
        "DEBTS_FILE": tmp_path / "debts.json",
    }
    for name, path in files.items():
        path.write_text(json.dumps({USER["email"]: [], "other@example.test": []}), encoding="utf-8")
        monkeypatch.setattr(finance_service, name, str(path))

    class FixedDateTime(RealDateTime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 21)

    monkeypatch.setattr(finance_api, "datetime", FixedDateTime)

    async def score(_user, month):
        assert month in {"2026-10", "2026-11"}
        return {"financial_health_score": {"total_score": 72, "health_status": "good"}}

    monkeypatch.setattr(finance_api.canonical_expense_analyzer, "analyze_monthly_expenses", score)
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: USER
    with TestClient(app) as client:
        yield client, files, app
    app.dependency_overrides.clear()


def _save(files, key, records):
    path = files[key]
    data = json.loads(path.read_text(encoding="utf-8"))
    data[USER["email"]] = records
    path.write_text(json.dumps(data), encoding="utf-8")


def test_chat_requires_authentication():
    response = TestClient(create_app()).post("/finance/ai-chat", json={"message": "spending this month"})
    assert response.status_code == 401


@pytest.mark.parametrize("message", ["", "   ", 3, None, "x" * 1001])
def test_chat_rejects_empty_or_invalid_messages(advisor_client, message):
    client, _, _ = advisor_client
    assert client.post("/finance/ai-chat", json={"message": message}).status_code == 422


def test_chat_monthly_answers_score_budget_and_data_isolation(advisor_client):
    client, files, _ = advisor_client
    _save(files, "INCOMES_FILE", [
        {"amount": 3000, "date": "2026-11-10"},
        {"amount": 9000, "date": "2026-10-10"},
    ])
    _save(files, "EXPENSES_FILE", [
        {"amount": 1300, "date": "2026-11-11", "category": "Housing"},
        {"amount": 300, "date": "2026-11-12", "category": "Food"},
        {"amount": 10000, "date": "2026-10-11", "category": "Food"},
    ])
    _save(files, "BUDGETS_FILE", [
        {"month": "2026-11", "category": "Food", "limit": 200},
        {"month": "2026-10", "category": "Housing", "limit": 100},
    ])
    # The other user's synthetic data is deliberately extreme and must not leak.
    expense_path = files["EXPENSES_FILE"]
    raw = json.loads(expense_path.read_text(encoding="utf-8"))
    raw["other@example.test"] = [{"amount": 999999, "date": "2026-11-01", "category": "Food"}]
    expense_path.write_text(json.dumps(raw), encoding="utf-8")

    data = client.post("/finance/ai-chat", json={"message": "How much did I spend this month?"}).json()
    assert data["data"]["period"] == "2026-11"
    assert data["data"]["total_income"] == 3000
    assert data["data"]["total_expenses"] == 1600
    assert "1600.00" in data["response"]

    savings = client.post("/finance/ai-chat", json={"message": "How much did I save?"}).json()["response"]
    assert "$1400.00" in savings
    highest = client.post("/finance/ai-chat", json={"message": "Which category has highest expenses?"}).json()["response"]
    assert "Housing" in highest and "$1300.00" in highest
    spending_most = client.post("/finance/ai-chat", json={"message": "Where am I spending the most?"}).json()["response"]
    assert "Housing" in spending_most and "81.2%" in spending_most
    budget = client.post("/finance/ai-chat", json={"message": "Am I over my budget?"}).json()["response"]
    assert "Food by $100.00" in budget
    budget_variation = client.post(
        "/finance/ai-chat", json={"message": "Am I staying within my budgets?"}
    ).json()["response"]
    assert "Food by $100.00" in budget_variation
    score = client.post("/finance/ai-chat", json={"message": "What is my Financial Health Score?"}).json()["response"]
    assert "72" in score and "2026-11" in score
    money_goes = client.post(
        "/finance/ai-chat", json={"message": "Where does most of my money go?"}
    ).json()["response"]
    assert "Housing" in money_goes and "81.2%" in money_goes


def test_chat_handles_missing_data_unsupported_questions_and_debt_limit(advisor_client):
    client, _, _ = advisor_client
    missing = client.post("/finance/ai-chat", json={"message": "What is my total income this month?"}).json()["response"]
    assert "No income is recorded" in missing
    unknown = client.post("/finance/ai-chat", json={"message": "Will I get rich next year?"}).json()["response"]
    assert "cannot answer arbitrary questions" in unknown
    debt = client.post("/finance/ai-chat", json={"message": "What is my debt balance?"}).json()["response"]
    assert "does not infer a remaining balance" in debt


def test_chat_resolves_explicit_historical_months(advisor_client):
    client, files, _ = advisor_client
    _save(files, "EXPENSES_FILE", [
        {"amount": 123, "date": "2026-10-10", "category": "Food"},
        {"amount": 900, "date": "2026-11-10", "category": "Food"},
    ])
    previous = client.post("/finance/ai-chat", json={"message": "How much did I spend last month?"}).json()
    assert previous["data"]["period"] == "2026-10"
    assert previous["data"]["total_expenses"] == 123

    selected = client.post("/finance/ai-chat", json={"message": "How much did I spend in 2026-11?"}).json()
    assert selected["data"]["period"] == "2026-11"
    assert selected["data"]["total_expenses"] == 900


def test_savings_guidance_quantifies_category_reduction_scenarios(advisor_client):
    client, files, _ = advisor_client
    _save(files, "INCOMES_FILE", [{"amount": 3000, "date": "2026-11-10"}])
    _save(files, "EXPENSES_FILE", [
        {"amount": 1200, "date": "2026-11-11", "category": "Housing"},
        {"amount": 500, "date": "2026-11-12", "category": "Food"},
        {"amount": 300, "date": "2026-11-13", "category": "Transport"},
    ])

    response = client.post("/finance/ai-chat", json={"message": "Tell me how to save more"}).json()["response"]
    assert "Housing: $1200.00 (60.0%" in response
    assert "20% reduction would equal $240.00" in response
    assert "Food: $500.00 (25.0%" in response
    assert "10% reduction would equal $50.00" in response
    assert "scenario, not a forecast" in response
    assert "not guaranteed savings" in response

    # A category-specific reduction question should still receive actionable guidance.
    category_response = client.post(
        "/finance/ai-chat", json={"message": "How can I reduce Food expenses?"}
    ).json()["response"]
    assert "reviewing a 10% reduction would equal $50.00" in category_response


def test_savings_guidance_handles_zero_income_and_zero_expenses(advisor_client):
    client, files, _ = advisor_client
    _save(files, "EXPENSES_FILE", [
        {"amount": 100, "date": "2026-11-11", "category": "Food"},
    ])
    zero_income = client.post("/finance/ai-chat", json={"message": "How can I save more?"}).json()["response"]
    assert "No income is recorded" in zero_income
    assert "cannot establish affordability" in zero_income

    _save(files, "EXPENSES_FILE", [])
    no_expenses = client.post("/finance/ai-chat", json={"message": "How can I reduce my expenses?"}).json()["response"]
    assert "There are no expenses recorded" in no_expenses
    assert "$nan" not in no_expenses.casefold()


@pytest.mark.parametrize(("currency", "marker"), [("EUR", "€"), ("PLN", "PLN\u00a0")])
def test_chat_financial_responses_use_saved_currency_without_conversion(
    advisor_client, monkeypatch, currency, marker
):
    client, files, _ = advisor_client
    monkeypatch.setitem(USER, "currency", currency)
    _save(files, "INCOMES_FILE", [{"amount": 3000, "date": "2026-11-10"}])
    _save(files, "EXPENSES_FILE", [{"amount": 1250, "date": "2026-11-11", "category": "Food"}])

    result = client.post("/finance/ai-chat", json={"message": "How much did I save?"}).json()

    assert f"{marker}1,750.00" in result["response"]
    assert result["data"]["total_income"] == 3000
    assert result["data"]["total_expenses"] == 1250
    assert "currency" not in result["data"]
    assert "$1,750.00" not in result["response"]


def _save_overview_records(files):
    _save(files, "INCOMES_FILE", [{"amount": 3000, "date": "2026-11-10"}])
    _save(files, "EXPENSES_FILE", [
        {"amount": 1200, "date": "2026-11-11", "category": "Housing"},
        {"amount": 600, "date": "2026-11-12", "category": "Food"},
        {"amount": 300, "date": "2026-11-13", "category": "Transport"},
    ])
    _save(files, "BUDGETS_FILE", [
        {"month": "2026-11", "category": "Food", "limit": 500},
        {"month": "2026-11", "category": "Transport", "limit": 400},
    ])


@pytest.mark.parametrize("message", [
    "Analyze my financial situation this month.",
    "How am I doing financially?",
    "Give me an overview of my finances.",
    "Am I spending too much?",
    "How healthy are my finances?",
])
def test_chat_general_analysis_variations_use_monthly_records(advisor_client, message):
    client, files, _ = advisor_client
    _save_overview_records(files)

    result = client.post("/finance/ai-chat", json={"message": message}).json()
    response = result["response"]

    assert result["data"]["period"] == "2026-11"
    assert result["data"]["total_income"] == 3000
    assert result["data"]["total_expenses"] == 2100
    assert "Recorded income: $3000.00" in response
    assert "Recorded expenses: $2100.00" in response
    assert "Income minus expenses: $900.00" in response
    assert "Housing: $1200.00 (57.1%" in response
    assert "Food: $600.00 (28.6%" in response
    assert "Food: $600.00 of $500.00 (120.0% used)" in response
    assert "Financial Health Score: 72 (good)" in response
    assert "Most important observation" in response
    assert "Practical next steps" in response
    assert "not a bank balance or guaranteed savings" in response


@pytest.mark.parametrize("message", [
    "What should I improve financially?",
    "Give me recommendations based on my expenses.",
    "What can I improve about my finances?",
])
def test_chat_general_recommendations_are_personalized_and_actionable(advisor_client, message):
    client, files, _ = advisor_client
    _save_overview_records(files)

    response = client.post("/finance/ai-chat", json={"message": message}).json()["response"]

    assert response.startswith("Recommendations based on your recorded 2026-11 data:")
    assert "Food is $100.00 over its $500.00 limit" in response
    assert "Housing ($1200.00)" in response
    assert "Recorded income minus expenses is $900.00" in response
    assert "actual balances" in response
    assert "not a forecast" not in response


def test_chat_general_analysis_and_recommendations_handle_empty_and_incomplete_data(advisor_client):
    client, files, _ = advisor_client
    overview = client.post(
        "/finance/ai-chat", json={"message": "Analyze my financial situation"}
    ).json()["response"]
    assert "no recorded income or expense entries" in overview
    assert "not a bank balance" not in overview
    assert "$nan" not in overview.casefold()

    _save(files, "EXPENSES_FILE", [{"amount": 100, "date": "2026-11-11", "category": "Food"}])
    recommendations = client.post(
        "/finance/ai-chat", json={"message": "Give me financial recommendations"}
    ).json()["response"]
    assert "Income is not recorded" in recommendations
    assert "cannot judge affordability" in recommendations
    assert "$nan" not in recommendations.casefold()

    _save(files, "INCOMES_FILE", [{"amount": 1000, "date": "2026-11-10"}])
    _save(files, "EXPENSES_FILE", [])
    zero_expense_overview = client.post(
        "/finance/ai-chat", json={"message": "Analyze my finances"}
    ).json()["response"]
    zero_expense_recommendations = client.post(
        "/finance/ai-chat", json={"message": "Give me recommendations based on expenses"}
    ).json()["response"]
    assert "Recorded expenses: $0.00 across 0 record(s)" in zero_expense_overview
    assert "No positive expense category totals" in zero_expense_overview
    assert "no recorded expense entries" not in zero_expense_recommendations
    assert "$nan" not in zero_expense_overview.casefold()


@pytest.mark.parametrize(("currency", "marker"), [("USD", "$"), ("EUR", "\u20ac")])
def test_chat_general_analysis_formats_saved_currency_without_converting(
    advisor_client, monkeypatch, currency, marker
):
    client, files, _ = advisor_client
    monkeypatch.setitem(USER, "currency", currency)
    _save_overview_records(files)

    result = client.post(
        "/finance/ai-chat", json={"message": "How am I doing financially?"}
    ).json()

    thousands_separator = "," if currency == "EUR" else ""
    assert f"Recorded income: {marker}3{thousands_separator}000.00" in result["response"]
    assert f"Recorded expenses: {marker}2{thousands_separator}100.00" in result["response"]
    assert result["data"]["total_income"] == 3000
    assert result["data"]["total_expenses"] == 2100
