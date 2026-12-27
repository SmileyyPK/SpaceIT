import pytest

from spaceit.engine import treemap
from spaceit.engine.categories import category, extension

from .helpers import TREE, find, make_scan


def tiles(top):
    stack = [top]
    while stack:
        tile = stack.pop()
        yield tile
        stack.extend(tile.tiles)


def test_area_matches_size():
    scan = make_scan({f"f{i}.bin": i for i in range(1, 30)})
    for tile in treemap.layout(scan.root, 1000, 500).tiles:
        assert tile.w * tile.h / 500_000 == pytest.approx(tile.node.size / scan.root.size, rel=1e-6)


def test_tiles_stay_inside_and_do_not_overlap():
    scan = make_scan({"a": {f"{i}.jpg": 1 + i % 7 for i in range(80)}, "b": TREE, "c.iso": 500})
    for tile in tiles(treemap.layout(scan.root, 900, 400)):
        for inner in tile.tiles:
            assert inner.x >= tile.x - 1e-6 and inner.x + inner.w <= tile.x + tile.w + 1e-6
            assert inner.y >= tile.y - 1e-6 and inner.y + inner.h <= tile.y + tile.h + 1e-6
        for number, one in enumerate(tile.tiles):
            for two in tile.tiles[number + 1:]:
                assert (one.x + one.w <= two.x + 1e-6 or two.x + two.w <= one.x + 1e-6
                        or one.y + one.h <= two.y + 1e-6 or two.y + two.h <= one.y + 1e-6)


def test_tiny_files_share_one_area():
    scan = make_scan({"big.iso": 1000, **{f"{i}.tmp": 0.01 for i in range(20_000)}})
    top = treemap.layout(scan.root, 400, 300)
    assert len(top.tiles) == 1
    node, _, _, w, h = top.rest
    assert category(node.name) == "system"
    assert w * h == pytest.approx(400 * 300 * 200 / 1200, rel=0.02)


def test_point_and_node_lookup():
    scan = make_scan(TREE)
    top = treemap.layout(scan.root, 800, 400)
    film = find(scan, "Films", "a.mp4")
    tile = treemap.tile_of(top, film)
    assert tile.node is film
    assert treemap.tile_at(top, tile.x + tile.w / 2, tile.y + tile.h / 2) is tile
    assert treemap.tile_at(top, -5, 10) is None
    assert treemap.tile_of(treemap.layout(find(scan, "Photos"), 800, 400), film) is None


def test_empty_folder():
    top = treemap.layout(make_scan({"nothing": {}}).root, 100, 100)
    assert top.tiles == [] and top.rest is None


def test_categories():
    assert extension("Film.MKV") == "mkv"
    assert extension(".gitignore") == "" and extension("README") == ""
    assert [category(n) for n in ("a.mp4", "b.PNG", "c.ts", "d.unknown", "e")] == \
        ["video", "images", "code", "other", "other"]
