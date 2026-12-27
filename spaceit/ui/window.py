"""The main window: sidebar with the sections and the free space, the pages, an update banner and short messages.
It also runs the scan and moving to the Bin in the background. Changing the language rebuilds the pages in place."""

from __future__ import annotations

import os
import sys
import threading
from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QFont, QKeySequence, QLinearGradient, QPainter, QPen,
                           QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QMenu, QStackedWidget, QVBoxLayout, QWidget)

from .. import fmt, selfupdate, theme
from ..engine import suggest, trash
from ..engine.drives import drives
from ..engine.scanner import Node, Scan, long_path
from ..i18n import t
from ..settings import Settings
from . import actions
from .base import GlassPanel, Meter, button, clear, label, paint_backdrop
from .clean_page import CleanPage
from .dialogs import ask
from .files_page import FilesPage
from .icons import pixmap
from .map_page import MapPage
from .settings_page import SettingsPage
from .suggest_page import SuggestPage
from .tree_view import outermost

SECTIONS = ("map", "files", "cleanup", "suggest", "settings")
MOD = "⌘" if sys.platform == "darwin" else "Ctrl+"


class NavButton(QAbstractButton):
    """A sidebar item: icon, text and shortcut hint. The active one is red glass."""

    def __init__(self, key: str, shortcut: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.key = key
        self.shortcut = shortcut
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(40)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self) -> QSize:
        return QSize(190, 40)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self.isChecked()
        if active:
            gradient = QLinearGradient(rect.topLeft(), rect.topRight())
            gradient.setColorAt(0.0, theme.color(theme.RED, 56))
            gradient.setColorAt(1.0, theme.color(theme.RED, 14))
            painter.setBrush(QBrush(gradient))
            painter.setPen(QPen(theme.color(theme.RED, 90), 1))
            painter.drawRoundedRect(rect, 10, 10)
        elif self.underMouse():
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 13))
            painter.drawRoundedRect(rect, 10, 10)
        painter.drawPixmap(14, 12, pixmap(self.key, theme.RED if active else theme.MUTED, 16))
        painter.setFont(theme.sans(14, QFont.DemiBold if active else QFont.Normal))
        painter.setPen(QColor(theme.TEXT if active else theme.MUTED))
        painter.drawText(QRectF(40, 0, rect.width() - 80, rect.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        if self.underMouse() and self.shortcut:
            painter.setFont(theme.mono(10))
            painter.setPen(QColor(theme.DIM))
            painter.drawText(QRectF(rect.right() - 60, 0, 50, rect.height()), Qt.AlignVCenter | Qt.AlignRight,
                             self.shortcut)


class Sidebar(GlassPanel):
    selected = Signal(str)

    def __init__(self, icon_path: str) -> None:
        super().__init__(radius=20)
        self.setFixedWidth(226)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 18, 14, 16)
        layout.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        image = QPixmap(icon_path)
        if not image.isNull():
            image = image.scaled(68, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            image.setDevicePixelRatio(2.0)
            logo.setPixmap(image)
        logo.setFixedSize(34, 34)
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label("SpaceIT", 16, theme.TEXT, QFont.Bold))
        names.addWidget(label(t("app.tagline"), 11, theme.DIM))
        brand.addLayout(names)
        brand.addStretch(1)
        layout.addLayout(brand)
        layout.addSpacing(18)
        self.buttons: dict[str, NavButton] = {}
        for number, key in enumerate(SECTIONS, start=1):
            nav = NavButton(key, f"{MOD}," if key == "settings" else f"{MOD}{number}")
            nav.setText(t(f"nav.{key}"))
            nav.clicked.connect(lambda *_, k=key: self.selected.emit(k))
            layout.addWidget(nav)
            self.buttons[key] = nav
        layout.addStretch(1)
        self.disks = QVBoxLayout()
        self.disks.setSpacing(4)
        layout.addLayout(self.disks)

    def set_active(self, key: str) -> None:
        for name, nav in self.buttons.items():
            nav.setChecked(name == key)

    def set_drives(self, found) -> None:
        """Free space of the first disks."""
        clear(self.disks)
        for drive in found[:3]:
            self.disks.addWidget(label(drive.path.rstrip("\\") or "/", 12, theme.MUTED, QFont.DemiBold, mono=True))
            self.disks.addWidget(Meter(theme.SUCCESS, 4, warn=True, fraction=drive.used / drive.total))
            free = t("side.free", free=fmt.size(drive.free), total=fmt.size(drive.total, 0))
            self.disks.addWidget(label(free, 11, theme.DIM))


class Banner(GlassPanel):
    self_update = Signal(str, str)  # "status" / "failed" / "quit", text (from the update thread)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, radius=14, glow=theme.RED, glow_at=(0.0, 0.5), glow_alpha=60)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 10, 8)
        self.text = label("", 13, theme.TEXT, QFont.DemiBold)
        layout.addWidget(self.text, 1)
        self.release = None
        self.action = button(selfupdate.t("install"), self._open, primary=True, height=30)
        layout.addWidget(self.action)
        layout.addWidget(button(t("update.later"), self.hide, primary=False, height=30))
        self.self_update.connect(self._on_self_update)
        self.hide()

    def show_release(self, release) -> None:
        self.release = release
        if self.action.isEnabled():  # a running update shows its progress
            self.text.setText(t("update.banner", version=release.version))
        self.show()

    def _open(self) -> None:
        """Downloads the new version, replaces the app and starts it again (or opens the browser)."""
        if not self.release:
            return
        emit = self.self_update.emit
        if selfupdate.update_or_open(self.release, lambda url: QDesktopServices.openUrl(QUrl(url)),
                                     lambda text: emit("status", text), lambda: emit("quit", ""),
                                     on_failed=lambda text: emit("failed", text)):
            self.action.setEnabled(False)
        else:
            self.hide()

    def _on_self_update(self, kind: str, text: str) -> None:
        if kind == "quit":
            from PySide6.QtWidgets import QApplication
            QApplication.quit()
            return
        self.text.setText(text)
        if kind == "failed":
            self.action.setEnabled(True)


class Toast(GlassPanel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, radius=14, strong=True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        self.text = label("", 13, theme.TEXT)
        layout.addWidget(self.text)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_text(self, text: str, stay: bool = False) -> None:
        self.text.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        self.move((parent.width() - self.width()) // 2 + 113, parent.height() - self.height() - 24)
        self.show()
        self.raise_()
        if stay:
            self._timer.stop()
        else:
            self._timer.start(5000)


class MainWindow(QWidget):
    language_changed = Signal(str)
    check_updates = Signal()
    _scanned = Signal(object, object)       # Scan, error or None (from the scan thread)
    _trashed = Signal(object, object)       # moved nodes, [(node, TrashError)] (from the Bin thread)
    _uninstalled = Signal(object, object)   # Program, True / False / TrashError (from the uninstall thread)

    def __init__(self, settings: Settings, icon_path: str, find_drives=drives) -> None:
        super().__init__()
        self.settings = settings
        self.icon_path = icon_path
        self.find_drives = find_drives
        self.section = "map"
        self.scan: Optional[Scan] = None        # finished and shown
        self.running: Optional[Scan] = None
        self.trashing = False
        self.forever = False                    # the removal that is running deletes for good
        self.setWindowTitle("SpaceIT")
        self.setAcceptDrops(True)
        self.setMinimumSize(1080, 700)
        self.resize(1320, 860)
        self._root = QHBoxLayout(self)
        self._root.setContentsMargins(12, 12, 12, 12)
        self._root.setSpacing(12)
        self._content: Optional[QWidget] = None
        self.toast = Toast(self)
        self._scanned.connect(self._on_scanned)
        self._trashed.connect(self._on_trashed)
        self._uninstalled.connect(self._on_uninstalled)
        self.build()
        for number, key in enumerate(SECTIONS[:-1], start=1):
            QShortcut(QKeySequence(f"Ctrl+{number}"), self, activated=lambda k=key: self.show_section(k))
        QShortcut(QKeySequence("Ctrl+,"), self, activated=lambda: self.show_section("settings"))
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.choose_folder)
        QShortcut(QKeySequence("F5"), self, activated=self.rescan)
        QShortcut(QKeySequence.Find, self, activated=self._find)

    def build(self) -> None:
        """(Re)creates the sidebar and pages, e.g. after a language change."""
        if self._content is not None:
            self.clean.stop()
            self.suggest.stop()
            self._root.removeWidget(self._content)
            self._content.hide()
            self._content.deleteLater()
        content = QWidget()
        row = QHBoxLayout(content)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.sidebar = Sidebar(self.icon_path)
        self.sidebar.selected.connect(self.show_section)
        row.addWidget(self.sidebar)
        right = QVBoxLayout()
        right.setSpacing(10)
        self.banner = Banner()
        right.addWidget(self.banner)
        self.stack = QStackedWidget()
        self.map, self.files = MapPage(), FilesPage()
        self.clean, self.options = CleanPage(), SettingsPage(self.settings)
        self.suggest = SuggestPage()
        self.pages = {"map": self.map, "files": self.files, "cleanup": self.clean, "suggest": self.suggest,
                      "settings": self.options}
        for key in SECTIONS:
            self.stack.addWidget(self.pages[key])
        self.map.start.chosen.connect(self.start_scan)
        self.map.scanning.cancelled.connect(self.cancel_scan)
        result = self.map.result
        result.new_scan.connect(self.new_scan)
        result.rescan.connect(self.rescan)
        result.menu_requested.connect(self.show_menu)
        result.trash_requested.connect(self.trash)
        result.forever_requested.connect(lambda nodes: self.trash(nodes, forever=True))
        result.open_requested.connect(lambda node: actions.open_path(node.path))
        self.files.go_to_map.connect(lambda: self.show_section("map"))
        self.files.show_requested.connect(self.show_node)
        self.files.menu_requested.connect(self.show_menu)
        self.files.trash_requested.connect(self.trash)
        self.files.forever_requested.connect(lambda nodes: self.trash(nodes, forever=True))
        self.suggest.go_to_map.connect(lambda: self.show_section("map"))
        self.suggest.show_requested.connect(self.show_node)
        self.suggest.menu_requested.connect(self.show_menu)
        self.suggest.trash_requested.connect(self.trash)
        self.suggest.forever_requested.connect(lambda nodes: self.trash(nodes, forever=True))
        self.suggest.uninstall_requested.connect(self.uninstall)
        self.clean.toast.connect(self.toast.show_text)
        self.clean.cleaned.connect(self.refresh_drives)
        self.options.language_changed.connect(self.language_changed.emit)
        self.options.map_changed.connect(self._map_look)
        self.options.check_updates.connect(self.check_updates.emit)
        right.addWidget(self.stack, 1)
        row.addLayout(right, 1)
        self._root.addWidget(content)
        self._content = content
        self._map_look()
        self.refresh_drives()
        if self.scan is not None:
            self._show_result()
        if self.running is not None:
            self._show_running()
        self.show_section(self.section)

    def show_section(self, key: str) -> None:
        self.section = key
        self.sidebar.set_active(key)
        self.stack.setCurrentWidget(self.pages[key])
        if key == "cleanup" and not self.clean.measured:
            self.clean.measure()
        if key == "suggest" and not self.suggest.loaded:
            self.suggest.load()

    def highlight_settings(self) -> None:
        self.show_section("settings")
        self.options.highlight()

    def refresh_drives(self) -> None:
        found = self.find_drives()
        self.sidebar.set_drives(found)
        self.map.start.refresh(found)

    def _map_look(self) -> None:
        view = self.map.result.map
        view.labels, view.shading = self.settings.labels, self.settings.shading
        view.rebuild()

    def _find(self) -> None:
        self.show_section("files")
        self.files.search.setFocus()

    # --- scanning ------------------------------------------------------------------------------------------

    def start_scan(self, path: str) -> None:
        if self.trashing:
            return
        if self.running is not None:
            self.running.cancel()
        scan = Scan(path)
        self.running = scan
        self.map.start.show_error("")
        self.show_section("map")
        self._show_running()

        def work() -> None:
            error = None
            try:
                scan.run()
            except Exception as problem:
                error = problem
            self._scanned.emit(scan, error)

        threading.Thread(target=work, name="scan", daemon=True).start()

    def _show_running(self) -> None:
        used = {os.path.normcase(d.path): d.used for d in self.find_drives()}
        self.map.scanning.start(self.running, used.get(os.path.normcase(self.running.path), 0))
        self.map.setCurrentWidget(self.map.scanning)

    def cancel_scan(self) -> None:
        if self.running is not None:
            self.running.cancel()
            self.running = None
        self.map.scanning.stop()
        self.map.setCurrentWidget(self.map.result if self.scan else self.map.start)

    def _on_scanned(self, scan: Scan, error) -> None:
        if scan is not self.running:
            return      # cancelled, or replaced by a newer one
        self.running = None
        self.map.scanning.stop()
        if error is not None:
            self.map.start.show_error(t("scan.error", path=scan.path))
            self.map.setCurrentWidget(self.map.start)
            return
        self.scan = scan
        self._show_result()
        self.refresh_drives()

    def _show_result(self) -> None:
        self.map.result.show_scan(self.scan)
        self.map.setCurrentWidget(self.map.result)
        self.files.set_stats(self.scan.stats)
        self.suggest.set_root(self.scan.root)

    def new_scan(self) -> None:
        self.refresh_drives()
        self.map.setCurrentWidget(self.map.start)

    def rescan(self) -> None:
        if self.scan is not None and self.running is None:
            self.start_scan(self.scan.path)

    def choose_folder(self) -> None:
        self.show_section("map")
        self.map.start.pick()

    def dragEnterEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if len(urls) == 1 and os.path.isdir(urls[0].toLocalFile()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.start_scan(event.mimeData().urls()[0].toLocalFile())

    # --- files ---------------------------------------------------------------------------------------------

    def show_node(self, node: Node) -> None:
        self.show_section("map")
        if self.running is None:
            self.map.setCurrentWidget(self.map.result)
        self.map.result.show_node(node)

    def show_menu(self, nodes: list, position) -> None:
        self.build_menu(nodes).exec(position)

    def build_menu(self, nodes: list) -> QMenu:
        menu = QMenu(self)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        if len(nodes) == 1:
            node = nodes[0]
            path = node.path
            menu.addAction(t("act.open"), lambda: actions.open_path(path))
            menu.addAction(actions.reveal_text(), lambda: actions.reveal(path))
            if self.section == "map":
                folder = node if node.is_dir else node.parent
                if folder is not self.map.result.map.root:
                    menu.addAction(t("act.zoom"), lambda: self.map.result.zoom(folder))
                if self.map.result.map.root.parent is not None:
                    menu.addAction(t("act.up"), self.map.result.zoom_out)
        menu.addAction(t("act.copy"), lambda: actions.copy([n.path for n in nodes]))
        menu.addSeparator()
        allowed = not self.trashing and not any(trash.is_protected(n.path) for n in nodes)
        for text, key, forever in (("act.trash", actions.TRASH_KEY, False), ("act.forever", actions.FOREVER_KEY, True)):
            remove = menu.addAction(t(text), lambda f=forever: self.trash(nodes, forever=f))
            remove.setShortcut(QKeySequence(key))       # shown only; the pages handle the keys
            remove.setShortcutContext(Qt.WidgetShortcut)
            remove.setShortcutVisibleInContextMenu(True)
            remove.setEnabled(allowed)
        return menu

    def trash(self, nodes: list, forever: bool = False) -> None:
        """Asks, then moves the files to the Bin, or deletes them for good, in the background."""
        nodes = [n for n in outermost(nodes) if n.parent is not None]
        if not nodes or self.trashing or self.running is not None:
            return
        paths = [(node, node.path) for node in nodes]
        blocked = next((node for node, path in paths if trash.is_protected(path)), None)
        if blocked is not None:
            self.toast.show_text(t("forever.failed" if forever else "trash.failed", name=blocked.name,
                                   reason=t("trash.err.protected")))
            return
        size = fmt.size(sum(n.size for n in nodes))
        if len(nodes) == 1:
            text = t("trash.one", name=paths[0][1], size=size, files=fmt.count(nodes[0].files))
        else:
            names = "\n".join(f"• {n.name}" for n in nodes[:6]) + ("\n…" if len(nodes) > 6 else "")
            text = t("trash.many", count=len(nodes), size=size, names=names)
        kind = "forever" if forever else "trash"
        note = t(f"{kind}.note")
        if any("program files" in path.lower() or path.startswith("/Applications/") for _, path in paths):
            note = t("trash.programs") + "\n\n" + note
        if not ask(self, t(f"{kind}.title"), text, t(f"{kind}.confirm"), note):
            return
        self.trashing, self.forever = True, forever
        self.toast.show_text(t(f"{kind}.working"), stay=True)
        remove = trash.delete_forever if forever else trash.move_to_trash

        def work() -> None:
            moved, failed = [], []
            for node, path in paths:
                try:
                    remove(path)
                    moved.append(node)
                except OSError as error:
                    failed.append((node, error))
            self._trashed.emit(moved, failed)

        threading.Thread(target=work, name="trash", daemon=True).start()

    def _on_trashed(self, moved: list, failed: list) -> None:
        self.trashing = False
        kind = "forever" if self.forever else "trash"
        if self.forever:        # a folder with a file in use loses everything else
            moved = moved + [gone for node, _ in failed for gone in vanished(node)]
        size = fmt.size(sum(n.size for n in moved))
        if moved:
            self.map.result.remove(moved)
            self.files.refresh()
            self.suggest.refresh()
            self.refresh_drives()
            self.clean.measured = False     # the Bin has changed
        if not failed:
            self.toast.show_text(t(f"{kind}.done", size=size))
            return
        node, error = failed[0]
        reason = t(f"trash.err.{getattr(error, 'reason', 'failed')}")
        self.toast.show_text(t(f"{kind}.partly", size=size, count=len(failed), reason=reason) if moved
                             else t(f"{kind}.failed", name=node.name, reason=reason))

    def uninstall(self, program: suggest.Program) -> None:
        """Windows: starts the program's own uninstaller. macOS: moves the app to the Bin."""
        if self.trashing or self.running is not None:
            return
        note = t("uninstall.note_mac" if actions.IS_MAC else "uninstall.note")
        text = t("uninstall.text", name=program.name, folder=program.folder)
        if not ask(self, t("uninstall.title"), text, t("act.uninstall"), note):
            return

        def work() -> None:
            try:
                if actions.IS_MAC:
                    trash.move_to_trash(program.folder)
                    result = True
                else:
                    result = suggest.start_uninstaller(program)
            except OSError as error:
                result = error
            self._uninstalled.emit(program, result)

        threading.Thread(target=work, name="uninstall", daemon=True).start()

    def _on_uninstalled(self, program: suggest.Program, result) -> None:
        if result is not True:
            reason = t(f"trash.err.{getattr(result, 'reason', 'failed')}")
            self.toast.show_text(t("uninstall.failed", name=program.name, reason=reason))
            return
        if not actions.IS_MAC:
            self.toast.show_text(t("uninstall.started", name=program.name))
            return
        self.suggest.forget(program)
        node = suggest.find_node(self.scan.root, program.folder) if self.scan and self.running is None else None
        if node is not None and node.parent is not None:
            self.map.result.remove([node])
            self.files.refresh()
        self.clean.measured = False
        self.refresh_drives()
        self.toast.show_text(t("trash.done", size=fmt.size(program.size)))

    # --- window --------------------------------------------------------------------------------------------

    def show_release(self, release) -> None:
        self.banner.show_release(release)

    def paintEvent(self, event) -> None:
        paint_backdrop(QPainter(self), QRectF(self.rect()))

    def closeEvent(self, event) -> None:
        if self.trashing or self.clean.busy:    # let it finish
            self.toast.show_text(t("forever.working" if self.forever else "trash.working") if self.trashing
                                 else t("clean.working"))
            event.ignore()
            return
        if self.running is not None:
            self.running.cancel()
        event.accept()


def vanished(node: Node) -> list[Node]:
    """The highest nodes that are no longer on the disk, e.g. after deleting a folder with one file in use."""
    result, stack = [], [(node, node.path)]
    while stack:
        item, path = stack.pop()
        if not os.path.lexists(long_path(path)):
            result.append(item)
        else:
            stack.extend((child, os.path.join(path, child.name)) for child in item.children or ())
    return result
