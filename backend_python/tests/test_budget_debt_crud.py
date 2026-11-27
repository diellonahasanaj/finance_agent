"""Budget and debt API tests against isolated synthetic JSON storage."""
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.core.app import create_app
from app.services import finance_service
from app.utils.auth import get_current_user


OWNER = {"_id": "budget-debt-owner", "email": "owner@example.test"}
OTHER = {"_id": "budget-debt-other", "email": "other@example.test"}


@pytest.fixture
def finance_client(tmp_path, monkeypatch):
    paths = {}
    for setting, name in (
        ("BUDGETS_FILE", "budgets.json"),
        ("DEBTS_FILE", "debts.json"),
    ):
        path = tmp_path / name
        path.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(finance_service, setting, str(path))
        paths[setting] = path

    app = create_app()
    current_user = {"user": OWNER}
    app.dependency_overrides[get_current_user] = lambda: current_user["user"]
    with TestClient(app) as client:
        yield client, paths, current_user
    app.dependency_overrides.clear()


def test_budget_create_upsert_list_delete_and_isolation(finance_client):
    client, paths, current_user = finance_client
    created = client.post("/finance/budget", json={"category": "Food", "limit": 300, "month": "2026-05"})
    assert created.status_code == 200
    first = created.json()
    record_id = first["_id"]
    listed = client.get("/finance/budget")
    assert listed.status_code == 200
    assert listed.json()[0]["_id"] == record_id

    updated = client.post("/finance/budget", json={"category": "Food", "limit": 275, "month": "2026-05"})
    assert updated.status_code == 200
    assert updated.json()["_id"] == record_id
    assert datetime.fromisoformat(updated.json()["created_at"]) == datetime.fromisoformat(first["created_at"])
    assert updated.json()["limit"] == 275
    rejected_update = client.post("/finance/budget", json={"category": "Food", "limit": 0, "month": "2026-05"})
    assert rejected_update.status_code == 422
    assert client.get("/finance/budget").json()[0]["limit"] == 275
    persisted = json.loads(paths["BUDGETS_FILE"].read_text(encoding="utf-8"))
    assert len(persisted[OWNER["email"]]) == 1
    assert persisted[OWNER["email"]][0]["limit"] == 275

    current_user["user"] = OTHER
    assert client.get("/finance/budget").json() == []
    assert client.delete(f"/finance/budget/{record_id}").status_code == 404
    other_budget = client.post("/finance/budget", json={"category": "Housing", "limit": 900, "month": "2026-05"}).json()

    current_user["user"] = OWNER
    assert client.delete(f"/finance/budget/{other_budget['_id']}").status_code == 404
    assert client.delete(f"/finance/budget/{record_id}").status_code == 200
    final = json.loads(paths["BUDGETS_FILE"].read_text(encoding="utf-8"))
    assert final[OWNER["email"]] == []
    assert final[OTHER["email"]][0]["_id"] == other_budget["_id"]


def test_budget_rejects_invalid_limit_and_month_without_mutating_storage(finance_client):
    client, paths, _ = finance_client
    for payload in (
        {"category": "Food", "limit": 0, "month": "2026-05"},
        {"category": "Food", "limit": -1, "month": "2026-05"},
        {"category": "   ", "limit": 10, "month": "2026-05"},
        {"category": "Food", "limit": 10, "month": "2026-13"},
    ):
        assert client.post("/finance/budget", json=payload).status_code == 422
    assert json.loads(paths["BUDGETS_FILE"].read_text(encoding="utf-8")) == {}


def test_debt_create_list_partial_update_delete_and_isolation(finance_client):
    client, paths, current_user = finance_client
    created = client.post("/finance/debt", json={
        "amount": 1200, "creditor": "Bank", "interest_rate": 4.5,
        "monthly_payment": 100, "due_date": "2026-06-15", "description": "Loan",
    })
    assert created.status_code == 200
    record = created.json()
    record_id = record["_id"]
    assert client.get("/finance/debt").json()[0]["_id"] == record_id

    rejected_update = client.put(f"/finance/debt/{record_id}", json={"amount": 0, "creditor": "Invalid"})
    assert rejected_update.status_code == 422
    null_amount_update = client.put(f"/finance/debt/{record_id}", json={"amount": None})
    assert null_amount_update.status_code == 422
    assert client.get("/finance/debt").json()[0]["creditor"] == "Bank"
    assert client.get("/finance/debt").json()[0]["amount"] == 1200

    updated = client.put(f"/finance/debt/{record_id}", json={"amount": 1100})
    assert updated.status_code == 200
    assert updated.json()["amount"] == 1100
    assert updated.json()["creditor"] == "Bank"
    assert updated.json()["due_date"] == "2026-06-15"
    persisted = json.loads(paths["DEBTS_FILE"].read_text(encoding="utf-8"))
    assert persisted[OWNER["email"]][0]["description"] == "Loan"

    cleared = client.put(f"/finance/debt/{record_id}", json={"due_date": None})
    assert cleared.status_code == 200
    assert cleared.json()["due_date"] is None

    current_user["user"] = OTHER
    assert client.get("/finance/debt").json() == []
    assert client.put(f"/finance/debt/{record_id}", json={"amount": 10}).status_code == 404
    assert client.delete(f"/finance/debt/{record_id}").status_code == 404

    current_user["user"] = OWNER
    deleted = client.delete(f"/finance/debt/{record_id}")
    assert deleted.status_code == 200
    persisted = json.loads(paths["DEBTS_FILE"].read_text(encoding="utf-8"))
    assert persisted[OWNER["email"]] == []


def test_debt_accepts_empty_optional_dates_as_null_and_rejects_invalid_values(finance_client):
    client, paths, _ = finance_client
    created = client.post("/finance/debt", json={"amount": 500, "due_date": "", "date": ""})
    assert created.status_code == 200
    assert created.json()["due_date"] is None
    assert created.json()["date"] is None

    assert client.post("/finance/debt", json={"amount": 0, "due_date": "2026-06-15"}).status_code == 422
    assert client.post("/finance/debt", json={"amount": 20, "due_date": "2026-02-30"}).status_code == 422
    assert len(json.loads(paths["DEBTS_FILE"].read_text(encoding="utf-8"))[OWNER["email"]]) == 1


def test_financial_crud_routes_require_authentication():
    client = TestClient(create_app())
    for endpoint in ("/finance/income", "/finance/expense", "/finance/budget", "/finance/debt"):
        response = client.get(endpoint)
        assert response.status_code == 401
