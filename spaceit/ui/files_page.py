"""Largest files: the biggest files of the last scan, by type, with search and moving to the Bin."""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QStackedWidget,
                               QTableView, QVBoxLayout, QWidget)

from .. import fmt, theme
from ..engine.categories import CATEGORIES, COLORS, category
from ..engine.scanner import Node, Stats
from ..i18n import t
from . import actions
from .base import GlassPanel, button, label
from .icons import pixmap

COLUMNS = ("name", "size", "modified", "folder")
LIMIT = 300


class FilesModel(QAbstractTableModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.rows: list[tuple[Node, str]] = []      # node, its folder
        self._icons = {name: pixmap("file", color, 14) for name, color in COLORS.items()}

    def set_rows(self, rows: list[tuple[Node, str]]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return t(f"col.{COLUMNS[section]}")
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | (Qt.AlignRight if section in (1, 2) else Qt.AlignLeft))
        return None

    def data(self, index, role=Qt.DisplayRole):
        node, folder = self.rows[index.row()]
        column = COLUMNS[index.column()]
        if role == Qt.DisplayRole:
            return {"name": node.name, "size": fmt.size(node.size), "modified": fmt.date(node.mtime),
                    "folder": folder}[column]
        if role == Qt.ToolTipRole:
            return os.path.join(folder, node.name)
        if role == Qt.DecorationRole and column == "name":
            return self._icons[category(node.name)]
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | (Qt.AlignRight if column in ("size", "modified") else Qt.AlignLeft))
        if role == Qt.FontRole and column in ("size", "modified"):
            return theme.mono(12)
        if role == Qt.ForegroundRole:
            return QColor(theme.TEXT if column in ("name", "size") else theme.MUTED)
        return None


class FilesPage(QStackedWidget):
    go_to_map = Signal()
    show_requested = Signal(object)             # Node
    menu_requested = Signal(object, object)     # [Node], global position
    trash_requested = Signal(object)            # [Node]
    forever_requested = Signal(object)          # [Node]

    def __init__(self) -> None:
        super().__init__()
        self.stats: Optional[Stats] = None
        empty = QWidget()
        column = QVBoxLayout(empty)
        column.addStretch(1)
        text = label(t("files.none"), 14, theme.MUTED)
        column.addWidget(text, 0, Qt.AlignHCenter)
        column.addSpacing(10)
        column.addWidget(button(t("files.go"), self.go_to_map.emit), 0, Qt.AlignHCenter)
        column.addStretch(1)
        self.addWidget(empty)

        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        head = QHBoxLayout()
        head.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label(t("files.title"), 26, theme.TEXT, QFont.Bold))
        self.summary = label("", 13, theme.MUTED)
        titles.addWidget(self.summary)
        head.addLayout(titles, 1)
        self.type = QComboBox()
        self.type.addItem(t("files.all"), "")
        for name in CATEGORIES:
            self.type.addItem(t(f"type.{name}"), name)
        self.type.setMinimumWidth(190)
        self.type.currentIndexChanged.connect(self.refresh)
        head.addWidget(self.type)
        self.search = QLineEdit()
        self.search.setObjectName("field")
        self.search.setPlaceholderText(t("files.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(260)
        self.search.textChanged.connect(self.refresh)
        head.addWidget(self.search)
        root.addLayout(head)
        panel = GlassPanel(radius=18)
        inside = QVBoxLayout(panel)
        inside.setContentsMargins(8, 8, 8, 8)
        self.model = FilesModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 130)
        self.table.selectionModel().selectionChanged.connect(self._selection)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.doubleClicked.connect(lambda index: self.show_requested.emit(self.model.rows[index.row()][0]))
        inside.addWidget(self.table)
        root.addWidget(panel, 1)
        foot = QHBoxLayout()
        self.selected = label("", 13, theme.MUTED)
        foot.addWidget(self.selected, 1)
        self.forever = button(t("act.forever"), self._forever, primary=False)
        foot.addWidget(self.forever)
        self.trash = button(t("act.trash"), self._trash)
        foot.addWidget(self.trash)
        root.addLayout(foot)
        self.addWidget(page)
        self._selection()

    def set_stats(self, stats: Optional[Stats]) -> None:
        self.stats = stats
        self.setCurrentIndex(1 if stats else 0)
        self.refresh()

    def refresh(self, *_) -> None:
        if self.stats is None:
            self.model.set_rows([])
            return
        wanted = self.type.currentData()
        files = self.stats.largest.get(wanted, []) if wanted else \
            [f for group in self.stats.largest.values() for f in group]
        needle = self.search.text().strip().lower()
        rows = []
        for node in sorted(files, key=lambda n: n.size, reverse=True):
            folder = node.parent.path
            if not needle or needle in node.name.lower() or needle in folder.lower():
                rows.append((node, folder))
                if len(rows) == LIMIT:
                    break
        self.model.set_rows(rows)
        self.summary.setText(t("files.summary", count=len(rows), size=fmt.size(sum(n.size for n, _ in rows))))
        self._selection()

    def nodes(self) -> list[Node]:
        return [self.model.rows[i.row()][0] for i in self.table.selectionModel().selectedRows()]

    def _selection(self, *_) -> None:
        nodes = self.nodes()
        self.trash.setEnabled(bool(nodes))
        self.forever.setEnabled(bool(nodes))
        self.selected.setText(t("files.selected", count=len(nodes), size=fmt.size(sum(n.size for n in nodes)))
                              if nodes else "")

    def _menu(self, position) -> None:
        if self.nodes():
            self.menu_requested.emit(self.nodes(), self.table.viewport().mapToGlobal(position))

    def _trash(self) -> None:
        self.trash_requested.emit(self.nodes())

    def _forever(self) -> None:
        self.forever_requested.emit(self.nodes())

    def keyPressEvent(self, event) -> None:
        wanted = actions.delete_key(event)
        if wanted and self.nodes():
            self._trash() if wanted == "trash" else self._forever()
        else:
            super().keyPressEvent(event)
