"""Reading a disk or a folder into a tree of nodes.

Several threads list folders at once (os.scandir gives names, sizes and dates in one system call per folder), and
when they finish the sizes are added up from the deepest folders to the root. Nothing is opened or changed.

What is not counted, so the total matches what really takes up the disk:
  * symbolic links and Windows junctions (their target is counted where it really is),
  * files that exist only in the cloud (OneDrive "online-only"): they take no space, so their size is 0,
  * the unused part of compressed and sparse files (virtual disks, some games): only what they take on the disk,
  * on a Mac: further hard links to a file that was already counted.
"""

from __future__ import annotations

import gc
import os
import stat
import sys
import threading
import time
from typing import Iterator, Optional

from .categories import BY_EXTENSION, extension

IS_WIN = sys.platform.startswith("win")
THREADS = 6
TOP_FILES = 300                     # largest files kept per category
CLOUD_ONLY = 0x1000 | 0x400000      # FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
PACKED = 0x200 | 0x800              # FILE_ATTRIBUTE_SPARSE_FILE | FILE_ATTRIBUTE_COMPRESSED
DAY = 86400
BULK_FILES, BULK_SHARE = 10, 0.5     # see Scan._last_use
MAC_SKIP = {"/System/Volumes", "/Volumes", "/dev", "/net", "/home"}  # the same files again, or other disks


class Node:
    """A file (children is None) or a folder. `row` is the position in the parent, as shown in the tree.
    `used`: a folder's day of last use (days since 1970); a file's (day of the last change, day of the last read)."""

    __slots__ = ("name", "parent", "children", "size", "files", "mtime", "row", "denied", "used")

    def __init__(self, name: str, parent: Optional["Node"], is_dir: bool, size: int = 0, mtime: float = 0.0) -> None:
        self.name = name
        self.parent = parent
        self.children: Optional[list[Node]] = [] if is_dir else None
        self.size = size
        self.files = 0 if is_dir else 1
        self.mtime = mtime
        self.row = 0
        self.denied = False
        self.used = 0 if is_dir else (int(mtime // DAY), 0)

    @property
    def is_dir(self) -> bool:
        return self.children is not None

    @property
    def path(self) -> str:
        parts = []
        node: Optional[Node] = self
        while node.parent is not None:
            parts.append(node.name)
            node = node.parent
        return os.path.join(node.name, *reversed(parts))

    def chain(self) -> list["Node"]:
        """From the root down to this node."""
        result, node = [], self
        while node is not None:
            result.append(node)
            node = node.parent
        return result[::-1]

    def walk_files(self) -> Iterator["Node"]:
        stack = [self]
        while stack:
            node = stack.pop()
            if node.children is None:
                yield node
            else:
                stack.extend(node.children)


class Stats:
    """Totals per extension and the largest files of every category."""

    def __init__(self) -> None:
        self.extensions: dict[str, list[int]] = {}      # ext -> [bytes, files]
        self.largest: dict[str, list[Node]] = {}

    def categories(self) -> dict[str, list[int]]:
        result: dict[str, list[int]] = {}
        for ext, (size, count) in self.extensions.items():
            entry = result.setdefault(BY_EXTENSION.get(ext, "other"), [0, 0])
            entry[0] += size
            entry[1] += count
        return result

    def remove(self, *nodes: Node) -> None:
        gone = set()
        for item in (file for node in nodes for file in node.walk_files()):
            gone.add(id(item))
            entry = self.extensions.get(extension(item.name))
            if entry:
                entry[0] -= item.size
                entry[1] -= 1
        for name, files in self.largest.items():
            self.largest[name] = [f for f in files if id(f) not in gone]


def long_path(path: str) -> str:
    """Windows: the \\\\?\\ form, which also works for paths over 260 characters."""
    if IS_WIN and len(path) > 2 and path[1] == ":":
        return "\\\\?\\" + path
    return path


def disk_size(path: str, size: int) -> int:
    """Windows: how much a compressed or sparse file really takes; `size` when the system does not tell."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCompressedFileSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetCompressedFileSizeW.restype = wintypes.DWORD
    high = wintypes.DWORD()
    ctypes.set_last_error(0)
    low = kernel.GetCompressedFileSizeW(path, ctypes.byref(high))
    if low == 0xFFFFFFFF and ctypes.get_last_error():
        return size
    return min(size, (high.value << 32) + low)


class Scan:
    """One scan. run() blocks (call it in a thread); progress() and cancel() are safe from any other thread."""

    def __init__(self, path: str, threads: int = THREADS) -> None:
        self.path = os.path.abspath(path)
        self.root = Node(self.path, None, True)
        self.stats = Stats()
        self.current = self.path
        self.denied = 0
        self.cancelled = False
        self.finishing = False
        self._threads = threads
        self._counts = [[0, 0] for _ in range(threads)]     # files and bytes, one pair per thread
        self._folders: list[Node] = [self.root]             # parents always before their children
        self._stack: list[tuple[Node, str]] = [(self.root, long_path(self.path))]
        self._ready = threading.Condition()
        self._busy = 0
        self._links: set[tuple[int, int]] = set()
        self._days: dict[tuple[int, int], tuple[int, int]] = {}     # equal pairs share one object
        self._error: Optional[BaseException] = None

    def progress(self) -> tuple[int, int]:
        """(files, bytes) so far."""
        return sum(c[0] for c in self._counts), sum(c[1] for c in self._counts)

    def cancel(self) -> None:
        self.cancelled = True
        with self._ready:
            self._ready.notify_all()

    def run(self) -> Optional[Node]:
        """The finished tree, or None when cancelled. An unreadable start folder raises OSError."""
        with os.scandir(long_path(self.path)):
            pass
        collecting = gc.isenabled()
        gc.unfreeze()
        gc.collect()        # the previous tree
        gc.disable()        # millions of new objects and no garbage: collecting would only slow the scan down
        try:
            workers = [threading.Thread(target=self._work, args=(i,), name=f"scan-{i}", daemon=True)
                       for i in range(self._threads)]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join()
            if self._error:
                raise self._error
            if self.cancelled:
                return None
            self.finishing = True
            self._finish()
            return self.root
        finally:
            gc.freeze()
            if collecting:
                gc.enable()

    def _work(self, index: int) -> None:
        counts = self._counts[index]
        try:
            while True:
                with self._ready:
                    while not self._stack and self._busy and not self.cancelled:
                        self._ready.wait()
                    if self.cancelled or not self._stack:
                        self._ready.notify_all()
                        return
                    folder, path = self._stack.pop()
                    self._busy += 1
                found: list[tuple[Node, str]] = []
                try:
                    self._list(folder, path, counts, found)
                finally:
                    with self._ready:
                        self._stack.extend(found)
                        self._busy -= 1
                        if found or not self._busy:
                            self._ready.notify_all()
        except BaseException as error:  # a bug must end the scan, not hang it
            self._error = error
            self.cancel()

    def _list(self, folder: Node, path: str, counts: list[int], found: list[tuple[Node, str]]) -> None:
        self.current = path
        children = folder.children
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink() or (IS_WIN and entry.is_junction()):
                            continue
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue        # deleted in the meantime, or a broken entry
                    if stat.S_ISDIR(info.st_mode):
                        if not IS_WIN and entry.path in MAC_SKIP:
                            continue
                        node = Node(entry.name, folder, True, mtime=info.st_mtime)
                        children.append(node)
                        self._folders.append(node)
                        found.append((node, entry.path))
                        continue
                    size = self._size(info, entry.path)
                    node = Node(entry.name, folder, False, size, info.st_mtime)
                    # A new copy keeps the old date of change, so the day it was created counts too.
                    changed = int(max(info.st_mtime, getattr(info, "st_birthtime", 0)) // DAY)
                    read = int(info.st_atime // DAY)
                    days = (changed, read if read > changed else 0)
                    node.used = self._days.setdefault(days, days)
                    children.append(node)
                    counts[0] += 1
                    counts[1] += size
        except FileNotFoundError:
            pass
        except OSError:
            folder.denied = True

    def _size(self, info: os.stat_result, path: str) -> int:
        if IS_WIN:
            if info.st_file_attributes & CLOUD_ONLY:
                return 0
            return disk_size(path, info.st_size) if info.st_file_attributes & PACKED else info.st_size
        if info.st_nlink > 1:
            key = (info.st_dev, info.st_ino)
            if key in self._links:
                return 0
            self._links.add(key)
        return info.st_blocks * 512

    def _finish(self) -> None:
        extensions = self.stats.extensions
        big: dict[str, list[Node]] = {}
        reads: dict[int, tuple[int, dict[int, int]]] = {}    # id(folder) -> see _last_use
        today = int(time.time() // DAY)
        for folder in reversed(self._folders):
            size = files = 0
            newest = 0.0
            for child in folder.children:
                size += child.size
                files += child.files
                if child.mtime > newest:
                    newest = child.mtime
                if child.children is None:
                    ext = extension(child.name)
                    entry = extensions.get(ext)
                    if entry is None:
                        extensions[ext] = [child.size, 1]
                    else:
                        entry[0] += child.size
                        entry[1] += 1
                    if child.size:
                        big.setdefault(BY_EXTENSION.get(ext, "other"), []).append(child)
            folder.size, folder.files = size, files
            folder.mtime = newest or folder.mtime
            self._last_use(folder, reads, today)
            folder.children.sort(key=_by_size, reverse=True)
            for row, child in enumerate(folder.children):
                child.row = row
            self.denied += folder.denied
        for name, files in big.items():
            files.sort(key=_by_size, reverse=True)
            self.stats.largest[name] = files[:TOP_FILES]

    @staticmethod
    def _last_use(folder: Node, reads: dict[int, tuple[int, dict[int, int]]], today: int) -> None:
        """The newest day a file in the folder was changed or opened.

        When most files of a folder were last read on one day, that was a program going through all of them (an
        antivirus, a backup, thumbnails) and not somebody using the folder, so that day does not count.
        `reads` passes (newest change, {day: files last read then}) of every folder to its parent.
        """
        newest, days = 0, {}
        for child in folder.children:
            if child.children is None:
                changed, read = child.used
                if read:
                    days[read] = days.get(read, 0) + 1
            else:
                changed, inside = reads.pop(id(child))
                for day, count in inside.items():
                    days[day] = days.get(day, 0) + count
            if newest < changed <= today:       # a date in the future is a broken one
                newest = changed
        if folder.files >= BULK_FILES:
            days = {day: count for day, count in days.items() if count < folder.files * BULK_SHARE}
        reads[id(folder)] = newest, days
        folder.used = max([newest, *(day for day in days if day <= today)])


def _by_size(node: Node) -> int:
    return node.size


def detach(node: Node) -> None:
    """Takes a node out of the tree and subtracts it from every folder above."""
    parent = node.parent
    if parent is None:
        return
    del parent.children[node.row]
    for row in range(node.row, len(parent.children)):
        parent.children[row].row = row
    while parent is not None:
        parent.size -= node.size
        parent.files -= node.files
        parent = parent.parent
