"""Deleting is tested only on folders that pytest made for the test."""

import os
import time

from spaceit.engine import cleanup
from spaceit.engine.cleanup import WEEK, Target, process

from .helpers import link, write


def target(folder, min_age=0.0):
    return Target("x", [str(folder)], min_age=min_age).find()


def test_measuring_deletes_nothing(tmp_path):
    write(tmp_path / "cache" / "a" / "1.bin", 1000)
    write(tmp_path / "cache" / "2.bin", 500)
    result = process(target(tmp_path / "cache"), delete=False)
    assert (result.size, result.files) == (1500, 2)
    assert (tmp_path / "cache" / "a" / "1.bin").exists()


def test_cleaning_keeps_the_folder_itself_and_its_neighbours(tmp_path):
    write(tmp_path / "cache" / "a" / "1.bin", 1000)
    write(tmp_path / "precious.txt", 10)
    result = process(target(tmp_path / "cache"), delete=True)
    assert result.files == 1 and result.skipped == 0
    assert list((tmp_path / "cache").iterdir()) == []
    assert (tmp_path / "precious.txt").exists()


def test_links_are_neither_followed_nor_deleted(tmp_path):
    write(tmp_path / "private" / "photo.jpg", 100)
    write(tmp_path / "cache" / "1.bin", 100)
    link(tmp_path / "private", tmp_path / "cache" / "link")
    process(target(tmp_path / "cache"), delete=True)
    assert (tmp_path / "private" / "photo.jpg").exists()
    assert (tmp_path / "cache" / "link" / "photo.jpg").exists()
    link(tmp_path / "private", tmp_path / "linked-cache")
    assert target(tmp_path / "linked-cache").folders == []


def test_fresh_temporary_files_stay(tmp_path):
    file = tmp_path / "temp" / "sub" / "old.tmp"
    write(file, 100)
    old = time.time() - 30 * 86400
    os.utime(file, (old, old))
    # an installer may write a file with an old date: when it appeared on the disk matters too
    assert process(target(tmp_path / "temp", WEEK), delete=True).files == 0
    assert process(target(tmp_path / "temp", WEEK), delete=True, now=time.time() + 8 * 86400).files == 1
    assert not file.exists()


def test_running_programs_are_left_alone(tmp_path):
    write(tmp_path / "temp" / "_MEI12345" / "module.dll", 100)
    assert process(target(tmp_path / "temp"), delete=True).files == 0
    assert (tmp_path / "temp" / "_MEI12345" / "module.dll").exists()


def test_a_file_that_cannot_be_deleted_is_skipped(tmp_path, monkeypatch):
    write(tmp_path / "cache" / "used.bin", 100)
    write(tmp_path / "cache" / "free.bin", 100)
    real = os.unlink

    def unlink(path):
        if str(path).endswith("used.bin"):
            raise PermissionError
        real(path)

    monkeypatch.setattr(cleanup.os, "unlink", unlink)
    result = process(target(tmp_path / "cache"), delete=True)
    assert (result.files, result.skipped) == (1, 1)


def test_real_targets_are_deep_inside_known_folders():
    """No target may ever be a disk, the home folder or another short path (this only lists them)."""
    for item in cleanup.targets():
        for folder in item.folders:
            assert len(os.path.normpath(folder).split(os.sep)) >= 3, folder
            assert os.path.normcase(folder) != os.path.normcase(os.path.expanduser("~"))
