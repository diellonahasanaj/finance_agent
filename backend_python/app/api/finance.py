import csv
import io
import json
import re
from functools import wraps

from fastapi import APIRouter, Depends, Query, UploadFile, File, HTTPException, Response
from fastapi.responses import JSONResponse
from app.schemas.finance import IncomeCreate, ExpenseCreate, BudgetCreate, DebtCreate, DebtUpdate, IncomeUpdate, ExpenseUpdate
from app.services.finance_service import (
    add_income, add_expense, set_budget, add_debt,
    get_user_incomes, get_user_expenses, get_user_budgets, get_user_debts,
    build_dashboard_data, build_analytics_data, delete_budget,
    update_expense, delete_expense, update_income, delete_income,
    update_debt, delete_debt,
    get_transactions, get_category_statistics, get_user_export_data,
    generate_sample_data as generate_canonical_sample_data,
    load_data, INCOMES_FILE, EXPENSES_FILE, BUDGETS_FILE,
    format_currency_text,
)
from app.services.expense_analysis import canonical_expense_analyzer
from app.services.financial_planning_service import debt_repayment_planner, savings_goal_planner, financial_health_analyzer
from app.services.alerts_service import alerts_manager
from app.utils.auth import get_current_user
from app.services.json_store import mutate_json
from app.core.config import settings
from app.services.financial_import_service import FinancialImportError, import_csv, import_json
from typing import Optional
from datetime import datetime

router = APIRouter()

EXPORT_CSV_HEADERS = (
    "record_type", "_id", "amount", "source", "category", "description", "date",
    "limit", "month", "creditor", "interest_rate", "monthly_payment", "due_date",
    "is_paid_off", "classification_confidence", "auto_classified", "created_at", "updated_at",
)
_CSV_TEXT_FIELDS = {"_id", "source", "category", "description", "creditor"}


def _csv_safe_value(field: str, value):
    # Prevent spreadsheet formula execution while leaving financial numbers and
    # dates unchanged. The apostrophe is only added to risky text cells.
    if field in _CSV_TEXT_FIELDS and isinstance(value, str):
        first_non_space = value.lstrip(" \t\r\n")[:1]
        if first_non_space in {"=", "+", "-", "@"}:
            return "'" + value
    return value


def _export_csv(data: dict) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=EXPORT_CSV_HEADERS, extrasaction="ignore", lineterminator="\r\n")
    writer.writeheader()
    for entity, records in data.items():
        for record in records:
            row = {field: _csv_safe_value(field, value) for field, value in record.items()}
            writer.writerow({"record_type": entity, **row})
    return output.getvalue()


@router.get("/export/json")
async def export_financial_data_json(user=Depends(get_current_user)):
    """Download this authenticated user's allow-listed financial records as JSON."""
    data = get_user_export_data(user)
    content = json.dumps(data, ensure_ascii=False, indent=2, default=str, allow_nan=False)
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="financial-data.json"'},
    )


@router.get("/export/csv")
async def export_financial_data_csv(user=Depends(get_current_user)):
    """Download this authenticated user's allow-listed financial records as CSV."""
    data = get_user_export_data(user)
    content = _export_csv(data)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="financial-data.csv"'},
    )

# Basic CRUD operations
@router.post("/income")
async def create_income(income: IncomeCreate, user=Depends(get_current_user)):
    return await add_income(user, income)

@router.get("/income")
async def get_incomes(user=Depends(get_current_user)):
    """Get all user's income records."""
    return await get_user_incomes(user)

@router.put("/income/{income_id}")
async def update_income_record(income_id: str, update: IncomeUpdate, user=Depends(get_current_user)):
    """Update an income record."""
    result = await update_income(user, income_id, update)
    if not result:
        raise HTTPException(status_code=404, detail="Income not found")
    return result

@router.delete("/income/{income_id}")
async def delete_income_record(income_id: str, user=Depends(get_current_user)):
    """Delete an income record."""
    deleted = await delete_income(user, income_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Income not found")
    return {"message": "Income deleted successfully"}

@router.post("/expense")
async def create_expense(expense: ExpenseCreate, user=Depends(get_current_user)):
    return await add_expense(user, expense)

@router.get("/expense")
async def get_expenses(user=Depends(get_current_user)):
    """Get all user's expense records."""
    return await get_user_expenses(user)

@router.put("/expense/{expense_id}")
async def update_expense_record(expense_id: str, update: ExpenseUpdate, user=Depends(get_current_user)):
    """Update an expense record."""
    result = await update_expense(user, expense_id, update)
    if not result:
        raise HTTPException(status_code=404, detail="Expense not found")
    return result

@router.delete("/expense/{expense_id}")
async def delete_expense_record(expense_id: str, user=Depends(get_current_user)):
    """Delete an expense record."""
    deleted = await delete_expense(user, expense_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Expense not found")
    return {"message": "Expense deleted successfully"}

@router.post("/budget")
async def create_budget(budget: BudgetCreate, user=Depends(get_current_user)):
    return await set_budget(user, budget)

@router.get("/budget")
async def get_budgets(user=Depends(get_current_user)):
    """Get all user's budget records."""
    return await get_user_budgets(user)

@router.delete("/budget/{budget_id}")
async def delete_budget_record(budget_id: str, user=Depends(get_current_user)):
    """Delete one of the authenticated user's budget records."""
    if not await delete_budget(user, budget_id):
        raise HTTPException(status_code=404, detail="Budget not found")
    return {"message": "Budget deleted successfully"}

@router.post("/debt")
async def create_debt(debt: DebtCreate, user=Depends(get_current_user)):
    return await add_debt(user, debt)

@router.get("/debt")
async def get_debts(user=Depends(get_current_user)):
    """Get all user's debt records."""
    return await get_user_debts(user)

@router.put("/debt/{debt_id}")
async def update_debt_record(debt_id: str, update: DebtUpdate, user=Depends(get_current_user)):
    """Update a debt record."""
    result = await update_debt(user, debt_id, update)
    return result

@router.delete("/debt/{debt_id}")
async def delete_debt_record(debt_id: str, user=Depends(get_current_user)):
    """Delete a debt record."""
    deleted = await delete_debt(user, debt_id)
    return deleted

@router.get("/dashboard")
async def get_dashboard_data(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="Filter by month (YYYY-MM)"),
    user=Depends(get_current_user),
):
    """Get comprehensive dashboard data with alerts and recommendations."""
    try:
        return await build_dashboard_data(user, month)
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to build dashboard data") from None


@router.get("/analytics")
async def get_analytics_data(
    months: int = Query(default=6, ge=1, le=60, description="Number of months for trend analysis"),
    user=Depends(get_current_user),
):
    """Get analytics data for charts and visualizations."""
    try:
        return await build_analytics_data(user, months)
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to build analytics data") from None


@router.get("/transactions")
async def list_transactions(
    type: Optional[str] = Query(None, description="Filter by type: income or expense"),
    search: Optional[str] = Query(None, description="Search in description, category, source"),
    category: Optional[str] = Query(None, description="Filter by category or source"),
    month: Optional[str] = Query(None, description="Filter by month (YYYY-MM)"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    user=Depends(get_current_user),
):
    """Get paginated, searchable transaction list."""
    return await get_transactions(user, type, search, category, month, page, page_size)


@router.get("/categories/statistics")
async def category_statistics(
    month: Optional[str] = Query(None, description="Filter by month (YYYY-MM)"),
    user=Depends(get_current_user),
):
    """Get category statistics for expenses and income."""
    return await get_category_statistics(user, month)


@router.post("/ai-chat")
async def ai_chat(query: dict, user=Depends(get_current_user)):
    """Answer supported finance questions using this user's current-month JSON records."""
    message = query.get("message") if isinstance(query, dict) else None
    if not isinstance(message, str) or not message.strip() or len(message) > 1000:
        raise HTTPException(status_code=422, detail="Enter a question of 1 to 1000 characters")

    current_month = datetime.now().strftime("%Y-%m")
    month = _advisor_requested_month(message, current_month)
    try:
        from app.services.finance_service import _filter_by_month

        incomes = _filter_by_month(await get_user_incomes(user), month)
        expenses = _filter_by_month(await get_user_expenses(user), month)
        budgets = [item for item in await get_user_budgets(user) if item.get("month") == month]
        total_income = sum(float(item["amount"]) for item in incomes)
        total_expenses = sum(float(item["amount"]) for item in expenses)
        balance = total_income - total_expenses
        spending_by_category = {}
        for expense in expenses:
            category = expense.get("category") or "Other"
            amount = float(expense["amount"])
            spending_by_category[category] = spending_by_category.get(category, 0) + amount
        top_categories = sorted(spending_by_category.items(), key=lambda x: x[1], reverse=True)[:3]
        budget_analysis = []
        for budget in budgets:
            category = budget.get("category")
            budget_limit = float(budget.get("limit") or 0)
            spent = spending_by_category.get(category, 0)
            percentage_used = spent / budget_limit * 100 if budget_limit > 0 else 0
            budget_analysis.append({
                "category": category,
                "limit": budget_limit,
                "spent": spent,
                "percentage_used": percentage_used,
                "status": "over_budget" if spent > budget_limit else "on_track",
            })
        analysis = await canonical_expense_analyzer.analyze_monthly_expenses(user, month)
        data = {
            "period": month,
            "currency": user.get("currency", "USD"),
            "total_income": total_income,
            "total_expenses": total_expenses,
            "balance": balance,
            "savings_rate": balance / total_income * 100 if total_income > 0 else None,
            "financial_health_score": analysis["financial_health_score"]["total_score"],
            "financial_health_status": analysis["financial_health_score"].get("health_status"),
            "spending_by_category": spending_by_category,
            "top_categories": top_categories,
            "budget_analysis": budget_analysis,
            "incomes": incomes,
            "expenses": expenses,
            "budgets": budgets,
            "budget_count": len(budgets),
            "expense_count": len(expenses),
        }
        response = process_natural_language_query(message.strip(), data)
        return {
            "response": response,
            "data": {key: value for key, value in data.items() if key not in {
                "incomes", "expenses", "budgets", "currency", "financial_health_status"
            }},
        }
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to process the financial request") from None

def _format_advisor_currency(function):
    """Apply the saved display currency to amounts in rule-based responses."""
    @wraps(function)
    def formatted(message, data):
        return format_currency_text(function(message, data), data.get("currency", "USD"))
    return formatted


@_format_advisor_currency
def process_natural_language_query(message: str, financial_data: dict) -> str:
    """Answer supported natural-language intents from one monthly data snapshot."""
    question = re.sub(r"\s+", " ", re.sub(r"[^\w\s%'-]", " ", message.casefold())).strip()
    month = financial_data["period"]
    income = financial_data["total_income"]
    expenses = financial_data["total_expenses"]
    balance = financial_data["balance"]
    cats = financial_data["spending_by_category"]
    budgets = financial_data["budget_analysis"]
    period_text = month

    savings_words = ("save", "saving", "savings", "surplus")
    reduction_words = ("reduce", "cut", "lower", "spend less")
    advice_words = ("how can", "how do i", "what should", "improve", "biggest problem", "financial problem")
    asks_for_savings_target = any(phrase in question for phrase in (
        "how much should i save", "how much should i set aside", "savings target", "save this month"
    ))
    asks_for_savings_guidance = (
        any(word in question for word in savings_words)
        and (any(phrase in question for phrase in advice_words) or "more" in question or "target" in question)
    ) or any(word in question for word in reduction_words) or any(
        phrase in question for phrase in ("biggest financial problem", "biggest financial issue", "financial problems")
    )
    asks_for_score = "score" in question and any(word in question for word in ("health", "financial"))
    asks_for_general_analysis = (
        any(word in question for word in ("analyze", "analyse", "analysis", "overview"))
        or any(phrase in question for phrase in (
            "financial situation", "how am i doing financially", "how am i doing with my finances",
            "how are my finances", "am i spending too much", "spending too much",
            "how healthy are my finances", "how healthy is my financial situation",
        ))
        or ("health" in question or "healthy" in question) and "score" not in question
    )
    asks_for_general_recommendations = (
        any(word in question for word in ("recommend", "suggestion", "suggestions"))
        or any(phrase in question for phrase in (
            "what should i improve", "what can i improve", "what could i improve",
            "improve financially", "improve my finances", "financial advice",
        ))
    )

    if any(word in question for word in ("debt", "loan", "credit card")):
        return "Debt balances and payoff estimates are not available in this chat summary. Check your Debt page for the records currently stored; this assistant does not infer a remaining balance."
    if asks_for_score:
        return f"Your Financial Health Score is {financial_data['financial_health_score']} for {period_text}. It uses the application's canonical monthly scoring calculation."
    if asks_for_savings_target:
        if income <= 0:
            return f"There is no recorded income for {period_text}, so I cannot calculate a data-based savings target. Expenses total ${expenses:.2f}; a reduction scenario may still help, but it would not establish available cash."
        if balance <= 0:
            return (f"For {period_text}, recorded income is ${income:.2f} and expenses are ${expenses:.2f}, leaving a difference of ${balance:.2f}. "
                    "There is no positive recorded difference to use as a savings target. Review expense records and essential costs first; this difference is not a bank balance.")
        target = balance * 0.20
        return (f"For {period_text}, recorded income minus expenses is ${balance:.2f}. A cautious planning target could be up to ${target:.2f} "
                f"(20% of that positive difference), if it remains available after bills and essentials. This is a suggested target, not actual or guaranteed savings.")
    if "income" in question and any(word in question for word in ("expense", "spend", "cost")):
        return (f"For {period_text}, recorded income is ${income:.2f} and recorded expenses are ${expenses:.2f}. "
                f"Their difference is ${balance:.2f}; this is not a bank account balance.")
    if "budget" in question or "over budget" in question:
        if not budgets:
            return f"No budgets are set for {period_text}, so I cannot assess budget usage for this period."
        exceeded = [item for item in budgets if item["status"] == "over_budget"]
        if exceeded:
            items = ", ".join(f"{item['category']} by ${item['spent'] - item['limit']:.2f}" for item in exceeded)
            return f"For {period_text}, these categories exceed their budgets: {items}. Spending and limits use that same month's records."
        return f"No set budget is exceeded for {period_text}. Spending is compared with budgets for that same month."
    if asks_for_savings_guidance:
        if not cats:
            return f"There are no expenses recorded for {period_text}, so I cannot identify categories for reduction or estimate potential savings. Add expense records to receive a data-based scenario."
        ranked = sorted(cats.items(), key=lambda item: item[1], reverse=True)[:3]
        suggestions = []
        total_scenario = 0.0
        for category, amount in ranked:
            share = amount / expenses * 100 if expenses > 0 else 0
            reduction_rate = 0.20 if share >= 60 else 0.15 if share >= 30 else 0.10
            potential = amount * reduction_rate
            total_scenario += potential
            suggestions.append(
                f"{category}: ${amount:.2f} ({share:.1f}% of recorded expenses); reviewing a {reduction_rate:.0%} reduction would equal ${potential:.2f}"
            )
        if income <= 0:
            context_parts = ["No income is recorded, so these expense scenarios cannot establish affordability or a savings amount."]
        elif balance < 0:
            context_parts = [f"Recorded expenses exceed recorded income by ${abs(balance):.2f}."]
        else:
            context_parts = [f"Recorded income minus expenses is ${balance:.2f}; that difference is not guaranteed savings."]
        exceeded = [item for item in budgets if item["status"] == "over_budget"]
        if exceeded:
            over_budget_text = ", ".join(
                f"{item['category']} by ${item['spent'] - item['limit']:.2f}" for item in exceeded
            )
            context_parts.append(f"Recorded monthly budgets are exceeded in: {over_budget_text}.")
        return (
            f"For {period_text}, start by reviewing these largest expense categories: {'; '.join(suggestions)}. "
            f"Together, the example reductions total ${total_scenario:.2f} per month if the same spending pattern and reductions apply. "
            f"This is a scenario, not a forecast: check which costs are flexible, choose one specific change, and compare next month's recorded spending. {' '.join(context_parts)}"
        )
    if asks_for_general_recommendations:
        return _build_personalized_advisor_recommendations(financial_data)
    if asks_for_general_analysis:
        return _build_advisor_financial_overview(financial_data)
    if any(cat.casefold() in question for cat in cats):
        category = next(cat for cat in cats if cat.casefold() in question)
        return f"For {period_text}, {category} expenses total ${cats[category]:.2f}. This is based on recorded expenses in that category."
    if any(word in question for word in ("highest", "most", "largest")):
        if not cats:
            return f"There are no expenses recorded for {period_text}, so I cannot identify a highest-spending category."
        category, amount = max(cats.items(), key=lambda item: item[1])
        share = amount / expenses * 100 if expenses > 0 else 0
        return f"Your highest expense category for {period_text} is {category} at ${amount:.2f}, or {share:.1f}% of recorded expenses. This is calculated from expense records dated in that month."
    if "categor" in question:
        if not cats:
            return f"There are no expenses recorded for {period_text}, so no category breakdown is available."
        breakdown = ", ".join(f"{category}: ${amount:.2f}" for category, amount in sorted(cats.items(), key=lambda item: item[1], reverse=True))
        return f"Recorded expenses by category for {period_text}: {breakdown}."
    if any(word in question for word in savings_words):
        if income <= 0:
            return f"Income is not recorded for {period_text}, so a savings rate cannot be calculated. Expenses total ${expenses:.2f}."
        rate = financial_data["savings_rate"]
        return f"For {period_text}, income is ${income:.2f} and expenses are ${expenses:.2f}; the difference is ${balance:.2f} ({rate:.1f}% of recorded income). This is a calculated monthly difference, not a guarantee of cash savings."
    if any(word in question for word in ("income", "earn", "salary")):
        if not financial_data["incomes"]:
            return f"No income is recorded for {period_text}, so I cannot calculate your income for that period."
        return f"Your recorded income for {period_text} is ${income:.2f}, from {len(financial_data['incomes'])} income record(s)."
    if any(word in question for word in ("reduce", "cut", "improve", "advice", "recommend", "should")):
        if not financial_data["expenses"]:
            return f"There are no expenses recorded for {period_text}, so I cannot identify a category to reduce. Add expense records to get data-based guidance."
        top = max(cats.items(), key=lambda item: item[1])
        if balance < 0:
            return f"For {period_text}, expenses exceed recorded income by ${abs(balance):.2f}. Review the largest recorded category, {top[0]} (${top[1]:.2f}), and verify the records before making changes."
        return f"For {period_text}, {top[0]} is your largest expense category at ${top[1]:.2f}. Reviewing that category may help you find reductions; the records alone do not show which costs are avoidable."
    if any(word in question for word in ("expense", "spend", "spent", "spending", "cost")):
        return f"Your recorded expenses for {period_text} total ${expenses:.2f} across {len(financial_data['expenses'])} expense record(s)."
    if any(word in question for word in ("balance", "left", "remaining", "net")):
        return f"For {period_text}, recorded income minus recorded expenses is ${balance:.2f}. This is a period net amount, not a bank account balance."
    return ("I can answer questions about this month's recorded income, expenses, savings difference, highest expense category, "
            "monthly budgets, Financial Health Score, and general monthly financial overview or recommendations. "
            "I cannot answer arbitrary questions or infer unrecorded financial details.")


def _build_advisor_financial_overview(data: dict) -> str:
    """Build a concise monthly overview strictly from the supplied records."""
    period = data["period"]
    income = data["total_income"]
    expenses = data["total_expenses"]
    balance = data["balance"]
    categories = sorted(data["spending_by_category"].items(), key=lambda item: item[1], reverse=True)
    budgets = data["budget_analysis"]
    incomes_count = len(data["incomes"])
    expenses_count = len(data["expenses"])

    if incomes_count == 0 and expenses_count == 0:
        return (
            f"Monthly financial overview for {period}: there are no recorded income or expense entries, "
            "so I cannot assess cash flow, spending categories, or savings from this data. "
            "Add the records for this month to receive a personalized analysis."
        )

    lines = [
        f"Monthly financial overview for {period}:",
        f"Recorded income: ${income:.2f} across {incomes_count} record(s).",
        f"Recorded expenses: ${expenses:.2f} across {expenses_count} record(s).",
        f"Income minus expenses: ${balance:.2f}. This period difference is not a bank balance or guaranteed savings.",
    ]

    if categories and expenses > 0:
        top = categories[:3]
        category_text = "; ".join(
            f"{name}: ${amount:.2f} ({amount / expenses * 100:.1f}% of recorded expenses)"
            for name, amount in top
        )
        lines.append(f"Largest spending categories: {category_text}.")
    else:
        lines.append("No positive expense category totals are available for this period.")

    exceeded = [budget for budget in budgets if budget["status"] == "over_budget"]
    if budgets:
        budget_text = "; ".join(
            f"{budget['category']}: ${budget['spent']:.2f} of ${budget['limit']:.2f} "
            f"({budget['percentage_used']:.1f}% used)"
            for budget in budgets
        )
        lines.append(f"Monthly budget usage: {budget_text}.")
    else:
        lines.append(f"No budgets are set for {period}.")

    if incomes_count or expenses_count:
        score = data.get("financial_health_score")
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            interpretation = data.get("financial_health_status") or "status unavailable"
            lines.append(
                f"Financial Health Score: {score} ({interpretation}), using the canonical monthly scoring rules. "
                "It reflects recorded inputs and is not a professional assessment."
            )

    if balance < 0:
        observation = f"Most important observation: recorded expenses exceed recorded income by ${abs(balance):.2f}."
    elif not incomes_count:
        observation = "Most important observation: income is missing, so affordability and savings cannot be assessed."
    elif exceeded:
        names = ", ".join(budget["category"] for budget in exceeded)
        observation = f"Most important observation: the recorded monthly budget is exceeded for {names}."
    elif categories:
        observation = f"Most important observation: {categories[0][0]} is the largest recorded expense category."
    else:
        observation = "Most important observation: current records show no recorded expenses."
    lines.append(observation)

    actions = []
    if balance < 0:
        actions.append("Review the records and identify which costs are flexible before deciding what to change.")
    if exceeded:
        actions.append("Check transactions in exceeded categories and distinguish essential costs from optional ones.")
    elif not budgets:
        actions.append("Consider setting monthly limits for the largest categories you want to monitor.")
    elif categories:
        actions.append(f"Review recent {categories[0][0]} transactions for recurring or optional costs; do not assume essentials can be reduced.")
    if balance > 0:
        actions.append("Compare this calculated difference with bills and actual account balances before treating any amount as available to save.")
    elif not incomes_count:
        actions.append("Add your income records for this month before setting a data-based savings target.")
    if not actions:
        actions.append("Keep recording transactions and review the monthly totals again as more data becomes available.")

    lines.append("Practical next steps: " + " ".join(f"{index + 1}. {action}" for index, action in enumerate(actions[:3])))
    return "\n".join(lines)


def _build_personalized_advisor_recommendations(data: dict) -> str:
    """Offer a few actionable suggestions without asserting unsupported savings."""
    period = data["period"]
    income = data["total_income"]
    expenses = data["total_expenses"]
    balance = data["balance"]
    categories = sorted(data["spending_by_category"].items(), key=lambda item: item[1], reverse=True)
    budgets = data["budget_analysis"]
    if not data["incomes"] and not data["expenses"]:
        return (
            f"I do not have income or expense records for {period}, so I cannot personalize recommendations yet. "
            "Record transactions and, if useful, monthly budgets; I will base suggestions on those entries."
        )

    suggestions = []
    exceeded = [budget for budget in budgets if budget["status"] == "over_budget"]
    if exceeded:
        descriptions = "; ".join(
            f"{budget['category']} is ${budget['spent'] - budget['limit']:.2f} over its ${budget['limit']:.2f} limit"
            for budget in exceeded[:2]
        )
        suggestions.append(
            f"Review the exceeded budget(s): {descriptions}. Check the underlying transactions and separate essential from flexible costs before changing spending."
        )

    if categories:
        non_exceeded = [item for item in categories if item[0] not in {budget["category"] for budget in exceeded}]
        candidates = non_exceeded or categories
        category_text = "; ".join(f"{name} (${amount:.2f})" for name, amount in candidates[:2])
        suggestions.append(
            f"Your largest recorded category or categories are {category_text}. Review those transactions for recurring or optional costs; the category total alone does not show what can be reduced."
        )
    elif not budgets:
        suggestions.append("Start by recording expenses by category so future suggestions can be based on actual spending.")

    if income <= 0:
        suggestions.append("Income is not recorded for this month, so I cannot judge affordability or estimate a savings target. Add income records before setting one.")
    elif balance < 0:
        suggestions.append(
            f"Recorded expenses exceed income by ${abs(balance):.2f}. Verify the entries, then prioritize any changes you identify as feasible; this assistant cannot determine which costs are essential."
        )
    else:
        suggestions.append(
            f"Recorded income minus expenses is ${balance:.2f}; this is not guaranteed available cash. Check bills and actual balances before deciding whether to save any of it."
        )

    return f"Recommendations based on your recorded {period} data:\n" + "\n".join(
        f"{index + 1}. {suggestion}" for index, suggestion in enumerate(suggestions[:3])
    )


def _advisor_requested_month(message: str, current_month: str) -> str:
    """Resolve explicit supported periods; otherwise use the current calendar month."""
    requested = re.search(r"\b(\d{4}-(?:0[1-9]|1[0-2]))\b", message)
    if requested:
        return requested.group(1)
    if re.search(r"\b(last|previous)\s+month\b", message, re.IGNORECASE):
        from app.services.finance_service import _shift_month

        return _shift_month(current_month, -1)
    return current_month

@_format_advisor_currency
def answer_question(message: str, data: dict) -> str:
    """Answer specific questions about finances."""
    words = message.split()
    
    # Income questions
    if any(word in words for word in ['income', 'earn', 'make', 'salary']):
        if data['total_income'] > 0:
            return f"💰 Your current total income is ${data['total_income']:.2f}. Based on your financial records, this comes from {len(data['incomes'])} income source(s). Your monthly income flow {'looks healthy' if data['total_income'] > data['total_expenses'] else 'needs attention as it\'s less than your expenses'}."
        else:
            return "📊 I don't see any income records in your account. Adding your income sources will help me provide better financial analysis."
    
    # Expense questions
    elif any(word in words for word in ['expense', 'spend', 'cost', 'pay']):
        if data['total_expenses'] > 0:
            top_cat = data['top_categories'][0] if data['top_categories'] else ('None', 0)
            return f"💳 Your total expenses are ${data['total_expenses']:.2f}. Your highest spending category is {top_cat[0]} at ${top_cat[1]:.2f}. You have {len(data['expenses'])} expense transactions recorded."
        else:
            return "📝 No expenses recorded yet. Start tracking your expenses to see spending patterns and get budget recommendations."
    
    # Balance questions
    elif any(word in words for word in ['balance', 'left', 'remaining', 'net']):
        if data['balance'] >= 0:
            return f"✅ Your current balance is ${data['balance']:.2f}. This means you're living within your means and have {'a surplus to save or invest' if data['balance'] > 0 else 'break-even finances'}."
        else:
            return f"⚠️ Your balance is negative at ${abs(data['balance']):.2f}. This indicates you're spending more than you earn. I recommend reviewing your expenses and finding areas to cut back."
    
    # Budget questions
    elif any(word in words for word in ['budget', 'limit', 'allocation']):
        if data['budget_analysis']:
            over_budget = [b for b in data['budget_analysis'] if b['status'] == 'over_budget']
            if over_budget:
                return f"📊 You have {len(data['budget_analysis'])} budgets set. {len(over_budget)} are over budget. {over_budget[0]['category']} is ${over_budget[0]['spent'] - over_budget[0]['limit']:.2f} over limit."
            else:
                return f"🎯 Great job! All {len(data['budget_analysis'])} budgets are on track. Your budget discipline is helping you maintain financial stability."
        else:
            return "📋 No budgets set yet. I recommend setting budgets for your top spending categories to control your spending."
    
    # Category-specific questions
    elif any(word in words for word in ['category', 'food', 'transport', 'shopping', 'entertainment']):
        mentioned_category = None
        for category in data['spending_by_category'].keys():
            if any(word in message.lower() for word in category.split()):
                mentioned_category = category
                break
        
        if mentioned_category:
            amount = data['spending_by_category'][mentioned_category]
            percentage = (amount / data['total_expenses'] * 100) if data['total_expenses'] > 0 else 0
            return f"📈 You spent ${amount:.2f} on {mentioned_category}, which is {percentage:.1f}% of your total expenses. {'This seems reasonable' if percentage < 20 else 'This is a significant portion of your spending'}."
        else:
            return f"🔍 I can analyze any spending category. Your top categories are: {', '.join([cat[0] for cat in data['top_categories']])}. Ask me about any of these!"
    
    # Default question response
    else:
        return f"🤔 I can answer questions about your income, expenses, budget, spending categories, and balance. Try asking something like 'How much do I spend on food?' or 'What's my current balance?'"

@_format_advisor_currency
def handle_request(message: str, data: dict) -> str:
    """Handle specific requests for information or actions."""
    words = message.split()
    
    # Show requests
    if any(word in words for word in ['show', 'tell', 'display']):
        if any(word in words for word in ['spending', 'expenses']):
            return f"📊 **Your Spending Breakdown:**\n\n" + "\n".join([f"• {cat}: ${amount:.2f}" for cat, amount in data['top_categories']])
        
        elif any(word in words for word in ['budget', 'budgets']):
            if data['budget_analysis']:
                return f"📋 **Budget Status:**\n\n" + "\n".join([f"• {b['category']}: ${b['spent']:.2f}/${b['limit']:.2f} ({b['percentage_used']:.1f}%)" for b in data['budget_analysis']])
            else:
                return "No budgets set. Would you like help creating one?"
        
        elif any(word in words for word in ['income', 'earnings']):
            return f"💰 **Income Overview:**\n\nTotal: ${data['total_income']:.2f}\nSources: {len(data['incomes'])}"
    
    # Calculate requests
    elif any(word in words for word in ['calculate', 'compute']):
        if any(word in words for word in ['save', 'saving']):
            if data['balance'] > 0:
                return f"💡 **Savings Calculation:**\n\nMonthly surplus: ${data['balance']:.2f}\nAnnual savings potential: ${data['balance'] * 12:.2f}\n5-year savings: ${data['balance'] * 60:.2f}"
            else:
                return f"📊 **Savings Analysis:**\n\nCurrently no surplus to save. Reducing expenses by ${abs(data['balance']) + 100:.2f} would enable monthly savings of $100."
        
        elif any(word in words for word in ['budget', 'budgets']):
            if data['total_expenses'] > 0:
                return f"📋 **Recommended Budgets:**\n\n" + "\n".join([f"• {cat}: ${amount * 1.1:.2f} (10% buffer)" for cat, amount in data['top_categories']])
    
    # Explain requests
    elif any(word in words for word in ['explain', 'why']):
        if data['balance'] < 0:
            return f"🔍 **Deficit Explanation:**\n\nYour expenses (${data['total_expenses']:.2f}) exceed income (${data['total_income']:.2f}) by ${abs(data['balance']):.2f}. Main contributors: {', '.join([cat[0] for cat in data['top_categories'][:2]])}."
        elif data['balance'] > 0:
            return f"✅ **Surplus Explanation:**\n\nYour income (${data['total_income']:.2f}) exceeds expenses (${data['total_expenses']:.2f}) by ${data['balance']:.2f}. This creates opportunities for savings and investments."
    
    return "🤔 I'm not sure how to handle that request. Try asking me to show, calculate, or explain something specific about your finances."

def handle_comparison(message: str, data: dict) -> str:
    """Handle comparison requests."""
    words = message.split()
    
    # Income vs expenses
    if any(word in words for word in ['income', 'expense']):
        if data['total_income'] > data['total_expenses']:
            ratio = data['total_expenses'] / data['total_income'] * 100
            return f"📊 **Income vs Expenses:**\n\nIncome: ${data['total_income']:.2f}\nExpenses: ${data['total_expenses']:.2f}\nRatio: {ratio:.1f}%\n\n✅ You're spending {ratio:.1f}% of your income, which is {'excellent' if ratio < 70 else 'good' if ratio < 90 else 'concerning'}."
        else:
            return f"📊 **Income vs Expenses:**\n\nIncome: ${data['total_income']:.2f}\nExpenses: ${data['total_expenses']:.2f}\n\n⚠️ Expenses exceed income by ${abs(data['balance']):.2f}. This needs immediate attention."
    
    # Category comparisons
    elif any(word in words for word in ['category', 'categories']):
        if len(data['top_categories']) >= 2:
            cat1, cat2 = data['top_categories'][0], data['top_categories'][1]
            return f"📈 **Category Comparison:**\n\n{cat1[0]}: ${cat1[1]:.2f}\n{cat2[0]}: ${cat2[1]:.2f}\n\n{cat1[0]} is ${cat1[1] - cat2[1]:.2f} {'higher' if cat1[1] > cat2[1] else 'lower'} than {cat2[0]}."
    
    return "📊 I can compare income vs expenses, or different spending categories. What would you like me to compare?"

def give_advice(message: str, data: dict) -> str:
    """Provide personalized advice based on financial situation."""
    words = message.split()
    
    # General advice
    if any(word in words for word in ['general', 'overall', 'advice']):
        advice = []
        if data['balance'] < 0:
            advice.append("🔴 **Priority 1:** Fix negative cash flow by reducing expenses or increasing income")
        if len([b for b in data['budget_analysis'] if b['status'] == 'over_budget']) > 0:
            advice.append("🟡 **Priority 2:** Review and adjust over-budget categories")
        if data['balance'] > 0:
            advice.append(f"🟢 **Priority 3:** Use ${data['balance']:.2f} surplus for savings/debt reduction")
        
        return "\n\n".join(advice) if advice else "✅ Your finances look good! Keep maintaining your current habits."
    
    # Specific advice
    elif any(word in words for word in ['save', 'saving']):
        if data['balance'] > 0:
            return f"💡 **Savings Advice:**\n\nWith a ${data['balance']:.2f} monthly surplus:\n• Emergency fund: ${data['balance'] * 3:.2f} (3 months)\n• Retirement: ${data['balance'] * 0.3:.2f}/month\n• Investments: ${data['balance'] * 0.2:.2f}/month"
        else:
            return "💡 **Savings Advice:**\n\nFirst, achieve positive cash flow. Then start with $1,000 emergency fund before other savings goals."
    
    elif any(word in words for word in ['budget', 'budgeting']):
        return f"📋 **Budgeting Advice:**\n\nBased on your spending:\n" + "\n".join([f"• {cat}: ${amount * 1.1:.2f} (with 10% buffer)" for cat, amount in data['top_categories']])
    
    return "🎯 I can give advice on saving, budgeting, debt reduction, or general financial planning. What specific area would you like advice on?"

@_format_advisor_currency
def solve_problem(message: str, data: dict) -> str:
    """Help solve financial problems."""
    words = message.split()
    
    # Overspending problem
    if any(word in words for word in ['overspend', 'over', 'too much']):
        over_budget = [b for b in data['budget_analysis'] if b['status'] == 'over_budget']
        if over_budget:
            return f"🔧 **Overspending Solution:**\n\nProblem areas: {', '.join([b['category'] for b in over_budget])}\n\nAction plan:\n" + "\n".join([f"• {b['category']}: Reduce by ${(b['spent'] - b['limit']):.2f}" for b in over_budget])
        else:
            return "✅ No overspending detected. Your budget discipline is working well!"
    
    # Low income problem
    elif any(word in words for word in ['income', 'low', 'increase']):
        return f"📈 **Income Improvement:**\n\nCurrent income: ${data['total_income']:.2f}\n\nSuggestions:\n• Negotiate salary raise\n• Develop new skills\n• Side hustle/freelance\n• Passive income streams\n\nTarget: Increase by ${data['total_expenses'] - data['total_income'] + 500:.2f} to achieve healthy surplus"
    
    # High expenses problem
    elif any(word in words for word in ['expense', 'cost', 'reduce', 'cut']):
        categories_str = "\n".join([f"{i+1}. {cat}: ${amount:.2f}" for i, (cat, amount) in enumerate(data.get('top_categories', []))])
        return f"✂️ **Expense Reduction:**\n\nTop 3 expense categories:\n{categories_str}\n\nFocus on reducing the top category by 20-30% for maximum impact."
    
    return "🔧 I can help with overspending, low income, or high expense problems. What specific financial challenge are you facing?"

@_format_advisor_currency
def generate_intelligent_response(message: str, data: dict) -> str:
    """Generate intelligent responses for general queries."""
    
    # Analyze the message content and financial context
    if data['balance'] < 0:
        return f"💬 I notice you're currently operating with a deficit of ${abs(data['balance']):.2f}. This requires immediate attention. Would you like me to help you create a plan to get back on track?"
    
    elif len([b for b in data['budget_analysis'] if b['status'] == 'over_budget']) > 0:
        count = len([b for b in data['budget_analysis'] if b['status'] == 'over_budget'])
        return f"💬 You have {count} budget category{'s' if count > 1 else ''} that need attention. I can help you analyze these and create a recovery plan. Shall we look at the details?"
    
    elif data['balance'] > 0:
        return f"💬 Great news! You have a monthly surplus of ${data['balance']:.2f}. This puts you in a strong position to build wealth. Would you like guidance on optimal allocation strategies?"
    
    else:
        return f"💬 I'm here to help with your financial questions. You can ask me about spending analysis, budget optimization, savings strategies, or any other financial topic. What's on your mind?"

# Data import and handling
IMPORT_TYPES = {"income", "expenses", "budgets", "debts"}


async def _import_financial_file(file: UploadFile, data_type: str, user: dict, file_format: str):
    if data_type not in IMPORT_TYPES:
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "imported_count": 0,
                "duplicate_count": 0,
                "errors": [{"record": 1, "message": "unsupported financial entity type"}],
                "message": "Unsupported data type.",
            },
        )
    filename = file.filename or ""
    if not filename.lower().endswith(f".{file_format}"):
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "imported_count": 0,
                "duplicate_count": 0,
                "errors": [{"record": 1, "message": f"file must have a .{file_format} extension"}],
                "message": f"File must be a {file_format.upper()} file.",
            },
        )

    max_bytes = settings.FINANCIAL_IMPORT_MAX_BYTES
    if file.size is not None and file.size > max_bytes:
        return JSONResponse(
            status_code=413,
            content={
                "success": False,
                "imported_count": 0,
                "duplicate_count": 0,
                "errors": [],
                "message": f"Upload exceeds the {max_bytes}-byte limit.",
            },
        )
    raw_content = await file.read(max_bytes + 1)
    if len(raw_content) > max_bytes:
        return JSONResponse(
            status_code=413,
            content={
                "success": False,
                "imported_count": 0,
                "duplicate_count": 0,
                "errors": [],
                "message": f"Upload exceeds the {max_bytes}-byte limit.",
            },
        )
    try:
        content = raw_content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "imported_count": 0,
                "duplicate_count": 0,
                "errors": [{"record": 1, "message": "file must use UTF-8 encoding"}],
                "message": "File encoding is not supported.",
            },
        )

    try:
        return import_json(user, content, data_type) if file_format == "json" else import_csv(user, content, data_type)
    except FinancialImportError as exc:
        return JSONResponse(status_code=exc.status_code, content=exc.as_response())


@router.post("/import/csv")
async def import_csv_data(
    file: UploadFile = File(...),
    data_type: str = Query(..., description="Type of data: expenses, income, budgets, debts"),
    user=Depends(get_current_user)
):
    """Validate and atomically append a user's CSV financial records to JSON storage."""
    return await _import_financial_file(file, data_type, user, "csv")

@router.post("/import/json")
async def import_json_data(
    file: UploadFile = File(...),
    data_type: str = Query(..., description="Type of data: expenses, income, budgets, debts"),
    user=Depends(get_current_user)
):
    """Validate and atomically append a user's JSON financial records to JSON storage."""
    return await _import_financial_file(file, data_type, user, "json")

@router.post("/generate-sample-data")
async def generate_sample_data(
    months: int = Query(default=6, ge=1, le=60, description="Number of calendar months of sample data"),
    user=Depends(get_current_user)
):
    """Generate deterministic sample records in the authenticated user's JSON store."""
    return await generate_canonical_sample_data(user, months)

# Expense analysis endpoints
@router.get("/analysis/monthly")
async def get_monthly_analysis(
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="Month in YYYY-MM format"),
    user=Depends(get_current_user)
):
    """Get comprehensive monthly financial analysis."""
    analysis = await canonical_expense_analyzer.analyze_monthly_expenses(user, month)
    return analysis

@router.get("/analysis/trends")
async def get_spending_trends(
    months: int = Query(default=6, ge=1, le=60, description="Number of calendar months to analyze"),
    user=Depends(get_current_user)
):
    """Get spending trends over multiple months."""
    trends = await canonical_expense_analyzer.analyze_spending_trends(user, months)
    return trends

@router.get("/analysis/anomalies")
async def detect_anomalies(
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="Month in YYYY-MM format"),
    user=Depends(get_current_user)
):
    """Detect spending anomalies and unusual patterns."""
    anomalies = await canonical_expense_analyzer.detect_anomalies(user, month)
    return {"anomalies": anomalies, "month": month}

@router.get("/analysis/budget-recommendations")
async def get_budget_recommendations(user=Depends(get_current_user)):
    """Get intelligent budget recommendations."""
    recommendations = await canonical_expense_analyzer.generate_budget_recommendations(user)
    return {"recommendations": recommendations}

@router.get("/recommendations")
async def get_recommendations(user=Depends(get_current_user)):
    """Get personalized financial recommendations."""
    try:
        from app.services.recommendation_engine_v2 import financial_recommendation_engine
        recommendations = await financial_recommendation_engine.generate_for_user(user)
        
        # Convert enum objects to strings for JSON serialization
        for rec in recommendations:
            if 'type' in rec and hasattr(rec['type'], 'value'):
                rec['type'] = rec['type'].value
            if 'priority' in rec and hasattr(rec['priority'], 'value'):
                rec['priority'] = rec['priority'].value
        
        return {"recommendations": recommendations}
    except Exception as e:
        raise HTTPException(status_code=500, detail="Unable to generate recommendations") from None

# Financial health endpoints
@router.get("/health/score")
async def get_financial_health_score(
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="Month in YYYY-MM format"),
    user=Depends(get_current_user)
):
    """Get comprehensive financial health score."""
    analysis = await canonical_expense_analyzer.analyze_monthly_expenses(user, month)
    return {
        "health_score": analysis["financial_health_score"],
        "month": month,
        "summary": analysis["summary"]
    }

@router.get("/health/dashboard")
async def get_health_dashboard(
    months: int = Query(default=6, ge=1, le=60, description="Number of calendar months to analyze"),
    user=Depends(get_current_user)
):
    """Get comprehensive financial health dashboard."""
    # Get trends
    trends = await canonical_expense_analyzer.analyze_spending_trends(user, months)
    
    # Get latest month analysis
    current_month = datetime.now().strftime('%Y-%m')
    latest_analysis = await canonical_expense_analyzer.analyze_monthly_expenses(user, current_month)

    # Generate recommendations from the same current-month canonical records.
    incomes = [record for record in await get_user_incomes(user) if str(record.get("date", ""))[:7] == current_month]
    expenses = [record for record in await get_user_expenses(user) if str(record.get("date", ""))[:7] == current_month]
    budgets = [record for record in await get_user_budgets(user) if record.get("month") == current_month]
    total_income = sum(canonical_expense_analyzer._amount(record) for record in incomes)
    total_expenses = sum(canonical_expense_analyzer._amount(record) for record in expenses)
    category_breakdown = {}
    for record in expenses:
        category = record.get("category", "Other")
        category_breakdown[category] = (
            category_breakdown.get(category, 0) + canonical_expense_analyzer._amount(record)
        )
    budget_data = {
        record["category"]: canonical_expense_analyzer._amount(record, "limit")
        for record in budgets
        if record.get("category") and "limit" in record
    }
    from app.services.recommendation_engine_v2 import financial_recommendation_engine
    recommendations = await financial_recommendation_engine.generate_recommendations(
        user_id=str(user.get("_id", "")),
        financial_data={
            "totalIncome": total_income,
            "totalExpenses": total_expenses,
            "categoryBreakdown": category_breakdown,
        },
        budget_data=budget_data,
    )
    
    return {
        "trends": trends,
        "latest_analysis": latest_analysis,
        "recommendations": recommendations[:5],  # Top 5 recommendations
        "health_score": latest_analysis["financial_health_score"]
    }

# Privacy and transparency endpoints
@router.get("/privacy/data-summary")
async def get_data_summary(user=Depends(get_current_user)):
    """Get summary of user's data for transparency."""
    from app.services.finance_service import load_data, INCOMES_FILE, EXPENSES_FILE, BUDGETS_FILE, DEBTS_FILE
    from app.services.recommendation_history import recommendation_history_path, read_recommendation_history

    user_key = user.get("email", str(user["_id"]))
    summary = {
        "expenses": len(load_data(EXPENSES_FILE).get(user_key, [])),
        "incomes": len(load_data(INCOMES_FILE).get(user_key, [])),
        "budgets": len(load_data(BUDGETS_FILE).get(user_key, [])),
        "debts": len(load_data(DEBTS_FILE).get(user_key, [])),
    }
    if recommendation_history_path().exists():
        summary["recommendations"] = len(read_recommendation_history().get(user_key, []))

    return {
        "data_summary": summary,
        "total_records": sum(summary.values()),
        "privacy_policy": "Your data is used only to provide personalized financial recommendations and is never shared with third parties.",
        "data_retention": "Data is retained for as long as you use the service. You can request deletion at any time.",
    }

@router.delete("/privacy/delete-data")
async def delete_user_data(user=Depends(get_current_user)):
    """Delete all user financial data (GDPR compliance)."""
    from app.services.recommendation_history import clear_recommendation_history_for_user
    from app.services.finance_service import (
        INCOMES_FILE, EXPENSES_FILE, BUDGETS_FILE, DEBTS_FILE,
    )

    user_key = user.get("email", str(user["_id"]))
    deleted_counts = {}

    for filename in [INCOMES_FILE, EXPENSES_FILE, BUDGETS_FILE, DEBTS_FILE]:
        def clear_financial_records(data):
            records = data.get(user_key, [])
            count = len(records)
            data[user_key] = []
            return True, count

        count = mutate_json(filename, clear_financial_records)
        deleted_counts[filename.replace(".json", "")] = count

    rec_count = clear_recommendation_history_for_user(user_key)
    if rec_count is not None:
        deleted_counts["recommendations"] = rec_count

    return {
        "message": "All your financial data has been deleted successfully",
        "deleted_records": deleted_counts,
        "total_deleted": sum(deleted_counts.values()),
    }
