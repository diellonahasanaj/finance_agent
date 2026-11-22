"""
Finance service logic for income, expense, budget, and debt operations.
Handles file-based storage for financial data.
"""
from collections import defaultdict
from datetime import datetime, timezone
from fastapi import HTTPException
from typing import Dict, List, Optional
import hashlib
import calendar
import re
from app.schemas.finance import IncomeCreate, ExpenseCreate, BudgetCreate, DebtCreate, DebtUpdate, IncomeUpdate, ExpenseUpdate
from app.services.expense_classifier import expense_classifier
from app.services.json_store import mutate_json, read_json, write_json
from bson import ObjectId


_SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP", "CHF", "PLN"}
_CURRENCY_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "CHF": "CHF\u00a0", "PLN": "PLN\u00a0"}


def format_currency_text(text: str, currency: Optional[str] = None) -> str:
    """Format generated dollar-denominated text using the user's display currency.

    This changes labels only; it does not convert the underlying amounts. The
    supported codes and USD fallback match the frontend currency utility.
    """
    code = currency.upper() if isinstance(currency, str) else "USD"
    if code not in _SUPPORTED_CURRENCIES:
        code = "USD"
    if code == "USD":
        return text
    symbol = _CURRENCY_SYMBOLS[code]

    def replace(match: re.Match) -> str:
        raw_amount = match.group(1).replace(",", "")
        try:
            amount = float(raw_amount)
        except ValueError:
            return match.group(0)
        sign = "-" if amount < 0 else ""
        return f"{sign}{symbol}{abs(amount):,.2f}"

    return re.sub(r"\$\s*(-?\d[\d,]*(?:\.\d+)?)", replace, text)


# File-based storage for financial data
INCOMES_FILE = "incomes.json"
EXPENSES_FILE = "expenses.json"
BUDGETS_FILE = "budgets.json"
DEBTS_FILE = "debts.json"

EXPORT_RECORD_FIELDS = {
    "income": ("_id", "amount", "source", "date", "created_at", "updated_at"),
    "expenses": (
        "_id", "amount", "category", "description", "date",
        "classification_confidence", "auto_classified", "created_at", "updated_at",
    ),
    "budgets": ("_id", "category", "limit", "month", "created_at", "updated_at"),
    "debts": (
        "_id", "amount", "creditor", "date", "interest_rate", "monthly_payment",
        "due_date", "description", "is_paid_off", "created_at", "updated_at",
    ),
}

def load_data(filename):
    """Load data from file."""
    return read_json(filename)

def save_data(filename, data):
    """Save data to file."""
    write_json(filename, data)


def get_user_export_data(user) -> dict:
    """Return allow-listed canonical financial records owned by one user."""
    user_key = _user_key(user)
    files = {
        "income": INCOMES_FILE,
        "expenses": EXPENSES_FILE,
        "budgets": BUDGETS_FILE,
        "debts": DEBTS_FILE,
    }
    exported = {}
    for entity, filename in files.items():
        user_records = load_data(filename).get(user_key, [])
        fields = EXPORT_RECORD_FIELDS[entity]
        exported[entity] = [
            {field: record[field] for field in fields if field in record}
            for record in user_records
            if isinstance(record, dict)
        ]
    return exported

async def add_income(user, income: IncomeCreate):
    """
    Add a new income record for the user.
    """
    income_dict = income.dict()
    income_dict["_id"] = str(ObjectId())
    income_dict["user_id"] = str(user["_id"])
    income_dict["created_at"] = datetime.utcnow()
    
    # Use user email as key since we're using file storage
    user_key = user.get("email", str(user["_id"]))
    def append_income(incomes):
        incomes.setdefault(user_key, []).append(income_dict)
        return True, income_dict

    mutate_json(INCOMES_FILE, append_income)
    
    return income_dict

async def add_expense(user, expense: ExpenseCreate):
    """
    Add a new expense record for the user.
    Auto-classifies category from description when not provided or set to Other.
    """
    expense_dict = expense.dict()
    title = expense_dict.get("description") or expense_dict.get("category") or ""
    classified_category, confidence = expense_classifier.classify_expense(
        title, expense_dict.get("description") or ""
    )
    if not expense_dict.get("category") or expense_dict.get("category") in ("Other", "General"):
        expense_dict["category"] = classified_category
    expense_dict["classification_confidence"] = confidence
    expense_dict["auto_classified"] = expense_dict["category"] == classified_category

    expense_dict["_id"] = str(ObjectId())
    expense_dict["user_id"] = str(user["_id"])
    expense_dict["created_at"] = datetime.utcnow()
    
    user_key = user.get("email", str(user["_id"]))
    def append_expense(expenses):
        expenses.setdefault(user_key, []).append(expense_dict)
        return True, expense_dict

    mutate_json(EXPENSES_FILE, append_expense)
    
    return expense_dict

async def set_budget(user, budget: BudgetCreate):
    """
    Set or update a budget for a category and month.
    """
    budget_dict = budget.dict()
    budget_dict["_id"] = str(ObjectId())
    budget_dict["user_id"] = str(user["_id"])
    budget_dict["created_at"] = datetime.utcnow()
    
    user_key = user.get("email", str(user["_id"]))
    def upsert_budget(budgets):
        user_budgets = budgets.setdefault(user_key, [])
        existing_index = next((
            index for index, existing in enumerate(user_budgets)
            if existing.get("category") == budget_dict["category"]
            and existing.get("month") == budget_dict["month"]
        ), None)
        if existing_index is None:
            user_budgets.append(budget_dict)
            result = budget_dict
        else:
            existing = user_budgets[existing_index]
            updated = {**existing, "limit": budget_dict["limit"], "updated_at": datetime.utcnow()}
            updated.setdefault("_id", budget_dict["_id"])
            updated.setdefault("created_at", budget_dict["created_at"])
            user_budgets[existing_index] = updated
            result = updated
        return True, result

    saved_budget = mutate_json(BUDGETS_FILE, upsert_budget)
    
    return saved_budget

async def delete_budget(user, budget_id: str) -> bool:
    """Delete one budget owned by the authenticated user."""
    user_key = _user_key(user)

    def remove_budget(budgets):
        user_budgets = budgets.get(user_key, [])
        remaining = [budget for budget in user_budgets if budget.get("_id") != budget_id]
        if len(remaining) == len(user_budgets):
            return False, False
        budgets[user_key] = remaining
        return True, True

    return mutate_json(BUDGETS_FILE, remove_budget, create_if_missing=False)

async def add_debt(user, debt: DebtCreate):
    """
    Add a new debt record for the user.
    """
    debt_dict = debt.dict()
    debt_dict["_id"] = str(ObjectId())
    debt_dict["user_id"] = str(user["_id"])
    debt_dict["created_at"] = datetime.utcnow()
    
    # If due_date is provided but date is not, use due_date as date
    if "due_date" in debt_dict and debt_dict["due_date"] and ("date" not in debt_dict or not debt_dict["date"]):
        debt_dict["date"] = debt_dict["due_date"]
    
    user_key = user.get("email", str(user["_id"]))
    def append_debt(debts):
        debts.setdefault(user_key, []).append(debt_dict)
        return True, debt_dict

    mutate_json(DEBTS_FILE, append_debt)
    
    return debt_dict

async def update_debt(user, debt_id: str, update: DebtUpdate):
    """
    Update an existing debt record.
    """
    user_key = user.get("email", str(user["_id"]))
    update_dict = update.dict(exclude_unset=True)

    def update_record(debts):
        for debt in debts.get(user_key, []):
            if debt.get("_id") == debt_id:
                debt.update(update_dict)
                debt["updated_at"] = datetime.utcnow()
                return True, debt
        raise HTTPException(status_code=404, detail="Debt not found")

    return mutate_json(DEBTS_FILE, update_record)

async def delete_debt(user, debt_id: str):
    """
    Delete a debt record.
    """
    user_key = user.get("email", str(user["_id"]))

    def remove_record(debts):
        user_debts = debts.get(user_key, [])
        debt_index = next((index for index, debt in enumerate(user_debts) if debt.get("_id") == debt_id), None)
        if debt_index is None:
            raise HTTPException(status_code=404, detail="Debt not found")
        user_debts.pop(debt_index)
        return True, None

    mutate_json(DEBTS_FILE, remove_record)
    return {"message": "Debt deleted successfully"}

async def get_user_incomes(user):
    """Get all incomes for a user."""
    incomes = load_data(INCOMES_FILE)
    user_key = user.get("email", str(user["_id"]))
    return incomes.get(user_key, [])

async def get_user_expenses(user):
    """Get all expenses for a user."""
    expenses = load_data(EXPENSES_FILE)
    user_key = user.get("email", str(user["_id"]))
    return expenses.get(user_key, [])

async def get_user_budgets(user):
    """Get all budgets for a user."""
    budgets = load_data(BUDGETS_FILE)
    user_key = user.get("email", str(user["_id"]))
    return budgets.get(user_key, [])

async def get_user_debts(user):
    """Get all debts for a user."""
    debts = load_data(DEBTS_FILE)
    user_key = user.get("email", str(user["_id"]))
    return debts.get(user_key, [])


def _sample_record_id(owner_id: str, entity: str, identity: str) -> str:
    """Return a stable 24-hex ID in a namespace reserved for generated samples."""
    material = f"personal-finance-sample-v1|{owner_id}|{entity}|{identity}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:24]


def _sample_record(owner_id: str, entity: str, identity: str, values: dict) -> dict:
    return {
        **values,
        "_id": _sample_record_id(owner_id, entity, identity),
        "user_id": owner_id,
        "sample_data": "generated",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def _sample_payload(record: dict) -> dict:
    return {
        key: value for key, value in record.items()
        if key not in {"_id", "user_id", "created_at"}
    }


async def generate_sample_data(user, months: int = 6) -> dict:
    """Append deterministic, user-scoped sample records to canonical JSON files.

    Existing records are never replaced. Identical generated records are
    recognized by their stable IDs; budget entries are also skipped when a
    budget already exists for the same user, category, and month.
    """
    if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 60:
        raise HTTPException(status_code=422, detail="months must be an integer between 1 and 60")
    if not isinstance(user, dict) or not user.get("_id"):
        raise HTTPException(status_code=401, detail="Authentication is required")

    owner_id = str(user["_id"])
    user_key = _user_key(user)
    current_month = datetime.now().strftime("%Y-%m")
    month_keys = [_shift_month(current_month, offset) for offset in range(-(months - 1), 1)]

    expense_templates = (
        ("rent", "Housing", "Monthly Rent", 1500.0, "monthly", True),
        ("groceries", "Food", "Grocery Shopping", 200.0, "weekly", False),
        ("fuel", "Transportation", "Gas Station", 50.0, "weekly", False),
        ("utilities", "Utilities", "Electricity Bill", 120.0, "monthly", True),
        ("subscription", "Entertainment", "Netflix Subscription", 15.0, "monthly", False),
        ("dining", "Food", "Restaurant Dinner", 45.0, "biweekly", False),
        ("clothing", "Shopping", "Clothing Purchase", 80.0, "monthly", False),
        ("pharmacy", "Healthcare", "Pharmacy", 25.0, "monthly", True),
    )
    expense_records = []
    income_records = []
    budget_records = []
    category_month_spending: dict[tuple[str, str], float] = defaultdict(float)

    for month in month_keys:
        year, month_number = (int(part) for part in month.split("-"))
        last_day = calendar.monthrange(year, month_number)[1]
        monthly_expenses = []
        for template_key, category, description, base_amount, frequency, essential in expense_templates:
            if frequency == "monthly":
                occurrences = [(1, 1.0)]
            elif frequency == "weekly":
                occurrences = [(min(day, last_day), 1.0) for day in (3, 10, 17, 24)]
            else:
                occurrences = [(min(day, last_day), 1.0) for day in (8, 22)]

            for occurrence, (day, factor) in enumerate(occurrences, start=1):
                amount = round(base_amount * factor, 2)
                record = _sample_record(
                    owner_id,
                    "expense",
                    f"{month}|{template_key}|{occurrence}",
                    {
                        "amount": amount,
                        "category": category,
                        "description": description,
                        "date": f"{month}-{day:02d}",
                        "is_essential": essential,
                    },
                )
                monthly_expenses.append(record)
                category_month_spending[(month, category)] += amount
        expense_records.extend(monthly_expenses)

        income_records.append(_sample_record(
            owner_id,
            "income",
            month,
            {"amount": 4500.0, "source": "Monthly Salary", "date": f"{month}-01"},
        ))

        for category in ("Housing", "Food", "Transportation", "Utilities", "Entertainment", "Shopping", "Healthcare"):
            spent = category_month_spending[(month, category)]
            if spent:
                budget_records.append(_sample_record(
                    owner_id,
                    "budget",
                    f"{month}|{category}",
                    {"category": category, "limit": round(spent * 0.8, 2), "month": month},
                ))

    first_month = month_keys[0]
    debt_records = [_sample_record(
        owner_id,
        "debt",
        "credit-card",
        {
            "amount": 5000.0,
            "creditor": "Credit Card Company",
            "date": f"{first_month}-01",
            "interest_rate": 18.9,
            "monthly_payment": 150.0,
            "due_date": f"{current_month}-15",
            "description": "Sample credit card balance",
            "is_paid_off": False,
        },
    )]

    # Fail before writing anything if any canonical file is malformed or has an
    # invalid root/user-bucket structure. Per-file replacements remain atomic;
    # the JSON architecture cannot provide a transaction across all four files.
    entity_files = {
        "expenses": (EXPENSES_FILE, expense_records),
        "income": (INCOMES_FILE, income_records),
        "budgets": (BUDGETS_FILE, budget_records),
        "debts": (DEBTS_FILE, debt_records),
    }
    for filename, _records in entity_files.values():
        stored = load_data(filename)
        if not isinstance(stored, dict) or not isinstance(stored.get(user_key, []), list):
            raise HTTPException(status_code=500, detail="Financial storage has an invalid structure")

    # Detect stable-ID conflicts across every file before the first write, so
    # ordinary conflicts cannot leave only some entity types generated.
    for entity, (filename, candidates) in entity_files.items():
        stored_records = load_data(filename).get(user_key, [])
        by_id = {
            str(record.get("_id")): record
            for record in stored_records
            if isinstance(record, dict) and record.get("_id") is not None
        }
        for candidate in candidates:
            existing = by_id.get(candidate["_id"])
            if existing is not None:
                if (
                    existing.get("sample_data") == "generated"
                    and _sample_payload(existing) == _sample_payload(candidate)
                ):
                    continue
                raise HTTPException(status_code=409, detail="Generated sample record ID conflicts with existing data")

    generated_data = {entity: 0 for entity in entity_files}
    existing_data = {entity: 0 for entity in entity_files}
    skipped_data = {entity: 0 for entity in entity_files}

    for entity, (filename, candidates) in entity_files.items():
        def append_samples(all_users):
            if not isinstance(all_users, dict):
                raise HTTPException(status_code=500, detail="Financial storage has an invalid structure")
            records = all_users.get(user_key, [])
            if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
                raise HTTPException(status_code=500, detail="Financial storage has an invalid structure")

            by_id = {str(item.get("_id")): item for item in records if item.get("_id") is not None}
            pending = []
            duplicates = 0
            skipped = 0
            for candidate in candidates:
                record_id = candidate["_id"]
                existing = by_id.get(record_id)
                if existing is not None:
                    if existing.get("sample_data") == "generated" and _sample_payload(existing) == _sample_payload(candidate):
                        duplicates += 1
                        continue
                    raise HTTPException(status_code=409, detail="Generated sample record ID conflicts with existing data")

                if entity == "budgets" and any(
                    item.get("category") == candidate.get("category")
                    and item.get("month") == candidate.get("month")
                    for item in records
                ):
                    skipped += 1
                    continue
                pending.append(candidate)
                by_id[record_id] = candidate

            if pending:
                all_users.setdefault(user_key, []).extend(pending)
            return bool(pending), (len(pending), duplicates, skipped)

        inserted, duplicates, skipped = mutate_json(filename, append_samples)
        generated_data[entity] = inserted
        existing_data[entity] = duplicates
        skipped_data[entity] = skipped

    return {
        "success": True,
        "generated_data": generated_data,
        "existing_data": existing_data,
        "skipped_data": skipped_data,
        "message": f"Sample data generated or reused for {months} month(s); existing records were preserved.",
    }


def _user_key(user) -> str:
    return user.get("email", str(user["_id"]))


async def update_expense(user, expense_id: str, update: ExpenseUpdate):
    """Update an existing expense record."""
    user_key = _user_key(user)
    update_dict = update.dict(exclude_unset=True)

    def update_record(expenses):
        user_expenses = expenses.get(user_key, [])
        for index, expense in enumerate(user_expenses):
            if expense.get("_id") == expense_id:
                updated = {**expense}
                for field, value in update_dict.items():
                    if value is not None:
                        updated[field] = value
                if update.description or update.category:
                    title = updated.get("description") or updated.get("category") or ""
                    classified_category, confidence = expense_classifier.classify_expense(
                        title, updated.get("description") or ""
                    )
                    if update.category in (None, "Other", "General"):
                        updated["category"] = classified_category
                    updated["classification_confidence"] = confidence
                updated["updated_at"] = datetime.utcnow()
                user_expenses[index] = updated
                return True, updated
        return False, None

    return mutate_json(EXPENSES_FILE, update_record)


async def delete_expense(user, expense_id: str) -> bool:
    """Delete an expense record."""
    user_key = _user_key(user)

    def remove_record(expenses):
        user_expenses = expenses.get(user_key, [])
        filtered = [expense for expense in user_expenses if expense.get("_id") != expense_id]
        if len(filtered) == len(user_expenses):
            return False, False
        expenses[user_key] = filtered
        return True, True

    return mutate_json(EXPENSES_FILE, remove_record)


async def update_income(user, income_id: str, update: IncomeUpdate):
    """Update an existing income record."""
    user_key = _user_key(user)
    update_dict = update.dict(exclude_unset=True)

    def update_record(incomes):
        user_incomes = incomes.get(user_key, [])
        for index, income in enumerate(user_incomes):
            if income.get("_id") == income_id:
                updated = {**income}
                for field, value in update_dict.items():
                    if value is not None:
                        updated[field] = value
                updated["updated_at"] = datetime.utcnow()
                user_incomes[index] = updated
                return True, updated
        return False, None

    return mutate_json(INCOMES_FILE, update_record)


async def delete_income(user, income_id: str) -> bool:
    """Delete an income record."""
    user_key = _user_key(user)

    def remove_record(incomes):
        user_incomes = incomes.get(user_key, [])
        filtered = [income for income in user_incomes if income.get("_id") != income_id]
        if len(filtered) == len(user_incomes):
            return False, False
        incomes[user_key] = filtered
        return True, True

    return mutate_json(INCOMES_FILE, remove_record)


async def get_category_statistics(user, month: Optional[str] = None) -> dict:
    """Get expense and income category statistics."""
    expenses = _filter_by_month(await get_user_expenses(user), month)
    incomes = _filter_by_month(await get_user_incomes(user), month)

    expense_stats = _category_breakdown(expenses)
    income_stats: Dict[str, float] = defaultdict(float)
    for income in incomes:
        source = income.get("source", "Other")
        income_stats[source] += income.get("amount", 0)

    return {
        "expense_categories": [
            {"category": k, "amount": v, "type": "expense"}
            for k, v in sorted(expense_stats.items(), key=lambda x: x[1], reverse=True)
        ],
        "income_categories": [
            {"category": k, "amount": v, "type": "income"}
            for k, v in sorted(income_stats.items(), key=lambda x: x[1], reverse=True)
        ],
        "total_expenses": sum(expense_stats.values()),
        "total_income": sum(income_stats.values()),
    }


async def get_transactions(
    user,
    type_filter: Optional[str] = None,
    search: Optional[str] = None,
    category: Optional[str] = None,
    month: Optional[str] = None,
    page: int = 1,
    page_size: int = 10,
) -> dict:
    """Get paginated, filterable list of all transactions."""
    incomes = await get_user_incomes(user)
    expenses = await get_user_expenses(user)

    transactions = []
    for income in incomes:
        transactions.append({**income, "type": "income", "label": income.get("source", "Income")})
    for expense in expenses:
        transactions.append({
            **expense,
            "type": "expense",
            "label": expense.get("description") or expense.get("category", "Expense"),
        })

    if type_filter in ("income", "expense"):
        transactions = [t for t in transactions if t["type"] == type_filter]

    if month:
        transactions = [t for t in transactions if str(t.get("date", "")).startswith(month)]

    if category:
        transactions = [
            t for t in transactions
            if t.get("category", "").lower() == category.lower()
            or t.get("source", "").lower() == category.lower()
        ]

    if search:
        query = search.lower()
        transactions = [
            t for t in transactions
            if query in str(t.get("label", "")).lower()
            or query in str(t.get("category", "")).lower()
            or query in str(t.get("source", "")).lower()
            or query in str(t.get("description", "")).lower()
            or query in str(t.get("amount", ""))
        ]

    transactions.sort(key=lambda x: x.get("date", ""), reverse=True)

    total = len(transactions)
    start = (page - 1) * page_size
    end = start + page_size

    return {
        "items": transactions[start:end],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


def _filter_by_month(records: List[dict], month: Optional[str]) -> List[dict]:
    if not month:
        return records
    try:
        parsed_month = datetime.strptime(month, "%Y-%m")
        if parsed_month.strftime("%Y-%m") != month:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("Month must use YYYY-MM format")
    filtered = []
    for record in records:
        try:
            record_month = datetime.strptime(str(record.get("date", ""))[:7], "%Y-%m").strftime("%Y-%m")
        except (TypeError, ValueError):
            continue
        if record_month == month:
            filtered.append(record)
    return filtered


def _shift_month(month: str, offset: int) -> str:
    year, month_number = (int(part) for part in month.split("-"))
    month_index = year * 12 + month_number - 1 + offset
    return f"{month_index // 12:04d}-{month_index % 12 + 1:02d}"


def _category_breakdown(expenses: List[dict]) -> Dict[str, float]:
    breakdown: Dict[str, float] = defaultdict(float)
    for expense in expenses:
        category = expense.get("category", "Other")
        breakdown[category] += expense.get("amount", 0)
    return dict(breakdown)


def _monthly_trends(
    incomes: List[dict], expenses: List[dict], months: int = 6, end_month: Optional[str] = None
) -> List[dict]:
    if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 60:
        raise ValueError("months must be an integer between 1 and 60")
    end_month = end_month or datetime.now().strftime("%Y-%m")
    try:
        parsed_end_month = datetime.strptime(end_month, "%Y-%m")
        if parsed_end_month.strftime("%Y-%m") != end_month:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("end_month must use YYYY-MM format")
    start_month = _shift_month(end_month, -(months - 1))
    month_keys: Dict[str, dict] = {
        _shift_month(start_month, offset): {"month": _shift_month(start_month, offset), "income": 0.0, "expenses": 0.0}
        for offset in range(months)
    }
    for record in incomes:
        try:
            month = datetime.strptime(str(record.get("date", ""))[:7], "%Y-%m").strftime("%Y-%m")
            if month in month_keys:
                month_keys[month]["income"] += float(record.get("amount", 0))
        except (TypeError, ValueError):
            continue
    for record in expenses:
        try:
            month = datetime.strptime(str(record.get("date", ""))[:7], "%Y-%m").strftime("%Y-%m")
            if month in month_keys:
                month_keys[month]["expenses"] += float(record.get("amount", 0))
        except (TypeError, ValueError):
            continue

    trends = []
    for month in month_keys:
        data = month_keys[month]
        trends.append(
            {
                "month": month,
                "income": data["income"],
                "expenses": data["expenses"],
                "savings": data["income"] - data["expenses"],
            }
        )
    return trends


async def build_dashboard_data(user, month: Optional[str] = None) -> dict:
    """Build unified dashboard payload from file-based financial records."""
    month = month or datetime.now().strftime("%Y-%m")
    incomes = _filter_by_month(await get_user_incomes(user), month)
    expenses = _filter_by_month(await get_user_expenses(user), month)
    budgets = await get_user_budgets(user)
    debts = await get_user_debts(user)

    if month:
        budgets = [b for b in budgets if b.get("month") == month]

    total_income = sum(i.get("amount", 0) for i in incomes)
    total_expenses = sum(e.get("amount", 0) for e in expenses)
    balance = total_income - total_expenses
    total_debts = sum(d.get("amount", 0) for d in debts if not d.get("is_paid_off", False))
    category_breakdown = _category_breakdown(expenses)

    budget_status = []
    for budget in budgets:
        category = budget.get("category")
        category_expenses = category_breakdown.get(category, 0)
        budget_limit = budget.get("limit", 0)
        percentage_used = (category_expenses / budget_limit * 100) if budget_limit > 0 else 0
        budget_status.append(
            {
                "category": category,
                "limit": budget_limit,
                "spent": category_expenses,
                "remaining": budget_limit - category_expenses,
                "percentage_used": percentage_used,
                "percentage": percentage_used,
                "month": budget.get("month"),
            }
        )

    alerts = []
    if balance < 0:
        alerts.append(
            {
                "type": "error",
                "message": "Monthly balance is negative",
                "reason": f"Total expenses (${total_expenses:.2f}) exceed total income (${total_income:.2f})",
                "impact": f"You are spending ${abs(balance):.2f} more than you earn this month",
            }
        )

    for budget_stat in budget_status:
        if budget_stat["percentage_used"] > 100:
            alerts.append(
                {
                    "type": "warning",
                    "message": f"{budget_stat['category']} budget exceeded",
                    "reason": f"Spent ${budget_stat['spent']:.2f} of ${budget_stat['limit']:.2f} budget",
                    "impact": f"Over budget by ${budget_stat['spent'] - budget_stat['limit']:.2f}",
                }
            )
        elif budget_stat["percentage_used"] >= 80:
            alerts.append(
                {
                    "type": "info",
                    "message": f"{budget_stat['category']} budget nearly exceeded",
                    "reason": f"Used {budget_stat['percentage_used']:.1f}% of budget",
                    "impact": f"Only ${budget_stat['remaining']:.2f} remaining",
                }
            )

    recommendations = []
    for budget_stat in budget_status:
        if budget_stat["percentage_used"] > 100:
            recommendations.append(
                {
                    "category": budget_stat["category"],
                    "title": f"Reduce {budget_stat['category']} spending",
                    "description": f"Cut back on {budget_stat['category']} by ${budget_stat['spent'] - budget_stat['limit']:.2f}",
                    "priority": "high",
                    "reasoning": (
                        f"You spent ${budget_stat['spent']:.2f} on {budget_stat['category']}, "
                        f"which exceeds your ${budget_stat['limit']:.2f} budget."
                    ),
                }
            )

    if balance > 0:
        recommendations.append(
            {
                "category": "Savings",
                "title": "Increase savings",
                "description": f"You have a surplus of ${balance:.2f}. Consider adding it to savings.",
                "priority": "medium",
                "reasoning": f"Your positive balance of ${balance:.2f} can improve financial security.",
            }
        )

    currency = user.get("currency")
    for item in alerts + recommendations:
        for field, value in item.items():
            if isinstance(value, str):
                item[field] = format_currency_text(value, currency)

    savings_target = user.get("savings_goal") or (total_income * 0.20)
    savings_progress = min((balance / savings_target * 100) if savings_target > 0 else 0, 100)

    recent = sorted(
        [{**expense, "type": "expense"} for expense in expenses]
        + [{**income, "type": "income"} for income in incomes],
        key=lambda x: x.get("date", ""),
        reverse=True,
    )[:8]

    return {
        "total_income": total_income,
        "total_expenses": total_expenses,
        "balance": balance,
        "net_income": balance,
        "total_debts": total_debts,
        "budget_status": budget_status,
        "budgets": budget_status,
        "categoryBreakdown": category_breakdown,
        "alerts": alerts,
        "recommendations": recommendations,
        "recent_transactions": recent[:5],
        "income_count": len(incomes),
        "expense_count": len(expenses),
        "budget_count": len(budgets),
        "debt_count": len([d for d in debts if not d.get("is_paid_off", False)]),
        "savings_rate": (balance / total_income * 100) if total_income > 0 else 0,
        "savings_goal_progress": max(savings_progress, 0),
        "month": month,
    }


async def build_analytics_data(user, months: int = 6) -> dict:
    """Build analytics payload with real category and trend data."""
    if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 60:
        raise ValueError("months must be an integer between 1 and 60")
    incomes = await get_user_incomes(user)
    expenses = await get_user_expenses(user)
    budgets = await get_user_budgets(user)
    current_month = datetime.now().strftime("%Y-%m")
    trends = _monthly_trends(incomes, expenses, months, current_month)
    start_month = trends[0]["month"]
    period_expenses = []
    for record in expenses:
        try:
            record_month = datetime.strptime(str(record.get("date", ""))[:7], "%Y-%m").strftime("%Y-%m")
        except (TypeError, ValueError):
            continue
        if start_month <= record_month <= current_month:
            period_expenses.append(record)
    dashboard = await build_dashboard_data(user, current_month)

    category_breakdown = [
        {"category": cat, "amount": amt}
        for cat, amt in sorted(
            _category_breakdown(period_expenses).items(), key=lambda x: x[1], reverse=True
        )
    ]

    current_budgets = [b for b in budgets if b.get("month") == current_month]
    current_expenses = _filter_by_month(expenses, current_month)
    total_budget = sum(b.get("limit", 0) for b in current_budgets)
    total_spent = sum(e.get("amount", 0) for e in current_expenses)
    period_income = sum(item["income"] for item in trends)
    period_expenses = sum(item["expenses"] for item in trends)

    return {
        "categoryBreakdown": category_breakdown,
        "monthlyTrends": trends,
        "budgetStatus": {
            "total_budget": total_budget,
            "total_spent": total_spent,
            "percentage": (total_spent / total_budget * 100) if total_budget > 0 else 0,
        },
        "savingsRate": (period_income - period_expenses) / period_income * 100 if period_income > 0 else 0,
        "total_income": dashboard["total_income"],
        "total_expenses": dashboard["total_expenses"],
        "period": current_month,
        "period_start": start_month,
    }
