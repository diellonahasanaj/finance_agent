"""CRUD and validation coverage using temporary synthetic JSON records."""
import json

import pytest
from fastapi.testclient import TestClient

from app.core.app import create_app
from app.services import finance_service
from app.utils.auth import get_current_user


USER = {"_id": "synthetic-owner", "email": "owner@example.test"}
OTHER_EMAIL = "other@example.test"


@pytest.fixture
def client_and_income_file(tmp_path, monkeypatch):
    income_file = tmp_path / "incomes.json"
    income_file.write_text(json.dumps({USER["email"]: [], OTHER_EMAIL: []}), encoding="utf-8")
    expense_file = tmp_path / "expenses.json"
    expense_file.write_text(json.dumps({USER["email"]: [], OTHER_EMAIL: []}), encoding="utf-8")
    monkeypatch.setattr(finance_service, "INCOMES_FILE", str(income_file))
    monkeypatch.setattr(finance_service, "EXPENSES_FILE", str(expense_file))
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: USER
    with TestClient(app) as client:
        yield client, income_file, expense_file, app
    app.dependency_overrides.clear()


def test_income_api_create_list_update_delete_persist_and_isolate_owners(client_and_income_file):
    client, income_file, _, app = client_and_income_file
    created = client.post("/finance/income", json={"amount": 125.5, "date": "2026-04-10", "source": None})
    assert created.status_code == 200
    record = created.json()
    assert record["source"] is None
    record_id = record["_id"]
    persisted = json.loads(income_file.read_text(encoding="utf-8"))
    assert persisted[USER["email"]][0]["_id"] == record_id

    listed = client.get("/finance/income")
    assert listed.status_code == 200
    assert [item["_id"] for item in listed.json()] == [record_id]

    updated = client.put(f"/finance/income/{record_id}", json={"amount": 200, "date": "2026-04-11", "source": None})
    assert updated.status_code == 200
    assert updated.json()["amount"] == 200
    # Null source is treated as unchanged by the service and remains null.
    assert updated.json()["source"] is None
    assert json.loads(income_file.read_text(encoding="utf-8"))[USER["email"]][0]["amount"] == 200

    # The same record ID cannot be modified or deleted under another user's storage key.
    app.dependency_overrides[get_current_user] = lambda: {"_id": "synthetic-other", "email": OTHER_EMAIL}
    assert client.put(f"/finance/income/{record_id}", json={"amount": 99}).status_code == 404
    assert client.delete(f"/finance/income/{record_id}").status_code == 404
    app.dependency_overrides[get_current_user] = lambda: USER
    assert json.loads(income_file.read_text(encoding="utf-8"))[OTHER_EMAIL] == []

    deleted = client.delete(f"/finance/income/{record_id}")
    assert deleted.status_code == 200
    persisted = json.loads(income_file.read_text(encoding="utf-8"))
    assert persisted[USER["email"]] == []
    assert persisted[OTHER_EMAIL] == []


@pytest.mark.parametrize("amount", [0, -1, "NaN", "Infinity", True])
def test_income_api_rejects_invalid_amounts_without_persisting(client_and_income_file, amount):
    client, income_file, _, _ = client_and_income_file
    response = client.post("/finance/income", json={"amount": amount, "date": "2026-04-10"})
    assert response.status_code == 422
    assert json.loads(income_file.read_text(encoding="utf-8"))[USER["email"]] == []


@pytest.mark.parametrize("date", ["2026-02-30", "2026-13-01", "04/10/2026"])
def test_income_api_rejects_invalid_dates(client_and_income_file, date):
    client, income_file, _, _ = client_and_income_file
    response = client.post("/finance/income", json={"amount": 10, "date": date})
    assert response.status_code == 422
    assert json.loads(income_file.read_text(encoding="utf-8"))[USER["email"]] == []


def test_expense_transaction_api_create_list_edit_delete(client_and_income_file):
    client, _, expense_file, _ = client_and_income_file
    created = client.post("/finance/expense", json={
        "amount": 19.25, "date": "2026-04-12", "category": "Food", "description": "Lunch"
    })
    assert created.status_code == 200
    expense_id = created.json()["_id"]
    second = client.post("/finance/expense", json={
        "amount": 5, "date": "2026-04-11", "category": "Transport", "description": "Bus"
    })
    second_id = second.json()["_id"]
    listed = client.get("/finance/transactions", params={"type": "expense", "page": 1, "page_size": 1})
    assert listed.status_code == 200
    assert listed.json()["total"] == 2
    assert listed.json()["total_pages"] == 2
    filtered = client.get("/finance/transactions", params={"type": "expense", "search": "Lunch", "month": "2026-04"})
    assert [item["_id"] for item in filtered.json()["items"]] == [expense_id]

    updated = client.put(f"/finance/expense/{expense_id}", json={
        "amount": 21, "date": "2026-04-13", "category": "Food", "description": "Dinner"
    })
    assert updated.status_code == 200
    record = json.loads(expense_file.read_text(encoding="utf-8"))[USER["email"]][0]
    assert record["amount"] == 21
    assert record["description"] == "Dinner"

    deleted = client.delete(f"/finance/expense/{expense_id}")
    assert deleted.status_code == 200
    assert client.delete(f"/finance/expense/{second_id}").status_code == 200
    assert json.loads(expense_file.read_text(encoding="utf-8"))[USER["email"]] == []
