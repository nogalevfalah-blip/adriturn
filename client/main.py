import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shared.frameless import FramelessResizeMixin
from shared.models import Person
from shared.paths import options_json_path, state_json_path, state_lock_path, usernames_json_path
from shared.storage import load_json, modify_state
from shared.theme import COLORS, FONT_BODY, FONT_DISPLAY, app_stylesheet, load_fonts
from shared.titlebar import TitleBar

SHARED_USER_MARKER = "ask"
FREE_TEXT_MARKER = "✎ אחר..."


class DropdownLineEdit(QLineEdit):
    """A combo box's line edit, subclassed (not monkeypatched) so the click
    override actually reaches Qt's dispatch — PySide6 only honors instance-
    level virtual-method overrides on objects constructed in Python; a plain
    combo.lineEdit() is created internally in C++ and silently ignores them.
    Read-only: any click opens the combo's popup. Not read-only (free-text
    mode): clicks behave like a normal text field."""

    def __init__(self, combo: QComboBox):
        super().__init__()
        self._combo = combo

    def mousePressEvent(self, event):
        if self.isReadOnly():
            self._combo.showPopup()
        else:
            super().mousePressEvent(event)


class NameDialog(QDialog, FramelessResizeMixin):
    """Styled replacement for QInputDialog, used when a Windows account is
    shared by several people and we need to ask which one is sitting here."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(app_stylesheet() + f"QDialog {{ background: {COLORS['bg']}; }}")
        self.setMinimumSize(320, 210)
        self.resize(360, 210)
        self._init_frameless_resize()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(TitleBar(self, "מי אתה?"))

        body = QWidget()
        outer.addWidget(body, 1)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        msg = QLabel("המשתמש הזה משמש כמה אנשים — מה השם שלך?")
        msg.setWordWrap(True)
        msg.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        msg.setStyleSheet(
            f"font-family: '{FONT_BODY}'; font-size: 14px; color: {COLORS['text_dark']};"
            f" background: transparent;"
        )
        layout.addWidget(msg)

        self.name_edit = QLineEdit()
        self.name_edit.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        self.name_edit.setStyleSheet(
            f"""
            QLineEdit {{
                background: {COLORS['card_bg']}; border: 1.5px solid {COLORS['border']};
                border-radius: 12px; padding: 8px 12px; font-size: 14px;
                font-family: '{FONT_BODY}'; color: {COLORS['text_dark']};
            }}
            """
        )
        self.name_edit.returnPressed.connect(self.accept)
        layout.addWidget(self.name_edit)

        layout.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        ok_btn = QPushButton("אישור")
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {COLORS['pink_strong']}; color: #fdf7f2; border: none;
                border-radius: 16px; padding: 8px 22px; font-weight: 700; font-size: 14px;
                font-family: '{FONT_BODY}';
            }}
            QPushButton:hover {{ background: #d99a90; }}
            """
        )
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)

        cancel_btn = QPushButton("ביטול")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: transparent; color: {COLORS['text_heading']};
                border: 1.5px solid {COLORS['border']}; border-radius: 16px;
                padding: 7px 20px; font-weight: 700; font-size: 14px;
                font-family: '{FONT_BODY}';
            }}
            QPushButton:hover {{ background: rgba(165, 96, 79, 0.08); }}
            """
        )
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        layout.addLayout(btn_row)
        self.name_edit.setFocus()

    def name(self) -> str:
        return self.name_edit.text().strip()

    def mouseMoveEvent(self, event):
        self.frameless_mouse_move(event)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if not self.frameless_mouse_press(event):
            super().mousePressEvent(event)


class ClientWindow(QWidget, FramelessResizeMixin):
    def __init__(self):
        super().__init__()
        load_fonts()
        self.setWindowTitle("AdriTurn — הצטרפות לתור")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(app_stylesheet() + f"QWidget#clientRoot {{ background: {COLORS['bg']}; }}")
        self.setObjectName("clientRoot")
        self.setMinimumSize(340, 380)
        self.resize(420, 480)
        self._init_frameless_resize()

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)
        outer_layout.addWidget(TitleBar(self, "AdriTurn — הצטרפות לתור"))

        body = QWidget()
        outer_layout.addWidget(body, 1)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(28, 22, 28, 26)
        layout.setSpacing(10)

        self.username = getpass.getuser()
        usernames = load_json(usernames_json_path(), {})
        # Windows usernames are case-insensitive (T8197 == t8197), so match
        # the same way rather than requiring an exact-case key in the file.
        usernames_ci = {k.lower(): v for k, v in usernames.items()}
        mapped = usernames_ci.get(self.username.lower())

        if mapped and mapped.strip().lower() == SHARED_USER_MARKER:
            self.display_name = self._ask_for_name()
        elif mapped:
            self.display_name = mapped
        else:
            self.display_name = self.username
            warn = QLabel("שם לא נמצא בקובץ המשתמשים — פונה למנהל להוספה")
            warn.setStyleSheet(f"color: {COLORS['danger']}; font-size: 12px; background: transparent;")
            warn.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
            layout.addWidget(warn)

        options = load_json(options_json_path(), {"seats": [], "tasks": [], "countries": []})

        greeting = QLabel(f"שלום, {self.display_name}")
        greeting.setStyleSheet(
            f"font-family: '{FONT_DISPLAY}'; font-size: 24px; color: {COLORS['text_heading']};"
            f" background: transparent;"
        )
        greeting.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        layout.insertWidget(0, greeting)
        layout.addSpacing(6)

        layout.addWidget(self._label("איפה אתה יושב?"))
        self.seat_combo = self._combo(options.get("seats", []))
        layout.addWidget(self.seat_combo)

        layout.addWidget(self._label("על מה אתה עובד?"))
        self.task_combo = self._combo(options.get("tasks", []))
        layout.addWidget(self.task_combo)

        layout.addWidget(self._label("מדינה"))
        self.country_combo = self._combo(options.get("countries", []))
        layout.addWidget(self.country_combo)

        layout.addStretch(1)

        self.add_button = QPushButton("הוסף אותי לתור")
        self.add_button.setCursor(Qt.PointingHandCursor)
        self.add_button.setStyleSheet(
            f"""
            QPushButton {{
                background: {COLORS['pink_strong']}; color: #fdf7f2; border: none;
                border-radius: 20px; padding: 12px; font-weight: 700; font-size: 15px;
                font-family: '{FONT_BODY}';
            }}
            QPushButton:hover {{ background: #d99a90; }}
            QPushButton:disabled {{ background: #e9d8d4; color: #b8a49b; }}
            """
        )
        self.add_button.clicked.connect(self._on_add_clicked)
        layout.addWidget(self.add_button)

        for combo in (self.seat_combo, self.task_combo, self.country_combo):
            combo.currentIndexChanged.connect(self._update_button_state)
        self._update_button_state()

    def _ask_for_name(self) -> str:
        while True:
            dialog = NameDialog(self)
            if dialog.exec() != QDialog.Accepted:
                return self.username
            name = dialog.name()
            if name:
                return name

    def _label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        label.setStyleSheet(
            f"font-family: '{FONT_BODY}'; font-size: 13px; font-weight: 600;"
            f" color: {COLORS['text_heading']}; background: transparent; margin-top: 4px;"
        )
        return label

    def _combo(self, items) -> QComboBox:
        combo = QComboBox()
        combo.setLayoutDirection(Qt.RightToLeft)
        combo.addItem("")
        combo.addItems(items)
        combo.addItem(FREE_TEXT_MARKER)

        # A closed (non-editable) QComboBox ignores setAlignment for its
        # current-value text on most styles — the standard workaround is a
        # read-only editable line edit, which does honor alignment. Use our
        # own subclass (see DropdownLineEdit) rather than the auto-created
        # one, so its click override is actually respected.
        combo.setEditable(True)
        line_edit = DropdownLineEdit(combo)
        combo.setLineEdit(line_edit)
        line_edit.setReadOnly(True)
        line_edit.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        line_edit.setCursor(Qt.PointingHandCursor)

        combo.setStyleSheet(
            f"""
            QComboBox {{
                background: {COLORS['card_bg']}; border: 1.5px solid {COLORS['border']};
                border-radius: 12px; padding: 8px 30px 8px 12px; font-size: 14px;
                font-family: '{FONT_BODY}'; color: {COLORS['text_dark']};
            }}
            QComboBox QLineEdit {{
                background: transparent; border: none; padding: 0;
                font-size: 14px; font-family: '{FONT_BODY}'; color: {COLORS['text_dark']};
            }}
            QComboBox::drop-down {{ border: none; width: 28px; }}
            QComboBox QAbstractItemView {{
                background: {COLORS['card_bg']}; selection-background-color: {COLORS['pink']};
                border: 1px solid {COLORS['border']}; outline: none;
            }}
            """
        )

        arrow = QLabel("▾", combo)
        arrow.setStyleSheet(
            f"color: {COLORS['text_heading']}; font-size: 13px; background: transparent;"
        )
        arrow.setAttribute(Qt.WA_TransparentForMouseEvents)

        def position_arrow(event=None):
            arrow.adjustSize()
            arrow.move(10, (combo.height() - arrow.height()) // 2)

        combo.resizeEvent = lambda event, c=combo: (QComboBox.resizeEvent(c, event), position_arrow())
        position_arrow()

        # The line edit's own click handling is on DropdownLineEdit above.
        # This covers the combo box itself, for a click landing outside the
        # line edit's own rect (its border/padding) — combo was constructed
        # directly in Python, so an instance-level override here does work.
        def combo_press(event, c=combo):
            if line_edit.isReadOnly():
                c.showPopup()
            else:
                QComboBox.mousePressEvent(c, event)

        combo.mousePressEvent = combo_press

        def enter_free_text():
            line_edit.setReadOnly(False)
            line_edit.clear()
            line_edit.setCursor(Qt.IBeamCursor)
            line_edit.setFocus()

        def exit_free_text():
            line_edit.setReadOnly(True)
            line_edit.setCursor(Qt.PointingHandCursor)
            self._update_button_state()

        def on_item_activated(index, c=combo):
            if c.itemText(index) == FREE_TEXT_MARKER:
                enter_free_text()

        combo.activated.connect(on_item_activated)
        line_edit.editingFinished.connect(exit_free_text)
        line_edit.textChanged.connect(lambda text: self._update_button_state())

        return combo

    def _update_button_state(self):
        combos = (
            getattr(self, "seat_combo", None),
            getattr(self, "task_combo", None),
            getattr(self, "country_combo", None),
        )
        if not all(combos):
            return  # still under construction — nothing to update yet
        self.add_button.setEnabled(all(c.currentText().strip() for c in combos))

    def _on_add_clicked(self):
        person = Person(
            username=self.username,
            name=self.display_name,
            seat=self.seat_combo.currentText(),
            task=self.task_combo.currentText(),
            country=self.country_combo.currentText(),
        )
        try:
            with modify_state(state_json_path(), state_lock_path()) as state:
                if not state.lines:
                    from shared.models import Line

                    state.lines.append(Line(name="תור 1"))
                state.lines[0].people.append(person)
        except Exception as exc:
            QMessageBox.critical(self, "שגיאה", f"לא הצלחתי להוסיף אותך לתור:\n{exc}")
            return

        QMessageBox.information(self, "הצטרפות לתור", "נוספת לתור")
        self.close()

    def mouseMoveEvent(self, event):
        self.frameless_mouse_move(event)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if not self.frameless_mouse_press(event):
            super().mousePressEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    window = ClientWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
