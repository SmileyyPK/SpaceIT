"""An invented tree of nodes for tests (no real disk), and small files in pytest's temporary folder."""

import os
import subprocess
import sys

from spaceit.engine.scanner import Node, Scan

MB = 1024 ** 2
TREE = {"Films": {"a.mp4": 700, "b.mkv": 300, "Old": {"c.avi": 50}}, "Photos": {"p.jpg": 5, "q.png": 3},
        "readme.txt": 1}


def make_scan(tree, name="C:\\"):
    """{'folder': {'film.mp4': 700}} -> a finished Scan; sizes in MB."""
    scan = Scan(".")
    scan.root.name = scan.path = name

    def add(folder, items):
        for key, value in items.items():
            is_dir = isinstance(value, dict)
            node = Node(key, folder, is_dir, 0 if is_dir else int(value * MB), 1_700_000_000)
            folder.children.append(node)
            if is_dir:
                scan._folders.append(node)
                add(node, value)

    add(scan.root, tree)
    scan._finish()
    return scan


def find(scan, *names):
    node = scan.root
    for name in names:
        node = next(c for c in node.children if c.name == name)
    return node


def write(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def link(target, place):
    if sys.platform.startswith("win"):      # a junction needs no admin rights
        subprocess.run(["cmd", "/c", "mklink", "/J", str(place), str(target)], check=True, capture_output=True)
    else:
        os.symlink(target, place)
