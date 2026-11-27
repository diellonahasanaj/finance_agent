"""Synthetic tests for finance persistence operations and API deletion."""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.api import finance as finance_api
from app.schemas.finance import IncomeCreate, IncomeUpdate
from app.services import finance_service
from app.services.json_store import JSONStorageError


@pytest.mark.asyncio
async def test_concurrent_finance_service_creates_do_not_lose_records(tmp_path, monkeypatch):
    incomes_path = tmp_path / "incomes.json"
    monkeypatch.setattr(finance_service, "INCOMES_FILE", str(incomes_path))
    user = {"_id": "synthetic-user", "email": "user@example.test"}

    def create(index):
        return asyncio.run(
            finance_service.add_income(
                user,
                IncomeCreate(amount=index + 1, source="Test", date="2025-01-01"),
            )
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        created = list(pool.map(create, range(40)))

    stored = json.loads(incomes_path.read_text(encoding="utf-8"))[user["email"]]
    assert len(created) == len(stored) == 40
    assert {record["_id"] for record in stored} == {record["_id"] for record in created}


@pytest.mark.asyncio
async def test_income_update_and_delete_remain_user_scoped(tmp_path, monkeypatch):
    path = tmp_path / "incomes.json"
    monkeypatch.setattr(finance_service, "INCOMES_FILE", str(path))
    user_a = {"_id": "user-a", "email": "a@example.test"}
    user_b = {"_id": "user-b", "email": "b@example.test"}
    finance_service.save_data(str(path), {
        user_a["email"]: [],
        user_b["email"]: [{"_id": "record-b", "amount": 25, "source": "Test", "date": "2025-01-01"}],
    })

    assert await finance_service.update_income(user_a, "record-b", IncomeUpdate(amount=99)) is None
    assert await finance_service.delete_income(user_a, "record-b") is False
    updated = await finance_service.update_income(user_b, "record-b", IncomeUpdate(amount=30))
    assert updated["_id"] == "record-b"
    assert updated["amount"] == 30
    assert "updated_at" in updated
    assert await finance_service.delete_income(user_b, "record-b") is True
    assert json.loads(path.read_text(encoding="utf-8")) == {
        user_a["email"]: [], user_b["email"]: []
    }


@pytest.mark.asyncio
async def test_delete_user_data_mutates_finance_files_atomically_and_preserves_other_users(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    user = {"_id": "synthetic-user", "email": "owner@example.test"}
    other_key = "other@example.test"
    files = {}
    for filename in ("INCOMES_FILE", "EXPENSES_FILE", "BUDGETS_FILE", "DEBTS_FILE"):
        path = tmp_path / filename.lower().replace("_file", ".json")
        path.write_text(json.dumps({
            user["email"]: [{"_id": f"owned-{filename}", "amount": 10}],
            other_key: [{"_id": f"other-{filename}", "amount": 20}],
        }), encoding="utf-8")
        files[filename] = path
        monkeypatch.setattr(finance_service, filename, str(path))

    recommendations_path = tmp_path / "recommendations.json"
    recommendations_path.write_text(json.dumps({
        user["email"]: [{"_id": "owned-rec"}],
        other_key: [{"_id": "other-rec"}],
    }), encoding="utf-8")
    real_mutate_json = finance_api.mutate_json

    def isolated_mutate(filename, mutator, default_factory=dict, **kwargs):
        path = Path(filename)
        if not path.is_absolute():
            path = tmp_path / path
        return real_mutate_json(path, mutator, default_factory, **kwargs)

    monkeypatch.setattr(finance_api, "mutate_json", isolated_mutate)

    response = await finance_api.delete_user_data(user=user)

    assert response["total_deleted"] == 5
    assert response["deleted_records"]["recommendations"] == 1
    for path in [*files.values(), recommendations_path]:
        stored = json.loads(path.read_text(encoding="utf-8"))
        assert stored[user["email"]] == []
        assert stored[other_key]


@pytest.mark.asyncio
async def test_delete_user_data_keeps_missing_file_behavior(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for filename in ("INCOMES_FILE", "EXPENSES_FILE", "BUDGETS_FILE", "DEBTS_FILE"):
        monkeypatch.setattr(finance_service, filename, str(tmp_path / filename.lower()))
    real_mutate_json = finance_api.mutate_json

    def isolated_mutate(filename, mutator, default_factory=dict, **kwargs):
        path = Path(filename)
        if not path.is_absolute():
            path = tmp_path / path
        return real_mutate_json(path, mutator, default_factory, **kwargs)

    monkeypatch.setattr(finance_api, "mutate_json", isolated_mutate)
    response = await finance_api.delete_user_data(user={"_id": "missing-user"})

    assert response["total_deleted"] == 0
    assert not (tmp_path / "recommendations.json").exists()
    for filename in ("INCOMES_FILE", "EXPENSES_FILE", "BUDGETS_FILE", "DEBTS_FILE"):
        path = tmp_path / filename.lower()
        assert json.loads(path.read_text(encoding="utf-8")) == {"missing-user": []}


@pytest.mark.asyncio
async def test_delete_user_data_does_not_overwrite_malformed_json(tmp_path, monkeypatch):
    first_path = tmp_path / "incomes.json"
    first_path.write_text("{malformed", encoding="utf-8")
    monkeypatch.setattr(finance_service, "INCOMES_FILE", str(first_path))
    for filename in ("EXPENSES_FILE", "BUDGETS_FILE", "DEBTS_FILE"):
        monkeypatch.setattr(finance_service, filename, str(tmp_path / filename.lower()))

    with pytest.raises(JSONStorageError, match="Invalid JSON"):
        await finance_api.delete_user_data(user={"_id": "synthetic-user"})
    assert first_path.read_text(encoding="utf-8") == "{malformed"
