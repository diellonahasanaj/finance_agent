"""Validate and import financial records into the canonical per-user JSON files."""
import csv
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from bson import ObjectId

from app.core.config import settings
from app.services import finance_service
from app.services.json_store import JSONStorageError, mutate_json


FILE_CONSTANTS = {
    "income": "INCOMES_FILE",
    "expenses": "EXPENSES_FILE",
    "budgets": "BUDGETS_FILE",
    "debts": "DEBTS_FILE",
}
GROUPED_JSON_KEYS = {"income", "expenses", "budgets", "debts"}

CSV_HEADERS = {
    "income": {"_id", "amount", "source", "date", "created_at", "updated_at"},
    "expenses": {
        "_id", "amount", "category", "description", "date",
        "classification_confidence", "auto_classified", "created_at", "updated_at",
    },
    "budgets": {"_id", "category", "limit", "month", "created_at", "updated_at"},
    "debts": {
        "_id", "amount", "creditor", "date", "interest_rate", "monthly_payment",
        "minimum_payment", "due_date", "description", "is_paid_off", "created_at", "updated_at",
    },
}
REQUIRED_CSV_HEADERS = {
    "income": {"amount", "date"},
    "expenses": {"amount", "category", "date"},
    "budgets": {"category", "limit", "month"},
    "debts": {"amount"},
}
REQUIRED_FIELDS = {
    "income": {"amount", "date"},
    "expenses": {"amount", "category", "date"},
    "budgets": {"category", "limit", "month"},
    "debts": {"amount"},
}
FIELDS = finance_service.EXPORT_RECORD_FIELDS
OWNERSHIP_FIELDS = {"user_id", "email", "account_id", "owner_id", "owner_email"}
STRING_FIELDS = {
    "income": {"source"},
    "expenses": {"category", "description"},
    "budgets": {"category", "month"},
    "debts": {"creditor", "description"},
}
OPTIONAL_STRING_FIELDS = {
    "income": {"source"},
    "expenses": {"description"},
    "budgets": set(),
    "debts": {"creditor", "date", "due_date", "description"},
}
DATE_FIELDS = {
    "income": {"date"},
    "expenses": {"date"},
    "budgets": set(),
    "debts": {"date", "due_date"},
}
AMOUNT_FIELDS = {
    "income": {"amount"},
    "expenses": {"amount", "classification_confidence"},
    "budgets": {"limit"},
    "debts": {"amount", "interest_rate", "monthly_payment"},
}
POSITIVE_FIELDS = {"amount", "limit"}
NONNEGATIVE_FIELDS = {"interest_rate", "monthly_payment"}


class FinancialImportError(Exception):
    """Expected import failure with a safe API status and record-scoped errors."""

    def __init__(self, status_code: int, message: str, errors: list[dict] | None = None):
        self.status_code = status_code
        self.message = message
        self.errors = errors or []
        super().__init__(message)

    def as_response(self) -> dict:
        return {
            "success": False,
            "imported_count": 0,
            "duplicate_count": 0,
            "errors": self.errors,
            "message": self.message,
        }


def _issue(record_index: int, message: str) -> dict:
    return {"record": record_index, "message": message}


def _fail(status: int, message: str, errors: list[dict] | None = None):
    raise FinancialImportError(status, message, errors)


def _validate_depth(text: str) -> None:
    limit = settings.FINANCIAL_IMPORT_MAX_JSON_DEPTH
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > limit:
                _fail(413, f"JSON nesting exceeds the {limit}-level limit.")
        elif char in "]}":
            depth = max(depth - 1, 0)


def _json_constant(_value: str):
    raise ValueError("Non-finite JSON numbers are not supported")


def _check_content_size(content: str) -> None:
    limit = settings.FINANCIAL_IMPORT_MAX_BYTES
    if len(content.encode("utf-8")) > limit:
        _fail(413, f"Upload exceeds the {limit}-byte limit.")


def _parse_iso(value: str) -> bool:
    try:
        if "T" in value or " " in value:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be a finite number")
    try:
        decimal_value = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError(f"{field} must be a finite number") from None
    if not decimal_value.is_finite():
        raise ValueError(f"{field} must be a finite number")
    if field in POSITIVE_FIELDS and decimal_value <= 0:
        raise ValueError(f"{field} must be greater than zero")
    if field in NONNEGATIVE_FIELDS and decimal_value < 0:
        raise ValueError(f"{field} cannot be negative")
    if field == "classification_confidence" and not Decimal(0) <= decimal_value <= Decimal(1):
        raise ValueError("classification_confidence must be between zero and one")
    converted = float(decimal_value)
    if not Decimal(str(converted)).is_finite() or Decimal(str(converted)) != decimal_value:
        raise ValueError(f"{field} has more precision than the storage format supports")
    return converted


def _boolean(value: Any, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"true", "1"}:
            return True
        if normalized in {"false", "0"}:
            return False
    raise ValueError(f"{field} must be true or false")


def _normalize_record(entity: str, item: Any, record_index: int, *, csv_mode: bool = False) -> dict:
    if not isinstance(item, dict):
        raise ValueError("record must be an object")
    keys = set(item)
    forbidden = keys & OWNERSHIP_FIELDS
    if forbidden:
        raise ValueError("ownership fields are not accepted")

    allowed = set(FIELDS[entity])
    if csv_mode and entity == "debts":
        allowed.add("minimum_payment")
    unknown = keys - allowed
    if unknown:
        raise ValueError("record contains unsupported fields")

    normalized = {}
    for field in FIELDS[entity]:
        if field not in item:
            continue
        value = item[field]
        if csv_mode and isinstance(value, str) and not value.strip():
            if field == "_id" or field not in REQUIRED_FIELDS[entity]:
                continue
        if field == "_id":
            if not isinstance(value, str) or not value.strip() or len(value) > 128:
                raise ValueError("_id must be a non-empty string of at most 128 characters")
            normalized[field] = value
        elif field in AMOUNT_FIELDS[entity]:
            if value is None and field not in POSITIVE_FIELDS and field not in NONNEGATIVE_FIELDS:
                normalized[field] = None
            else:
                normalized[field] = _number(value, field)
        elif field == "auto_classified" or field == "is_paid_off":
            normalized[field] = _boolean(value, field)
        elif field in STRING_FIELDS[entity] or field in DATE_FIELDS[entity]:
            if value is None and field in OPTIONAL_STRING_FIELDS[entity]:
                normalized[field] = None
                continue
            if not isinstance(value, str):
                raise ValueError(f"{field} must be a string")
            if not value.strip() and field not in OPTIONAL_STRING_FIELDS[entity]:
                raise ValueError(f"{field} is required")
            if field in DATE_FIELDS[entity] and value:
                if entity == "budgets":
                    pass
                elif entity == "debts" and field == "due_date" and value.isdigit() and 1 <= int(value) <= 31:
                    pass
                elif not _parse_iso(value):
                    raise ValueError(f"{field} must use an ISO date or datetime format")
            normalized[field] = value
        elif field in {"created_at", "updated_at"}:
            if value is None:
                normalized[field] = None
            elif not isinstance(value, str) or not _parse_iso(value):
                raise ValueError(f"{field} must use an ISO datetime format")
            else:
                normalized[field] = value

    if entity == "income":
        normalized.setdefault("source", "Salary")
    elif entity == "expenses":
        normalized.setdefault("description", None)
    elif entity == "debts":
        normalized.setdefault("creditor", None)
        normalized.setdefault("date", None)
        normalized.setdefault("interest_rate", None)
        normalized.setdefault("monthly_payment", None)
        normalized.setdefault("due_date", None)
        normalized.setdefault("description", None)
        normalized.setdefault("is_paid_off", False)
    missing_fields = REQUIRED_FIELDS[entity] - normalized.keys()
    if missing_fields:
        raise ValueError(f"missing required field: {sorted(missing_fields)[0]}")
    if entity == "budgets":
        month = normalized.get("month")
        if (
            not isinstance(month, str)
            or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month)
            or month.startswith("0000-")
        ):
            raise ValueError("month must use YYYY-MM format")

    if csv_mode and entity == "debts" and "minimum_payment" in item:
        alias_value = item.get("minimum_payment")
        payment_value = item.get("monthly_payment")
        if alias_value not in (None, ""):
            alias_number = _number(alias_value, "monthly_payment")
            if payment_value not in (None, ""):
                current_number = _number(payment_value, "monthly_payment")
                if alias_number != current_number:
                    raise ValueError("minimum_payment conflicts with monthly_payment")
            normalized["monthly_payment"] = alias_number
    return normalized


def _normalize_and_collect(entity: str, items: list, *, csv_mode: bool = False) -> tuple[list[dict], int]:
    if len(items) > settings.FINANCIAL_IMPORT_MAX_RECORDS:
        _fail(413, f"Import exceeds the {settings.FINANCIAL_IMPORT_MAX_RECORDS}-record limit.")
    if not items:
        _fail(422, "The import contains no records.")

    errors = []
    normalized_items = []
    for index, item in enumerate(items, start=1):
        try:
            normalized_items.append(_normalize_record(entity, item, index, csv_mode=csv_mode))
        except (TypeError, ValueError) as exc:
            errors.append(_issue(index, str(exc)))
    if errors:
        _fail(422, "One or more records failed validation; no records were imported.", errors)

    by_id: dict[str, dict] = {}
    unique_items = []
    duplicate_count = 0
    conflicts = []
    for index, record in enumerate(normalized_items, start=1):
        record_id = record.get("_id")
        if record_id is not None and record_id in by_id:
            if _record_payload(by_id[record_id]) == _record_payload(record):
                duplicate_count += 1
            else:
                conflicts.append(_issue(index, "record ID conflicts with an earlier record in this file"))
            continue
        if record_id is not None:
            by_id[record_id] = record
        unique_items.append(record)
    if conflicts:
        _fail(409, "Duplicate record IDs have conflicting data; no records were imported.", conflicts)
    return unique_items, duplicate_count


def _record_payload(record: dict) -> dict:
    return {key: value for key, value in record.items() if key not in {"_id", "user_id"}}


def _check_existing_and_append(entity: str, user: dict, items: list[dict], initial_duplicate_count: int) -> dict:
    filename = getattr(finance_service, FILE_CONSTANTS[entity])
    user_key = finance_service._user_key(user)
    owner_id = str(user["_id"])

    def append_batch(all_users):
        if not isinstance(all_users, dict):
            raise JSONStorageError("Invalid financial storage structure")
        existing_records = all_users.get(user_key, [])
        if not isinstance(existing_records, list):
            raise JSONStorageError("Invalid financial storage structure")

        existing_by_id = {
            str(record.get("_id")): record
            for record in existing_records
            if isinstance(record, dict) and record.get("_id") is not None
        }
        added = []
        duplicates = initial_duplicate_count
        conflicts = []
        for index, imported in enumerate(items, start=1):
            record = dict(imported)
            record["user_id"] = owner_id
            if "_id" not in record:
                record["_id"] = str(ObjectId())
                while record["_id"] in existing_by_id:
                    record["_id"] = str(ObjectId())
            record_id = str(record["_id"])
            existing = existing_by_id.get(record_id)
            if existing is not None:
                comparable_existing = {
                    field: existing[field]
                    for field in FIELDS[entity]
                    if field in existing and field != "_id"
                }
                if _record_payload(comparable_existing) == _record_payload(record):
                    duplicates += 1
                else:
                    conflicts.append(_issue(index, "record ID conflicts with an existing record; no records were imported"))
                continue
            existing_by_id[record_id] = record
            added.append(record)

        if conflicts:
            raise FinancialImportError(409, "Record IDs conflict with existing data; no records were imported.", conflicts)
        if added:
            all_users.setdefault(user_key, []).extend(added)
        return bool(added), {
            "success": True,
            "imported_count": len(added),
            "duplicate_count": duplicates,
            "errors": [],
            "message": f"Imported {len(added)} {entity} record(s); skipped {duplicates} duplicate(s).",
        }

    return mutate_json(filename, append_batch)


def _persist(entity: str, user: dict, source_items: list, *, csv_mode: bool = False) -> dict:
    unique_items, duplicate_count = _normalize_and_collect(entity, source_items, csv_mode=csv_mode)
    return _check_existing_and_append(entity, user, unique_items, duplicate_count)


def import_json(user: dict, content: str, entity: str) -> dict:
    _check_content_size(content)
    _validate_depth(content)
    try:
        parsed = json.loads(content, parse_float=Decimal, parse_constant=_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError):
        _fail(400, "Invalid JSON file.", [_issue(1, "file is not valid JSON")])

    if isinstance(parsed, dict) and parsed.keys() & GROUPED_JSON_KEYS:
        if set(parsed) != GROUPED_JSON_KEYS or not all(isinstance(parsed[key], list) for key in GROUPED_JSON_KEYS):
            _fail(422, "Grouped JSON must contain arrays for all four financial entities.", [_issue(1, "invalid grouped export structure")])
        items = parsed[entity]
    elif isinstance(parsed, list):
        items = parsed
    elif isinstance(parsed, dict):
        items = [parsed]
    else:
        _fail(422, "JSON must be a record, a list of records, or a grouped export.", [_issue(1, "unsupported JSON structure")])

    if len(items) > settings.FINANCIAL_IMPORT_MAX_RECORDS:
        _fail(413, f"Import exceeds the {settings.FINANCIAL_IMPORT_MAX_RECORDS}-record limit.")
    return _persist(entity, user, items)


def import_csv(user: dict, content: str, entity: str) -> dict:
    _check_content_size(content)
    try:
        reader = csv.DictReader(io.StringIO(content, newline=""), strict=True)
        headers = reader.fieldnames
        if not headers:
            _fail(422, "CSV must include a header row.", [_issue(1, "missing header row")])
        if len(headers) != len(set(headers)) or any(not header.strip() for header in headers):
            _fail(422, "CSV headers must be non-empty and unique.", [_issue(1, "invalid or duplicate header")])
        unknown = set(headers) - CSV_HEADERS[entity]
        if unknown:
            _fail(422, "CSV contains unsupported columns.", [_issue(1, "record contains unsupported columns")])
        missing = REQUIRED_CSV_HEADERS[entity] - set(headers)
        if missing:
            _fail(422, "CSV is missing required columns.", [_issue(1, f"missing column: {sorted(missing)[0]}")])

        rows = []
        row_errors = []
        for record_index, row in enumerate(reader, start=1):
            if record_index > settings.FINANCIAL_IMPORT_MAX_RECORDS:
                _fail(413, f"Import exceeds the {settings.FINANCIAL_IMPORT_MAX_RECORDS}-record limit.")
            csv_row_number = reader.line_num
            if row == {} or all(value in (None, "") for value in row.values() if value is not None):
                continue
            if None in row:
                row_errors.append(_issue(csv_row_number, "row contains more values than the header"))
                continue
            if any(value is None for value in row.values()):
                row_errors.append(_issue(csv_row_number, "row has missing column values"))
                continue
            rows.append(row)
            if len(rows) > settings.FINANCIAL_IMPORT_MAX_RECORDS:
                _fail(413, f"Import exceeds the {settings.FINANCIAL_IMPORT_MAX_RECORDS}-record limit.")
        if row_errors:
            _fail(422, "One or more CSV rows are malformed; no records were imported.", row_errors)
    except csv.Error:
        _fail(400, "Invalid CSV file.", [_issue(1, "CSV quoting or row structure is malformed")])
    return _persist(entity, user, rows, csv_mode=True)
