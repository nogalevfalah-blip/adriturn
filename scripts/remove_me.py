"""Standalone console helper: removes the current Windows user from every
line in the shared queue (data/state.json next to this script). Run via
remove_me.bat. Deliberately has ZERO dependency on the shared/ package (no
compiled exe, no bundled modules needed) — just the standard library."""
import getpass
import json
import os
import time
from pathlib import Path

LOCK_STALE_SECONDS = 10
LOCK_RETRY_SECONDS = 3
LOCK_RETRY_INTERVAL = 0.1


def _acquire_lock(lock_path: Path):
    deadline = time.monotonic() + LOCK_RETRY_SECONDS
    while True:
        try:
            return os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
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
                raise TimeoutError(f"Could not acquire lock: {lock_path}")
            time.sleep(LOCK_RETRY_INTERVAL)


def main():
    base_dir = Path(__file__).resolve().parent
    state_path = base_dir / "data" / "state.json"
    lock_path = base_dir / "data" / "state.json.lock"
    username = getpass.getuser().lower()

    removed = 0
    try:
        fd = _acquire_lock(lock_path)
        try:
            if state_path.exists():
                with open(state_path, "r", encoding="utf-8") as f:
                    state = json.load(f)
            else:
                state = {"lines": []}

            for line in state.get("lines", []):
                people = line.get("people", [])
                before = len(people)
                line["people"] = [
                    p for p in people if (p.get("username") or "").lower() != username
                ]
                removed += before - len(line["people"])

            tmp_path = state_path.with_suffix(state_path.suffix + ".tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, state_path)
        finally:
            os.close(fd)
            try:
                lock_path.unlink()
            except OSError:
                pass
    except Exception as exc:
        print(f"שגיאה בהסרה מהתור: {exc}")
        input("לחץ Enter לסגירה...")
        return

    if removed:
        print(f"הוסרת מהתור ({removed} רשומות נמחקו).")
    else:
        print("לא נמצאת באף תור.")
    input("לחץ Enter לסגירה...")


if __name__ == "__main__":
    main()
