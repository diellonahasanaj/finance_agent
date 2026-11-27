"""Isolated tests for shared JSON persistence primitives."""
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services import json_store
from app.services.json_store import JSONStorageError, mutate_json, read_json, resolve_storage_path, write_json


def test_relative_path_resolution_ignores_current_working_directory(tmp_path, monkeypatch):
    before = resolve_storage_path("incomes.json")
    monkeypatch.chdir(tmp_path)
    after = resolve_storage_path("incomes.json")

    assert before == after == json_store.BACKEND_DIR / "incomes.json"
    assert resolve_storage_path("incomes.json", base_dir=tmp_path) == tmp_path / "incomes.json"


def test_write_uses_atomic_replacement_and_utf8(tmp_path):
    target = tmp_path / "records.json"
    write_json(target, {"name": "café"})

    assert json.loads(target.read_text(encoding="utf-8")) == {"name": "café"}
    assert list(tmp_path.iterdir()) == [target]


def test_malformed_json_is_not_silently_replaced(tmp_path):
    target = tmp_path / "records.json"
    original = "{malformed"
    target.write_text(original, encoding="utf-8")

    with pytest.raises(JSONStorageError, match="Invalid JSON"):
        read_json(target)
    with pytest.raises(JSONStorageError, match="Invalid JSON"):
        write_json(target, {})
    with pytest.raises(JSONStorageError, match="Invalid JSON"):
        mutate_json(target, lambda data: (True, None))

    assert target.read_text(encoding="utf-8") == original


def test_mutations_serialize_concurrent_in_process_increments(tmp_path):
    target = tmp_path / "counter.json"
    write_json(target, {"count": 0})

    def increment(_):
        mutate_json(target, lambda data: (data.update(count=data["count"] + 1) is None, None))

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(increment, range(120)))

    assert read_json(target)["count"] == 120


def test_failed_atomic_replace_cleans_temporary_file(tmp_path, monkeypatch):
    target = tmp_path / "records.json"
    target.write_text('{"old": true}', encoding="utf-8")

    def fail_replace(*_args):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(json_store.os, "replace", fail_replace)
    with pytest.raises(JSONStorageError, match="Unable to atomically write"):
        write_json(target, {"new": True})

    assert target.read_text(encoding="utf-8") == '{"old": true}'
    assert list(tmp_path.iterdir()) == [target]

@pytest.mark.skipif(os.name != "nt", reason="Windows-specific file locking behavior")
def test_transient_windows_replace_denial_is_retried(tmp_path, monkeypatch):
    target = tmp_path / "records.json"
    write_json(target, {"old": True})
    original_replace = json_store.os.replace
    attempts = 0

    def fail_twice_then_replace(source, destination):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise PermissionError("temporary Windows file lock")
        return original_replace(source, destination)

    monkeypatch.setattr(json_store.os, "replace", fail_twice_then_replace)
    write_json(target, {"new": True})

    assert attempts == (3 if json_store.os.name == "nt" else 1)
    assert read_json(target) == {"new": True}
