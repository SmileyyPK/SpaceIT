"""Squarified treemap: a rectangle for every file, as close to a square as possible, its area equal to its size.

Folders are nested: the bigger ones get a small header with their name. Whatever would be smaller than a few pixels
is drawn together as one plain area per folder, so even a million files are laid out quickly.
"""

from __future__ import annotations

from typing import Optional

from .scanner import Node

MIN_AREA = 14.0      # px²: smaller tiles are not drawn
HEADER = 19.0
HEADER_DEPTH = 3     # folder names on this many levels


class Tile:
    __slots__ = ("node", "x", "y", "w", "h", "depth", "header", "tiles", "rest")

    def __init__(self, node: Node, x: float, y: float, w: float, h: float, depth: int) -> None:
        self.node = node
        self.x, self.y, self.w, self.h = x, y, w, h
        self.depth = depth
        self.header = False
        self.tiles: list[Tile] = []
        self.rest: Optional[tuple[Node, float, float, float, float]] = None    # the biggest small file, its area

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h


Place = tuple[Node, float, float, float, float]     # node, x, y, width, height


def squarify(nodes: list[Node], x: float, y: float, w: float, h: float) -> tuple[list[Place], Optional[Place]]:
    """Places nodes (largest first) in the rectangle. Those under MIN_AREA share the second result."""
    total = sum(n.size for n in nodes)
    if total <= 0 or w <= 0 or h <= 0:
        return [], None
    scale = w * h / total
    result = []
    index, count = 0, len(nodes)
    while index < count and nodes[index].size * scale >= MIN_AREA and w > 0 and h > 0:
        side = min(w, h)
        row_area = 0.0
        largest = nodes[index].size * scale
        worst = float("inf")
        end = index
        while end < count:
            area = nodes[end].size * scale
            if area < MIN_AREA:
                break
            new_area = row_area + area
            thickness = new_area / side
            # the most elongated tile of the row, if this one joined it
            ratio = max(largest / thickness / thickness, thickness * thickness / area)
            if ratio > worst:
                break
            row_area, worst = new_area, ratio
            end += 1
        thickness = row_area / side
        offset = 0.0
        for node in nodes[index:end]:
            length = node.size * scale / thickness
            if w >= h:
                result.append((node, x, y + offset, thickness, length))
            else:
                result.append((node, x + offset, y, length, thickness))
            offset += length
        if w >= h:
            x, w = x + thickness, w - thickness
        else:
            y, h = y + thickness, h - thickness
        index = end
    if index < count and nodes[index].size and w > 1 and h > 1:
        return result, (nodes[index], x, y, w, h)
    return result, None


def layout(root: Node, width: float, height: float, labels: bool = True) -> Tile:
    top = Tile(root, 0.0, 0.0, width, height, 0)
    stack = [top]
    while stack:
        tile = stack.pop()
        if tile.node.children is None:
            continue
        x, y, w, h = tile.x, tile.y, tile.w, tile.h
        if tile.depth:
            gap = 2.0 if min(w, h) > 60 else 1.0 if min(w, h) > 14 else 0.0
            x, y, w, h = x + gap, y + gap, w - 2 * gap, h - 2 * gap
            if labels and tile.depth <= HEADER_DEPTH and w > 64 and h > 48:
                tile.header = True
                y, h = y + HEADER - gap, h - HEADER + gap
        nodes = sorted(tile.node.children, key=lambda n: n.size, reverse=True)
        placed, rest = squarify(nodes, x, y, w, h)
        if rest:
            small = rest[0]
            while small.children:
                small = max(small.children, key=lambda n: n.size)
            tile.rest = (small, *rest[1:])
        for node, nx, ny, nw, nh in placed:
            child = Tile(node, nx, ny, nw, nh, tile.depth + 1)
            tile.tiles.append(child)
            if node.children is not None:
                stack.append(child)
    return top


def tile_at(top: Tile, x: float, y: float) -> Optional[Tile]:
    """The deepest tile under a point."""
    if not top.contains(x, y):
        return None
    tile = top
    while True:
        inner = next((t for t in tile.tiles if t.contains(x, y)), None)
        if inner is None:
            return tile
        tile = inner


def tile_of(top: Tile, node: Node) -> Optional[Tile]:
    """The tile of a node, or of the closest folder above it that is big enough to be drawn."""
    chain = node.chain()
    if top.node not in chain:
        return None
    tile = top
    for step in chain[chain.index(top.node) + 1:]:
        inner = next((t for t in tile.tiles if t.node is step), None)
        if inner is None:
            break
        tile = inner
    return tile
