"""Pastel-floral visual theme shared by both windows."""
from PySide6.QtGui import QFontDatabase

from .paths import assets_fonts_dir

FONT_DISPLAY = "Varela Round"
FONT_BODY = "Assistant"

COLORS = {
    "bg": "#faf5ee",
    "titlebar_from": "#ecc9c4",
    "titlebar_to": "#e6cdd6",
    "toolbar_border": "#e4d2c4",
    "pink": "#f2d7d3",
    "pink_strong": "#e3aea6",
    "tan": "#e9dcc4",
    "blue": "#d4e1ea",
    "mauve": "#e6cdd6",
    "card_bg": "#fffaf4",
    "text_dark": "#4a3327",
    "text_heading": "#6b4a3f",
    "text_muted": "#a4897a",
    "danger": "#a5604f",
    "danger_border": "#b97b6c",
    "border": "#e4d6c9",
}

COLUMN_PALETTE = ["pink", "tan", "blue", "mauve"]
COLUMN_HEADING = {
    "pink": "#6b4234",
    "tan": "#6b5230",
    "blue": "#3f5566",
    "mauve": "#5c4258",
}

_loaded = False


def load_fonts():
    """Register the bundled TTFs with Qt so the family names above resolve.
    Safe to call more than once; safe if the font files are missing (falls
    back to the platform's default sans-serif)."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    fonts_dir = assets_fonts_dir()
    if not fonts_dir.is_dir():
        return
    for ttf in fonts_dir.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(ttf))


def app_stylesheet() -> str:
    c = COLORS
    return f"""
        QWidget {{
            font-family: '{FONT_BODY}', 'Segoe UI', sans-serif;
            color: {c['text_dark']};
        }}
        QToolTip {{
            font-family: '{FONT_BODY}', 'Segoe UI', sans-serif;
        }}
    """
