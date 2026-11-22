"""Authenticated export tests using only temporary synthetic finance records."""
import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

from app.core.app import create_app
from app.services import finance_service
from app.utils.auth import get_current_user


USER = {"_id": "synthetic-user-id", "email": "owner@example.test"}
OTHER_KEY = "other@example.test"


def _install_export_files(tmp_path, monkeypatch, *, empty=False):
    paths = {}
    names = {
        "income": "INCOMES_FILE",
        "expenses": "EXPENSES_FILE",
        "budgets": "BUDGETS_FILE",
        "debts": "DEBTS_FILE",
    }
    owner_records = {
        "income": [{
            "_id": "income-1", "amount": 123.456789, "source": "Consulting – 東京",
            "date": "2025-02-03T10:11:12Z", "created_at": "2025-02-03T10:11:12Z",
            "user_id": "synthetic-user-id", "password": "must-not-export",
            "reset_token": "must-not-export", "access_token": "must-not-export",
        }],
        "expenses": [{
            "_id": "expense-1", "amount": 45.678901, "category": "Café",
            "description": 'Lunch, "special" ☕', "date": "2025-02-04",
            "classification_confidence": 0.987654, "auto_classified": True,
            "user_id": "synthetic-user-id", "password_hash": "must-not-export",
        }],
        "budgets": [{
            "_id": "budget-1", "category": "Groceries", "limit": 250.125,
            "month": "2025-02", "user_id": "synthetic-user-id", "verification_token": "must-not-export",
        }],
        "debts": [{
            "_id": "debt-1", "amount": 1000.75, "creditor": "Crédit Union",
            "interest_rate": 0.12345678, "monthly_payment": 90.55,
            "date": "2025-02-05", "due_date": "2025-03-05", "description": "Loan – 東京",
            "is_paid_off": False, "user_id": "synthetic-user-id", "refresh_token": "must-not-export",
        }],
    }
    for entity, constant in names.items():
        path = tmp_path / f"{entity}.json"
        records = [] if empty else owner_records[entity]
        path.write_text(json.dumps({USER["email"]: records, OTHER_KEY: [{"_id": "other-user-record"}]}), encoding="utf-8")
        paths[entity] = path
        monkeypatch.setattr(finance_service, constant, str(path))
    return paths


def _authenticated_client(monkeypatch):
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: USER
    return TestClient(app)


@pytest.mark.parametrize("format_name", ["json", "csv"])
def test_export_formats_include_only_user_allowlisted_records_and_download_headers(
    format_name, tmp_path, monkeypatch
):
    _install_export_files(tmp_path, monkeypatch)
    client = _authenticated_client(monkeypatch)

    response = client.get(f"/finance/export/{format_name}")

    assert response.status_code == 200
    expected_content_type = "application/json" if format_name == "json" else "text/csv"
    assert response.headers["content-type"].startswith(expected_content_type)
    assert response.headers["content-disposition"] == f'attachment; filename="financial-data.{format_name}"'
    body = response.content.decode("utf-8")
    assert "must-not-export" not in body
    assert "other-user-record" not in body
    assert "synthetic-user-id" not in body

    if format_name == "json":
        data = response.json()
        assert {key: len(value) for key, value in data.items()} == {
            "income": 1, "expenses": 1, "budgets": 1, "debts": 1,
        }
        assert data["income"][0]["amount"] == 123.456789
        assert data["income"][0]["date"] == "2025-02-03T10:11:12Z"
        assert data["expenses"][0]["description"] == 'Lunch, "special" ☕'
        assert data["budgets"][0]["limit"] == 250.125
        assert data["debts"][0]["interest_rate"] == 0.12345678
        assert data["debts"][0]["due_date"] == "2025-03-05"
    else:
        reader = csv.DictReader(io.StringIO(body, newline=""))
        assert reader.fieldnames == [
            "record_type", "_id", "amount", "source", "category", "description", "date",
            "limit", "month", "creditor", "interest_rate", "monthly_payment", "due_date",
            "is_paid_off", "classification_confidence", "auto_classified", "created_at", "updated_at",
        ]
        records = list(reader)
        by_type = {record["record_type"]: record for record in records}
        assert set(by_type) == {"income", "expenses", "budgets", "debts"}
        assert by_type["income"]["amount"] == "123.456789"
        assert by_type["income"]["date"] == "2025-02-03T10:11:12Z"
        assert by_type["expenses"]["description"] == 'Lunch, "special" ☕'
        assert by_type["budgets"]["limit"] == "250.125"
        assert by_type["debts"]["interest_rate"] == "0.12345678"
        assert by_type["debts"]["due_date"] == "2025-03-05"


@pytest.mark.parametrize("format_name", ["json", "csv"])
def test_empty_export_is_valid(format_name, tmp_path, monkeypatch):
    _install_export_files(tmp_path, monkeypatch, empty=True)
    response = _authenticated_client(monkeypatch).get(f"/finance/export/{format_name}")

    assert response.status_code == 200
    if format_name == "json":
        assert response.json() == {"income": [], "expenses": [], "budgets": [], "debts": []}
    else:
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8"), newline="")))
        assert rows == []
        assert response.content.startswith(b"record_type,_id,amount")


def test_export_requires_authentication():
    app = create_app()
    response = TestClient(app).get("/finance/export/json")

    assert response.status_code == 401


def test_csv_text_cells_are_safe_to_open_in_spreadsheet_software():
    from app.api.finance import _export_csv

    response = _export_csv({"expenses": [{"_id": "=1+1", "description": "  @SUM(A1:A2)", "amount": 12.34}]})
    row = next(csv.DictReader(io.StringIO(response, newline="")))

    assert row["_id"] == "'=1+1"
    assert row["description"] == "'  @SUM(A1:A2)"
    assert row["amount"] == "12.34"
