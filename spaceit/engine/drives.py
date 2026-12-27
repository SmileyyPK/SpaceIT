"""Disks of this computer with their free space."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Drive:
    path: str
    name: str
    total: int
    free: int

    @property
    def used(self) -> int:
        return self.total - self.free


def _paths() -> list[tuple[str, str]]:
    if sys.platform.startswith("win"):
        import ctypes
        kernel = ctypes.windll.kernel32
        result = []
        mask = kernel.GetLogicalDrives()
        for number in range(26):
            path = f"{chr(65 + number)}:\\"
            if not mask >> number & 1 or kernel.GetDriveTypeW(path) not in (2, 3):   # removable, fixed
                continue
            name = ctypes.create_unicode_buffer(261)
            kernel.GetVolumeInformationW(path, name, 261, None, None, None, None, 0)
            result.append((path, name.value))
        return result
    result = [("/", "Macintosh HD" if sys.platform == "darwin" else "")]
    if os.path.isdir("/Volumes"):
        result += [(e.path, e.name) for e in os.scandir("/Volumes") if e.is_dir() and not e.is_symlink()]
    return result


def drives() -> list[Drive]:
    result = []
    for path, name in _paths():
        try:
            usage = shutil.disk_usage(path)
        except OSError:     # an empty card reader
            continue
        if usage.total:
            result.append(Drive(path, name, usage.total, usage.free))
    return result
