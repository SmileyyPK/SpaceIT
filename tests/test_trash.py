import os
import sys

import pytest

from spaceit.engine import trash

HOME = os.path.expanduser("~")
IS_WIN = sys.platform.startswith("win")


def test_system_places_are_protected():
    places = [HOME, os.path.join(HOME, "Documents"), os.path.dirname(HOME)]
    if IS_WIN:
        root = os.environ["SystemRoot"]
        drive = os.environ["SystemDrive"] + "\\"
        places += [drive, "D:\\", root, os.path.join(root, "System32", "kernel32.dll"), root.upper() + "\\",
                   drive + "pagefile.sys", drive + "$Recycle.Bin", os.environ["ProgramFiles"],
                   os.path.join(HOME, "AppData", "Local"), root + "\\..\\Windows\\Temp"]
    else:
        places += ["/", "/System", "/usr/bin/true", "/Applications", os.path.join(HOME, "Library")]
    for place in places:
        assert trash.is_protected(place), place


def test_ordinary_files_are_not_protected():
    places = [os.path.join(HOME, "Documents", "report.pdf"), os.path.join(HOME, "Downloads", "old"),
              os.path.join(HOME, "Desktop2")]
    places += ["C:\\Games\\Old", "D:\\film.mkv", "C:\\WindowsOld"] if IS_WIN else ["/Applications/Old.app"]
    for place in places:
        assert not trash.is_protected(place), place


def test_missing_file_is_reported():
    with pytest.raises(trash.TrashError) as error:
        trash.move_to_trash(os.path.join(HOME, "no-such-file-spaceit"))
    assert error.value.reason == "missing"


@pytest.mark.skipif(os.environ.get("GITHUB_ACTIONS") != "true", reason="puts a file in the real Bin: only on GitHub")
def test_moving_to_the_real_bin():
    folder = os.path.join(HOME, "spaceit-test-żółw")
    os.makedirs(folder)
    with open(os.path.join(folder, "file.txt"), "w") as out:
        out.write("SpaceIT test")
    before = trash.bin_size() if IS_WIN else None
    trash.move_to_trash(folder)
    assert not os.path.exists(folder)
    if IS_WIN:
        assert trash.bin_size()[1] > before[1]
