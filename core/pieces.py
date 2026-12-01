"""Piece shape data. External coordinates: y=0 is the bottom, r=0..3 (0=spawn,1=R,2=180,3=L).

A pose (x, y, r) is the *fumen pivot* convention (docs/SCHEMA.md): cells = (x+dx, y+dy) for (dx, dy) in SHAPES[piece][r].
SRS rotation/kick data is defined on the SRS box, so BOX holds the box shapes and ROT_SHIFT derives the pivot
translation between rotation states (pivot_new = pivot_old + ROT_SHIFT + kick).
Sources: fumen offsets from tetris-fumen (MIT, spec reference); box shapes/spawn from triangle.js engine (MIT, spec reference).
"""
from __future__ import annotations

PIECES = "IOTSZLJ"
WIDTH = 10
HEIGHT = 40  # full board height (20 visible + 20 buffer)
SPAWN_TOP = 22  # y of the top row of the spawn box

# fumen pivot offsets, y-up. SHAPES[piece][r] = ((dx, dy) * 4)
SHAPES: dict[str, tuple[tuple[tuple[int, int], ...], ...]] = {
    "I": (((-1, 0), (0, 0), (1, 0), (2, 0)), ((0, -2), (0, -1), (0, 0), (0, 1)), ((-2, 0), (-1, 0), (0, 0), (1, 0)), ((0, -1), (0, 0), (0, 1), (0, 2))),
    "O": (((0, 0), (0, 1), (1, 0), (1, 1)), ((0, -1), (0, 0), (1, -1), (1, 0)), ((-1, -1), (-1, 0), (0, -1), (0, 0)), ((-1, 0), (-1, 1), (0, 0), (0, 1))),
    "T": (((-1, 0), (0, 0), (0, 1), (1, 0)), ((0, -1), (0, 0), (0, 1), (1, 0)), ((-1, 0), (0, -1), (0, 0), (1, 0)), ((-1, 0), (0, -1), (0, 0), (0, 1))),
    "S": (((-1, 0), (0, 0), (0, 1), (1, 1)), ((0, 0), (0, 1), (1, -1), (1, 0)), ((-1, -1), (0, -1), (0, 0), (1, 0)), ((-1, 0), (-1, 1), (0, -1), (0, 0))),
    "Z": (((-1, 1), (0, 0), (0, 1), (1, 0)), ((0, -1), (0, 0), (1, 0), (1, 1)), ((-1, 0), (0, -1), (0, 0), (1, -1)), ((-1, -1), (-1, 0), (0, 0), (0, 1))),
    "L": (((-1, 0), (0, 0), (1, 0), (1, 1)), ((0, -1), (0, 0), (0, 1), (1, -1)), ((-1, -1), (-1, 0), (0, 0), (1, 0)), ((-1, 1), (0, -1), (0, 0), (0, 1))),
    "J": (((-1, 0), (-1, 1), (0, 0), (1, 0)), ((0, -1), (0, 0), (0, 1), (1, 1)), ((-1, 0), (0, 0), (1, -1), (1, 0)), ((-1, -1), (0, -1), (0, 0), (0, 1))),
}

# SRS box: (w, h, per-rotation cells as (bx, by_down) with by_down measured from the box top)
BOX: dict[str, tuple[int, int, tuple[tuple[tuple[int, int], ...], ...]]] = {
    "I": (4, 4, (((0, 1), (1, 1), (2, 1), (3, 1)), ((2, 0), (2, 1), (2, 2), (2, 3)), ((3, 2), (2, 2), (1, 2), (0, 2)), ((1, 3), (1, 2), (1, 1), (1, 0)))),
    "O": (2, 2, (((0, 0), (1, 0), (0, 1), (1, 1)), ((1, 0), (1, 1), (0, 0), (0, 1)), ((1, 1), (0, 1), (1, 0), (0, 0)), ((0, 1), (0, 0), (1, 1), (1, 0)))),
    "T": (3, 3, (((1, 0), (0, 1), (1, 1), (2, 1)), ((2, 1), (1, 0), (1, 1), (1, 2)), ((1, 2), (2, 1), (1, 1), (0, 1)), ((0, 1), (1, 2), (1, 1), (1, 0)))),
    "S": (3, 3, (((1, 0), (2, 0), (0, 1), (1, 1)), ((2, 1), (2, 2), (1, 0), (1, 1)), ((1, 2), (0, 2), (2, 1), (1, 1)), ((0, 1), (0, 0), (1, 2), (1, 1)))),
    "Z": (3, 3, (((0, 0), (1, 0), (1, 1), (2, 1)), ((2, 0), (2, 1), (1, 1), (1, 2)), ((2, 2), (1, 2), (1, 1), (0, 1)), ((0, 2), (0, 1), (1, 1), (1, 0)))),
    "L": (3, 3, (((2, 0), (0, 1), (1, 1), (2, 1)), ((2, 2), (1, 0), (1, 1), (1, 2)), ((0, 2), (2, 1), (1, 1), (0, 1)), ((0, 0), (1, 2), (1, 1), (1, 0)))),
    "J": (3, 3, (((0, 0), (0, 1), (1, 1), (2, 1)), ((2, 0), (1, 0), (1, 1), (1, 2)), ((2, 2), (2, 1), (1, 1), (0, 1)), ((0, 2), (1, 2), (1, 1), (1, 0)))),
}


def _pivot_in_box() -> dict[str, tuple[tuple[int, int], ...]]:
    out = {}
    for p in PIECES:
        w, h, rots = BOX[p]
        ts = []
        for r in range(4):
            box = sorted((bx, h - 1 - byd) for bx, byd in rots[r])
            fum = sorted(SHAPES[p][r])
            t = (box[0][0] - fum[0][0], box[0][1] - fum[0][1])
            if box != [(dx + t[0], dy + t[1]) for dx, dy in fum]:
                raise AssertionError(f"fumen/box shapes are not congruent: {p} r={r}")
            ts.append(t)
        out[p] = tuple(ts)
    return out


# PIVOT_IN_BOX[p][r] = pivot cell position inside the box (box bottom-left origin)
PIVOT_IN_BOX = _pivot_in_box()


def rot_shift(piece: str, r_from: int, r_to: int) -> tuple[int, int]:
    a, b = PIVOT_IN_BOX[piece][r_from], PIVOT_IN_BOX[piece][r_to]
    return (b[0] - a[0], b[1] - a[1])


ROT_SHIFT = {p: {(a, b): rot_shift(p, a, b) for a in range(4) for b in range(4)} for p in PIECES}


def _spawn(p: str) -> tuple[int, int, int]:
    w, h, _ = BOX[p]
    x0, y0 = (WIDTH - w) // 2, SPAWN_TOP - (h - 1)
    t = PIVOT_IN_BOX[p][0]
    return (x0 + t[0], y0 + t[1], 0)


SPAWN = {p: _spawn(p) for p in PIECES}


def cells(piece: str, x: int, y: int, r: int) -> list[tuple[int, int]]:
    return [(x + dx, y + dy) for dx, dy in SHAPES[piece][r]]
