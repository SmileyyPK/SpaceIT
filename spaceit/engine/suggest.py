"""What may be worth removing: programs not started and folders not used for a long time. Nothing is changed here.

Programs. Only a recorded start counts, because the dates of program files change without anybody using them:
  * Windows keeps the last start of programs opened from the desktop, Start or Explorer (UserAssist in the registry),
  * Steam keeps the last time each game was played,
  * macOS keeps the last use of every app (Spotlight).
A program without such a record is not suggested, and neither is one that is running now.

Folders come from the scan (Scan._last_use), without the places that belong to the system and to programs.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from . import trash
from .scanner import DAY, Node, long_path

IS_WIN = sys.platform.startswith("win")
MIN_FOLDER = 50 * 1024 ** 2
UNINSTALLERS = re.compile(r"^(unins|uninst|setup|install|update\.exe)", re.I)


@dataclass
class Program:
    name: str
    folder: str                 # where it is installed; on a Mac the .app itself
    used: float = 0.0           # time of the last start, 0: not known
    size: int = 0               # 0: not counted yet (the registry often has a wrong one)
    uninstall: str = ""         # Windows: the command, or a steam:// address
    running: bool = False


@dataclass
class Programs:
    found: list[Program]        # with a known last start
    unknown: int = 0            # how many have no record
    places: list[str] = field(default_factory=list)     # folders of every installed program, also without a record


def programs() -> Programs:
    every = _windows() if IS_WIN else _mac() if sys.platform == "darwin" else []
    own = _key(sys.executable)
    places = [p.folder for p in every]
    every = [p for p in every if not _within(own, _key(p.folder))]
    return Programs([p for p in every if p.used or p.running],
                    sum(not p.used and not p.running for p in every), places)


def _key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path)) if path else ""


def _within(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def folder_size(path: str, stopped: Callable[[], bool] = lambda: False) -> int:
    """For programs outside the scan. Links are not followed."""
    total, stack = 0, [long_path(path)]
    while stack and not stopped():
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    if entry.is_symlink() or (IS_WIN and entry.is_junction()):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(entry.path)
                    else:
                        total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return total


# --- folders -----------------------------------------------------------------------------------------------------

def _program_places() -> list[str]:
    """Places whose folders belong to programs: removing one by hand would break something."""
    home = os.path.expanduser("~")
    if IS_WIN:
        env = os.environ.get
        places = [env("ProgramFiles"), env("ProgramFiles(x86)"), env("ProgramData"), os.path.join(home, "AppData")]
    else:
        places = ["/Applications", "/Library", "/opt", "/private", "/var", os.path.join(home, "Library"),
                  os.path.join(home, "Applications")]
    return [_key(p) for p in places if p]


def find_node(root: Node, path: str) -> Optional[Node]:
    """The scanned node of a path, or None when it is outside the scan."""
    start, full = _key(root.path), _key(path)
    if not full or not _within(full, start):
        return None
    node = root
    for part in full[len(start):].strip("\\/").split(os.sep):
        if part:
            node = next((c for c in node.children or () if os.path.normcase(c.name) == part), None)
            if node is None:
                return None
    return node


def folders(root: Node, days: int, installed: Iterable[str] = (), minimum: int = MIN_FOLDER,
            now: Optional[float] = None) -> list[Node]:
    """The highest folders where nothing was changed or opened for `days` days, the biggest first.

    `installed`: folders of programs. A folder that holds program files (a portable program, a game) is suggested
    as a whole or not at all: an old part of something in use may still be needed.
    """
    limit = int((time.time() if now is None else now) // DAY) - days
    skip = _program_places()
    taken = [_key(folder) for folder in installed if folder]
    found: list[Node] = []

    def holds_program(node: Node) -> bool:
        return node.name.lower().endswith(".app") or any(c.children is None and c.name.lower().endswith(".dll")
                                                         for c in node.children)

    def visit(node: Node, path: str) -> None:
        for child in node.children:
            if child.children is None or child.size < minimum:
                continue
            place = os.path.join(path, child.name)
            key = _key(place)
            # Folders with a dot in front (.cargo, .vscode) and Steam libraries are kept by programs, too.
            if child.name.startswith(".") or child.name.lower() in ("steamapps", "windowsapps") or key in skip \
                    or any(_within(key, folder) for folder in taken):
                continue
            around = any(_within(folder, key) for folder in taken + skip)
            protected = trash.is_protected(place)
            if child.used and child.used <= limit and not child.denied and not around and not protected:
                found.append(child)
            elif around or protected or not holds_program(child):
                visit(child, place)

    start = _key(root.path)
    if not any(_within(start, place) for place in skip):
        visit(root, root.path)
    return sorted(found, key=lambda n: n.size, reverse=True)


# --- Windows -----------------------------------------------------------------------------------------------------

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
USER_ASSIST = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
KNOWN = {   # folder ids used in UserAssist
    "{6D809377-6AF0-444B-8957-A3773F02200E}": "ProgramW6432",
    "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": "ProgramFiles(x86)",
}


def _windows() -> list[Program]:
    result, starts, running = [], user_assist(), _running()
    for entry in _registry():
        program = from_registry(entry)
        if program is not None:
            program.used = last_start(program, starts)
            result.append(program)
    result += _steam()
    for program in result:
        folder = _key(program.folder)
        program.running = any(_within(path, folder) for path in running)
    return list({(p.name.lower(), _key(p.folder)): p for p in result}.values())


def _registry() -> list[dict]:
    import winreg
    result = []
    for hive, view in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
                       (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY), (winreg.HKEY_CURRENT_USER, 0)):
        try:
            root = winreg.OpenKey(hive, UNINSTALL, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for number in range(winreg.QueryInfoKey(root)[0]):
                try:
                    name = winreg.EnumKey(root, number)
                    with winreg.OpenKey(root, name) as key:
                        values = [winreg.EnumValue(key, i)[:2] for i in range(winreg.QueryInfoKey(key)[1])]
                except OSError:
                    continue
                result.append({"key": name, **dict(values)})
    return result


def from_registry(entry: dict) -> Optional[Program]:
    """None for parts of Windows, updates, Steam games (read from Steam) and entries without a usable folder."""
    name, command = str(entry.get("DisplayName") or "").strip(), str(entry.get("UninstallString") or "").strip()
    if not name or not command or entry.get("SystemComponent") == 1 or entry.get("ParentKeyName") \
            or entry["key"].startswith("Steam App "):
        return None
    folder = os.path.expandvars(str(entry.get("InstallLocation") or "")).strip(' "')
    if not folder:
        icon = os.path.expandvars(str(entry.get("DisplayIcon") or "")).rsplit(",", 1)[0].strip(' "')
        folder = os.path.dirname(icon)
    # A disk, "Program Files" or a system folder says nothing about this one program.
    if not os.path.isabs(folder) or trash.is_protected(folder) or not os.path.isdir(folder) \
            or _within(_key(folder), _key(os.path.join(os.environ.get("ProgramData", "C:\\ProgramData"),
                                                       "Package Cache"))):
        return None
    return Program(name, os.path.normpath(folder), uninstall=command)


def user_assist() -> list[tuple[str, float]]:
    """(path or name of what was started, time of the last start)."""
    import codecs
    import struct
    import winreg
    result = []
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, USER_ASSIST)
    except OSError:
        return result
    with root:
        for number in range(winreg.QueryInfoKey(root)[0]):
            try:
                with winreg.OpenKey(root, winreg.EnumKey(root, number) + r"\Count") as key:
                    values = [winreg.EnumValue(key, i)[:2] for i in range(winreg.QueryInfoKey(key)[1])]
            except OSError:
                continue
            for name, data in values:
                if not isinstance(data, bytes) or len(data) < 68:
                    continue
                stamp = struct.unpack_from("<Q", data, 60)[0]
                if stamp:
                    name = codecs.decode(name, "rot13")
                    for guid, variable in KNOWN.items():
                        if name.upper().startswith(guid):
                            name = os.environ.get(variable, "") + name[len(guid):]
                    result.append((name, stamp / 1e7 - 11644473600))
    return result


def _plain(text: str) -> str:
    text = re.sub(r"\(.*?\)|\b\d+(\.\d+)+\b|\bversion\b", "", text.lower())
    return re.sub(r"[^\w]", "", text)


def last_start(program: Program, starts: list[tuple[str, float]]) -> float:
    """The last start of any program file inside the folder. A shortcut or an app id that looks like this program
    can only make the date newer: a similar name alone is not enough to call a program unused."""
    folder, name = _key(program.folder), _plain(program.name)
    sure = similar = 0.0
    for started, when in starts:
        if os.path.isabs(started) and not started.lower().endswith(".lnk"):
            if _within(_key(started), folder) and not UNINSTALLERS.match(os.path.basename(started)):
                sure = max(sure, when)
            continue
        short = os.path.splitext(os.path.basename(started))[0] if started.lower().endswith(".lnk") \
            else re.split(r"[.!]", started)[-1]
        short = _plain(short)
        if len(short) >= 3 and (short in name or name and name in short):
            similar = max(similar, when)
    return max(sure, similar) if sure else 0.0


def _steam() -> list[Program]:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            home = os.path.normpath(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return []
    libraries = {_key(home): home}
    try:
        with open(os.path.join(home, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as file:
            for path in re.findall(r'"path"\s+"([^"]+)"', file.read()):
                path = os.path.normpath(path.replace("\\\\", "\\"))
                libraries[_key(path)] = path
    except OSError:
        pass
    return [game for library in libraries.values() for game in steam_games(library)]


def steam_games(library: str) -> list[Program]:
    apps = os.path.join(library, "steamapps")
    result = []
    try:
        names = [n for n in os.listdir(apps) if n.startswith("appmanifest_") and n.endswith(".acf")]
    except OSError:
        return result
    for name in names:
        try:
            with open(os.path.join(apps, name), encoding="utf-8", errors="replace") as file:
                values = dict(re.findall(r'^\s*"(\w+)"\s+"([^"]*)"', file.read(), re.M))
            app, played = int(values["appid"]), int(values.get("LastPlayed") or 0)
            folder = os.path.join(apps, "common", values["installdir"])
            size = int(values.get("SizeOnDisk") or 0)
        except (OSError, KeyError, ValueError):
            continue
        if app != 228980 and os.path.isdir(folder):     # 228980: files shared by the games
            result.append(Program(values.get("name") or values["installdir"], folder, played, size,
                                  f"steam://uninstall/{app}"))
    return result


def _running() -> set[str]:
    """Paths of the programs running now."""
    import ctypes
    from ctypes import wintypes
    kernel, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                  ctypes.POINTER(wintypes.DWORD)]
    ids, needed = (wintypes.DWORD * 8192)(), wintypes.DWORD()
    if not psapi.EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(needed)):
        return set()
    result = set()
    for pid in ids[:needed.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = kernel.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            continue
        text, length = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if kernel.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(length)):
            result.add(_key(text.value))
        kernel.CloseHandle(handle)
    return result


def split_command(command: str) -> tuple[str, str]:
    """An uninstall command from the registry -> (program, arguments). Paths with spaces often have no quotes."""
    command = os.path.expandvars(command.strip())
    match = re.match(r'"([^"]+)"\s*(.*)$', command) or re.match(r"(.+?\.(?:exe|cmd|bat|com))(?=\s|$)\s*(.*)$", command, re.I)
    if match is None:
        first, _, rest = command.partition(" ")
        return first, rest
    program, arguments = match.groups()
    if os.path.basename(program).lower() in ("msiexec.exe", "msiexec"):
        arguments = re.sub(r"/I(?=\s*\{)", "/X", arguments, flags=re.I)     # /I would open "change or repair"
    return program, arguments


def start_uninstaller(program: Program) -> bool:
    """Windows: opens the program's own uninstaller, which asks what it needs. False when it could not start."""
    import ctypes
    from ctypes import wintypes
    if program.uninstall.startswith("steam://"):
        file, arguments = program.uninstall, ""
    else:
        file, arguments = split_command(program.uninstall)
        if os.path.isabs(file) and not os.path.isfile(file):
            return False
    execute = ctypes.windll.shell32.ShellExecuteW
    execute.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                        ctypes.c_int]
    execute.restype = ctypes.c_ssize_t
    return execute(None, None, file, arguments or None, None, 1) > 32


# --- macOS -------------------------------------------------------------------------------------------------------

def _mac() -> list[Program]:
    apps = []
    for place in ("/Applications", os.path.expanduser("~/Applications")):
        try:
            entries = list(os.scandir(place))
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink() or not entry.is_dir():
                continue
            if entry.name.endswith(".app"):
                apps.append(entry.path)
            else:       # a folder of apps, e.g. "Adobe Photoshop 2026"
                try:
                    apps += [e.path for e in os.scandir(entry.path) if e.name.endswith(".app") and not e.is_symlink()]
                except OSError:
                    continue
    apps = [a for a in apps if os.path.basename(a) != "Safari.app"]     # a part of the system
    if not apps:
        return []
    try:
        out = subprocess.run(["mdls", "-name", "kMDItemLastUsedDate", "-raw", *apps], capture_output=True,
                             text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [Program(os.path.basename(app)[:-4], app, used) for app, used in zip(apps, mac_dates(out))]


def mac_dates(text: str) -> list[float]:
    """mdls -raw: '2026-12-01 10:00:00 +0000' or '(null)', separated by zeros."""
    import calendar
    result = []
    for part in text.split("\0"):
        try:
            result.append(float(calendar.timegm(time.strptime(part.strip()[:19], "%Y-%m-%d %H:%M:%S"))))
        except ValueError:
            result.append(0.0)
    return result
