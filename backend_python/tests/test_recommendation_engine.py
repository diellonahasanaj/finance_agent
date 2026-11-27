"""Tests for rule-based financial recommendation engine."""
import pytest
from app.services.recommendation_engine_v2 import financial_recommendation_engine


@pytest.mark.asyncio
async def test_budget_exceeded_recommendation():
    financial_data = {
        "totalIncome": 3000,
        "totalExpenses": 2500,
        "categoryBreakdown": {"Food": 600},
    }
    budget_data = {"Food": 500}

    recommendations = await financial_recommendation_engine.generate_recommendations(
        "test_user", financial_data, budget_data
    )

    budget_recs = [r for r in recommendations if "Budget" in r["title"]]
    assert len(budget_recs) >= 1
    assert budget_recs[0]["explanation"]
    assert budget_recs[0]["action_steps"]


@pytest.mark.asyncio
async def test_deficit_warning():
    financial_data = {
        "totalIncome": 2000,
        "totalExpenses": 2500,
        "categoryBreakdown": {"Food": 800},
    }
    budget_data = {}

    recommendations = await financial_recommendation_engine.generate_recommendations(
        "test_user", financial_data, budget_data
    )

    deficit_recs = [r for r in recommendations if "Exceed Income" in r["title"]]
    assert len(deficit_recs) == 1
    assert deficit_recs[0]["priority"] == "high"


@pytest.mark.asyncio
async def test_savings_recommendation():
    financial_data = {
        "totalIncome": 4000,
        "totalExpenses": 3800,
        "categoryBreakdown": {"Food": 500},
    }
    budget_data = {}

    recommendations = await financial_recommendation_engine.generate_recommendations(
        "test_user", financial_data, budget_data
    )

    savings_recs = [r for r in recommendations if r["type"] == "Savings"]
    assert len(savings_recs) >= 1


@pytest.mark.asyncio
async def test_zero_income_budget_overrun_is_reported_without_savings_advice():
    recommendations = await financial_recommendation_engine.generate_recommendations(
        "synthetic-user",
        {"totalIncome": 0, "totalExpenses": 700, "categoryBreakdown": {"Food": 700}},
        {"Food": 500},
    )

    titles = [item["title"] for item in recommendations]
    assert "Food Budget Exceeded" in titles
    assert "Critical: Expenses Exceed Income" in titles
    assert not any(item["type"] == "Savings" for item in recommendations)
    deficit = next(item for item in recommendations if item["id"] == "financial_deficit")
    assert "potential_savings" not in deficit
    assert len(recommendations) == len({item["id"] for item in recommendations})


@pytest.mark.asyncio
async def test_budget_specific_advice_replaces_duplicate_category_spending_advice():
    recommendations = await financial_recommendation_engine.generate_recommendations(
        "synthetic-user",
        {"totalIncome": 1000, "totalExpenses": 700, "categoryBreakdown": {"Food": 700}},
        {"Food": 500},
    )

    food_recommendations = [item for item in recommendations if item.get("category") == "Food"]
    assert [item["title"] for item in food_recommendations] == ["Food Budget Exceeded"]


def test_spending_guideline_is_labeled_as_an_application_rule_not_expert_advice():
    recommendations = financial_recommendation_engine._analyze_spending_patterns(
        {"Entertainment": 500}, total_income=1000
    )

    text = " ".join(
        [recommendations[0]["recommendation"], recommendations[0]["explanation"]]
    )
    assert "illustrative" in text
    assert "not a professional benchmark" in text
    assert "Financial experts recommend" not in text


def test_category_spending_threshold_is_labeled_as_illustrative():
    recommendations = financial_recommendation_engine._analyze_category_spending(
        {"Shopping": 200}, total_income=1000
    )

    shopping = next(item for item in recommendations if item["id"] == "high_shopping")
    assert "illustrative guideline" in shopping["recommendation"]
    assert "not a professional benchmark" in shopping["explanation"]
