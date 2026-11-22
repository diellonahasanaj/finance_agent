"""Deterministic financial calculation tests using synthetic records only."""
from datetime import datetime

import pytest

from app.services import finance_service
from app.services import financial_planning_service
from app.services.financial_planning_service import (
    DebtRepaymentPlanner,
    FinancialHealthAnalyzer,
    SavingsGoalPlanner,
)


def test_debt_payoff_zero_interest_and_exact_final_payment():
    plan = DebtRepaymentPlanner().calculate_payoff_plan(
        [{"amount": 1200, "interest_rate": 0, "minimum_payment": 100, "creditor": "Card"}],
        300,
    )

    assert plan["status"] == "success"
    assert plan["payoff_months"] == 4
    assert plan["total_interest"] == 0
    assert [month["total_payment"] for month in plan["schedule"]] == [300, 300, 300, 300]
    assert plan["schedule"][-1]["remaining_balance"] == 0


def test_debt_interest_and_minimum_then_extra_are_calculated_per_month():
    plan = DebtRepaymentPlanner().calculate_payoff_plan(
        [{"amount": 1200, "interest_rate": 12, "minimum_payment": 100, "creditor": "Card"}],
        200,
    )

    assert plan["schedule"][0]["total_interest"] == pytest.approx(12)
    assert plan["schedule"][0]["payments"][0]["payment"] == pytest.approx(200)
    assert plan["schedule"][0]["payments"][0]["interest"] == pytest.approx(12)
    assert plan["schedule"][0]["remaining_balance"] == pytest.approx(1012)
    assert plan["schedule"][1]["total_interest"] == pytest.approx(10.12)
    assert plan["schedule"][1]["remaining_balance"] == pytest.approx(822.12)
    assert all(item["remaining"] >= 0 for month in plan["schedule"] for item in month["payments"])


def test_paid_debt_gets_no_later_interest_or_payment():
    plan = DebtRepaymentPlanner().calculate_payoff_plan(
        [
            {"amount": 100, "interest_rate": 12, "minimum_payment": 50, "creditor": "Small"},
            {"amount": 1000, "interest_rate": 0, "minimum_payment": 50, "creditor": "Large"},
        ],
        250,
        "snowball",
    )

    assert plan["schedule"][0]["payments"][0]["debt"] == "Small"
    assert plan["schedule"][0]["remaining_balance"] == pytest.approx(851)
    assert all(payment["debt"] != "Small" for payment in plan["schedule"][1]["payments"])
    assert plan["schedule"][1]["total_interest"] == 0


def test_complete_debt_payoff_matches_hand_schedule_and_calendar_date(monkeypatch):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2024, 1, 31)

    monkeypatch.setattr(financial_planning_service, "datetime", FrozenDateTime)
    plan = DebtRepaymentPlanner().calculate_payoff_plan(
        [{"amount": 1200, "interest_rate": 12, "minimum_payment": 100, "creditor": "Card"}],
        400,
    )

    assert plan["payoff_months"] == 4
    assert plan["payoff_date"] == "2024-05"
    assert plan["total_interest"] == pytest.approx(24.564412)
    assert [month["total_payment"] for month in plan["schedule"]] == pytest.approx([400, 400, 400, 24.564412])
    assert plan["schedule"][-1]["remaining_balance"] == pytest.approx(0)


def test_minimum_payment_fallback_is_disclosed_and_monthly_payment_is_not_minimum():
    plan = DebtRepaymentPlanner().calculate_payoff_plan(
        [{"amount": 1000, "interest_rate": 0, "monthly_payment": 200, "creditor": "Card"}],
        50,
    )

    assert plan["status"] == "success"
    assumptions = plan["minimum_payment_assumptions"]
    assert assumptions["fallback_rate"] == 0.02
    assert assumptions["debts"] == [{
        "debt": "Card",
        "minimum_payment": 20,
        "source": "estimated_2_percent_of_initial_balance",
        "estimated": True,
    }]
    assert "fixed" in assumptions["fallback_method"]

    user_minimum_plan = DebtRepaymentPlanner().calculate_payoff_plan(
        [{"amount": 1000, "interest_rate": 0, "minimum_payment": 40, "creditor": "Card"}],
        50,
    )
    assert user_minimum_plan["minimum_payment_assumptions"]["debts"][0]["source"] == "user_provided_minimum_payment"
    assert user_minimum_plan["minimum_payment_assumptions"]["debts"][0]["estimated"] is False


@pytest.mark.parametrize("value", [True, False])
def test_debt_planner_rejects_boolean_numeric_inputs(value):
    planner = DebtRepaymentPlanner()
    assert planner.calculate_payoff_plan(
        [{"amount": 100, "interest_rate": 0}], value
    ).get("error")
    assert planner.calculate_payoff_plan(
        [{"amount": value, "interest_rate": 0}], 100
    ).get("error")
    assert planner.calculate_payoff_plan(
        [{"amount": 100, "interest_rate": 0}], 100, "timeline", value
    ).get("error")


def test_snowball_and_avalanche_prioritize_different_debts():
    debts = [
        {"amount": 500, "interest_rate": 0, "minimum_payment": 50, "creditor": "Small"},
        {"amount": 1000, "interest_rate": 24, "minimum_payment": 50, "creditor": "High rate"},
    ]
    planner = DebtRepaymentPlanner()
    snowball = planner.calculate_payoff_plan(debts, 300, "snowball")
    avalanche = planner.calculate_payoff_plan(debts, 300, "avalanche")

    snowball_first = {p["debt"]: p["payment"] for p in snowball["schedule"][0]["payments"]}
    avalanche_first = {p["debt"]: p["payment"] for p in avalanche["schedule"][0]["payments"]}
    assert snowball_first == {"Small": 250, "High rate": 50}
    assert avalanche_first == {"Small": 50, "High rate": 250}
    assert avalanche["total_interest"] < snowball["total_interest"]


def test_debt_shortfall_paid_off_records_and_invalid_inputs():
    planner = DebtRepaymentPlanner()
    shortfall = planner.calculate_payoff_plan(
        [{"amount": 1000, "interest_rate": 0, "minimum_payment": 100}], 50
    )
    all_paid = planner.calculate_payoff_plan(
        [{"amount": 0, "interest_rate": 0}], 100
    )
    invalid = planner.calculate_payoff_plan(
        [{"amount": -10, "interest_rate": 0}], 100
    )

    assert shortfall["status"] == "warning"
    assert all_paid["status"] == "success"
    assert all_paid["payoff_months"] == 0
    assert invalid["error"]
    assert planner.calculate_payoff_plan(
        [{"amount": 1000, "interest_rate": 1200, "minimum_payment": 1}], 1
    )["status"] == "impossible"


def test_timeline_checks_interest_and_target_duration():
    plan = DebtRepaymentPlanner().calculate_payoff_plan(
        [{"amount": 1200, "interest_rate": 12, "minimum_payment": 50}],
        200,
        "timeline",
        6,
    )
    invalid = DebtRepaymentPlanner().calculate_payoff_plan(
        [{"amount": 1200, "interest_rate": 0, "minimum_payment": 50}],
        200,
        "timeline",
        0,
    )

    assert plan["status"] == "impossible"
    assert plan["payoff_months"] > 6
    assert invalid["error"]


def test_savings_goals_respect_requested_duration_and_existing_savings():
    planner = SavingsGoalPlanner()
    twelve_months = planner.calculate_goal_plan(1200, 200, 100, 12)
    twenty_months = planner.calculate_goal_plan(1200, 200, 50, 20)
    no_deadline = planner.calculate_goal_plan(1200, 200, 100)

    assert twelve_months["remaining"] == 1000
    assert twelve_months["required_monthly_contribution"] == pytest.approx(1000 / 12)
    assert twelve_months["meets_target"] is True
    assert twenty_months["required_monthly_contribution"] == 50
    assert twenty_months["meets_target"] is True
    assert no_deadline["months_to_goal"] == 10
    assert planner.calculate_goal_plan(100, 0, 0, 10)["meets_target"] is False
    assert planner.calculate_goal_plan(0, 0, 10)["status"] == "error"
    assert planner.calculate_goal_plan(100, 0, 10, -1)["status"] == "error"


@pytest.mark.parametrize("value", [True, False])
def test_savings_planner_rejects_boolean_numeric_inputs(value):
    planner = SavingsGoalPlanner()
    assert planner.calculate_goal_plan(value, 0, 10)["status"] == "error"
    assert planner.calculate_goal_plan(100, value, 10)["status"] == "error"
    assert planner.calculate_goal_plan(100, 0, value)["status"] == "error"
    assert planner.calculate_goal_plan(100, 0, 10, value)["status"] == "error"


def test_financial_health_uses_consistent_period_metrics_and_available_savings():
    analysis = FinancialHealthAnalyzer().analyze_financial_health({
        "totalIncome": 5000,
        "totalExpenses": 3000,
        "totalDebt": 6000,
        "monthlyDebtPayments": 900,
        "savings": 6000,
        "period": "2026-11",
    })
    unavailable_savings = FinancialHealthAnalyzer().analyze_financial_health({
        "totalIncome": 5000,
        "totalExpenses": 3000,
        "totalDebt": 6000,
        "monthlyDebtPayments": 900,
        "savings": None,
        "period": "2026-11",
    })

    assert analysis["metrics"]["savings_rate"] == pytest.approx(0.4)
    assert analysis["metrics"]["debt_to_income"] == pytest.approx(0.18)
    assert analysis["metrics"]["emergency_fund_ratio"] == pytest.approx(2)
    assert analysis["score"] == 85
    assert unavailable_savings["metrics"]["emergency_fund_ratio"] is None
    assert unavailable_savings["score"] == 100
    assert unavailable_savings["score_is_partial"] is True
    assert unavailable_savings["status"] == "incomplete"


def test_financial_health_does_not_recommend_saving_during_a_monthly_deficit():
    analysis = FinancialHealthAnalyzer().analyze_financial_health({
        "totalIncome": 1000,
        "totalExpenses": 1200,
        "totalDebt": 0,
        "monthlyDebtPayments": 0,
        "savings": None,
        "period": "2026-11",
    })

    assert not any(item["category"] == "savings" for item in analysis["recommendations"])
    assert any(item["category"] == "expenses" for item in analysis["recommendations"])


def test_monthly_trends_include_zero_activity_months_and_reject_bad_ranges():
    trends = finance_service._monthly_trends(
        [{"date": "2026-01-12", "amount": 1000}, {"date": "2026-04-01", "amount": 2000}],
        [{"date": "2026-04-10", "amount": 500}],
        months=4,
        end_month="2026-04",
    )

    assert [item["month"] for item in trends] == ["2026-01", "2026-02", "2026-03", "2026-04"]
    assert trends[1]["income"] == trends[1]["expenses"] == trends[1]["savings"] == 0
    assert trends[3]["savings"] == 1500
    with pytest.raises(ValueError):
        finance_service._monthly_trends([], [], months=0, end_month="2026-04")


def test_monthly_trend_range_boundaries_and_year_rollover():
    one_month = finance_service._monthly_trends([], [], months=1, end_month="2026-01")
    sixty_months = finance_service._monthly_trends([], [], months=60, end_month="2026-01")
    rollover = finance_service._monthly_trends([], [], months=3, end_month="2026-01")

    assert [item["month"] for item in one_month] == ["2026-01"]
    assert len(sixty_months) == 60
    assert sixty_months[0]["month"] == "2021-02"
    assert sixty_months[-1]["month"] == "2026-01"
    assert [item["month"] for item in rollover] == ["2025-11", "2025-12", "2026-01"]
    for invalid_month in ("2026-1", "2026-13", "2026-00"):
        with pytest.raises(ValueError):
            finance_service._monthly_trends([], [], months=1, end_month=invalid_month)


@pytest.mark.asyncio
async def test_analytics_budget_and_spending_use_same_current_month(monkeypatch):
    now = datetime.now()
    current_month = now.strftime("%Y-%m")
    previous = finance_service._shift_month(current_month, -1)
    user = {"_id": "synthetic", "email": "synthetic@example.test"}
    incomes = [
        {"date": f"{previous}-15", "amount": 1000},
        {"date": f"{current_month}-15", "amount": 2000},
    ]
    expenses = [
        {"date": f"{previous}-15", "amount": 900, "category": "Food"},
        {"date": f"{current_month}-15", "amount": 300, "category": "Food"},
    ]
    budgets = [
        {"month": previous, "category": "Food", "limit": 1000},
        {"month": current_month, "category": "Food", "limit": 500},
    ]
    monkeypatch.setattr(finance_service, "get_user_incomes", lambda _user: _async_value(incomes))
    monkeypatch.setattr(finance_service, "get_user_expenses", lambda _user: _async_value(expenses))
    monkeypatch.setattr(finance_service, "get_user_budgets", lambda _user: _async_value(budgets))
    monkeypatch.setattr(finance_service, "get_user_debts", lambda _user: _async_value([]))

    result = await finance_service.build_analytics_data(user, months=2)

    assert result["budgetStatus"] == {"total_budget": 500, "total_spent": 300, "percentage": 60}
    assert result["total_income"] == 2000
    assert result["total_expenses"] == 300
    assert result["period_start"] == previous
    assert result["savingsRate"] == pytest.approx(60)
    assert result["categoryBreakdown"] == [{"category": "Food", "amount": 1200}]
    assert result["monthlyTrends"][-1]["month"] == current_month
    assert result["monthlyTrends"][-1]["expenses"] == 300


@pytest.mark.asyncio
async def test_empty_analytics_has_six_calendar_months_and_no_nan_values(monkeypatch):
    user = {"_id": "synthetic", "email": "synthetic@example.test"}
    monkeypatch.setattr(finance_service, "get_user_incomes", lambda _user: _async_value([]))
    monkeypatch.setattr(finance_service, "get_user_expenses", lambda _user: _async_value([]))
    monkeypatch.setattr(finance_service, "get_user_budgets", lambda _user: _async_value([]))
    monkeypatch.setattr(finance_service, "get_user_debts", lambda _user: _async_value([]))

    result = await finance_service.build_analytics_data(user, months=6)

    assert len(result["monthlyTrends"]) == 6
    assert result["period_start"] == result["monthlyTrends"][0]["month"]
    assert result["period"] == result["monthlyTrends"][-1]["month"]
    assert result["savingsRate"] == 0
    assert result["budgetStatus"]["percentage"] == 0
    assert result["categoryBreakdown"] == []


async def _async_value(value):
    return value
