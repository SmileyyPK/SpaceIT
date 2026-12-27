"""Moving files to the Bin, deleting them for good, and the list of places SpaceIT never touches.

Windows: SHFileOperation with a "nuke warning". When something can't go to the Recycle Bin (it is bigger than the
Bin allows, or the disk has none), Windows asks before deleting it for good instead of doing it silently.
macOS: send2trash.
"""

from __future__ import annotations

import os
import stat
import sys
from functools import lru_cache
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


@lru_cache(maxsize=1)
def _moved_personal() -> tuple[str, ...]:
    """Windows: where Desktop, Documents and so on really are (OneDrive or the user may have moved them)."""
    if not IS_WIN:
        return ()
    import winreg
    names = ("Desktop", "Personal", "My Pictures", "My Music", "My Video", "{374DE290-123F-4565-9164-39C4925E467B}")
    result = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            for name in names:
                try:
                    result.append(os.path.expandvars(winreg.QueryValueEx(key, name)[0]))
                except OSError:
                    continue
    except OSError:
        pass
    return tuple(path for path in result if os.path.isabs(path))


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
    only += _moved_personal()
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


def delete_forever(path: str) -> None:
    """Deletes one file or folder for good, past the Bin.

    Links and junctions inside are removed themselves, never what they point to. What can't be deleted is left and
    reported with TrashError at the end; the rest of the folder is gone by then.
    """
    from .scanner import long_path
    path = os.path.abspath(path)
    if is_protected(path):
        raise TrashError("protected")
    full = long_path(path)
    if not os.path.lexists(full):
        raise TrashError("missing")
    errors: list[OSError] = []
    _delete(full, errors)
    if os.path.lexists(full):
        used = any(isinstance(e, PermissionError) or getattr(e, "winerror", 0) in (32, 33) for e in errors)
        raise TrashError("in_use" if used else "failed", str(errors[0]) if errors else "")


def _delete(path: str, errors: list[OSError]) -> None:
    try:
        link = os.path.islink(path) or (IS_WIN and os.path.isjunction(path))
        folder = not link and stat.S_ISDIR(os.lstat(path).st_mode)
        if folder:
            with os.scandir(path) as entries:
                inside = [entry.path for entry in entries]
            for item in inside:
                _delete(item, errors)
        _remove(path, folder, link)
    except FileNotFoundError:
        pass
    except OSError as error:
        errors.append(error)


def _remove(path: str, folder: bool, link: bool) -> None:
    action = os.rmdir if folder else os.unlink
    try:
        action(path)
    except PermissionError:
        if not IS_WIN or link:
            raise
        os.chmod(path, stat.S_IWRITE)       # a read-only file, e.g. in .git
        action(path)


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
