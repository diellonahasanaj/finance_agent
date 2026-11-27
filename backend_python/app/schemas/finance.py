import math
import re
from datetime import date
from pydantic import BaseModel, Field, field_validator
from typing import Optional


def _finite_numeric(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean values are not valid financial amounts")
    try:
        if not math.isfinite(float(value)):
            raise ValueError("Financial values must be finite")
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Financial values must be finite numbers") from None
    return value


def _finite_required_numeric(value):
    if value is None:
        raise ValueError("Financial amount cannot be null")
    return _finite_numeric(value)


def _iso_date(value):
    if value is None:
        return value
    if not isinstance(value, str):
        raise ValueError("Date must use YYYY-MM-DD format")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Date must use YYYY-MM-DD format") from None
    if parsed.isoformat() != value:
        raise ValueError("Date must use YYYY-MM-DD format")
    return value


def _optional_iso_date(value):
    """Treat an empty optional date field like an omitted value."""
    if value == "":
        return None
    return _iso_date(value)


def _iso_month(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise ValueError("Month must use YYYY-MM format")
    if int(value[:4]) < 1:
        raise ValueError("Month year must be between 0001 and 9999")
    return value

class IncomeCreate(BaseModel):
    amount: float = Field(gt=0)
    source: Optional[str] = "Salary"
    date: str

    _numbers = field_validator("amount", mode="before")(_finite_numeric)
    _dates = field_validator("date", mode="before")(_iso_date)

class IncomeUpdate(BaseModel):
    amount: Optional[float] = Field(default=None, gt=0)
    source: Optional[str] = None
    date: Optional[str] = None

    _numbers = field_validator("amount", mode="before")(_finite_numeric)
    _dates = field_validator("date", mode="before")(_iso_date)

class ExpenseCreate(BaseModel):
    amount: float = Field(gt=0)
    category: str
    description: Optional[str] = None
    date: str

    _numbers = field_validator("amount", mode="before")(_finite_numeric)
    _dates = field_validator("date", mode="before")(_iso_date)

class ExpenseUpdate(BaseModel):
    amount: Optional[float] = Field(default=None, gt=0)
    category: Optional[str] = None
    description: Optional[str] = None
    date: Optional[str] = None

    _numbers = field_validator("amount", mode="before")(_finite_numeric)
    _dates = field_validator("date", mode="before")(_iso_date)

class BudgetCreate(BaseModel):
    category: str = Field(min_length=1)
    limit: float = Field(gt=0)
    month: str

    _numbers = field_validator("limit", mode="before")(_finite_numeric)
    _months = field_validator("month", mode="before")(_iso_month)

    @field_validator("category", mode="before")
    @classmethod
    def _nonempty_category(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Category must not be empty")
        return value.strip()

class DebtCreate(BaseModel):
    amount: float = Field(gt=0)
    creditor: Optional[str] = None
    date: Optional[str] = None
    interest_rate: Optional[float] = Field(default=None, ge=0)
    monthly_payment: Optional[float] = Field(default=None, ge=0)
    due_date: Optional[str] = None
    description: Optional[str] = None
    is_paid_off: Optional[bool] = False

    _numbers = field_validator("amount", "interest_rate", "monthly_payment", mode="before")(_finite_numeric)
    _dates = field_validator("date", "due_date", mode="before")(_optional_iso_date)

class DebtUpdate(BaseModel):
    amount: Optional[float] = Field(default=None, gt=0)
    creditor: Optional[str] = None
    date: Optional[str] = None
    interest_rate: Optional[float] = Field(default=None, ge=0)
    monthly_payment: Optional[float] = Field(default=None, ge=0)
    due_date: Optional[str] = None
    description: Optional[str] = None
    is_paid_off: Optional[bool] = None

    _numbers = field_validator("interest_rate", "monthly_payment", mode="before")(_finite_numeric)
    _amount = field_validator("amount", mode="before")(_finite_required_numeric)
    _dates = field_validator("date", "due_date", mode="before")(_optional_iso_date)
