"""User settings saved as JSON in paths.config_dir()/settings.json. A missing or broken file gives the defaults."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from . import i18n, paths


def settings_path() -> Path:
    return paths.config_dir() / "settings.json"


@dataclass
class Settings:
    language: str = i18n.DEFAULT_LANGUAGE
    labels: bool = True         # folder names on the treemap
    shading: bool = True        # soft gradients on the treemap tiles

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Settings":
        try:
            data = json.loads(Path(path or settings_path()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        result = cls()
        if not isinstance(data, dict):
            return result
        if data.get("language") in i18n.LANGUAGES:
            result.language = data["language"]
        for name in ("labels", "shading"):
            if isinstance(data.get(name), bool):
                setattr(result, name, data[name])
        return result

    def save(self, path: Optional[Path] = None) -> None:
        path = Path(path or settings_path())
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
            tmp.replace(path)  # atomic: a crash never leaves half a file
        except OSError:
            pass  # an unwritable settings folder must not break the app
