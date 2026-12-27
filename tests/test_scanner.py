import os
import subprocess
import sys

import pytest

from spaceit.engine.scanner import Scan, detach

from .helpers import MB, TREE, find, link, make_scan, write

IS_WIN = sys.platform.startswith("win")


def test_sizes_counts_and_order(tmp_path):
    write(tmp_path / "a" / "big.mp4", 300_000)
    write(tmp_path / "a" / "deep" / "er" / "x.jpg", 50_000)
    write(tmp_path / "small.txt", 10_000)
    (tmp_path / "empty").mkdir()
    scan = Scan(str(tmp_path))
    root = scan.run()
    assert root.files == 3 and scan.progress()[0] == 3
    assert root.size == sum(c.size for c in root.children)
    assert root.size >= 360_000
    if IS_WIN:
        assert root.size == 360_000
    assert [c.name for c in root.children][:2] == ["a", "small.txt"]
    assert [c.row for c in root.children] == [0, 1, 2]
    assert find(scan, "a", "deep", "er", "x.jpg").path == str(tmp_path / "a" / "deep" / "er" / "x.jpg")
    assert scan.stats.categories()["video"][1] == 1


def test_links_are_not_followed(tmp_path):
    write(tmp_path / "outside" / "film.mp4", 100_000)
    write(tmp_path / "scan" / "file.txt", 5_000)
    link(tmp_path / "outside", tmp_path / "scan" / "link")
    root = Scan(str(tmp_path / "scan")).run()
    assert [c.name for c in root.children] == ["file.txt"]


def test_many_folders_with_every_thread_count(tmp_path):
    for number in range(150):
        write(tmp_path / str(number % 10) / str(number) / "f.bin", 1000)
    assert {Scan(str(tmp_path), threads=n).run().files for n in (1, 2, 6)} == {150}


def test_long_paths(tmp_path):
    folder = str(tmp_path)
    prefix = "\\\\?\\" if IS_WIN else ""
    for _ in range(8):
        folder = os.path.join(folder, "n" * 40)
    os.makedirs(prefix + folder)
    with open(prefix + os.path.join(folder, "f.txt"), "wb") as out:
        out.write(b"x" * 9000)
    assert Scan(str(tmp_path)).run().files == 1


def test_cancel_and_missing_folder(tmp_path):
    scan = Scan(str(tmp_path))
    scan.cancel()
    assert scan.run() is None
    with pytest.raises(OSError):
        Scan(str(tmp_path / "nothing")).run()


@pytest.mark.skipif(IS_WIN, reason="Mac: hard links share their blocks")
def test_hard_links_count_once(tmp_path):
    write(tmp_path / "a.bin", 100_000)
    os.link(tmp_path / "a.bin", tmp_path / "b.bin")
    root = Scan(str(tmp_path)).run()
    assert root.files == 2
    assert sorted(c.size > 0 for c in root.children) == [False, True]


@pytest.mark.skipif(not IS_WIN, reason="Windows: sparse files")
def test_sparse_file_counts_what_it_takes(tmp_path):
    path = tmp_path / "disk.vhdx"
    path.touch()
    subprocess.run(["fsutil", "sparse", "setflag", str(path)], check=True, capture_output=True)
    with open(path, "r+b") as out:
        out.seek(200 * MB - 1)      # truncate() would write 200 MB of zeros
        out.write(b"x")
    assert path.stat().st_size == 200 * MB
    assert Scan(str(tmp_path)).run().size < MB


def test_detach_updates_every_folder_above():
    scan = make_scan(TREE)
    old = find(scan, "Films", "Old")
    scan.stats.remove(old)
    detach(old)
    assert find(scan, "Films").size == 1000 * MB
    assert scan.root.size == 1009 * MB and scan.root.files == 5
    assert [c.row for c in find(scan, "Films").children] == [0, 1]
    assert scan.stats.extensions["avi"] == [0, 0]
    assert "c.avi" not in [n.name for n in scan.stats.largest["video"]]
