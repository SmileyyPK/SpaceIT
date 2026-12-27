"""Disk map: choosing a disk, the scan, and the result (folder tree, file types and the treemap)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QItemSelectionModel, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QFileDialog, QGridLayout, QHBoxLayout,
                               QPushButton, QScrollArea, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from .. import fmt, theme
from ..engine.categories import COLORS
from ..engine.drives import Drive
from ..engine.scanner import Node, Scan
from ..i18n import t
from . import actions
from .base import GlassPanel, Meter, button, clear, label
from .icons import IconLabel
from .tree_view import FolderTree, TreeModel
from .treemap_view import TreemapView


class Card(GlassPanel):
    """A big clickable tile: a disk, or "Choose a folder"."""

    clicked = Signal()

    def __init__(self, icon: str, title: str, text: str, fraction: Optional[float] = None) -> None:
        super().__init__(radius=18, hover=True, glow=theme.RED if fraction and fraction >= 0.9 else None)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{title}. {text}")
        self.setMinimumWidth(300)
        self.setFixedHeight(128)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(IconLabel(icon, theme.RED, 22))
        head.addWidget(label(title, 17, theme.TEXT, QFont.Bold), 1)
        layout.addLayout(head)
        layout.addStretch(1)
        layout.addWidget(label(text, 12, theme.MUTED))
        if fraction is not None:
            layout.addWidget(Meter(theme.SUCCESS, 6, warn=True, fraction=fraction))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class StartView(QWidget):
    chosen = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(4)
        root.addWidget(label(t("start.title"), 26, theme.TEXT, QFont.Bold))
        root.addWidget(label(t("start.subtitle"), 13, theme.MUTED, wrap=True))
        self.error = label("", 13, theme.ERROR_TEXT, wrap=True)
        self.error.hide()
        root.addWidget(self.error)
        root.addSpacing(16)
        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        root.addLayout(self.grid)
        root.addStretch(1)

    def refresh(self, found: list[Drive]) -> None:
        clear(self.grid)
        cards = []
        for drive in found:
            title = f"{drive.name or t('start.disk')}  {drive.path.rstrip(chr(92))}"
            text = t("start.used", used=fmt.size(drive.used), free=fmt.size(drive.free), total=fmt.size(drive.total, 0))
            card = Card("drive", title, text, drive.used / drive.total)
            card.clicked.connect(lambda path=drive.path: self.chosen.emit(path))
            cards.append(card)
        folder = Card("folder", t("start.folder"), t("start.folder_text"))
        folder.clicked.connect(self.pick)
        cards.append(folder)
        for number, card in enumerate(cards):
            self.grid.addWidget(card, number // 2, number % 2)

    def pick(self) -> None:
        path = QFileDialog.getExistingDirectory(self, t("start.pick"))
        if path:
            self.chosen.emit(path)

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))


class ScanView(QWidget):
    cancelled = Signal()

    def __init__(self) -> None:
        super().__init__()
        root = QVBoxLayout(self)
        root.addStretch(1)
        panel = GlassPanel(radius=20, glow=theme.RED, glow_at=(0.5, 0.0), glow_alpha=40)
        panel.setFixedWidth(560)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(28, 26, 28, 24)
        layout.setSpacing(10)
        self.title = label("", 18, theme.TEXT, QFont.Bold, wrap=True)
        self.count = label("", 24, theme.TEXT, QFont.Bold, mono=True)
        self.current = label("", 11, theme.DIM, mono=True)
        self.meter = Meter(theme.RED, 6)
        for widget in (self.title, self.count, self.meter, self.current):
            layout.addWidget(widget)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(t("scan.cancel"), self.cancelled.emit, primary=False, height=34))
        layout.addLayout(row)
        root.addWidget(panel, 0, Qt.AlignHCenter)
        root.addStretch(1)
        self.scan: Optional[Scan] = None
        self.expected = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)

    def start(self, scan: Scan, expected: int) -> None:
        """expected: used bytes of the disk when a whole disk is scanned (0: unknown, no bar)."""
        self.scan, self.expected = scan, expected
        self.title.setText(t("scan.title", path=scan.path))
        self.meter.setVisible(bool(expected))
        self.refresh()
        self._timer.start(120)

    def stop(self) -> None:
        self._timer.stop()
        self.scan = None

    def refresh(self) -> None:
        if self.scan is None:
            return
        files, size = self.scan.progress()
        self.count.setText(t("scan.count", files=fmt.count(files), size=fmt.size(size)))
        path = t("scan.finishing") if self.scan.finishing else self.scan.current.replace("\\\\?\\", "")
        self.current.setText(self.current.fontMetrics().elidedText(path, Qt.ElideMiddle, 500))
        if self.expected:
            self.meter.set_fraction(size / self.expected)


class TypeRow(QAbstractButton):
    """A file type with its colour, size and share. Checked: highlighted on the map."""

    def __init__(self, name: str, size: int, share: float, widest: float) -> None:
        super().__init__()
        self.key, self.share, self.widest = name, share, widest
        self.size_text = fmt.size(size)
        self.setText(t(f"type.{name}"))
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(36)

    def sizeHint(self) -> QSize:
        return QSize(220, 36)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        if self.isChecked() or self.underMouse() or self.hasFocus():
            painter.setBrush(QColor(255, 255, 255, 26 if self.isChecked() else 12))
            painter.drawRoundedRect(self.rect(), 8, 8)
        color = QColor(COLORS[self.key])
        painter.setBrush(color)
        painter.drawRoundedRect(10, 9, 10, 10, 3, 3)
        width = self.width()
        painter.setFont(theme.sans(13))
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(28, 0, width - 118, 28, Qt.AlignVCenter | Qt.AlignLeft,
                         painter.fontMetrics().elidedText(self.text(), Qt.ElideRight, width - 118))
        painter.setFont(theme.mono(12))
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(width - 100, 0, 90, 28, Qt.AlignVCenter | Qt.AlignRight, self.size_text)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 16))
        painter.drawRoundedRect(28, 28, width - 38, 3, 1.5, 1.5)
        painter.setBrush(color)
        painter.drawRoundedRect(28, 28, int(max(3, (width - 38) * self.share / self.widest)), 3, 1.5, 1.5)


class TypesPanel(GlassPanel):
    highlighted = Signal(object)        # category or None

    def __init__(self) -> None:
        super().__init__(radius=18)
        self.setFixedWidth(280)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 14, 6, 10)
        layout.setSpacing(2)
        title = label(t("map.types"), 15, theme.TEXT, QFont.Bold)
        hint = label(t("map.types_hint"), 11, theme.DIM)
        for widget in (title, hint):
            widget.setContentsMargins(10, 0, 0, 0)
            layout.addWidget(widget)
        layout.addSpacing(6)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self.rows = QVBoxLayout(content)
        self.rows.setContentsMargins(0, 0, 4, 0)
        self.rows.setSpacing(2)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.items: list[TypeRow] = []

    def set_stats(self, categories: dict[str, list[int]], active: Optional[str] = None) -> None:
        clear(self.rows)
        found = sorted(((size, name) for name, (size, _) in categories.items() if size > 0), reverse=True)
        total = sum(size for size, _ in found) or 1
        self.items = []
        for size, name in found:
            row = TypeRow(name, size, size / total, found[0][0] / total)
            row.setChecked(name == active)
            row.clicked.connect(lambda checked, r=row: self._clicked(r, checked))
            self.rows.addWidget(row)
            self.items.append(row)
        self.rows.addStretch(1)

    def _clicked(self, row: TypeRow, checked: bool) -> None:
        for item in self.items:
            if item is not row:
                item.setChecked(False)
        self.highlighted.emit(row.key if checked else None)


class ResultView(QWidget):
    menu_requested = Signal(object, object)     # [Node], global position
    trash_requested = Signal(object)            # [Node]
    forever_requested = Signal(object)          # [Node]
    open_requested = Signal(object)             # Node (a file)
    rescan = Signal()
    new_scan = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.scan: Optional[Scan] = None
        self.model: Optional[TreeModel] = None
        self._syncing = False
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 8)
        root.setSpacing(10)
        head = QHBoxLayout()
        column = QVBoxLayout()
        column.setSpacing(2)
        self.title = label("", 22, theme.TEXT, QFont.Bold)
        self.summary = label("", 13, theme.MUTED)
        column.addWidget(self.title)
        column.addWidget(self.summary)
        head.addLayout(column, 1)
        head.addWidget(button(t("map.new"), self.new_scan.emit, primary=False, height=34))
        head.addWidget(button(t("map.rescan"), self.rescan.emit, primary=False, height=34))
        root.addLayout(head)

        split = QSplitter(Qt.Vertical)
        split.setHandleWidth(10)
        split.setChildrenCollapsible(False)
        upper = QWidget()
        row = QHBoxLayout(upper)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        panel = GlassPanel(radius=18)
        inside = QVBoxLayout(panel)
        inside.setContentsMargins(8, 8, 8, 8)
        self.tree = FolderTree()
        inside.addWidget(self.tree)
        row.addWidget(panel, 1)
        self.types = TypesPanel()
        row.addWidget(self.types)
        split.addWidget(upper)
        lower = QWidget()
        column = QVBoxLayout(lower)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.crumbs = QHBoxLayout()
        self.crumbs.setSpacing(2)
        column.addLayout(self.crumbs)
        self.map = TreemapView()
        column.addWidget(self.map, 1)
        self.status = label("", 11, theme.DIM, mono=True)
        column.addWidget(self.status)
        split.addWidget(lower)
        split.setSizes([360, 420])
        root.addWidget(split, 1)

        self.types.highlighted.connect(self.map.set_highlight)
        self.map.selected.connect(self.show_in_tree)
        self.map.zoom_requested.connect(self.zoom)
        self.map.menu_requested.connect(self._map_menu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.tree.doubleClicked.connect(self._double_clicked)

    # --- content -------------------------------------------------------------------------------------------

    def show_scan(self, scan: Scan) -> None:
        self.scan = scan
        self.model = TreeModel(scan.root)
        self.map.set_highlight(None)
        self.map.select(None)
        self.tree.show_model(self.model)
        self.tree.selectionModel().selectionChanged.connect(self._tree_selected)
        self.title.setText(scan.root.name)
        self.zoom(scan.root)
        self.refresh()
        self._set_status(None)

    def refresh(self) -> None:
        text = t("map.summary", files=fmt.count(self.scan.root.files), size=fmt.size(self.scan.root.size))
        if self.scan.denied:
            text += " · " + t("map.denied", count=fmt.count(self.scan.denied))
        self.summary.setText(text)
        self.types.set_stats(self.scan.stats.categories(), self.map.highlight)

    def zoom(self, node: Node) -> None:
        if self.map.root is not node:
            self.map.set_root(node)
        clear(self.crumbs)
        chain = node.chain()
        shown = chain if len(chain) <= 6 else [chain[0]] + chain[-5:]
        for position, step in enumerate(shown):
            if position:
                text = "›" if len(chain) <= 6 or position > 1 else "› … ›"
                self.crumbs.addWidget(label(text, 13, theme.DIM))
            name = self.fontMetrics().elidedText(step.name, Qt.ElideMiddle, 180).replace("&", "&&")
            crumb = QPushButton(name)
            crumb.setCursor(Qt.PointingHandCursor)
            color = theme.TEXT if step is node else theme.MUTED
            crumb.setStyleSheet(f"QPushButton {{ color: {color}; padding: 2px 6px; border-radius: 6px; font-size: 13px; }}"
                                "QPushButton:hover { background: rgba(255, 255, 255, 0.08); }")
            crumb.clicked.connect(lambda *_, n=step: self.zoom(n))
            self.crumbs.addWidget(crumb)
        self.crumbs.addStretch(1)

    def zoom_out(self) -> None:
        if self.map.root is not None and self.map.root.parent is not None:
            self.zoom(self.map.root.parent)

    def remove(self, nodes: list[Node]) -> None:
        """Takes the nodes out after they went to the Bin or were deleted."""
        for node in nodes:
            if self.map.root is not None and node in self.map.root.chain():
                self.zoom(node.parent)
            self.model.remove(node)
        self.scan.stats.remove(*nodes)
        self.map.select(None)
        self.map.rebuild()
        self.refresh()
        self._set_status(None)

    # --- selection -----------------------------------------------------------------------------------------

    def show_in_tree(self, node: Node) -> None:
        index = self.model.index_of(node)
        if not index.isValid():
            return
        self._syncing = True
        self.tree.selectionModel().setCurrentIndex(index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        self.tree.scrollTo(index, QAbstractItemView.PositionAtCenter)
        self._syncing = False
        self._set_status(node)

    def show_node(self, node: Node) -> None:
        """Selects a node everywhere, e.g. from the list of the largest files."""
        self.zoom(self.scan.root)
        self.show_in_tree(node)
        self.map.select(node)

    def _tree_selected(self, *_) -> None:
        if self._syncing:
            return
        nodes = self.tree.nodes()
        node = nodes[-1] if nodes else None
        if node is not None and self.map.root not in node.chain():
            self.zoom(self.scan.root)
        self.map.select(node)
        self._set_status(node)

    def _set_status(self, node: Optional[Node]) -> None:
        text = f"{fmt.size(node.size)}  {node.path}" if node else t("map.hint")
        self.status.setText(self.status.fontMetrics().elidedText(text, Qt.ElideMiddle, max(300, self.map.width() - 10)))

    def _map_menu(self, node: Node, position) -> None:
        self.menu_requested.emit([node], position)

    def _tree_menu(self, position) -> None:
        nodes = self.tree.nodes()
        if nodes:
            self.menu_requested.emit(nodes, self.tree.viewport().mapToGlobal(position))

    def _double_clicked(self, index) -> None:
        node = self.model.node(index)
        if not node.is_dir:
            self.open_requested.emit(node)

    def keyPressEvent(self, event) -> None:
        wanted = actions.delete_key(event)
        if wanted and self.tree.nodes():
            (self.trash_requested if wanted == "trash" else self.forever_requested).emit(self.tree.nodes())
        elif event.key() == Qt.Key_Backspace:
            self.zoom_out()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.BackButton:
            self.zoom_out()


class MapPage(QStackedWidget):
    def __init__(self) -> None:
        super().__init__()
        self.start = StartView()
        self.scanning = ScanView()
        self.result = ResultView()
        for view in (self.start, self.scanning, self.result):
            self.addWidget(view)
