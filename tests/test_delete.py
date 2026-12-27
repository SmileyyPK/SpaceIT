"""Deleting for good, only inside pytest's temporary folder."""

import os
import stat
import sys

import pytest

from spaceit.engine import trash
from spaceit.engine.scanner import long_path

from .helpers import link, write

IS_WIN = sys.platform.startswith("win")


def test_deletes_a_folder_with_everything_inside(tmp_path):
    write(tmp_path / "old" / "deep" / "er" / "żółw.bin", 100)
    write(tmp_path / "stays.bin", 100)
    locked = tmp_path / "old" / "read-only.txt"
    write(locked, 5)
    os.chmod(locked, stat.S_IREAD)
    trash.delete_forever(str(tmp_path / "old"))
    assert os.listdir(tmp_path) == ["stays.bin"]


def test_deletes_one_file(tmp_path):
    write(tmp_path / "a.bin", 10)
    write(tmp_path / "b.bin", 10)
    trash.delete_forever(str(tmp_path / "a.bin"))
    assert os.listdir(tmp_path) == ["b.bin"]


def test_what_a_link_points_to_stays(tmp_path):
    write(tmp_path / "precious" / "photo.jpg", 100)
    write(tmp_path / "old" / "a.bin", 100)
    link(tmp_path / "precious", tmp_path / "old" / "link")
    trash.delete_forever(str(tmp_path / "old"))
    assert not (tmp_path / "old").exists()
    assert (tmp_path / "precious" / "photo.jpg").stat().st_size == 100
    link(tmp_path / "precious", tmp_path / "direct")
    trash.delete_forever(str(tmp_path / "direct"))
    assert not os.path.lexists(tmp_path / "direct") and (tmp_path / "precious" / "photo.jpg").exists()


def test_protected_places_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(trash, "_delete", lambda *a: pytest.fail("must not be reached"))
    home = os.path.expanduser("~")
    for place in (home, os.path.join(home, "Documents"), os.path.dirname(home), os.path.abspath(os.sep)):
        with pytest.raises(trash.TrashError) as error:
            trash.delete_forever(place)
        assert error.value.reason == "protected"


def test_missing(tmp_path):
    with pytest.raises(trash.TrashError) as error:
        trash.delete_forever(str(tmp_path / "nothing"))
    assert error.value.reason == "missing"


@pytest.mark.skipif(not IS_WIN, reason="Windows: an open file can't be deleted")
def test_file_in_use_is_left_and_reported(tmp_path):
    write(tmp_path / "game" / "free.bin", 10)
    write(tmp_path / "game" / "used.bin", 10)
    with open(tmp_path / "game" / "used.bin", "rb"):
        with pytest.raises(trash.TrashError) as error:
            trash.delete_forever(str(tmp_path / "game"))
    assert error.value.reason == "in_use"
    assert os.listdir(tmp_path / "game") == ["used.bin"]


@pytest.mark.skipif(not IS_WIN, reason="Windows: paths over 260 characters")
def test_long_paths(tmp_path):
    deep = long_path(str(tmp_path / "long"))
    for _ in range(6):
        deep = os.path.join(deep, "x" * 60)
    os.makedirs(deep)
    with open(os.path.join(deep, "a.bin"), "wb") as out:
        out.write(b"x")
    trash.delete_forever(str(tmp_path / "long"))
    assert not (tmp_path / "long").exists()


@pytest.mark.skipif(not IS_WIN, reason="Windows: Documents can be moved, e.g. to OneDrive")
def test_moved_personal_folders_are_protected(monkeypatch):
    monkeypatch.setattr(trash, "_moved_personal", lambda: ("D:\\Cloud\\Documents",))
    assert trash.is_protected("D:\\Cloud\\Documents") and trash.is_protected("D:\\Cloud")
    assert not trash.is_protected("D:\\Cloud\\Documents\\old")
