"""Monthly summaries built from the authenticated user's canonical JSON records."""
from datetime import datetime
import math

from app.services.finance_service import (
    _filter_by_month,
    get_user_budgets,
    get_user_debts,
    get_user_expenses,
    get_user_incomes,
)


def _amount(record: dict, field: str) -> float:
    """Read a required stored financial value without masking malformed records."""
    value = record.get(field)
    if isinstance(value, bool):
        raise ValueError("Stored financial record contains an invalid amount")
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        raise ValueError("Stored financial record contains an invalid amount") from None
    if not math.isfinite(parsed):
        raise ValueError("Stored financial record contains an invalid amount")
    return parsed


def _validate_month(month: str) -> str:
    try:
        parsed = datetime.strptime(month, "%Y-%m")
    except (TypeError, ValueError):
        raise ValueError("Month must use YYYY-MM format") from None
    if parsed.strftime("%Y-%m") != month:
        raise ValueError("Month must use YYYY-MM format")
    return month


async def get_monthly_summary(user, month: str):
    """Return the legacy monthly-summary response using canonical JSON data."""
    _validate_month(month)
    incomes = _filter_by_month(await get_user_incomes(user), month)
    expenses = _filter_by_month(await get_user_expenses(user), month)
    budgets = [b for b in await get_user_budgets(user) if b.get("month") == month]
    debts = await get_user_debts(user)

    total_income = sum(_amount(record, "amount") for record in incomes)
    total_expenses = sum(_amount(record, "amount") for record in expenses)
    savings = total_income - total_expenses
    savings_rate = savings / total_income * 100 if total_income else 0

    category_breakdown = {}
    for expense in expenses:
        category = expense.get("category", "Other")
        category_breakdown[category] = category_breakdown.get(category, 0) + _amount(expense, "amount")

    budget_violations = []
    recommendations = []
    for budget in budgets:
        category = budget.get("category")
        if not category or "limit" not in budget:
            continue
        limit = _amount(budget, "limit")
        if limit <= 0:
            continue
        spent = category_breakdown.get(category, 0)
        if spent > 0.8 * limit:
            budget_violations.append({
                "category": category,
                "spent": spent,
                "limit": limit,
                "percent": round(spent / limit * 100, 1),
            })
            if spent > limit:
                title = "Budget Exceeded"
                message = f"You exceeded your {category} budget!"
            else:
                title = "Approaching Budget Limit"
                message = f"You have spent over 80% of your {category} budget!"
            recommendations.append({
                "type": "warning",
                "title": title,
                "message": message,
                "reasoning": f"Spent {spent} of {limit} in {category}.",
            })

    if total_expenses > total_income:
        recommendations.append({
            "type": "alert",
            "title": "Financial Risk",
            "message": "Your expenses exceed your income this month.",
            "reasoning": f"Expenses: {total_expenses}, Income: {total_income}",
        })
    if savings_rate < 10:
        recommendations.append({
            "type": "suggestion",
            "title": "Increase Savings",
            "message": "Your savings rate is below 10%. Try to save more.",
            "reasoning": f"Savings rate: {savings_rate:.1f}%",
        })

    # Debt-to-income uses monthly debt payments, not outstanding debt balance.
    active_debts = [debt for debt in debts if not debt.get("is_paid_off", False)]
    payment_values = []
    for debt in active_debts:
        payment = debt.get("monthly_payment", debt.get("minimum_payment"))
        if payment is None:
            payment_values = []
            break
        payment_values.append(_amount({"payment": payment}, "payment"))
    if total_income and (not active_debts or len(payment_values) == len(active_debts)):
        debt_to_income = sum(payment_values) / total_income * 100
        if debt_to_income > 40:
            recommendations.append({
                "type": "suggestion",
                "title": "Prioritize Debt Repayment",
                "message": "Your monthly debt-payment ratio is high. Focus on paying down debt.",
                "reasoning": f"Monthly debt payments are {debt_to_income:.1f}% of monthly income.",
            })

    # Keep the established API field names and response shape.
    return {
        "totalIncome": total_income,
        "totalExpenses": total_expenses,
        "savingsRate": round(savings_rate, 1),
        "categoryBreakdown": category_breakdown,
        "budgetViolations": budget_violations,
        "recommendations": recommendations,
    }
