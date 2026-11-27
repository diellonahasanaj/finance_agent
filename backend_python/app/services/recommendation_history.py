"""Persistence helpers for explicitly saved recommendation history.

The original history file was opened relative to the process working directory.
Keep that location for compatibility while using the shared atomic JSON store.
Changing its location requires an inventory/migration decision because prior
launch directories may have produced separate files.
"""
import hashlib
import json
from pathlib import Path
from typing import Dict

from bson import ObjectId

from app.services.json_store import mutate_json, read_json


RECOMMENDATIONS_FILE = "recommendations.json"


def recommendation_history_path() -> Path:
    """Return the legacy CWD-relative history file as an absolute path."""
    return (Path.cwd() / RECOMMENDATIONS_FILE).resolve()


def read_recommendation_history() -> Dict:
    return read_json(recommendation_history_path())


def _fingerprint(record: Dict) -> str:
    stable = {
        key: value for key, value in record.items()
        if key not in {"_id", "user_id", "saved_at", "created_at", "is_implemented"}
    }
    encoded = json.dumps(stable, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def save_recommendation_for_user(user: Dict, recommendation: Dict) -> tuple[str, bool]:
    """Append once per logical recommendation ID, preserving the history shape."""
    user_key = user.get("email", str(user.get("_id", "")))
    account_id = str(user.get("_id", ""))
    candidate = dict(recommendation)
    logical_id = candidate.get("id") or candidate.get("_id")
    candidate_fingerprint = _fingerprint(candidate)
    candidate["_id"] = str(ObjectId())
    candidate["user_id"] = account_id

    def append(history):
        if not isinstance(history, dict):
            raise ValueError("Recommendation history has an invalid structure")
        records = history.get(user_key, [])
        if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
            raise ValueError("Recommendation history has an invalid structure")
        for existing in records:
            if logical_id and (existing.get("id") == logical_id or existing.get("_id") == logical_id):
                return False, (str(existing.get("_id", logical_id)), True)
            if not logical_id and _fingerprint(existing) == candidate_fingerprint:
                return False, (str(existing.get("_id", "")), True)
        from datetime import datetime, timezone

        candidate["saved_at"] = datetime.now(timezone.utc).isoformat()
        history.setdefault(user_key, []).append(candidate)
        return True, (candidate["_id"], False)

    return mutate_json(recommendation_history_path(), append)


def clear_recommendation_history_for_user(user_key: str):
    """Clear one user's saved history without creating an absent file."""
    def clear(history):
        if not isinstance(history, dict):
            raise ValueError("Recommendation history has an invalid structure")
        records = history.get(user_key, [])
        if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
            raise ValueError("Recommendation history has an invalid structure")
        count = len(records)
        history[user_key] = []
        return True, count

    return mutate_json(
        recommendation_history_path(), clear, create_if_missing=False
    )
