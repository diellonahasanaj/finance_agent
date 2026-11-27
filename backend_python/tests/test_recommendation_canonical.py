"""Synthetic tests for recommendation generation from canonical JSON records."""
import json
from datetime import datetime

import pytest
from fastapi import HTTPException

from app.api import finance as finance_api
from app.api import recommendations as recommendations_api
from app.services import finance_service
from app.services.recommendation_engine_v2 import financial_recommendation_engine


@pytest.fixture
def canonical_files(tmp_path, monkeypatch):
    paths = {}
    for key, name in {
        "INCOMES_FILE": "incomes.json",
        "EXPENSES_FILE": "expenses.json",
        "BUDGETS_FILE": "budgets.json",
        "DEBTS_FILE": "debts.json",
    }.items():
        path = tmp_path / name
        path.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(finance_service, key, str(path))
        paths[key] = path
    return paths


def _store(path, entries):
    path.write_text(json.dumps(entries), encoding="utf-8")


@pytest.mark.asyncio
async def test_recommendation_route_uses_current_month_canonical_records_and_is_user_scoped(canonical_files):
    month = datetime.now().strftime("%Y-%m")
    user = {"_id": "synthetic-a", "email": "a@example.test"}
    other = "b@example.test"
    _store(canonical_files["INCOMES_FILE"], {
        user["email"]: [{"amount": 1000, "date": f"{month}-02"}],
        other: [{"amount": 50000, "date": f"{month}-02"}],
    })
    _store(canonical_files["EXPENSES_FILE"], {
        user["email"]: [
            {"amount": 250, "category": "Food", "date": f"{month}-03"},
            {"amount": 9000, "category": "Food", "date": "2020-01-03"},
        ],
        other: [{"amount": 45000, "category": "Housing", "date": f"{month}-03"}],
    })
    _store(canonical_files["BUDGETS_FILE"], {
        user["email"]: [{"category": "Food", "limit": 200, "month": month}],
        other: [{"category": "Housing", "limit": 1, "month": month}],
    })

    response = await recommendations_api.get_recommendations(user)

    assert response["status"] == "success"
    assert response["total_count"] == len(response["recommendations"])
    assert any(rec["title"] == "Food Budget Exceeded" for rec in response["recommendations"])
    assert all("Housing" not in rec.get("title", "") for rec in response["recommendations"])
    assert all(rec["type"] != "Budget Alert" or rec["category"] == "Food" for rec in response["recommendations"])


@pytest.mark.asyncio
async def test_finance_recommendation_route_uses_the_same_canonical_generation(canonical_files, monkeypatch):
    user = {"_id": "synthetic-a", "email": "a@example.test"}
    month = datetime.now().strftime("%Y-%m")
    _store(canonical_files["INCOMES_FILE"], {user["email"]: [{"amount": 1000, "date": f"{month}-01"}]})
    _store(canonical_files["EXPENSES_FILE"], {user["email"]: [{"amount": 250, "category": "Food", "date": f"{month}-02"}]})
    _store(canonical_files["BUDGETS_FILE"], {user["email"]: [{"category": "Food", "limit": 200, "month": month}]})

    expected = await financial_recommendation_engine.generate_for_user(user)
    response = await finance_api.get_recommendations(user)
    assert response["recommendations"] == expected


@pytest.mark.asyncio
async def test_empty_canonical_records_return_no_recommendations(canonical_files):
    user = {"_id": "synthetic-a", "email": "a@example.test"}
    response = await recommendations_api.get_recommendations(user)
    assert response["recommendations"] == []
    assert response["total_count"] == 0


@pytest.mark.asyncio
async def test_malformed_canonical_json_is_not_reported_as_empty_or_exposed(canonical_files):
    canonical_files["INCOMES_FILE"].write_text("{ malformed", encoding="utf-8")
    with pytest.raises(HTTPException) as raised:
        await recommendations_api.get_recommendations({"_id": "synthetic-a", "email": "a@example.test"})
    assert raised.value.status_code == 500
    assert raised.value.detail == "Unable to generate recommendations"
    assert "malformed" not in raised.value.detail


@pytest.mark.asyncio
async def test_recommendation_history_save_is_atomic_idempotent_and_preserves_other_records(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "recommendations.json"
    path.write_text(json.dumps({
        "owner@example.test": [{"_id": "old-record", "title": "Previously saved"}],
        "other@example.test": [{"_id": "other-user-record", "title": "Other user's record"}],
    }), encoding="utf-8")
    user = {"_id": "synthetic-a", "email": "owner@example.test"}
    recommendation = {
        "id": "budget_food_2026-11",
        "title": "Review Food budget",
        "recommendation": "Adjust planned spending.",
    }

    first = await recommendations_api.save_recommendation(recommendation, user)
    second = await recommendations_api.save_recommendation(recommendation, user)
    saved = json.loads(path.read_text(encoding="utf-8"))

    assert first["recommendation_id"] == second["recommendation_id"]
    assert second["message"] == "Recommendation already saved"
    assert len(saved[user["email"]]) == 2
    assert saved[user["email"]][0]["_id"] == "old-record"
    assert len(saved["other@example.test"]) == 1
    new_record = saved[user["email"]][1]
    assert new_record["user_id"] == user["_id"]
    assert new_record["id"] == recommendation["id"]


@pytest.mark.asyncio
async def test_user_generation_does_not_construct_or_call_mongodb(canonical_files, monkeypatch):
    def forbidden_mongo(*_args, **_kwargs):
        raise AssertionError("MongoDB client construction is forbidden in product recommendation generation")

    monkeypatch.setattr("motor.motor_asyncio.AsyncIOMotorClient", forbidden_mongo)
    user = {"_id": "synthetic-a", "email": "a@example.test"}
    result = await financial_recommendation_engine.generate_for_user(user)
    assert result == []
