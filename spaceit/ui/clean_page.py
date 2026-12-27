"""Cleanup: caches, temporary files, crash reports and the Bin, each with its size and a tick box."""

from __future__ import annotations

import threading
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from .. import fmt, theme
from ..engine import cleanup, trash
from ..i18n import t
from .base import GlassPanel, Toggle, button, label
from .dialogs import ask


class CleanRow(GlassPanel):
    changed = Signal()

    def __init__(self, key: str, checked: bool, tooltip: str) -> None:
        super().__init__(radius=16)
        self.key = key
        self.size: Optional[int] = None
        self.wanted = checked
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(18)
        self.toggle = Toggle(False)
        self.toggle.setAccessibleName(t(f"clean.{key}"))
        self.toggle.clicked.connect(self._clicked)
        layout.addWidget(self.toggle)
        column = QVBoxLayout()
        column.setSpacing(2)
        column.addWidget(label(t(f"clean.{key}"), 15, theme.TEXT, QFont.DemiBold))
        column.addWidget(label(t(f"clean.{key}_text"), 12, theme.MUTED, wrap=True))
        layout.addLayout(column, 1)
        numbers = QVBoxLayout()
        numbers.setSpacing(2)
        self.amount = label("", 16, theme.TEXT, QFont.Bold, mono=True)
        self.count = label("", 11, theme.DIM)
        for widget in (self.amount, self.count):
            widget.setAlignment(Qt.AlignRight)
            numbers.addWidget(widget)
        layout.addLayout(numbers)
        self.setToolTip(tooltip)
        self.set_result(None, 0)

    def _clicked(self, on: bool) -> None:
        self.wanted = on
        self.changed.emit()

    def set_result(self, size: Optional[int], files: int) -> None:
        self.size = size
        self.amount.setText(t("clean.measuring") if size is None else fmt.size(size) if files else "–")
        self.count.setText("" if size is None else t("clean.files", count=fmt.count(files)) if files
                           else t("clean.nothing"))
        self.toggle.setEnabled(bool(size is not None and files))
        self.toggle.setChecked(self.wanted and self.toggle.isEnabled())
        self.changed.emit()


class CleanPage(QWidget):
    toast = Signal(str)
    cleaned = Signal()
    _measured = Signal(int, str, object, int)   # run number, key, size, files (from the worker thread)
    _finished = Signal(object)                  # cleanup.Result

    def __init__(self, find_targets: Callable = cleanup.targets) -> None:
        super().__init__()
        self._find = find_targets
        self.targets: dict[str, cleanup.Target] = {}
        self.rows: dict[str, CleanRow] = {}
        self._run = 0
        self.busy = False
        self.measured = False
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        head = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label(t("clean.title"), 26, theme.TEXT, QFont.Bold))
        titles.addWidget(label(t("clean.subtitle"), 13, theme.MUTED, wrap=True))
        head.addLayout(titles, 1)
        self.again = button(t("clean.refresh"), self.measure, primary=False, height=34)
        head.addWidget(self.again)
        root.addLayout(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self.list = QVBoxLayout(content)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(10)
        self.list.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.run = button(t("clean.run_none"), self.clean, height=40, size=14)
        self.run.setMinimumWidth(180)
        foot.addWidget(self.run)
        root.addLayout(foot)
        self._measured.connect(self._on_measured)
        self._finished.connect(self._on_finished)
        self._refresh_button()

    def measure(self) -> None:
        """Counts everything again in the background."""
        if self.busy:
            return
        self.measured = True
        self._run += 1
        wanted = {key: row.wanted for key, row in self.rows.items()}
        for row in self.rows.values():
            self.list.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.targets = {target.key: target for target in self._find()}
        self.rows = {}
        for key, target in self.targets.items():
            self._add(key, wanted.get(key, target.checked), "\n".join(target.folders))
        self._add("bin", wanted.get("bin", False), "")
        run, items = self._run, list(self.targets.values())

        def work() -> None:
            for target in items:
                result = cleanup.process(target, delete=False, stopped=lambda: run != self._run)
                if run != self._run:
                    return
                self._measured.emit(run, target.key, result.size, result.files)
            size, files = trash.bin_size() or (0, 0)
            if run == self._run:
                self._measured.emit(run, "bin", size, files)

        threading.Thread(target=work, name="clean-measure", daemon=True).start()

    def stop(self) -> None:
        """The page is going away: a count that is still running must not report to it."""
        self._run += 1

    def _add(self, key: str, checked: bool, tooltip: str) -> None:
        row = CleanRow(key, checked, tooltip)
        row.changed.connect(self._refresh_button)
        self.list.insertWidget(self.list.count() - 1, row)
        self.rows[key] = row

    def _on_measured(self, run: int, key: str, size, files: int) -> None:
        if run == self._run and key in self.rows:
            self.rows[key].set_result(size, files)

    def chosen(self) -> list[CleanRow]:
        return [row for row in self.rows.values() if row.toggle.isChecked()]

    def _refresh_button(self) -> None:
        rows = self.chosen()
        total = sum(row.size or 0 for row in rows)
        self.run.setEnabled(bool(rows) and not self.busy)
        self.again.setEnabled(not self.busy)
        self.run.setText(t("clean.working") if self.busy else t("clean.run", size=fmt.size(total)) if rows
                         else t("clean.run_none"))

    def clean(self) -> None:
        rows = self.chosen()
        if not rows or self.busy:
            return
        names = "\n".join(f"• {t(f'clean.{row.key}')}: {fmt.size(row.size or 0)}" for row in rows)
        text = t("clean.confirm", names=names, size=fmt.size(sum(row.size or 0 for row in rows)))
        if not ask(self, t("clean.confirm_title"), text, t("clean.confirm_button")):
            return
        keys = [row.key for row in rows]
        bin_size = self.rows["bin"].size or 0
        self.busy = True
        self._refresh_button()

        def work() -> None:
            total = cleanup.Result()
            for key in keys:
                if key == "bin":
                    if trash.empty_bin():
                        total.size += bin_size
                    continue
                part = cleanup.process(self.targets[key], delete=True)
                total.size += part.size
                total.files += part.files
                total.skipped += part.skipped
            self._finished.emit(total)

        threading.Thread(target=work, name="clean", daemon=True).start()

    def _on_finished(self, result: cleanup.Result) -> None:
        self.busy = False
        self.toast.emit(t("clean.done_skipped", size=fmt.size(result.size), count=fmt.count(result.skipped))
                        if result.skipped else t("clean.done", size=fmt.size(result.size)))
        self.measure()
        self.cleaned.emit()
