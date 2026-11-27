"""Synthetic tests for canonical JSON sample-data generation."""
from datetime import datetime

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from app.api import finance as finance_api
from app.services import finance_service
from app.services.finance_service import (
    _sample_record_id,
    generate_sample_data,
    get_user_budgets,
    get_user_debts,
    get_user_expenses,
    get_user_incomes,
)
from app.utils.auth import get_current_user, oauth2_scheme


@pytest.fixture
def isolated_finance_files(tmp_path, monkeypatch):
    names = {
        "INCOMES_FILE": "incomes.json",
        "EXPENSES_FILE": "expenses.json",
        "BUDGETS_FILE": "budgets.json",
        "DEBTS_FILE": "debts.json",
    }
    paths = {}
    for constant, filename in names.items():
        path = tmp_path / filename
        path.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(finance_service, constant, str(path))
        paths[constant] = path
    return paths


def _write_records(filename, user_key, records):
    data = finance_service.load_data(filename)
    data[user_key] = records
    finance_service.save_data(filename, data)


@pytest.mark.asyncio
async def test_authenticated_endpoint_generates_records_in_canonical_json(isolated_finance_files):
    user = {"_id": "synthetic-user-1", "email": "one@example.test"}
    month = datetime.now().strftime("%Y-%m")

    result = await finance_api.generate_sample_data(2, user)

    assert result["success"] is True
    assert set(result["generated_data"]) == {"expenses", "income", "budgets", "debts"}
    assert result["generated_data"] == {"expenses": 30, "income": 2, "budgets": 14, "debts": 1}
    incomes = await get_user_incomes(user)
    expenses = await get_user_expenses(user)
    budgets = await get_user_budgets(user)
    debts = await get_user_debts(user)
    assert len(incomes) == 2
    assert len(expenses) == 30
    assert len(budgets) == 14
    assert len(debts) == 1
    assert incomes[-1]["date"].startswith(month)
    assert all(record["user_id"] == user["_id"] for record in incomes + expenses + budgets + debts)
    assert all(record["sample_data"] == "generated" for record in incomes + expenses + budgets + debts)


@pytest.mark.asyncio
async def test_repeated_generation_reuses_sample_ids_without_adding_duplicates(isolated_finance_files):
    user = {"_id": "synthetic-user-1", "email": "one@example.test"}
    first = await generate_sample_data(user, months=3)
    first_ids = {
        key: [record["_id"] for record in finance_service.load_data(getattr(finance_service, filename))[user["email"]]]
        for key, filename in {
            "expenses": "EXPENSES_FILE",
            "income": "INCOMES_FILE",
            "budgets": "BUDGETS_FILE",
            "debts": "DEBTS_FILE",
        }.items()
    }

    second = await generate_sample_data(user, months=3)

    assert all(count == 0 for count in second["generated_data"].values())
    assert second["existing_data"] == first["generated_data"]
    second_ids = {
        key: [record["_id"] for record in finance_service.load_data(getattr(finance_service, filename))[user["email"]]]
        for key, filename in {
            "expenses": "EXPENSES_FILE",
            "income": "INCOMES_FILE",
            "budgets": "BUDGETS_FILE",
            "debts": "DEBTS_FILE",
        }.items()
    }
    assert second_ids == first_ids


@pytest.mark.asyncio
async def test_real_records_are_preserved_and_existing_monthly_budget_is_not_replaced(isolated_finance_files):
    user = {"_id": "synthetic-user-1", "email": "one@example.test"}
    current_month = datetime.now().strftime("%Y-%m")
    real_income = {"_id": "real-income", "amount": 1234, "source": "Work", "date": f"{current_month}-04", "user_id": user["_id"]}
    real_expense = {"_id": "real-expense", "amount": 77, "category": "Food", "date": f"{current_month}-05", "description": "Actual purchase", "user_id": user["_id"]}
    real_budget = {"_id": "real-budget", "category": "Housing", "limit": 999, "month": current_month, "user_id": user["_id"]}
    real_debt = {"_id": "real-debt", "amount": 4321, "creditor": "Actual lender", "user_id": user["_id"]}
    _write_records(finance_service.INCOMES_FILE, user["email"], [real_income])
    _write_records(finance_service.EXPENSES_FILE, user["email"], [real_expense])
    _write_records(finance_service.BUDGETS_FILE, user["email"], [real_budget])
    _write_records(finance_service.DEBTS_FILE, user["email"], [real_debt])

    result = await generate_sample_data(user, months=1)

    assert real_income in await get_user_incomes(user)
    assert real_expense in await get_user_expenses(user)
    assert real_debt in await get_user_debts(user)
    budgets = await get_user_budgets(user)
    assert real_budget in budgets
    assert sum(budget.get("category") == "Housing" and budget.get("month") == current_month for budget in budgets) == 1
    assert result["skipped_data"]["budgets"] == 1


@pytest.mark.asyncio
async def test_sample_records_are_isolated_by_authenticated_user(isolated_finance_files):
    user_one = {"_id": "synthetic-user-1", "email": "one@example.test"}
    user_two = {"_id": "synthetic-user-2", "email": "two@example.test"}

    await generate_sample_data(user_one, months=1)
    await generate_sample_data(user_two, months=1)

    one_income = await get_user_incomes(user_one)
    two_income = await get_user_incomes(user_two)
    assert len(one_income) == len(two_income) == 1
    assert one_income[0]["_id"] != two_income[0]["_id"]
    assert one_income[0]["user_id"] == user_one["_id"]
    assert two_income[0]["user_id"] == user_two["_id"]


@pytest.mark.asyncio
async def test_invalid_month_count_is_rejected(isolated_finance_files):
    with pytest.raises(HTTPException) as raised:
        await generate_sample_data({"_id": "synthetic-user", "email": "one@example.test"}, months=0)
    assert raised.value.status_code == 422


def test_sample_endpoint_requires_authenticated_user_dependency():
    route = next(
        route for route in finance_api.router.routes
        if isinstance(route, APIRoute) and route.path == "/generate-sample-data"
    )
    assert any(dependency.call is get_current_user for dependency in route.dependant.dependencies)
    assert oauth2_scheme.auto_error is True


@pytest.mark.asyncio
async def test_invalid_auth_token_is_rejected_by_endpoint_dependency():
    with pytest.raises(HTTPException) as raised:
        await get_current_user(token="invalid-token")
    assert raised.value.status_code == 401


@pytest.mark.asyncio
async def test_sample_endpoint_does_not_call_legacy_mongo_generator(isolated_finance_files, monkeypatch):
    user = {"_id": "synthetic-user-1", "email": "one@example.test"}
    calls = []

    class ForbiddenLegacyGenerator:
        async def generate_sample_data(self, *_args, **_kwargs):
            calls.append("mongo")
            raise AssertionError("legacy Mongo sample generation was used")

    monkeypatch.setattr(finance_api, "data_handler", ForbiddenLegacyGenerator(), raising=False)
    result = await finance_api.generate_sample_data(1, user)

    assert result["success"] is True
    assert calls == []


@pytest.mark.asyncio
async def test_sample_id_conflict_is_rejected_without_overwriting_or_partial_writes(isolated_finance_files):
    user = {"_id": "synthetic-user-1", "email": "one@example.test"}
    current_month = datetime.now().strftime("%Y-%m")
    colliding_id = _sample_record_id(user["_id"], "debt", "credit-card")
    real_record = {"_id": colliding_id, "amount": 20, "creditor": "Actual lender"}
    _write_records(finance_service.DEBTS_FILE, user["email"], [real_record])

    with pytest.raises(HTTPException) as raised:
        await generate_sample_data(user, months=1)

    assert raised.value.status_code == 409
    assert finance_service.load_data(finance_service.INCOMES_FILE) == {}
    assert finance_service.load_data(finance_service.EXPENSES_FILE) == {}
    assert finance_service.load_data(finance_service.BUDGETS_FILE) == {}
    assert finance_service.load_data(finance_service.DEBTS_FILE)[user["email"]] == [real_record]
