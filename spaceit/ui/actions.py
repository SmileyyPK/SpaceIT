"""What can be done with a file or folder: open it, show it in the system, copy its path."""

from __future__ import annotations

import subprocess
import sys
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

from ..i18n import t

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")
# Opening these from a disk map would start them, so they are only shown in their folder.
RUNNABLE = (".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".reg", ".lnk",
            ".hta", ".jar", ".command", ".app", ".pkg", ".sh", ".py", ".pyw", ".cpl", ".msc", ".pif", ".url")

# Deleting for good: Shift+Delete like in Explorer, on a Mac Option+Command+Delete like in Finder.
FOREVER_KEY = "Ctrl+Alt+Backspace" if IS_MAC else "Shift+Del"
TRASH_KEY = "Ctrl+Backspace" if IS_MAC else "Del"


def delete_key(event) -> Optional[str]:
    """"trash" or "forever" for the keys that remove the selection, else None. Qt calls the Mac's Command "Control"."""
    held = event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
    if IS_MAC:
        if event.key() in (Qt.Key_Backspace, Qt.Key_Delete):
            if held == Qt.ControlModifier | Qt.AltModifier:
                return "forever"
            if held == Qt.ControlModifier or (event.key() == Qt.Key_Delete and not held):
                return "trash"
        return None
    if event.key() == Qt.Key_Delete:
        return {Qt.NoModifier: "trash", Qt.ShiftModifier: "forever"}.get(held)
    return None


def reveal(path: str) -> None:
    if IS_WIN:
        subprocess.Popen(f'explorer.exe /select,"{path}"')     # Explorer wants exactly this quoting
    elif IS_MAC:
        subprocess.Popen(["open", "-R", path])


def open_path(path: str) -> None:
    if path.lower().endswith(RUNNABLE):
        reveal(path)
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def copy(paths: list[str]) -> None:
    QGuiApplication.clipboard().setText("\n".join(paths))


def reveal_text() -> str:
    return t("act.reveal_mac" if IS_MAC else "act.reveal_win")
