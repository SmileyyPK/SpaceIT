"""Moving files to the Bin, and the list of places SpaceIT never touches.

Windows: SHFileOperation with a "nuke warning". When something can't go to the Recycle Bin (it is bigger than the
Bin allows, or the disk has none), Windows asks before deleting it for good instead of doing it silently.
macOS: send2trash.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"


class TrashError(OSError):
    """Not moved; `reason` is a key of the translations (trash.err.*)."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path)).rstrip("\\/")


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + os.sep)


PERSONAL = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "Movies")  # not what is inside


def _places() -> tuple[list[str], list[str]]:
    """(folders protected with everything inside, folders protected only themselves)."""
    home = os.path.expanduser("~")
    if IS_WIN:
        env = os.environ.get
        drive = env("SystemDrive", "C:") + "\\"
        whole = [env("SystemRoot", drive + "Windows"), drive + "Recovery", drive + "Boot", drive + "EFI"]
        only = [env("ProgramFiles", drive + "Program Files"), env("ProgramFiles(x86)", drive + "Program Files (x86)"),
                env("ProgramData", drive + "ProgramData"), drive + "Users", home,
                os.path.join(home, "AppData"), os.path.join(home, "AppData", "Local"),
                os.path.join(home, "AppData", "LocalLow"), os.path.join(home, "AppData", "Roaming")]
        only += [os.environ[name] for name in ("OneDrive", "PUBLIC") if os.environ.get(name)]
    else:
        whole = ["/System", "/bin", "/sbin", "/usr", "/etc", "/private/etc", "/dev", "/private/var/db"]
        only = ["/Applications", "/Library", "/Users", "/private", "/var", "/private/var", "/opt", home,
                os.path.join(home, "Library"), os.path.join(home, "Library", "Application Support")]
    only += [os.path.join(home, name) for name in PERSONAL]
    return [_norm(p) for p in whole], [_norm(p) for p in only]


ROOT_FILES = {"pagefile.sys", "hiberfil.sys", "swapfile.sys", "dumpstack.log.tmp", "bootmgr", "$recycle.bin",
              "system volume information", "$winreagent", "documents and settings"}


def is_protected(path: str) -> bool:
    """True for disks, the system, and folders that must stay (or that contain such a place)."""
    full = _norm(path)
    drive, rest = os.path.splitdrive(full)
    if not rest.strip("\\/"):
        return True
    parts = rest.strip("\\/").split(os.sep)
    if IS_WIN and parts[0].lower() in ROOT_FILES:
        return True
    whole, only = _places()
    if any(_inside(full, place) for place in whole):
        return True
    return any(_inside(place, full) for place in whole + only)


def move_to_trash(path: str) -> None:
    """Moves one file or folder to the Bin, or raises TrashError and leaves it where it is."""
    path = os.path.abspath(path)
    if is_protected(path):
        raise TrashError("protected")
    if not os.path.lexists(path):
        raise TrashError("missing")
    if IS_WIN:
        _windows(path)
    else:
        try:
            from send2trash import send2trash
            send2trash(path)
        except Exception as error:  # the library has its own exceptions next to OSError
            raise TrashError("failed", str(error)) from error
    if os.path.lexists(path):
        raise TrashError("failed")


def _windows(path: str) -> None:
    import ctypes
    from ctypes import wintypes

    if len(path) >= 260:
        raise TrashError("long")

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                    ("pTo", ctypes.c_void_p), ("fFlags", wintypes.WORD), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    delete, allow_undo, no_confirmation, no_error_ui, nuke_warning = 0x3, 0x40, 0x10, 0x400, 0x4000
    source = ctypes.create_unicode_buffer(path + "\0")      # a list of paths ends with two zeros
    operation = Operation(None, delete, ctypes.cast(source, ctypes.c_void_p), None,
                          allow_undo | no_confirmation | no_error_ui | nuke_warning, False, None, None)
    function = ctypes.windll.shell32.SHFileOperationW
    function.argtypes = [ctypes.POINTER(Operation)]
    function.restype = ctypes.c_int
    code = function(ctypes.byref(operation))
    if operation.fAnyOperationsAborted or code in (0x4C7, 0x75):    # "No" in the warning from Windows
        raise TrashError("cancelled")
    if code:
        raise TrashError("in_use" if code in (0x20, 0x21, 5, 0x78) else "failed", f"0x{code:X}")


def bin_size() -> Optional[tuple[int, int]]:
    """(bytes, items) in the Bin; None when the system does not tell."""
    if IS_WIN:
        import ctypes
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]

        info = Info(cbSize=ctypes.sizeof(Info))
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)):
            return None
        return info.i64Size, info.i64NumItems
    from .scanner import Scan
    folder = os.path.expanduser("~/.Trash")
    try:
        root = Scan(folder, threads=1).run()
    except OSError:     # macOS: no Full Disk Access
        return None
    return (root.size, len(root.children)) if root else None


def empty_bin() -> bool:
    """Empties the Bin for good. The question is asked by the window."""
    if IS_WIN:
        import ctypes
        silent = 0x1 | 0x2 | 0x4
        return ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, silent) == 0
    import subprocess
    return subprocess.run(["osascript", "-e", 'tell application "Finder" to empty trash'],
                          capture_output=True).returncode == 0
