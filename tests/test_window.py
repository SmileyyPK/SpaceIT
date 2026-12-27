"""The whole window without a screen, on an invented disk. Nothing real is moved or deleted."""

import time

import pytest
from PySide6.QtCore import QItemSelectionModel, QPointF, Qt
from PySide6.QtTest import QTest

from spaceit import i18n
from spaceit.app import ICON
from spaceit.engine import suggest, trash, treemap
from spaceit.engine.cleanup import Target
from spaceit.engine.drives import Drive
from spaceit.engine.trash import TrashError
from spaceit.settings import Settings
from spaceit.ui import actions, clean_page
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
    monkeypatch.setattr(trash, "delete_forever", forbidden)
    monkeypatch.setattr(suggest, "start_uninstaller", forbidden)
    result = MainWindow(Settings(), ICON, find_drives=lambda: [Drive("C:\\", "Test", 1000 * MB, 100 * MB)])
    result.clean._find = lambda: []
    result.suggest._find = lambda: suggest.Programs([])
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


def press(widget, forever=False):
    key = Qt.Key_Backspace if actions.IS_MAC else Qt.Key_Delete
    held = Qt.ControlModifier if actions.IS_MAC else Qt.NoModifier
    if forever:
        held = Qt.ControlModifier | Qt.AltModifier if actions.IS_MAC else Qt.ShiftModifier
    QTest.keyClick(widget, key, held)
    QTest.keyClick(widget, Qt.Key_F24)      # otherwise Qt still thinks Shift is held, also in the next test


def test_keys_choose_bin_or_deleting(loaded, qapp, monkeypatch):
    done = []
    monkeypatch.setattr(trash, "move_to_trash", lambda path: done.append(("bin", path)))
    monkeypatch.setattr(trash, "delete_forever", lambda path: done.append(("gone", path)))
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: True)
    film, photos, picture = (find(loaded.scan, *p) for p in (("Films", "b.mkv"), ("Photos",), ("Photos", "p.jpg")))
    paths = film.path, photos.path
    loaded.map.result.show_in_tree(film)
    press(loaded.map.result.tree, forever=True)
    wait(qapp, lambda: not loaded.trashing)
    assert "Deleted permanently" in loaded.toast.text.text()
    loaded.map.result.show_in_tree(photos)
    press(loaded.map.result.tree)
    wait(qapp, lambda: not loaded.trashing)
    assert done == [("gone", paths[0]), ("bin", paths[1])]
    loaded.show_section("files")
    loaded.files.table.selectRow(0)
    chosen = loaded.files.nodes()[0].path
    press(loaded.files.table, forever=True)
    wait(qapp, lambda: not loaded.trashing)
    assert done[-1] == ("gone", chosen) and loaded.scan.root.files == 2
    assert picture not in [n for n, _ in loaded.files.model.rows]


def test_deleting_for_good_asks_and_says_so(loaded, monkeypatch):
    asked = []
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: asked.append(a) and False)
    loaded.trash([find(loaded.scan, "Films")], forever=True)
    assert asked[0][3] == "Delete permanently" and "can't be undone" in asked[0][4]
    assert not loaded.trashing and loaded.scan.root.files == 6


def test_half_deleted_folder_shows_what_is_left(window, qapp, tmp_path, monkeypatch):
    for name in ("used", "a", "b"):
        write(tmp_path / "game" / f"{name}.bin", 50_000)
    window.start_scan(str(tmp_path))
    wait(qapp, lambda: window.scan is not None)

    def partly(path):
        (tmp_path / "game" / "a.bin").unlink()
        (tmp_path / "game" / "b.bin").unlink()
        raise TrashError("in_use")

    monkeypatch.setattr(trash, "delete_forever", partly)
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: True)
    window.trash([find(window.scan, "game")], forever=True)
    wait(qapp, lambda: not window.trashing)
    assert [n.name for n in find(window.scan, "game").children] == ["used.bin"]
    assert "not fully deleted: 1" in window.toast.text.text()


def test_suggestions_page(loaded, qapp, monkeypatch, tmp_path):
    write(tmp_path / "Tool" / "tool.exe", 5000)
    old = suggest.Program("Tool", str(tmp_path / "Tool"), 1_600_000_000, uninstall="x.exe")
    fresh, running = suggest.Program("Fresh", "C:\\F", time.time()), suggest.Program("Runs", "C:\\R", 1.0, running=True)
    page = loaded.suggest
    page._find = lambda: suggest.Programs([old, fresh, running], unknown=4)
    loaded.show_section("suggest")
    wait(qapp, lambda: page.programs is not None and old.size)
    assert [row.name for row in page.model.rows] == ["Films", "Tool"]       # Photos is too small
    assert old.size == 5000 and "not listed: 4" in page.summary.text()
    started = []
    monkeypatch.setattr(suggest, "start_uninstaller", lambda program: started.append(program) or True)
    monkeypatch.setattr(trash, "move_to_trash", started.append)
    page.table.selectRow(1)
    assert page.uninstall.isVisible() and not page.trash.isVisible() and not page.nodes()
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: False)
    page.uninstall.click()
    press(page.table, forever=True)     # a program's files are never deleted with the key
    assert not started
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: True)
    page.uninstall.click()
    wait(qapp, lambda: started)
    qapp.processEvents()
    assert started == [str(tmp_path / "Tool") if actions.IS_MAC else old]
    page.table.selectionModel().select(page.model.index(0, 0), QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
    assert page.trash.isVisible() and not page.uninstall.isVisible()
    gone = []
    monkeypatch.setattr(trash, "delete_forever", gone.append)
    films = page.nodes()[0].path
    page.forever.click()
    wait(qapp, lambda: not loaded.trashing)
    assert gone == [films] and "Films" not in [row.name for row in page.model.rows]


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
    assert not any(action.isEnabled() for action in loaded.build_menu([node]).actions()[-2:])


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
