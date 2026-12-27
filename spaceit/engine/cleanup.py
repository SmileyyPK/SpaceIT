"""Known places with files that programs make again by themselves: temporary files, caches, crash dumps.

These are deleted for good (moving a cache to the Bin would free nothing), so the rules are strict:
  * only the folders listed here, and only what is inside them; the folder itself stays,
  * links and junctions are never followed and never deleted,
  * temporary files only when nothing touched them for a week,
  * a file in use is skipped.
"""

from __future__ import annotations

import glob
import os
import stat
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .scanner import long_path

IS_WIN = sys.platform.startswith("win")
WEEK = 7 * 86400


@dataclass
class Target:
    key: str                        # texts: clean.<key> and clean.<key>_text
    patterns: list[str]
    min_age: float = 0.0            # seconds since the last change
    checked: bool = True            # ticked at first
    folders: list[str] = field(default_factory=list)

    def find(self) -> "Target":
        """Fills `folders` with those that exist. A folder that is itself a link is left alone."""
        found = {os.path.normcase(p): p for pattern in self.patterns for p in glob.glob(pattern)}
        self.folders = [p for p in found.values() if os.path.isdir(p) and not _is_link(p)]
        return self


def _is_link(path: str) -> bool:
    return os.path.islink(path) or (IS_WIN and os.path.isjunction(path))


def targets() -> list[Target]:
    join = os.path.join
    home = os.path.expanduser("~")
    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA") or join(home, "AppData", "Local")
        roaming = os.environ.get("APPDATA") or join(home, "AppData", "Roaming")
        windows = os.environ.get("SystemRoot") or "C:\\Windows"
        chromium = [join(local, *parts, "User Data", "*", cache)
                    for parts in (("Google", "Chrome"), ("Microsoft", "Edge"), ("BraveSoftware", "Brave-Browser"))
                    for cache in ("Cache", "Code Cache", "GPUCache")]
        result = [
            Target("temp", [join(local, "Temp"), join(windows, "Temp")], min_age=WEEK),
            Target("browsers", chromium + [join(local, "Mozilla", "Firefox", "Profiles", "*", "cache2")]),
            Target("shaders", [join(local, "D3DSCache"), join(local, "NVIDIA", "DXCache"),
                               join(local, "NVIDIA", "GLCache"), join(local, "AMD", "DxCache")]),
            Target("chat", [join(roaming, app, cache) for app in ("discord", "Slack")
                            for cache in ("Cache", "Code Cache", "GPUCache")]),
            Target("dumps", [join(local, "CrashDumps"), join(local, "Microsoft", "Windows", "WER", "ReportArchive"),
                             join(local, "Microsoft", "Windows", "WER", "ReportQueue")]),
            Target("dev", [join(local, "pip", "Cache"), join(local, "npm-cache", "_cacache"),
                           join(local, "Yarn", "Cache")], checked=False),
        ]
    else:
        library = join(home, "Library")
        result = [
            Target("temp", [join(library, "Caches")], min_age=WEEK),
            Target("dumps", [join(library, "Logs")], min_age=WEEK),
            Target("dev", [join(library, "Developer", "Xcode", "DerivedData"), join(home, ".npm", "_cacache")],
                   checked=False),
        ]
    return [t for t in (target.find() for target in result) if t.folders]


@dataclass
class Result:
    size: int = 0
    files: int = 0
    skipped: int = 0


def process(target: Target, delete: bool, now: Optional[float] = None,
            stopped: Callable[[], bool] = lambda: False) -> Result:
    """Counts what would be deleted, or (delete=True) deletes it."""
    result = Result()
    limit = (time.time() if now is None else now) - target.min_age
    for folder in target.folders:
        _process_folder(long_path(folder), limit if target.min_age else None, delete, result, stopped)
    return result


def _process_folder(folder: str, limit: Optional[float], delete: bool, result: Result,
                    stopped: Callable[[], bool]) -> None:
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return
    for entry in entries:
        if stopped():
            return
        try:
            if entry.is_symlink() or (IS_WIN and entry.is_junction()):
                continue
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        fresh = limit is not None and max(info.st_mtime, info.st_ctime) > limit
        if stat.S_ISDIR(info.st_mode):
            if entry.name.startswith("_MEI"):   # an unpacked program (SpaceIT too) that may be running now
                continue
            _process_folder(entry.path, limit, delete, result, stopped)
            if delete and not fresh:
                try:
                    os.rmdir(entry.path)        # only when empty
                except OSError:
                    pass
            continue
        if fresh:
            continue
        if delete:
            try:
                os.unlink(entry.path)
            except OSError:
                result.skipped += 1
                continue
        result.size += info.st_size
        result.files += 1
