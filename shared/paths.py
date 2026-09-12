"""Path resolution shared by both exes.

config/ and data/ are resolved relative to the running exe (or script, in
dev) so copying the whole AdriTurn folder onto a network share "just works"
from any PC. usernames.json is the one exception: it lives at a fixed
absolute path, independent of where the exe copy sits.
"""
import sys
from pathlib import Path

# TODO: point this at the real network path once it's on the closed QA
# network (e.g. r"\\server\share\AdriTurn\usernames.json"). Left pointing at
# the local dist/ folder for now so the bundled exes have something to read
# out of the box.
USERNAMES_JSON_PATH = Path(r"C:\GIT\AdriTurn\dist\usernames.json")


def base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def options_json_path() -> Path:
    return base_dir() / "config" / "options.json"


def state_json_path() -> Path:
    return base_dir() / "data" / "state.json"


def state_lock_path() -> Path:
    return base_dir() / "data" / "state.json.lock"


def assets_fonts_dir() -> Path:
    # Fonts are bundled INTO the exe (PyInstaller datas), unlike config/data
    # which must stay editable next to it. When frozen, PyInstaller unpacks
    # bundled data under sys._MEIPASS at runtime.
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "assets" / "fonts"
    return base_dir() / "assets" / "fonts"
