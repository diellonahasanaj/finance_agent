"""Synthetic tests for validated imports into isolated canonical JSON files."""
import asyncio
import csv
import io
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.core.app import create_app
from app.schemas.finance import IncomeCreate
from app.services import finance_service
from app.services import financial_import_service as imports
from app.utils.auth import get_current_user


USER = {"_id": "synthetic-owner-id", "email": "owner@example.test"}
OTHER_EMAIL = "other@example.test"


def _install_files(tmp_path, monkeypatch):
    names = {
        "INCOMES_FILE": "incomes.json",
        "EXPENSES_FILE": "expenses.json",
        "BUDGETS_FILE": "budgets.json",
        "DEBTS_FILE": "debts.json",
    }
    paths = {}
    for constant, name in names.items():
        path = tmp_path / name
        paths[constant] = path
        monkeypatch.setattr(finance_service, constant, str(path))
    return paths


def _client(monkeypatch, user=USER):
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


@pytest.mark.parametrize(
    ("entity", "headers", "row", "record_check"),
    [
        ("income", "amount,source,date\n", "1250.75,Consulting,2025-04-03\n", {"amount": 1250.75, "source": "Consulting"}),
        ("expenses", "amount,category,description,date\n", '23.45,Café,"Lunch, \"special\" ☕",2025-04-04\n', {"amount": 23.45, "category": "Café", "description": 'Lunch, "special" ☕'}),
        ("budgets", "category,limit,month\n", "Groceries,400.25,2025-04\n", {"limit": 400.25, "category": "Groceries"}),
        ("debts", "amount,creditor,minimum_payment,date\n", "1200.50,Crédit Union,75.25,2025-04-05\n", {"amount": 1200.5, "monthly_payment": 75.25}),
    ],
)
def test_csv_imports_all_entities_into_canonical_files(
    entity, headers, row, record_check, tmp_path, monkeypatch
):
    paths = _install_files(tmp_path, monkeypatch)
    csv_content = headers + row
    if entity == "expenses":
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["amount", "category", "description", "date"])
        writer.writerow([23.45, "Café", 'Lunch, "special" ☕', "2025-04-04"])
        csv_content = output.getvalue()
    response = _client(monkeypatch).post(
        f"/finance/import/csv?data_type={entity}",
        files={"file": ("records.csv", csv_content.encode("utf-8-sig"), "text/csv")},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["success"] is True
    assert result["imported_count"] == 1
    assert result["duplicate_count"] == 0
    assert result["errors"] == []
    constant = {"income": "INCOMES_FILE", "expenses": "EXPENSES_FILE", "budgets": "BUDGETS_FILE", "debts": "DEBTS_FILE"}[entity]
    data = json.loads(paths[constant].read_text(encoding="utf-8"))
    assert len(data[USER["email"]]) == 1
    imported = data[USER["email"]][0]
    for field, expected in record_check.items():
        assert imported[field] == expected
    assert imported["user_id"] == USER["_id"]


@pytest.mark.parametrize(
    ("entity", "record"),
    [
        ("income", {"amount": 12.34, "source": "Salary", "date": "2025-01-02"}),
        ("expenses", {"amount": 12.34, "category": "Food", "description": "Lunch", "date": "2025-01-02"}),
        ("budgets", {"category": "Food", "limit": 200, "month": "2025-01"}),
        ("debts", {"amount": 500, "creditor": "Bank", "monthly_payment": 25, "date": "2025-01-02"}),
    ],
)
def test_json_imports_all_entities(entity, record, tmp_path, monkeypatch):
    _install_files(tmp_path, monkeypatch)
    response = _client(monkeypatch).post(
        f"/finance/import/json?data_type={entity}",
        files={"file": ("records.json", json.dumps([record]).encode(), "application/json")},
    )
    assert response.status_code == 200
    assert response.json()["imported_count"] == 1
    assert response.json()["success"] is True


def test_grouped_json_export_shape_round_trips_selected_entity(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    grouped = {
        "income": [{"_id": "income-export-id", "amount": 10.25, "source": "Job", "date": "2025-01-01"}],
        "expenses": [{"_id": "expense-export-id", "amount": 5.25, "category": "Food", "date": "2025-01-02"}],
        "budgets": [{"_id": "budget-export-id", "category": "Food", "limit": 100, "month": "2025-01"}],
        "debts": [{"_id": "debt-export-id", "amount": 300, "monthly_payment": 20}],
    }

    for entity, record in grouped.items():
        response = _client(monkeypatch).post(
            f"/finance/import/json?data_type={entity}",
            files={"file": ("export.json", json.dumps(grouped).encode(), "application/json")},
        )
        assert response.status_code == 200
        constant = {"income": "INCOMES_FILE", "expenses": "EXPENSES_FILE", "budgets": "BUDGETS_FILE", "debts": "DEBTS_FILE"}[entity]
        stored = json.loads(paths[constant].read_text(encoding="utf-8"))[USER["email"]]
        assert stored[0]["_id"] == record[0]["_id"]


def test_json_import_enforces_owner_and_rejects_ownership_or_sensitive_fields(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    body = [{"amount": 4, "date": "2025-01-01", "user_id": "attacker", "email": OTHER_EMAIL}]
    response = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps(body).encode(), "application/json")},
    )
    assert response.status_code == 422
    assert response.json()["imported_count"] == 0
    assert not paths["INCOMES_FILE"].exists()

    response = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps([{"amount": 4, "date": "2025-01-01", "password": "x"}]).encode(), "application/json")},
    )
    assert response.status_code == 422
    assert "password" not in response.text


def test_import_isolated_to_owner_and_existing_other_user_id_does_not_conflict(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    paths["INCOMES_FILE"].write_text(json.dumps({OTHER_EMAIL: [{"_id": "same-id", "amount": 99}]}), encoding="utf-8")
    response = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps([{"_id": "same-id", "amount": 4, "date": "2025-01-01"}]).encode(), "application/json")},
    )
    assert response.status_code == 200
    data = json.loads(paths["INCOMES_FILE"].read_text(encoding="utf-8"))
    assert data[USER["email"]][0]["user_id"] == USER["_id"]
    assert data[OTHER_EMAIL] == [{"_id": "same-id", "amount": 99}]


def test_imported_records_are_visible_through_existing_crud_reader(tmp_path, monkeypatch):
    _install_files(tmp_path, monkeypatch)
    result = imports.import_json(USER, json.dumps([{"amount": 45.50, "date": "2025-02-03"}]), "income")
    records = asyncio.run(finance_service.get_user_incomes(USER))
    assert result["imported_count"] == 1
    assert records[0]["amount"] == 45.5


def test_json_single_record_form_remains_supported(tmp_path, monkeypatch):
    _install_files(tmp_path, monkeypatch)
    response = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("record.json", b'{"amount":12,"date":"2025-01-02"}', "application/json")},
    )
    assert response.status_code == 200
    assert response.json()["imported_count"] == 1


@pytest.mark.parametrize(
    "body",
    [
        [{"amount": -1, "date": "2025-01-01"}],
        [{"amount": "NaN", "date": "2025-01-01"}],
        [{"amount": 1, "date": "not-a-date"}],
        [{"amount": True, "date": "2025-01-01"}],
    ],
)
def test_invalid_json_record_rejects_entire_batch_without_partial_write(body, tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    response = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps([{"amount": 5, "date": "2025-01-01"}, *body]).encode(), "application/json")},
    )
    assert response.status_code == 422
    assert response.json()["success"] is False
    assert response.json()["imported_count"] == 0
    assert response.json()["errors"]
    assert not paths["INCOMES_FILE"].exists()


@pytest.mark.parametrize(
    ("entity", "body"),
    [
        ("not-an-entity", "amount,date\n1,2025-01-01\n"),
        ("income", "amount,date,unexpected\n1,2025-01-01,x\n"),
        ("income", "amount,date\n1,not-a-date\n"),
        ("debts", "amount,monthly_payment,minimum_payment\n100,20,30\n"),
        ("income", "amount,date\n1,2025-01-01,extra\n"),
    ],
)
def test_csv_validation_errors_do_not_write(entity, body, tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    response = _client(monkeypatch).post(
        f"/finance/import/csv?data_type={entity}",
        files={"file": ("records.csv", body.encode(), "text/csv")},
    )
    assert response.status_code in {409, 413, 422}
    assert response.json()["success"] is False
    assert response.json()["imported_count"] == 0
    assert not any(path.exists() for path in paths.values())


def test_duplicate_ids_in_file_and_existing_identical_ids_are_counted(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    record = {"_id": "same-id", "amount": 3.25, "source": "Gift", "date": "2025-01-01"}
    client = _client(monkeypatch)
    first = client.post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps([record, record]).encode(), "application/json")},
    )
    assert first.status_code == 200
    assert first.json()["imported_count"] == 1
    assert first.json()["duplicate_count"] == 1
    second = client.post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps([record]).encode(), "application/json")},
    )
    assert second.status_code == 200
    assert second.json()["imported_count"] == 0
    assert second.json()["duplicate_count"] == 1
    assert len(json.loads(paths["INCOMES_FILE"].read_text())[USER["email"]]) == 1


def test_conflicting_ids_in_file_or_storage_reject_without_overwrite(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    client = _client(monkeypatch)
    first = {"_id": "id-1", "amount": 3, "date": "2025-01-01"}
    changed = {"_id": "id-1", "amount": 4, "date": "2025-01-01"}
    within_file = client.post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps([first, changed]).encode(), "application/json")},
    )
    assert within_file.status_code == 409
    assert not paths["INCOMES_FILE"].exists()

    imports.import_json(USER, json.dumps([first]), "income")
    before = paths["INCOMES_FILE"].read_text(encoding="utf-8")
    existing_conflict = client.post(
        "/finance/import/json?data_type=income",
        files={"file": ("records.json", json.dumps([changed]).encode(), "application/json")},
    )
    assert existing_conflict.status_code == 409
    assert paths["INCOMES_FILE"].read_text(encoding="utf-8") == before


def test_upload_encoding_empty_and_json_structure_errors(tmp_path, monkeypatch):
    _install_files(tmp_path, monkeypatch)
    client = _client(monkeypatch)
    bad_encoding = client.post(
        "/finance/import/csv?data_type=income",
        files={"file": ("x.csv", b"\xff\xfe", "text/csv")},
    )
    assert bad_encoding.status_code == 400
    malformed = client.post(
        "/finance/import/json?data_type=income",
        files={"file": ("x.json", b"{bad", "application/json")},
    )
    assert malformed.status_code == 400
    empty = client.post(
        "/finance/import/json?data_type=income",
        files={"file": ("x.json", b"[]", "application/json")},
    )
    assert empty.status_code == 422


def test_csv_validation_failure_after_valid_row_is_all_or_nothing(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    content = b"amount,source,date\n5,Salary,2025-01-01\n-2,Other,2025-01-02\n"
    response = _client(monkeypatch).post(
        "/finance/import/csv?data_type=income",
        files={"file": ("records.csv", content, "text/csv")},
    )
    assert response.status_code == 422
    assert response.json()["imported_count"] == 0
    assert not paths["INCOMES_FILE"].exists()


def test_financial_value_precision_is_rejected_instead_of_rounded(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    response = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("record.json", b'[{"amount":0.123456789012345678,"date":"2025-01-01"}]', "application/json")},
    )
    assert response.status_code == 422
    assert "precision" in response.json()["errors"][0]["message"]
    assert not paths["INCOMES_FILE"].exists()


def test_upload_record_and_json_depth_limits(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    monkeypatch.setattr(imports.settings, "FINANCIAL_IMPORT_MAX_BYTES", 20)
    too_large = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("x.json", b" " * 21, "application/json")},
    )
    assert too_large.status_code == 413
    assert not paths["INCOMES_FILE"].exists()

    monkeypatch.setattr(imports.settings, "FINANCIAL_IMPORT_MAX_BYTES", 5 * 1024 * 1024)
    monkeypatch.setattr(imports.settings, "FINANCIAL_IMPORT_MAX_RECORDS", 1)
    too_many = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("x.json", b'[{"amount":1,"date":"2025-01-01"},{"amount":2,"date":"2025-01-02"}]', "application/json")},
    )
    assert too_many.status_code == 413
    too_many_csv = _client(monkeypatch).post(
        "/finance/import/csv?data_type=income",
        files={"file": ("x.csv", b"amount,date\n1,2025-01-01\n2,2025-01-02\n", "text/csv")},
    )
    assert too_many_csv.status_code == 413
    monkeypatch.setattr(imports.settings, "FINANCIAL_IMPORT_MAX_RECORDS", 5000)

    monkeypatch.setattr(imports.settings, "FINANCIAL_IMPORT_MAX_JSON_DEPTH", 2)
    too_deep = _client(monkeypatch).post(
        "/finance/import/json?data_type=income",
        files={"file": ("x.json", b'[[[1]]]', "application/json")},
    )
    assert too_deep.status_code == 413
    assert not paths["INCOMES_FILE"].exists()


def test_concurrent_import_and_crud_create_do_not_lose_updates(tmp_path, monkeypatch):
    paths = _install_files(tmp_path, monkeypatch)
    import_content = json.dumps([{"_id": "imported-id", "amount": 7, "date": "2025-02-01"}])

    def run_import():
        return imports.import_json(USER, import_content, "income")

    def run_crud():
        return asyncio.run(finance_service.add_income(
            USER, IncomeCreate(amount=8, source="Job", date="2025-02-02")
        ))

    with ThreadPoolExecutor(max_workers=2) as executor:
        imported = executor.submit(run_import)
        created = executor.submit(run_crud)
        assert imported.result()["imported_count"] == 1
        assert created.result()["amount"] == 8

    stored = json.loads(paths["INCOMES_FILE"].read_text(encoding="utf-8"))[USER["email"]]
    assert len(stored) == 2
    assert {record["amount"] for record in stored} == {7.0, 8.0}


def test_import_endpoints_require_authentication():
    client = TestClient(create_app())
    response = client.post(
        "/finance/import/json?data_type=income",
        files={"file": ("x.json", b'[{"amount":1,"date":"2025-01-01"}]', "application/json")},
    )
    assert response.status_code == 401
