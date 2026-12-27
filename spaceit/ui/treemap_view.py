"""The treemap widget. The tiles are painted once into an image; hovering and selecting only draw an outline over it."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from .. import fmt, theme
from ..engine import treemap
from ..engine.categories import COLORS, category
from ..engine.scanner import Node
from ..i18n import t

GROUND = [QColor("#0c0c0f"), QColor("#141418"), QColor("#1a1a20"), QColor("#202027")]
RADIUS = 10


class TreemapView(QWidget):
    selected = Signal(object)               # Node
    zoom_requested = Signal(object)         # Node (a folder)
    menu_requested = Signal(object, object)  # Node, global position

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumHeight(160)
        self.root: Optional[Node] = None
        self.top: Optional[treemap.Tile] = None
        self.labels = True
        self.shading = True
        self.highlight: Optional[str] = None    # a category; the others are dimmed
        self._image: Optional[QImage] = None
        self._hover: Optional[treemap.Tile] = None
        self._selection: Optional[Node] = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.rebuild)
        self._fills: dict[tuple[str, bool], tuple[QColor, QColor, QColor]] = {}

    # --- content -------------------------------------------------------------------------------------------

    def set_root(self, root: Optional[Node]) -> None:
        self.root = root
        self.rebuild()

    def set_highlight(self, name: Optional[str]) -> None:
        self.highlight = name
        self._render()

    def select(self, node: Optional[Node]) -> None:
        self._selection = node
        self.update()

    def rebuild(self) -> None:
        self._hover = None
        if self.root is None or self.width() < 10 or self.height() < 10:
            self.top = self._image = None
        else:
            self.top = treemap.layout(self.root, float(self.width()), float(self.height()), self.labels)
            self._render()
        self.update()

    # --- painting ------------------------------------------------------------------------------------------

    def _colors(self, name: str) -> tuple[QColor, QColor, QColor]:
        """(flat, light, dark) for a category."""
        dimmed = self.highlight is not None and self.highlight != name
        found = self._fills.get((name, dimmed))
        if found is None:
            base = QColor(COLORS[name])
            if dimmed:
                base = QColor.fromHsvF(max(0.0, base.hsvHueF()), base.hsvSaturationF() * 0.25, 0.20)
            else:
                base = QColor.fromHsvF(max(0.0, base.hsvHueF()), base.hsvSaturationF() * 0.86, base.valueF() * 0.84)
            found = (base, base.lighter(122), base.darker(165))
            self._fills[(name, dimmed)] = found
        return found

    def _render(self) -> None:
        if self.top is None:
            return
        ratio = self.devicePixelRatioF()
        image = QImage(int(self.width() * ratio), int(self.height() * ratio), QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(GROUND[0])
        painter = QPainter(image)
        painter.setPen(Qt.NoPen)
        font = theme.sans(11, QFont.DemiBold)
        metrics = QFontMetrics(font)
        painter.setFont(font)
        stack = [self.top]
        while stack:
            tile = stack.pop()
            rect = QRectF(tile.x, tile.y, tile.w, tile.h)
            if tile.node.children is not None:
                if tile.depth:
                    painter.fillRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), GROUND[min(tile.depth, len(GROUND) - 1)])
                if tile.header:
                    painter.setPen(QColor(theme.TEXT if tile.depth == 1 else theme.MUTED))
                    text = f"{tile.node.name}  ·  {fmt.size(tile.node.size)}"
                    painter.drawText(QRectF(tile.x + 7, tile.y, tile.w - 12, treemap.HEADER),
                                     Qt.AlignVCenter | Qt.AlignLeft,
                                     metrics.elidedText(text, Qt.ElideRight, int(tile.w - 12)))
                    painter.setPen(Qt.NoPen)
                if tile.rest:
                    small, x, y, w, h = tile.rest
                    painter.fillRect(QRectF(x, y, w, h).adjusted(0.5, 0.5, -0.5, -0.5),
                                     self._colors(category(small.name))[2])
                stack.extend(tile.tiles)
                continue
            self._paint_file(painter, tile, rect, metrics)
        painter.end()
        self._image = image
        self.update()

    def _paint_file(self, painter: QPainter, tile: treemap.Tile, rect: QRectF, metrics: QFontMetrics) -> None:
        flat, light, dark = self._colors(category(tile.node.name))
        small = min(tile.w, tile.h) < 7
        gap = 0.25 if small else 0.75
        rect = rect.adjusted(gap, gap, -gap, -gap)
        if self.shading and not small:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, light)
            gradient.setColorAt(1.0, dark)
            brush = QBrush(gradient)
        else:
            brush = QBrush(flat)
        if min(tile.w, tile.h) > 18:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setBrush(brush)
            painter.drawRoundedRect(rect, 3.5, 3.5)
            painter.setRenderHint(QPainter.Antialiasing, False)
        else:
            painter.fillRect(rect, brush)
        if tile.w > 74 and tile.h > 24 and (self.highlight is None or category(tile.node.name) == self.highlight):
            painter.setPen(QColor(255, 255, 255, 235))
            box = rect.adjusted(7, 5, -6, -4)
            width = int(box.width())
            painter.drawText(box, Qt.AlignTop | Qt.AlignLeft,
                             metrics.elidedText(tile.node.name, Qt.ElideMiddle, width))
            if tile.h > 42:
                painter.setPen(QColor(255, 255, 255, 165))
                painter.drawText(box.adjusted(0, 15, 0, 0), Qt.AlignTop | Qt.AlignLeft,
                                 metrics.elidedText(fmt.size(tile.node.size), Qt.ElideRight, width))
            painter.setPen(Qt.NoPen)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(frame, RADIUS, RADIUS)
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), GROUND[0])
        if self._image is not None:
            painter.drawImage(QRectF(self.rect()), self._image)     # stretched for a moment while resizing
        if self.root is not None and self.root.size == 0:
            painter.setPen(QColor(theme.DIM))
            painter.drawText(self.rect(), Qt.AlignCenter, t("map.empty"))
        if self.top is not None and self._selection is not None:
            tile = treemap.tile_of(self.top, self._selection)
            if tile is not None and tile is not self.top:
                self._outline(painter, tile, QColor("#ffffff"), 2.0)
        if self._hover is not None:
            self._outline(painter, self._hover, QColor(255, 255, 255, 150), 1.2)
        painter.setPen(QPen(theme.GLASS_BORDER, 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(clip)

    @staticmethod
    def _outline(painter: QPainter, tile: treemap.Tile, color: QColor, width: float) -> None:
        painter.setPen(QPen(color, width))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(tile.x + 1, tile.y + 1, max(2.0, tile.w - 2), max(2.0, tile.h - 2)), 3.5, 3.5)

    def resizeEvent(self, event) -> None:
        self._timer.start(40 if self._image is not None else 0)

    # --- mouse ---------------------------------------------------------------------------------------------

    def _tile(self, position: QPointF) -> Optional[treemap.Tile]:
        if self.top is None or self._timer.isActive():
            return None
        tile = treemap.tile_at(self.top, position.x(), position.y())
        return None if tile is self.top else tile

    def mouseMoveEvent(self, event) -> None:
        tile = self._tile(event.position())
        if tile is not self._hover:
            self._hover = tile
            self.setCursor(Qt.PointingHandCursor if tile else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.update()

    def mousePressEvent(self, event) -> None:
        tile = self._tile(event.position())
        if tile is None:
            return
        self.select(tile.node)
        self.selected.emit(tile.node)
        if event.button() == Qt.RightButton:
            self.menu_requested.emit(tile.node, event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event) -> None:
        """One level deeper towards the pointer; the back mouse button or the path above the map goes back."""
        tile = self._tile(event.position())
        if tile is None or event.button() != Qt.LeftButton:
            return
        chain = tile.node.chain()
        inner = chain[chain.index(self.root) + 1]
        if inner.is_dir:
            self.zoom_requested.emit(inner)

    def event(self, event) -> bool:
        if event.type() == QEvent.ToolTip:
            tile = self._tile(QPointF(event.pos()))
            if tile is None:
                QToolTip.hideText()
            else:
                node = tile.node
                QToolTip.showText(event.globalPos(), f"{node.path}\n{fmt.size(node.size)} · {fmt.date(node.mtime)}", self)
            return True
        return super().event(event)
