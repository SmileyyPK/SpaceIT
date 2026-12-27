"""Where SpaceIT keeps its settings.

macOS ~/Library/Application Support/SpaceIT/settings.json, Windows %APPDATA%\\SpaceIT\\settings.json.
Tests override the folder with SPACEIT_CONFIG_DIR.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

CONFIG_ENV = "SPACEIT_CONFIG_DIR"
NAME = "SpaceIT"


def config_dir() -> Path:
    override = os.environ.get(CONFIG_ENV)
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / NAME
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / NAME
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / NAME.lower()
