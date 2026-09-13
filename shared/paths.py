"""Path resolution shared by both exes.

config/, data/, and usernames.json are all resolved relative to the running
exe (or script, in dev) so copying the whole AdriTurn folder onto a network
share "just works" from any PC, with no per-machine path to configure.
"""
import sys
from pathlib import Path


def base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def options_json_path() -> Path:
    return base_dir() / "config" / "options.json"


def usernames_json_path() -> Path:
    return base_dir() / "usernames.json"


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
