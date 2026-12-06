import sys
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt, QMimeData, QTimer
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from shared.frameless import FramelessResizeMixin
from shared.models import Line
from shared.paths import state_json_path, state_lock_path
from shared.storage import load_state, mtime_or_none, save_dict
from shared.theme import COLORS, COLUMN_HEADING, COLUMN_PALETTE, FONT_BODY, FONT_DISPLAY, app_stylesheet, load_fonts
from shared.titlebar import TitleBar

MIME_TYPE = "application/x-adriturn-person"
POLL_INTERVAL_MS = 1500

# Card size shrinks as a line fills up, so a couple of people show big and
# a long line still fits without scrolling. (max_count, style) pairs,
# checked in order; the last one is the floor for very long lines.
CARD_TIERS = [
    (3, dict(name=20, sub=15, pad_h=14, pad_v=12, btn=26, gap=4)),
    (6, dict(name=16, sub=13, pad_h=10, pad_v=9, btn=22, gap=3)),
    (10, dict(name=13, sub=11, pad_h=8, pad_v=6, btn=18, gap=2)),
]
CARD_TIER_MIN = dict(name=11, sub=10, pad_h=6, pad_v=4, btn=15, gap=1)


def join_time_text(added_at):
    """'HH:MM' with 'DD/MM' on a second line, of when the person joined the queue
    (added_at is an ISO string)."""
    try:
        return datetime.fromisoformat(added_at).strftime("%H:%M\n%d/%m")
    except (TypeError, ValueError):
        return ""


def tier_for_count(count):
    for limit, tier in CARD_TIERS:
        if count <= limit:
            return tier
    return CARD_TIER_MIN


class PersonCard(QWidget):
    def __init__(self, person, on_delete, tier):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(tier["pad_h"], tier["pad_v"], tier["pad_h"], tier["pad_v"])

        text_col = QVBoxLayout()
        text_col.setSpacing(tier["gap"])
        name_label = QLabel(person.name)
        name_label.setStyleSheet(
            f"font-family: '{FONT_BODY}'; font-size: {tier['name']}px;"
            f" font-weight: 800; color: {COLORS['text_dark']}; background: transparent;"
        )
        name_label.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        text_col.addWidget(name_label)

        subtext = " · ".join(v for v in (person.seat, person.country, person.task) if v)
        sub_label = QLabel(subtext)
        sub_label.setStyleSheet(
            f"font-family: '{FONT_BODY}'; font-size: {tier['sub']}px;"
            f" font-weight: 500; color: {COLORS['text_muted']}; background: transparent;"
        )
        sub_label.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        text_col.addWidget(sub_label)

        layout.addLayout(text_col, 1)

        delete_btn = QPushButton("×")
        delete_btn.setFixedSize(tier["btn"], tier["btn"])
        delete_btn.setCursor(Qt.PointingHandCursor)
        delete_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: transparent; border: none; border-radius: {tier['btn'] // 2}px;
                font-weight: bold; color: {COLORS['text_muted']};
            }}
            QPushButton:hover {{ background: rgba(165, 96, 79, 0.16); color: {COLORS['danger']}; }}
            """
        )
        delete_btn.clicked.connect(lambda checked=False: on_delete())
        layout.addWidget(delete_btn)

        # Added last, so in the RTL layout it lands at the far left of the card.
        time_label = QLabel(join_time_text(person.added_at))
        time_label.setToolTip("תאריך ושעת הצטרפות")
        # Digits-only text: force LTR so the RTL layout doesn't flip "06/12".
        time_label.setLayoutDirection(Qt.LeftToRight)
        time_label.setAlignment(Qt.AlignCenter)
        time_label.setStyleSheet(
            f"font-family: '{FONT_BODY}'; font-size: {tier['sub']}px;"
            f" font-weight: 700; color: {COLORS['text_muted']}; background: transparent;"
        )
        layout.addWidget(time_label)

        self.setStyleSheet(
            f"background: {COLORS['card_bg']}; border-radius: 12px;"
        )


class PersonListWidget(QListWidget):
    def __init__(self, line_id, controller):
        super().__init__()
        self.line_id = line_id
        self.controller = controller
        self.setLayoutDirection(Qt.RightToLeft)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSpacing(6)
        self.setStyleSheet("QListWidget { background: transparent; border: none; }")

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if item is None:
            return
        person_id = item.data(Qt.UserRole)
        mime = QMimeData()
        mime.setData(MIME_TYPE, f"{self.line_id}::{person_id}".encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        # exec() runs its own nested event loop for the whole drag — mark
        # the controller busy so nothing (the poll timer, in particular)
        # rebuilds/destroys widgets while it's live. See _busy().
        with self.controller._busy():
            drag.exec(Qt.MoveAction)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()

    def dropEvent(self, event):
        mime = event.mimeData()
        if not mime.hasFormat(MIME_TYPE):
            return
        raw = bytes(mime.data(MIME_TYPE)).decode("utf-8")
        from_line_id, person_id = raw.split("::", 1)
        row = self.indexAt(event.position().toPoint()).row()
        to_index = row if row != -1 else self.count()
        to_line_id = self.line_id
        controller = self.controller
        event.acceptProposedAction()
        # DO NOT call move_person() here directly. We're inside dropEvent,
        # which fires from within QDrag.exec()'s own nested event loop — the
        # drag SOURCE widget (possibly this very column) still has that
        # exec() call live on its stack. move_person() rebuilds columns and
        # calls deleteLater() on them; doing that before exec() returns
        # would destroy the source widget out from under its own
        # still-running call — a use-after-free crash. Deferring to the
        # next event-loop tick, on top of the busy-guard in render()/
        # _refresh_columns(), makes sure exec() has fully returned first.
        QTimer.singleShot(
            0, lambda: controller.move_person(from_line_id, person_id, to_line_id, to_index)
        )


class LineColumn(QWidget):
    def __init__(self, line, controller, color_key):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.line = line
        self.controller = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        self.header_row = QHBoxLayout()

        heading_color = COLUMN_HEADING.get(color_key, COLORS["text_heading"])
        self.header_label = QLabel(line.name)
        self.header_label.setStyleSheet(
            f"font-family: '{FONT_DISPLAY}'; font-size: 18px; color: {heading_color};"
            f" padding: 4px; background: transparent;"
        )
        self.header_label.setAlignment(Qt.AlignCenter)
        self.header_label.mouseDoubleClickEvent = self._start_rename
        self.header_row.addWidget(self.header_label, 1)

        delete_line_btn = QPushButton("✕")
        delete_line_btn.setFixedSize(22, 22)
        delete_line_btn.setCursor(Qt.PointingHandCursor)
        delete_line_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: rgba(255,255,255,0.4); border: none; border-radius: 11px;
                font-weight: bold; font-size: 10px; color: {heading_color};
            }}
            QPushButton:hover {{ background: rgba(255,255,255,0.75); color: {COLORS['danger']}; }}
            """
        )
        delete_line_btn.setToolTip("מחק תור")
        delete_line_btn.clicked.connect(lambda checked=False: controller.delete_line(line.id))
        self.header_row.addWidget(delete_line_btn)

        layout.addLayout(self.header_row)

        self.list_widget = PersonListWidget(line.id, controller)
        layout.addWidget(self.list_widget, 1)

        tier = tier_for_count(len(line.people))
        for person in line.people:
            card = controller.card_for_in_list(person, line.id, tier)
            item = QListWidgetItem()
            item.setData(Qt.UserRole, person.id)
            item.setSizeHint(card.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, card)

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumWidth(180)
        color = COLORS.get(color_key, COLORS["pink"])
        self.setStyleSheet(f"background: {color}; border-radius: 18px;")

    def _start_rename(self, event):
        edit = QLineEdit(self.line.name)
        edit.setAlignment(Qt.AlignCenter)

        def finish():
            new_name = edit.text().strip() or self.line.name
            self.controller.rename_line(self.line.id, new_name)

        edit.editingFinished.connect(finish)
        self.header_row.replaceWidget(self.header_label, edit)
        self.header_label.hide()
        edit.setFocus()
        edit.selectAll()


class ControllerWindow(QMainWindow, FramelessResizeMixin):
    def __init__(self):
        super().__init__()
        load_fonts()
        self.setWindowTitle("AdriTurn — ניהול תור לאדריכל")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setStyleSheet(app_stylesheet() + f"QMainWindow {{ background: {COLORS['bg']}; }}")
        self.setMinimumSize(640, 420)
        self.resize(1200, 720)
        self._init_frameless_resize()

        self._last_mtime = None
        self._busy_depth = 0
        self.state = load_state(state_json_path())

        central = QWidget()
        central.setStyleSheet(f"background: {COLORS['bg']};")
        self.setCentralWidget(central)
        outer_layout = QVBoxLayout(central)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        outer_layout.addWidget(TitleBar(self, "AdriTurn — ניהול תור לאדריכל"))

        body = QWidget()
        outer_layout.addWidget(body, 1)
        root_layout = QVBoxLayout(body)
        root_layout.setContentsMargins(8, 0, 8, 8)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(18, 14, 18, 14)
        toolbar.setSpacing(20)

        heading = QLabel("תור אדריכלים")
        heading.setStyleSheet(
            f"font-family: '{FONT_DISPLAY}'; font-size: 30px; color: {COLORS['text_heading']};"
            f" background: transparent;"
        )
        toolbar.addWidget(heading)

        add_line_btn = self._pill_button("+ תור חדש", filled=True)
        add_line_btn.clicked.connect(self.add_line)
        toolbar.addWidget(add_line_btn)

        refresh_btn = self._pill_button("רענן", filled=False)
        refresh_btn.setToolTip("רענון כפוי מהקובץ המשותף")
        refresh_btn.clicked.connect(self.force_refresh)
        toolbar.addWidget(refresh_btn)

        toolbar.addStretch(1)

        delete_all_btn = self._pill_button("מחק הכל", filled=False, danger=True)
        delete_all_btn.clicked.connect(self.delete_all)
        toolbar.addWidget(delete_all_btn)

        root_layout.addLayout(toolbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.columns_container = QWidget()
        self.columns_container.setStyleSheet("background: transparent;")
        self.columns_layout = QHBoxLayout(self.columns_container)
        self.columns_layout.setContentsMargins(18, 4, 18, 18)
        self.columns_layout.setSpacing(20)
        scroll.setWidget(self.columns_container)
        root_layout.addWidget(scroll, 1)

        self.render()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_refresh)
        self.timer.start(POLL_INTERVAL_MS)

    def _pill_button(self, text, filled, danger=False):
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        if filled:
            btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: {COLORS['pink_strong']}; color: #fdf7f2; border: none;
                    border-radius: 18px; padding: 9px 22px; font-weight: 700; font-size: 14px;
                    font-family: '{FONT_BODY}';
                }}
                QPushButton:hover {{ background: #d99a90; }}
                """
            )
        else:
            border = COLORS["danger_border"] if danger else COLORS["border"]
            color = COLORS["danger"] if danger else COLORS["text_heading"]
            btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: transparent; color: {color}; border: 1.5px solid {border};
                    border-radius: 18px; padding: 8px 20px; font-weight: 700; font-size: 14px;
                    font-family: '{FONT_BODY}';
                }}
                QPushButton:hover {{ background: rgba(165, 96, 79, 0.08); }}
                """
            )
        return btn

    def mouseMoveEvent(self, event):
        self.frameless_mouse_move(event)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if not self.frameless_mouse_press(event):
            super().mousePressEvent(event)

    def card_for_in_list(self, person, line_id, tier):
        return PersonCard(person, lambda pid=person.id, lid=line_id: self.delete_person(lid, pid), tier)

    @contextmanager
    def _busy(self):
        """Mark a modal/nested-event-loop operation (a drag, a QMessageBox,
        QInputDialog.getItem, ...) as in progress. While any of these is
        live, render()/_refresh_columns() must not destroy widgets — the
        exact same use-after-free class of crash applies to all of them,
        not just dragging: the 1.5s poll timer fires during nested loops
        too, and rebuilding the column a dialog/drag is still using out
        from under it is what was crashing the app. Reentrant (nested
        _busy() blocks are fine) since a dialog could in principle open
        during another's callback."""
        self._busy_depth += 1
        try:
            yield
        finally:
            self._busy_depth -= 1

    def render(self):
        """Full rebuild: every column destroyed and recreated. Needed only
        when the number/order of columns changes (add/delete line, or a
        reload from disk) — see _refresh_columns for the lighter path."""
        if self._busy_depth > 0:
            QTimer.singleShot(30, self.render)
            return
        while self.columns_layout.count():
            item = self.columns_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for index, line in enumerate(self.state.lines):
            color_key = COLUMN_PALETTE[index % len(COLUMN_PALETTE)]
            self.columns_layout.addWidget(LineColumn(line, self, color_key), 1)

        self._last_mtime = mtime_or_none(state_json_path())

    def _refresh_columns(self, line_ids):
        """Rebuild just the given columns in place. Moves/deletes/renames
        never change how many columns exist or their order, so there's no
        reason to tear down and recreate every other column too — lighter
        and less flicker than a full render()."""
        if self._busy_depth > 0:
            QTimer.singleShot(30, lambda: self._refresh_columns(line_ids))
            return
        for i in range(self.columns_layout.count()):
            widget = self.columns_layout.itemAt(i).widget()
            if not isinstance(widget, LineColumn) or widget.line.id not in line_ids:
                continue
            state_index = next(
                (idx for idx, l in enumerate(self.state.lines) if l.id == widget.line.id), None
            )
            if state_index is None:
                self.render()  # column no longer exists — fall back to a full rebuild
                return
            line = self.state.lines[state_index]
            color_key = COLUMN_PALETTE[state_index % len(COLUMN_PALETTE)]
            new_widget = LineColumn(line, self, color_key)
            self.columns_layout.removeWidget(widget)
            widget.deleteLater()
            self.columns_layout.insertWidget(i, new_widget, 1)

        self._last_mtime = mtime_or_none(state_json_path())

    def _persist_async(self):
        """Save the current in-memory state to disk on a background thread.
        The lock-acquire-with-retry + network file write used to run
        synchronously on the UI thread on every drag/delete/rename — over a
        real network share that's easily hundreds of ms to seconds, which is
        exactly what made dragging feel stuck. The UI already reflects the
        change (render() runs first, immediately); this just makes it
        durable without blocking anything. The snapshot is taken here, on
        the main thread, so the background thread never touches the live
        State object while the UI thread might still be mutating it."""
        snapshot = self.state.to_dict()
        threading.Thread(
            target=save_dict,
            args=(state_json_path(), state_lock_path(), snapshot),
            daemon=True,
        ).start()

    def move_person(self, from_line_id, person_id, to_line_id, to_index):
        person = None
        for line in self.state.lines:
            if line.id == from_line_id:
                for i, p in enumerate(line.people):
                    if p.id == person_id:
                        person = line.people.pop(i)
                        break
                break
        if person is None:
            return
        for line in self.state.lines:
            if line.id == to_line_id:
                idx = max(0, min(to_index, len(line.people)))
                line.people.insert(idx, person)
                break
        self._refresh_columns({from_line_id, to_line_id})
        self._persist_async()

    def rename_line(self, line_id, new_name):
        for line in self.state.lines:
            if line.id == line_id:
                line.name = new_name
                break
        self._refresh_columns({line_id})
        self._persist_async()

    def add_line(self):
        self.state.lines.append(Line(name=f"תור {len(self.state.lines) + 1}"))
        self.render()
        self._persist_async()

    def delete_line(self, line_id):
        # Everything interactive below (warning/confirm/getItem) opens its
        # own nested event loop — _busy() keeps the poll timer from
        # rebuilding widgets while any of them is still on screen.
        with self._busy():
            if len(self.state.lines) <= 1:
                QMessageBox.warning(self, "מחיקת תור", "לא ניתן למחוק את התור האחרון.")
                return
            line = next((l for l in self.state.lines if l.id == line_id), None)
            if line is None:
                return

            if line.people:
                other_lines = [l for l in self.state.lines if l.id != line_id]
                box = QMessageBox(self)
                box.setWindowTitle("מחיקת תור")
                box.setText(f'התור "{line.name}" מכיל {len(line.people)} אנשים. מה לעשות איתם?')
                move_btn = box.addButton("העבר לתור אחר", QMessageBox.ActionRole)
                delete_people_btn = box.addButton("מחק גם אותם", QMessageBox.DestructiveRole)
                box.addButton("ביטול", QMessageBox.RejectRole)
                box.exec()
                clicked = box.clickedButton()

                if clicked == move_btn:
                    if len(other_lines) == 1:
                        target_id = other_lines[0].id
                    else:
                        names = [l.name for l in other_lines]
                        name, ok = QInputDialog.getItem(
                            self, "העברת אנשים", "לאיזה תור להעביר אותם?", names, 0, False
                        )
                        if not ok:
                            return
                        target_id = next(l.id for l in other_lines if l.name == name)
                    dst = next((l for l in self.state.lines if l.id == target_id), None)
                    if dst is not None:
                        dst.people.extend(line.people)
                    self.state.lines = [l for l in self.state.lines if l.id != line_id]
                    self.render()
                    self._persist_async()
                    return
                elif clicked != delete_people_btn:
                    return  # cancel

            self.state.lines = [l for l in self.state.lines if l.id != line_id]
            self.render()
            self._persist_async()

    def delete_person(self, line_id, person_id):
        for line in self.state.lines:
            if line.id == line_id:
                line.people = [p for p in line.people if p.id != person_id]
                break
        self._refresh_columns({line_id})
        self._persist_async()

    def delete_all(self):
        with self._busy():
            reply = QMessageBox.question(
                self,
                "מחיקת הכל",
                "למחוק את כל האנשים מכל התורים?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        for line in self.state.lines:
            line.people = []
        self.render()
        self._persist_async()

    def poll_refresh(self):
        if self._busy_depth > 0:
            return  # a drag or dialog is live; try again next tick
        mtime = mtime_or_none(state_json_path())
        if mtime != self._last_mtime:
            self.state = load_state(state_json_path())
            self.render()

    def force_refresh(self):
        self.state = load_state(state_json_path())
        self.render()


def main():
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    window = ControllerWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
