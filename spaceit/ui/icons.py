"""Small stroke icons for the sidebar and buttons, drawn from inline SVG."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

PATHS = {
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "refresh": '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/>',
    "export": '<path d="M12 15V3M7 8l5-5 5 5M5 14v5a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "map": '<rect x="3" y="3" width="10" height="18" rx="2"/><rect x="15" y="3" width="6" height="10" rx="2"/>'
           '<rect x="15" y="15" width="6" height="6" rx="2"/>',
    "files": '<path d="M4 6h16M4 12h11M4 18h6"/>',
    "cleanup": '<path d="M14 4l6 6M17 7l-6 6"/><path d="M12 10l-2-2c-2 3-4 4-7 4 1 5 4 8 9 9 0-3 1-5 4-7l-2-2"/>',
    "suggest": '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.2h5c0-.9.4-1.6 1.1-2.2A6 6 0 0 0 12 3z"/>',
    "drive": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 14h18M7 16.5h.01"/>',
    "file": '<path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
}


def _svg(name: str, color: str, stroke: float) -> QByteArray:
    return QByteArray(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</svg>'.encode())


def pixmap(name: str, color: str, size: int = 16, stroke: float = 2.0, ratio: float = 2.0) -> QPixmap:
    result = QPixmap(int(size * ratio), int(size * ratio))
    result.fill(Qt.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(_svg(name, color, stroke)).render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    result.setDevicePixelRatio(ratio)
    return result


def icon(name: str, color: str, size: int = 16, stroke: float = 2.0) -> QIcon:
    return QIcon(pixmap(name, color, size, stroke))


class IconLabel(QWidget):
    """A fixed-size stroke icon that ignores the mouse."""

    def __init__(self, name: str, color: str, size: int = 16, stroke: float = 2.0, parent=None) -> None:
        super().__init__(parent)
        self._renderer = QSvgRenderer(_svg(name, color, stroke))
        self.setFixedSize(QSize(size, size))
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self._renderer.render(painter, QRectF(self.rect()))
