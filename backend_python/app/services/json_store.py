"""Shared JSON storage primitives for backend-relative application data."""
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Tuple


BACKEND_DIR = Path(__file__).resolve().parents[2]


class JSONStorageError(RuntimeError):
    """Safe storage error that never includes file contents."""


_LOCKS_GUARD = threading.Lock()
_FILE_LOCKS: dict[str, threading.RLock] = {}


def resolve_storage_path(filename: os.PathLike | str, *, base_dir: os.PathLike | str | None = None) -> Path:
    """Resolve relative paths against backend_python, independent of process CWD."""
    path = Path(filename).expanduser()
    if not path.is_absolute():
        path = Path(base_dir).expanduser() / path if base_dir is not None else BACKEND_DIR / path
    return path.resolve()


def _lock_for(path: Path) -> threading.RLock:
    key = os.path.normcase(str(path))
    with _LOCKS_GUARD:
        lock = _FILE_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _FILE_LOCKS[key] = lock
        return lock


def _read_json_unlocked(path: Path, default_factory: Callable[[], Any]) -> Any:
    if not path.exists():
        return default_factory()
    try:
        with path.open("r", encoding="utf-8") as source:
            return json.load(source)
    except (json.JSONDecodeError, UnicodeError):
        raise JSONStorageError("Invalid JSON in storage file") from None
    except OSError:
        raise JSONStorageError("Unable to read JSON storage file") from None


def read_json(filename: os.PathLike | str, default_factory: Callable[[], Any] = dict) -> Any:
    """Read UTF-8 JSON; missing files follow the caller's default factory."""
    path = resolve_storage_path(filename)
    with _lock_for(path):
        return _read_json_unlocked(path, default_factory)


def _atomic_write_unlocked(path: Path, data: Any, *, validate_existing: bool) -> None:
    if not path.parent.is_dir():
        raise JSONStorageError("JSON storage directory does not exist")
    if validate_existing and path.exists():
        # Do not let a direct save silently replace a corrupt existing file.
        _read_json_unlocked(path, dict)

    temporary_path = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
        )
        temporary_path = Path(temporary_name)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as destination:
            json.dump(data, destination, default=str)
            destination.flush()
            os.fsync(destination.fileno())
        # Windows scanners and indexers can briefly hold a newly flushed temp
        # file. Retry transient replacement denials a few times while retaining
        # the same-file lock; permanent failures still raise safely.
        for attempt in range(5):
            try:
                os.replace(temporary_path, path)
                break
            except PermissionError:
                if os.name != "nt" or attempt == 4:
                    raise
                time.sleep(0.01 * (2 ** attempt))
        temporary_path = None
    except Exception:
        raise JSONStorageError("Unable to atomically write JSON storage file") from None
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def write_json(filename: os.PathLike | str, data: Any) -> None:
    """Atomically replace one UTF-8 JSON file using existing serialization rules."""
    path = resolve_storage_path(filename)
    with _lock_for(path):
        _atomic_write_unlocked(path, data, validate_existing=True)


def mutate_json(
    filename: os.PathLike | str,
    mutator: Callable[[Any], Tuple[bool, Any]],
    default_factory: Callable[[], Any] = dict,
    *,
    create_if_missing: bool = True,
) -> Any:
    """Serialize one in-process read-modify-write operation for a file.

    The lock is process-local. It does not coordinate multiple workers or
    processes; deployments must not treat it as cross-process serialization.
    The mutator returns ``(changed, result)``. A false ``changed`` value skips
    the write while still returning ``result``.
    """
    path = resolve_storage_path(filename)
    with _lock_for(path):
        if not create_if_missing and not path.exists():
            return None
        data = _read_json_unlocked(path, default_factory)
        changed, result = mutator(data)
        if changed:
            _atomic_write_unlocked(path, data, validate_existing=False)
        return result
