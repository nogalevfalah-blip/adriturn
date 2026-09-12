"""Shared-file JSON state storage with a simple lock, safe for a network path.

Reads are lock-free (writes are atomic via os.replace, so a reader never sees
a half-written file). Writes take an exclusive lock file so two processes
don't clobber each other's read-modify-write.
"""
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from .models import State

LOCK_STALE_SECONDS = 10
LOCK_RETRY_SECONDS = 3
LOCK_RETRY_INTERVAL = 0.1


class LockTimeoutError(RuntimeError):
    pass


@contextmanager
def _file_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + LOCK_RETRY_SECONDS
    fd = None
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            break
        except FileExistsError:
            try:
                age = time.time() - lock_path.stat().st_mtime
            except OSError:
                age = 0
            if age > LOCK_STALE_SECONDS:
                try:
                    lock_path.unlink()
                except OSError:
                    pass
                continue
            if time.monotonic() > deadline:
                raise LockTimeoutError(f"Could not acquire lock: {lock_path}")
            time.sleep(LOCK_RETRY_INTERVAL)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        try:
            lock_path.unlink()
        except OSError:
            pass


def load_state(state_path: Path) -> State:
    if not state_path.exists():
        return State.empty()
    with open(state_path, "r", encoding="utf-8") as f:
        return State.from_dict(json.load(f))


def save_state(state_path: Path, lock_path: Path, state: State) -> None:
    with _file_lock(lock_path):
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = state_path.with_suffix(state_path.suffix + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(state.to_dict(), f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, state_path)


def mtime_or_none(path: Path):
    try:
        return path.stat().st_mtime
    except OSError:
        return None


@contextmanager
def modify_state(state_path: Path, lock_path: Path):
    """Load, yield a mutable State to modify, save under the same lock."""
    with _file_lock(lock_path):
        state = load_state(state_path)
        yield state
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = state_path.with_suffix(state_path.suffix + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(state.to_dict(), f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, state_path)


def load_json(path: Path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default
