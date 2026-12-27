"""The only question window: a clear action on one button and Cancel (the default) on the other."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget

from ..i18n import t


def ask(parent: QWidget, title: str, text: str, action: str, note: str = "") -> bool:
    box = QMessageBox(parent.window())
    box.setWindowTitle(title)
    box.setText(text)
    box.setInformativeText(note)
    yes = box.addButton(action, QMessageBox.DestructiveRole)
    no = box.addButton(t("common.cancel"), QMessageBox.RejectRole)
    box.setDefaultButton(no)
    box.setEscapeButton(no)
    box.exec()
    return box.clickedButton() is yes
