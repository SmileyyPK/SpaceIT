"""The whole window without a screen, on an invented disk. Nothing real is moved or deleted."""

import time

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from spaceit import i18n
from spaceit.app import ICON
from spaceit.engine import trash, treemap
from spaceit.engine.cleanup import Target
from spaceit.engine.drives import Drive
from spaceit.engine.trash import TrashError
from spaceit.settings import Settings
from spaceit.ui import clean_page
from spaceit.ui import window as window_module
from spaceit.ui.window import MainWindow

from .helpers import MB, TREE, find, make_scan, write


def wait(app, condition, seconds=10):
    end = time.time() + seconds
    while not condition():
        assert time.time() < end, "timed out"
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture
def window(qapp, monkeypatch):
    def forbidden(*_):
        raise AssertionError("the real Bin must not be touched")

    monkeypatch.setattr(trash, "bin_size", lambda: (5 * MB, 2))
    monkeypatch.setattr(trash, "empty_bin", forbidden)
    monkeypatch.setattr(trash, "move_to_trash", forbidden)
    result = MainWindow(Settings(), ICON, find_drives=lambda: [Drive("C:\\", "Test", 1000 * MB, 100 * MB)])
    result.clean._find = lambda: []
    result.show()
    qapp.processEvents()
    yield result
    result.trashing = result.clean.busy = False
    result.close()


@pytest.fixture
def loaded(window, qapp):
    window.scan = make_scan(TREE)
    window._show_result()
    wait(qapp, lambda: window.map.result.map.top is not None and not window.map.result.map._timer.isActive())
    return window


def test_scanning_a_folder(window, qapp, tmp_path):
    write(tmp_path / "a" / "film.mp4", 200_000)
    window.start_scan(str(tmp_path))
    assert window.map.currentWidget() is window.map.scanning
    wait(qapp, lambda: window.scan is not None)
    assert window.map.currentWidget() is window.map.result
    assert window.files.model.rowCount() == 1
    first = window.scan
    window.rescan()
    wait(qapp, lambda: window.scan is not first)


def test_unreadable_folder_and_cancel(window, qapp, tmp_path):
    window.start_scan(str(tmp_path / "nothing"))
    wait(qapp, lambda: window.running is None)
    assert window.map.currentWidget() is window.map.start and window.map.start.error.text()
    window.start_scan(str(tmp_path))
    window.cancel_scan()
    for _ in range(20):
        qapp.processEvents()
    assert window.scan is None and window.map.currentWidget() is window.map.start


def test_map_and_tree_select_together(loaded):
    result = loaded.map.result
    film = find(loaded.scan, "Films", "a.mp4")
    tile = treemap.tile_of(result.map.top, film)
    point = QPointF(tile.x + tile.w / 2, tile.y + tile.h / 2).toPoint()
    QTest.mouseClick(result.map, Qt.LeftButton, Qt.NoModifier, point)
    assert result.tree.nodes() == [film]
    QTest.mouseDClick(result.map, Qt.LeftButton, Qt.NoModifier, point)
    assert result.map.root is find(loaded.scan, "Films")
    result.zoom_out()
    assert result.map.root is loaded.scan.root


def test_sorting_keeps_the_tree_consistent(loaded):
    result = loaded.map.result
    film = find(loaded.scan, "Films", "b.mkv")
    result.show_in_tree(film)
    for column, order in ((0, Qt.AscendingOrder), (3, Qt.DescendingOrder), (0, Qt.DescendingOrder)):
        result.tree.sortByColumn(column, order)
        assert result.tree.nodes() == [film]
        for node in film.chain()[1:]:
            assert node.parent.children[node.row] is node
    names = [result.model.index(row, 0).data() for row in range(result.model.rowCount())]
    assert names == ["readme.txt", "Photos", "Films"]


def test_moving_to_the_bin(loaded, qapp, monkeypatch):
    moved = []
    monkeypatch.setattr(trash, "move_to_trash", moved.append)
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: True)
    old, film = find(loaded.scan, "Films", "Old"), find(loaded.scan, "Films", "Old", "c.avi")
    path = old.path
    loaded.map.result.zoom(old)
    loaded.trash([old, film])       # the file is inside the folder: one move is enough
    wait(qapp, lambda: not loaded.trashing)
    assert moved == [path]
    assert loaded.scan.root.size == 1009 * MB
    assert loaded.map.result.map.root is find(loaded.scan, "Films")
    assert "c.avi" not in [node.name for node, _ in loaded.files.model.rows]
    assert loaded.map.result.model.rowCount(loaded.map.result.model.index_of(find(loaded.scan, "Films"))) == 2


def test_nothing_happens_without_a_yes(loaded, monkeypatch):
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: False)
    loaded.trash([find(loaded.scan, "Films")])
    assert not loaded.trashing and loaded.scan.root.files == 6


def test_failed_move_stays_on_the_map(loaded, qapp, monkeypatch):
    def refuse(path):
        raise TrashError("in_use")

    monkeypatch.setattr(trash, "move_to_trash", refuse)
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: True)
    loaded.trash([find(loaded.scan, "Films")])
    wait(qapp, lambda: not loaded.trashing)
    assert loaded.scan.root.files == 6
    assert i18n.t("trash.err.in_use") in loaded.toast.text.text()


def test_protected_place_is_refused_before_asking(loaded, monkeypatch):
    asked = []
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: asked.append(a))
    monkeypatch.setattr(trash, "is_protected", lambda path: True)
    node = find(loaded.scan, "Films")
    loaded.trash([node])
    assert not asked and not loaded.trashing
    assert not loaded.build_menu([node]).actions()[-1].isEnabled()


def test_largest_files_filter(loaded):
    page = loaded.files
    assert [n.name for n, _ in page.model.rows][:2] == ["a.mp4", "b.mkv"]
    page.type.setCurrentIndex(page.type.findData("images"))
    assert [n.name for n, _ in page.model.rows] == ["p.jpg", "q.png"]
    page.search.setText("q.")
    assert page.model.rowCount() == 1


def test_highlight(loaded):
    result = loaded.map.result
    result.types.items[0].click()
    assert result.map.highlight == "video"
    result.types.items[1].click()
    assert result.map.highlight == "images" and not result.types.items[0].isChecked()
    result.types.items[1].click()
    assert result.map.highlight is None


def test_cleanup_page(window, qapp, tmp_path, monkeypatch):
    write(tmp_path / "cache" / "1.bin", 1000)
    page = window.clean
    page._find = lambda: [Target("browsers", [str(tmp_path / "cache")]).find()]
    window.show_section("cleanup")
    wait(qapp, lambda: all(row.size is not None for row in page.rows.values()))
    assert [row.key for row in page.chosen()] == ["browsers"]      # the Bin is never ticked at first
    monkeypatch.setattr(clean_page, "ask", lambda *a, **k: False)
    page.clean()
    assert (tmp_path / "cache" / "1.bin").exists() and not page.busy
    monkeypatch.setattr(clean_page, "ask", lambda *a, **k: True)
    page.clean()
    wait(qapp, lambda: not page.busy)
    assert not (tmp_path / "cache" / "1.bin").exists()


def test_language_change_keeps_the_scan(loaded):
    i18n.set_language("pl")
    loaded.show_section("settings")
    old = loaded._content
    loaded.build()
    assert old.isHidden()
    assert loaded.sidebar.buttons["map"].text() == "Mapa dysku"
    assert loaded.map.currentWidget() is loaded.map.result and loaded.section == "settings"


def test_start_shows_only_current_disks(window, qapp):
    window.refresh_drives()
    window.refresh_drives()
    qapp.processEvents()
    cards = [w for w in window.map.start.findChildren(clean_page.GlassPanel) if not w.isHidden()]
    assert len(cards) == 2      # one disk and "Choose a folder"
