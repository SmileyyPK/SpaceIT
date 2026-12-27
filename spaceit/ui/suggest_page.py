"""Suggestions: programs not started and folders not used for a long time, with uninstalling and removing."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional, Union

from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QMenu, QTableView,
                               QVBoxLayout, QWidget)

from .. import fmt, theme
from ..engine import suggest
from ..engine.scanner import DAY, Node
from ..engine.suggest import Program
from ..i18n import t
from . import actions
from .base import GlassPanel, button, label
from .icons import pixmap

COLUMNS = ("name", "kind", "used", "size", "folder")
AGES = (30, 90, 180, 365, 730)
SELECT_ROW = QItemSelectionModel.Select | QItemSelectionModel.Rows
Row = Union[Program, Node]


def last_used(row: Row) -> float:
    return row.used if isinstance(row, Program) else row.used * DAY + DAY / 2     # noon: the same day everywhere


class SuggestModel(QAbstractTableModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.rows: list[Row] = []
        self._icons = {True: pixmap("suggest", theme.RED, 14), False: pixmap("folder", theme.MUTED, 14)}

    def set_rows(self, rows: list[Row]) -> None:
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
            return int(Qt.AlignVCenter | (Qt.AlignRight if section in (2, 3) else Qt.AlignLeft))
        return None

    def data(self, index, role=Qt.DisplayRole):
        row, column = self.rows[index.row()], COLUMNS[index.column()]
        program = isinstance(row, Program)
        if role == Qt.DisplayRole:
            if column == "folder":
                return row.folder if program else row.parent.path
            return {"name": row.name, "kind": t("suggest.program" if program else "suggest.folder"),
                    "used": fmt.date(last_used(row)), "size": fmt.size(row.size) if row.size else "–"}[column]
        if role == Qt.ToolTipRole:
            return t("suggest.program_tip" if program else "suggest.folder_tip", date=fmt.date(last_used(row)))
        if role == Qt.DecorationRole and column == "name":
            return self._icons[program]
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignVCenter | (Qt.AlignRight if column in ("used", "size") else Qt.AlignLeft))
        if role == Qt.FontRole and column in ("used", "size"):
            return theme.mono(12)
        if role == Qt.ForegroundRole:
            return QColor(theme.TEXT if column in ("name", "size") else theme.MUTED)
        return None


class SuggestPage(QWidget):
    go_to_map = Signal()
    show_requested = Signal(object)             # Node
    menu_requested = Signal(object, object)     # [Node], global position
    trash_requested = Signal(object)            # [Node]
    forever_requested = Signal(object)          # [Node]
    uninstall_requested = Signal(object)        # Program
    _loaded = Signal(int, object)               # run number, Programs (from the worker thread)
    _sized = Signal(int, object, object)        # run number, Program, bytes

    def __init__(self, find_programs: Callable[[], suggest.Programs] = suggest.programs) -> None:
        super().__init__()
        self._find = find_programs
        self._run = 0
        self.loaded = False                     # asked for the programs already
        self.programs: Optional[suggest.Programs] = None
        self.root: Optional[Node] = None
        page = QVBoxLayout(self)
        page.setContentsMargins(28, 24, 28, 24)
        page.setSpacing(14)
        head = QHBoxLayout()
        head.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label(t("suggest.title"), 26, theme.TEXT, QFont.Bold))
        titles.addWidget(label(t("suggest.subtitle"), 13, theme.MUTED, wrap=True))
        head.addLayout(titles, 1)
        self.again = button(t("suggest.refresh"), self.load, primary=False, height=34)
        head.addWidget(self.again)
        page.addLayout(head)
        filters = QHBoxLayout()
        filters.setSpacing(10)
        self.kind, self.age = QComboBox(), QComboBox()
        for value in ("all", "programs", "folders"):
            self.kind.addItem(t(f"suggest.{value}"), value)
        for days in AGES:
            self.age.addItem(t(f"suggest.age_{days}"), days)
        self.age.setCurrentIndex(AGES.index(90))
        for box in (self.kind, self.age):
            box.setMinimumWidth(215)
            box.currentIndexChanged.connect(self.refresh)
            filters.addWidget(box)
        self.summary = label("", 13, theme.MUTED)
        filters.addWidget(self.summary, 1)
        page.addLayout(filters)
        self.hint = QWidget()
        line = QHBoxLayout(self.hint)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(label(t("suggest.no_scan"), 13, theme.TEXT), 1)
        line.addWidget(button(t("files.go"), self.go_to_map.emit, primary=False, height=32))
        page.addWidget(self.hint)
        panel = GlassPanel(radius=18)
        inside = QVBoxLayout(panel)
        inside.setContentsMargins(8, 8, 8, 8)
        self.model = SuggestModel(self)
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
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        for column, width in ((1, 100), (2, 160), (3, 110)):
            self.table.setColumnWidth(column, width)
        self.table.selectionModel().selectionChanged.connect(self._selection)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.doubleClicked.connect(self._double_clicked)
        inside.addWidget(self.table)
        page.addWidget(panel, 1)
        foot = QHBoxLayout()
        self.selected = label("", 13, theme.MUTED)
        foot.addWidget(self.selected, 1)
        self.show_map = button(t("act.show_map"), lambda: self.show_requested.emit(self.nodes()[0]), primary=False)
        self.uninstall = button(t("act.uninstall"), lambda: self.uninstall_requested.emit(self.chosen()[0]))
        self.forever = button(t("act.forever"), lambda: self.forever_requested.emit(self.nodes()), primary=False)
        self.trash = button(t("act.trash"), lambda: self.trash_requested.emit(self.nodes()))
        for widget in (self.show_map, self.uninstall, self.forever, self.trash):
            foot.addWidget(widget)
        page.addLayout(foot)
        self._loaded.connect(self._on_loaded)
        self._sized.connect(self._on_sized)
        self.refresh()

    # --- data ----------------------------------------------------------------------------------------------

    def load(self) -> None:
        """Reads in the background when the programs were last started, then counts how much they take."""
        self.loaded = True
        self._run += 1
        run, root = self._run, self.root
        self.programs = None
        self.again.setEnabled(False)
        self.refresh()

        def work() -> None:
            try:
                result = self._find()
            except Exception:       # a broken entry in the system must not leave the page waiting for ever
                result = suggest.Programs([])
            if run != self._run:
                return
            self._loaded.emit(run, result)
            old = time.time() - AGES[0] * DAY
            for program in result.found:
                if program.used < old and not program.running and not program.size and \
                        (root is None or suggest.find_node(root, program.folder) is None):
                    size = suggest.folder_size(program.folder, lambda: run != self._run)
                    if run != self._run:
                        return
                    self._sized.emit(run, program, size)

        threading.Thread(target=work, name="suggest", daemon=True).start()

    def stop(self) -> None:
        """The page is going away: a check that is still running must not report to it."""
        self._run += 1

    def _on_loaded(self, run: int, programs: suggest.Programs) -> None:
        if run == self._run:
            self.programs = programs
            self.again.setEnabled(True)
            self.refresh()

    def _on_sized(self, run: int, program: Program, size) -> None:
        if run == self._run:
            program.size = size
            self.refresh()

    def set_root(self, root: Optional[Node]) -> None:
        self.root = root
        self.refresh()

    def forget(self, program: Program) -> None:
        if self.programs and program in self.programs.found:
            self.programs.found.remove(program)
        self.refresh()

    def refresh(self, *_) -> None:
        """Applies the filters. A selection stays when its rows are still there."""
        kind, days = self.kind.currentData(), self.age.currentData()
        known = self.programs.found if self.programs else []
        rows: list[Row] = []
        if kind != "folders":
            limit = time.time() - days * DAY
            for program in known:
                if program.running or program.used > limit:
                    continue
                node = suggest.find_node(self.root, program.folder) if self.root else None
                if node is not None:
                    program.size = node.size
                rows.append(program)
        if kind != "programs" and self.root is not None and self.programs is not None:
            rows += suggest.folders(self.root, days, self.programs.places)
        rows.sort(key=lambda row: row.size, reverse=True)
        before = {id(row) for row in self.chosen()}
        self.model.set_rows(rows)
        for number, row in enumerate(rows):
            if id(row) in before:
                self.table.selectionModel().select(self.model.index(number, 0), SELECT_ROW)
        self.hint.setVisible(self.root is None)
        text = t("suggest.loading") if self.loaded and self.programs is None else \
            t("suggest.summary", count=len(rows), size=fmt.size(sum(r.size for r in rows))) if rows \
            else t("suggest.none")
        if self.programs and self.programs.unknown and kind != "folders":
            text += " · " + t("suggest.unknown", count=self.programs.unknown)
        self.summary.setText(text)
        self._selection()

    # --- selection -----------------------------------------------------------------------------------------

    def chosen(self) -> list[Row]:
        return [self.model.rows[i.row()] for i in self.table.selectionModel().selectedRows()]

    def nodes(self) -> list[Node]:
        """The selected folders; empty when a program is selected too, because programs are uninstalled instead."""
        rows = self.chosen()
        return [] if any(isinstance(row, Program) for row in rows) else rows

    def _selection(self, *_) -> None:
        rows, nodes = self.chosen(), self.nodes()
        self.uninstall.setVisible(any(isinstance(row, Program) for row in rows))
        self.uninstall.setEnabled(len(rows) == 1)       # uninstallers open one at a time
        for widget in (self.show_map, self.trash, self.forever):
            widget.setVisible(not self.uninstall.isVisibleTo(self))
            widget.setEnabled(bool(nodes))
        self.show_map.setEnabled(len(nodes) == 1)
        self.selected.setText(t("files.selected", count=len(rows), size=fmt.size(sum(r.size for r in rows)))
                              if rows else "")

    def _double_clicked(self, index) -> None:
        row = self.model.rows[index.row()]
        actions.reveal(row.folder) if isinstance(row, Program) else self.show_requested.emit(row)

    def _menu(self, position) -> None:
        rows, place = self.chosen(), self.table.viewport().mapToGlobal(position)
        if self.nodes():
            self.menu_requested.emit(self.nodes(), place)
        elif len(rows) == 1:
            program = rows[0]
            menu = QMenu(self)
            menu.setAttribute(Qt.WA_DeleteOnClose)
            menu.addAction(actions.reveal_text(), lambda: actions.reveal(program.folder))
            menu.addAction(t("act.copy"), lambda: actions.copy([program.folder]))
            menu.addSeparator()
            menu.addAction(t("act.uninstall"), lambda: self.uninstall_requested.emit(program))
            menu.exec(place)

    def keyPressEvent(self, event) -> None:
        wanted = actions.delete_key(event)
        if wanted and self.nodes():
            (self.trash_requested if wanted == "trash" else self.forever_requested).emit(self.nodes())
        else:
            super().keyPressEvent(event)
