"""The folder tree: a model straight over the scanned nodes (nothing is copied) and a bar showing each share."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyledItemDelegate, QTreeView

from .. import fmt, theme
from ..engine.categories import COLORS, category
from ..engine.scanner import Node, detach
from ..i18n import t
from .icons import pixmap

COLUMNS = ("name", "share", "size", "files", "modified")
SORT_KEYS = {"name": lambda n: n.name.lower(), "share": lambda n: n.size, "size": lambda n: n.size,
             "files": lambda n: n.files, "modified": lambda n: n.mtime}
NodeRole = Qt.UserRole + 1


class TreeModel(QAbstractItemModel):
    def __init__(self, root: Node, parent=None) -> None:
        super().__init__(parent)
        self.root = root
        self._removed: list[Node] = []      # Qt may still hold a pointer to a removed node: keep it alive
        self._sorted: Optional[set[int]] = None     # folders already in the current order; None: as scanned
        self._order = ("size", True)
        self._icons = {name: pixmap("file", color, 14) for name, color in COLORS.items()}
        self._folder = pixmap("folder", theme.MUTED, 14)

    def node(self, index: QModelIndex) -> Node:
        return index.internalPointer() if index.isValid() else self.root

    def index_of(self, node: Node, column: int = 0) -> QModelIndex:
        if node is self.root or node.parent is None:
            return QModelIndex()
        self._arrange(node.parent)
        return self.createIndex(node.row, column, node)

    def index(self, row: int, column: int, parent=QModelIndex()) -> QModelIndex:
        node = self.node(parent)
        if node.children is None or not 0 <= row < len(node.children) or not 0 <= column < len(COLUMNS):
            return QModelIndex()
        self._arrange(node)
        return self.createIndex(row, column, node.children[row])

    def parent(self, index: QModelIndex) -> QModelIndex:
        if not index.isValid():
            return QModelIndex()
        parent = index.internalPointer().parent
        return QModelIndex() if parent is None or parent is self.root else self.createIndex(parent.row, 0, parent)

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.column() > 0:
            return 0
        children = self.node(parent).children
        return len(children) if children else 0

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return t(f"col.{COLUMNS[section]}")
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | (Qt.AlignRight if section >= 2 else Qt.AlignLeft))
        return None

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        node, column = index.internalPointer(), COLUMNS[index.column()]
        if role == NodeRole:
            return node
        if role == Qt.DisplayRole:
            if column == "name":
                return node.name
            if column == "size":
                return fmt.size(node.size)
            if column == "files":
                return fmt.count(node.files) if node.is_dir else ""
            return fmt.date(node.mtime) if column == "modified" else None
        if role == Qt.DecorationRole and column == "name":
            return self._folder if node.is_dir else self._icons[category(node.name)]
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | (Qt.AlignRight if index.column() >= 2 else Qt.AlignLeft))
        if role == Qt.FontRole and column != "name":
            return theme.mono(12)
        if role == Qt.ForegroundRole:
            if node.denied:
                return QColor(theme.DIM)
            return QColor(theme.TEXT if column in ("name", "size") else theme.MUTED)
        return None

    # --- order ---------------------------------------------------------------------------------------------

    def _arrange(self, folder: Node) -> None:
        """Folders are sorted when they are first shown, so changing the order is instant on any disk."""
        if self._sorted is None or id(folder) in self._sorted:
            return
        self._sorted.add(id(folder))
        key, reverse = self._order
        folder.children.sort(key=SORT_KEYS[key], reverse=reverse)
        for row, child in enumerate(folder.children):
            child.row = row

    def sort(self, column: int, order=Qt.DescendingOrder) -> None:
        self.layoutAboutToBeChanged.emit()
        old = self.persistentIndexList()
        nodes = [(index.internalPointer(), index.column()) for index in old]
        self._order = (COLUMNS[column], order == Qt.DescendingOrder)
        self._sorted = set()
        self.changePersistentIndexList(old, [self.index_of(node, col) for node, col in nodes])
        self.layoutChanged.emit()

    def remove(self, node: Node) -> None:
        if node.parent is None:
            return
        self._arrange(node.parent)
        self.beginRemoveRows(self.index_of(node.parent), node.row, node.row)
        self._removed.append(node)
        detach(node)
        self.endRemoveRows()


class ShareDelegate(QStyledItemDelegate):
    """The share of the parent folder as a bar with a number."""

    def paint(self, painter: QPainter, option, index) -> None:
        super().paint(painter, option, index)
        node = index.data(NodeRole)
        whole = node.parent.size if node.parent else 0
        fraction = node.size / whole if whole else 0.0
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        area = QRectF(option.rect).adjusted(6, 0, -6, 0)
        bar = QRectF(area.left(), area.center().y() - 3, max(10.0, area.width() - 52), 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 18))
        painter.drawRoundedRect(bar, 3, 3)
        if fraction > 0:
            painter.setBrush(QColor(theme.RED) if node.is_dir else QColor(COLORS[category(node.name)]))
            painter.drawRoundedRect(QRectF(bar.left(), bar.top(), max(3.0, bar.width() * fraction), 6), 3, 3)
        painter.setFont(theme.mono(11))
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(area, Qt.AlignVCenter | Qt.AlignRight, f"{100 * fraction:.1f}%")
        painter.restore()


class FolderTree(QTreeView):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setItemDelegateForColumn(1, ShareDelegate(self))
        self.setIndentation(16)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setExpandsOnDoubleClick(True)

    def show_model(self, model: TreeModel) -> None:
        old, selection = self.model(), self.selectionModel()
        self.setSortingEnabled(False)
        self.setModel(model)
        for item in (selection, old):
            if item is not None:
                item.deleteLater()
        header = self.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column, width in ((1, 150), (2, 92), (3, 84), (4, 100)):
            header.setSectionResizeMode(column, QHeaderView.Interactive)
            self.setColumnWidth(column, width)
        header.setSortIndicator(2, Qt.DescendingOrder)
        self.setSortingEnabled(True)

    def nodes(self) -> list[Node]:
        """The selected nodes, without those inside another selected folder."""
        selection = self.selectionModel()
        if selection is None:
            return []
        return outermost([index.internalPointer() for index in selection.selectedRows(0)])


def outermost(nodes: list[Node]) -> list[Node]:
    chosen = {id(n) for n in nodes}
    return [n for n in nodes if not any(id(p) in chosen for p in n.chain()[:-1])]
