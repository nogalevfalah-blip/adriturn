"""Edge-drag resize for frameless windows (native title bars give you this
for free; a custom one has to do it manually)."""
from PySide6.QtCore import Qt

RESIZE_MARGIN = 8

_CURSORS = {
    Qt.LeftEdge: Qt.SizeHorCursor,
    Qt.RightEdge: Qt.SizeHorCursor,
    Qt.TopEdge: Qt.SizeVerCursor,
    Qt.BottomEdge: Qt.SizeVerCursor,
    Qt.TopEdge | Qt.LeftEdge: Qt.SizeFDiagCursor,
    Qt.BottomEdge | Qt.RightEdge: Qt.SizeFDiagCursor,
    Qt.TopEdge | Qt.RightEdge: Qt.SizeBDiagCursor,
    Qt.BottomEdge | Qt.LeftEdge: Qt.SizeBDiagCursor,
}


class FramelessResizeMixin:
    def _init_frameless_resize(self):
        self.setMouseTracking(True)

    def _edges_at(self, pos):
        m = RESIZE_MARGIN
        edges = Qt.Edges()
        if pos.x() <= m:
            edges |= Qt.LeftEdge
        elif pos.x() >= self.width() - m:
            edges |= Qt.RightEdge
        if pos.y() <= m:
            edges |= Qt.TopEdge
        elif pos.y() >= self.height() - m:
            edges |= Qt.BottomEdge
        return edges

    def frameless_mouse_move(self, event):
        edges = self._edges_at(event.position().toPoint())
        cursor = _CURSORS.get(edges)
        self.setCursor(cursor if cursor else Qt.ArrowCursor)

    def frameless_mouse_press(self, event) -> bool:
        if event.button() == Qt.LeftButton:
            edges = self._edges_at(event.position().toPoint())
            if edges:
                handle = self.windowHandle()
                if handle is not None:
                    handle.startSystemResize(edges)
                    return True
        return False
