"""Settings: language, the look of the map and updates."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import __version__, i18n, theme
from ..i18n import t
from ..settings import Settings
from .base import GlassPanel, Segmented, Toggle, button, label


class SettingRow(QWidget):
    def __init__(self, title: str, text: str, control: QWidget, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 10)
        column = QVBoxLayout()
        column.setSpacing(2)
        column.addWidget(label(title, 14, theme.TEXT, QFont.DemiBold))
        column.addWidget(label(text, 12, theme.MUTED, wrap=True))
        layout.addLayout(column, 1)
        layout.addSpacing(20)
        layout.addWidget(control, 0, Qt.AlignVCenter)


class SettingsPage(QWidget):
    language_changed = Signal(str)
    map_changed = Signal()
    check_updates = Signal()

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        root.addWidget(label(t("settings.title"), 26, theme.TEXT, QFont.Bold))
        root.addWidget(label(t("settings.subtitle"), 13, theme.MUTED))
        self.panel = GlassPanel(radius=18)
        rows = QVBoxLayout(self.panel)
        rows.setContentsMargins(20, 8, 20, 8)
        rows.setSpacing(0)
        language = Segmented(list(i18n.LANGUAGES.items()), settings.language)
        language.changed.connect(self.language_changed.emit)
        rows.addWidget(SettingRow(t("settings.language"), t("settings.language_text"), language))
        rows.addWidget(self._toggle("labels", t("settings.labels"), t("settings.labels_text")))
        rows.addWidget(self._toggle("shading", t("settings.shading"), t("settings.shading_text")))
        root.addWidget(self.panel)
        about = GlassPanel(radius=18)
        row = QHBoxLayout(about)
        row.setContentsMargins(20, 14, 20, 14)
        column = QVBoxLayout()
        column.addWidget(label(f"SpaceIT {__version__}", 14, theme.TEXT, QFont.DemiBold))
        self.update_status = label(t("settings.about"), 12, theme.MUTED, wrap=True)
        column.addWidget(self.update_status)
        row.addLayout(column, 1)
        row.addWidget(button(t("settings.check_updates"), self.check_updates.emit, primary=False, height=32))
        root.addWidget(about)
        root.addStretch(1)

    def _toggle(self, name: str, title: str, text: str) -> SettingRow:
        toggle = Toggle(getattr(self.settings, name))
        toggle.setAccessibleName(title)
        toggle.toggled.connect(lambda on: self._set(name, on))
        return SettingRow(title, text, toggle)

    def _set(self, name: str, value: bool) -> None:
        setattr(self.settings, name, value)
        self.settings.save()
        self.map_changed.emit()

    def highlight(self) -> None:
        """Called for `--settings`: briefly outline the settings panel in red."""
        self.panel.set_glow(theme.RED)
        QTimer.singleShot(1600, self, lambda: self.panel.set_glow(None))
