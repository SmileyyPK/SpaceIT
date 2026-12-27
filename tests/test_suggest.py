"""Suggestions on invented disks and invented records of the system."""

import os
import sys
import time

import pytest

from spaceit.engine import suggest
from spaceit.engine.scanner import DAY, Scan
from spaceit.engine.suggest import Program

from .helpers import find, make_scan, write

IS_WIN = sys.platform.startswith("win")
NOW = 20_000 * DAY + 100
ROOT = "D:\\" if IS_WIN else "/Volumes/Data"


def scan_of(tree):
    return make_scan(tree, ROOT)


def use(scan, day, *names):
    """Sets the day of last use of a folder and everything above it."""
    for node in find(scan, *names).chain():
        node.used = max(node.used, day)


@pytest.fixture
def disk():
    scan = scan_of({"Old": {"a": 200, "In": {"b": 300}}, "Mixed": {"Fresh": {"c": 500}, "Stale": {"d": 400}},
                    "Small": {"e": 5}, ".tool": {"f": 900}, "Games": {"Racer": {"g": 800}}})
    for node in scan._folders:
        node.used = 19_000
    use(scan, 19_990, "Mixed", "Fresh")
    return scan


def names(nodes):
    return [n.name for n in nodes]


def test_only_whole_unused_folders(disk):
    # "Old" once, without "In"; from "Mixed" only the unused part; nothing small, nothing with a dot in front
    assert names(suggest.folders(disk.root, 180, now=NOW)) == ["Games", "Old", "Stale"]
    assert names(suggest.folders(disk.root, 5, now=NOW)) == ["Mixed", "Games", "Old"]
    assert suggest.folders(disk.root, 1001, now=NOW) == []


def test_folders_of_programs_are_left_out(disk):
    racer = os.path.join(ROOT, "Games", "Racer")
    assert names(suggest.folders(disk.root, 180, [racer], now=NOW)) == ["Old", "Stale"]


def test_old_parts_of_a_program_in_use_are_not_suggested():
    scan = scan_of({"Portable": {"tool.dll": 1, "Cache": {"a": 500}}, "Done": {"old.dll": 1, "Data": {"b": 300}}})
    for node in scan._folders:
        node.used = 19_000
    use(scan, 19_999, "Portable")
    assert names(suggest.folders(scan.root, 180, now=NOW)) == ["Done"]


def test_system_and_program_places_are_left_out():
    home = os.path.expanduser("~")
    drive, rest = os.path.splitdrive(home)
    tree = inner = {}
    for part in rest.strip(os.sep).split(os.sep):
        inner[part] = {}
        inner = inner[part]
    inner["AppData" if IS_WIN else "Library"] = {"Something": {"a": 500}}
    inner["Documents"] = {"Thesis": {"b": 500}, "c": 200}
    if IS_WIN:
        tree["Program Files"] = {"Tool": {"d": 500}}
        tree["Windows"] = {"System32": {"e": 500}}
    scan = make_scan(tree, drive + os.sep)
    for node in scan._folders:
        node.used = 100
    assert names(suggest.folders(scan.root, 180, now=NOW)) == ["Thesis"]


def test_find_node(disk):
    assert suggest.find_node(disk.root, os.path.join(ROOT, "Old", "In")) is find(disk, "Old", "In")
    assert suggest.find_node(disk.root, ROOT) is disk.root
    assert suggest.find_node(disk.root, os.path.join(ROOT, "Ol")) is None
    assert suggest.find_node(disk.root, os.path.expanduser("~")) is None


READ = {}       # file name -> time of the last read; on a real disk the system may read a new file at any moment


def touch(path, days_ago_read, days_ago_changed):
    write(path, 10)
    now = time.time()
    READ[path.name] = now - days_ago_read * DAY
    os.utime(path, (now, now - days_ago_changed * DAY))


@pytest.fixture
def no_birth(monkeypatch):
    """Test files are created and read today; this leaves only the dates given to touch()."""
    from spaceit.engine import scanner
    READ.clear()

    class Info:
        def __init__(self, info, name):
            self._info = info
            self.st_atime = READ.get(name, info.st_atime)

        def __getattr__(self, name):
            if name == "st_birthtime":
                raise AttributeError(name)
            return getattr(self._info, name)

    class Entry:
        def __init__(self, entry):
            self._entry = entry

        def stat(self, **options):
            return Info(self._entry.stat(**options), self._entry.name)

        def __getattr__(self, name):
            return getattr(self._entry, name)

    class Entries:
        def __init__(self, path):
            self._it = os.scandir(path)

        def __enter__(self):
            return (Entry(e) for e in self._it)

        def __exit__(self, *_):
            self._it.close()

    class FakeOs:
        scandir = staticmethod(lambda path: Entries(path))

        def __getattr__(self, name):
            return getattr(os, name)

    monkeypatch.setattr(scanner, "os", FakeOs())


def ago(node):
    return int(time.time() // DAY) - node.used


def test_last_use_is_the_newest_change_or_opening(tmp_path, no_birth):
    touch(tmp_path / "a" / "1.txt", 300, 400)
    touch(tmp_path / "a" / "in" / "2.txt", 40, 400)
    touch(tmp_path / "b" / "3.txt", 500, 200)
    scan = Scan(str(tmp_path))
    scan.run()
    assert abs(ago(find(scan, "a")) - 40) <= 1 and abs(ago(find(scan, "b")) - 200) <= 1


def test_reading_everything_at_once_is_not_use(tmp_path, no_birth):
    for number in range(20):        # an antivirus went through all of them 12 days ago
        touch(tmp_path / "films" / str(number % 5) / f"{number}.mp4", 12, 400)
    scan = Scan(str(tmp_path))
    scan.run()
    assert abs(ago(find(scan, "films")) - 400) <= 1
    touch(tmp_path / "films" / "0" / "0.mp4", 5, 400)       # and one was watched later
    scan = Scan(str(tmp_path))
    scan.run()
    assert abs(ago(find(scan, "films")) - 5) <= 1


def test_a_fresh_copy_of_old_files_is_not_unused(tmp_path):
    touch(tmp_path / "copied" / "a.txt", 900, 900)
    scan = Scan(str(tmp_path))
    scan.run()
    assert ago(find(scan, "copied")) <= 1


# --- programs ----------------------------------------------------------------------------------------------------

@pytest.mark.skipif(not IS_WIN, reason="Windows paths")
def test_last_start():
    program = Program("Racer 2.1 (64-bit)", "C:\\Games\\Racer")
    start = suggest.last_start
    assert start(program, [("c:\\games\\racer\\bin\\Racer.exe", 50.0), ("C:\\Games\\Racer2\\x.exe", 90.0)]) == 50
    assert start(program, [("C:\\Games\\Racer\\unins000.exe", 90.0)]) == 0      # uninstalling is not using
    assert start(program, [("C:\\Menu\\Racer.lnk", 70.0)]) == 0                 # a similar name alone is not enough
    assert start(program, [("C:\\Games\\Racer\\r.exe", 50.0), ("C:\\Menu\\Racer.lnk", 70.0)]) == 70


@pytest.mark.skipif(not IS_WIN, reason="Windows registry")
def test_registry_entries(tmp_path):
    good = {"key": "Racer", "DisplayName": "Racer", "UninstallString": "x.exe", "InstallLocation": f'"{tmp_path}"'}
    assert suggest.from_registry(good).folder == str(tmp_path)
    icon = {**good, "InstallLocation": "", "DisplayIcon": f"{tmp_path}\\racer.exe,0"}
    assert suggest.from_registry(icon).folder == str(tmp_path)
    for change in ({"SystemComponent": 1}, {"ParentKeyName": "Office"}, {"UninstallString": ""}, {"DisplayName": ""},
                   {"InstallLocation": "C:\\"}, {"InstallLocation": os.environ["ProgramFiles"]},
                   {"InstallLocation": os.environ["SystemRoot"] + "\\System32"}, {"key": "Steam App 730"}):
        assert suggest.from_registry({**good, **change}) is None, change


def test_uninstall_commands():
    split = suggest.split_command
    assert split('"C:\\Program Files\\A b\\unins000.exe" /x') == ("C:\\Program Files\\A b\\unins000.exe", "/x")
    assert split("C:\\Program Files\\A b\\un.exe --remove") == ("C:\\Program Files\\A b\\un.exe", "--remove")
    assert split("MsiExec.exe /I{12-AB}") == ("MsiExec.exe", "/X{12-AB}")


def test_steam_games(tmp_path):
    apps = tmp_path / "steamapps"
    (apps / "common" / "Racer").mkdir(parents=True)
    text = '"AppState"\n{\n\t"appid"\t\t"%d"\n\t"name"\t\t"%s"\n\t"installdir"\t\t"%s"\n\t"LastPlayed"\t\t"%d"\n' \
           '\t"SizeOnDisk"\t\t"1000"\n}\n'
    (apps / "appmanifest_10.acf").write_text(text % (10, "Racer", "Racer", 123456))
    (apps / "appmanifest_11.acf").write_text(text % (11, "Gone", "Gone", 5))
    (apps / "appmanifest_12.acf").write_text("broken")
    games = suggest.steam_games(str(tmp_path))
    assert [(g.name, g.used, g.size, g.uninstall) for g in games] == [("Racer", 123456, 1000, "steam://uninstall/10")]


def test_mac_dates():
    assert suggest.mac_dates("2026-01-01 00:00:00 +0000\0(null)") == [1767225600.0, 0.0]


def test_reading_this_computer_changes_nothing_and_works():
    result = suggest.programs()
    assert all(p.used or p.running for p in result.found) and result.unknown >= 0
