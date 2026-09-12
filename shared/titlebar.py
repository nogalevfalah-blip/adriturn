from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .theme import COLORS, FONT_DISPLAY


class TitleBar(QWidget):
    """Custom frameless-window title bar: drag-to-move, minimize + close only."""

    def __init__(self, window, title: str):
        super().__init__(window)
        self._window = window
        self.setFixedHeight(48)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
            f" stop:0 {COLORS['titlebar_from']}, stop:1 {COLORS['titlebar_to']});"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 10, 0)
        layout.setSpacing(8)

        title_label = QLabel(title)
        title_label.setStyleSheet(
            f"font-family: '{FONT_DISPLAY}'; font-size: 14px;"
            f" color: {COLORS['text_heading']}; background: transparent;"
        )
        layout.addWidget(title_label)
        layout.addStretch(1)

        min_btn = self._make_button("—", danger=False)
        min_btn.clicked.connect(window.showMinimized)
        layout.addWidget(min_btn)

        close_btn = self._make_button("×", danger=True)
        close_btn.clicked.connect(window.close)
        layout.addWidget(close_btn)

    def _make_button(self, glyph: str, danger: bool) -> QPushButton:
        btn = QPushButton(glyph)
        btn.setFixedSize(26, 26)
        btn.setCursor(Qt.PointingHandCursor)
        color = COLORS["danger"] if danger else COLORS["text_heading"]
        btn.setStyleSheet(
            f"""
            QPushButton {{
                background: rgba(255, 255, 255, 0.45);
                border: none;
                border-radius: 8px;
                font-weight: bold;
                font-size: 13px;
                color: {color};
            }}
            QPushButton:hover {{ background: rgba(255, 255, 255, 0.8); }}
            """
        )
        return btn

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemMove()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self._window.isMaximized():
                self._window.showNormal()
            else:
                self._window.showMaximized()
        event.accept()
