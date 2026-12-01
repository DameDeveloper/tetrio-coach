"""Reachable final placements (assumes instant ARR/soft drop; DAS/gravity timing is the replay/practice layer's job)."""
from __future__ import annotations

from collections import deque

from .board import fits
from .pieces import SPAWN, cells
from .rules import Rules
from .spin import detect_spin, rotate
from .state import Move

_ACTIONS = (("L", None), ("R", None), ("CW", 1), ("CCW", -1), ("R180", 2))


def _search(rows, piece, rules, spawn):
    sx, sy, sr = spawn or SPAWN[piece]
    if not fits(rows, piece, sx, sy, sr):
        return {}
    start = (sx, sy, sr, "none")
    parent = {start: None}
    q = deque([start])
    while q:
        s = q.popleft()
        x, y, r, sp = s
        nxt = []
        for name, d in _ACTIONS:
            if name == "L":
                if fits(rows, piece, x - 1, y, r): nxt.append((name, (x - 1, y, r, "none")))
            elif name == "R":
                if fits(rows, piece, x + 1, y, r): nxt.append((name, (x + 1, y, r, "none")))
            else:
                res = rotate(rows, piece, (x, y, r), d, rules)
                if res:
                    (nx, ny, nr), k = res
                    nxt.append((name, (nx, ny, nr, detect_spin(rows, piece, (nx, ny, nr), r, k, rules))))
        if fits(rows, piece, x, y - 1, r):
            ny = y - 1
            while fits(rows, piece, x, ny - 1, r):
                ny -= 1
            nxt.append(("SD", (x, ny, r, "none")))
        for name, n in nxt:
            if n not in parent:
                parent[n] = (s, name)
                q.append(n)
    return parent


def _path(parent, s):
    out = []
    while parent[s] is not None:
        s, a = parent[s]
        out.append(a)
    return out[::-1]


def reachable(rows, piece: str, rules: Rules | None = None, spawn=None, paths: bool = False,
              dedupe_cells: bool = False) -> dict:
    """Returns {Move: path|None} for every lockable final state (cannot move down). path = input names then 'HD'.
    dedupe_cells: keep only the lowest r among poses occupying the same cells with the same spin (O/S/Z/I)."""
    rules = rules or Rules()
    parent = _search(rows, piece, rules, spawn)
    out, seen = {}, set()
    for s in sorted(parent, key=lambda t: t[2]) if dedupe_cells else parent:
        x, y, r, sp = s
        if not fits(rows, piece, x, y - 1, r):
            if dedupe_cells:
                key = (frozenset(cells(piece, x, y, r)), sp)
                if key in seen:
                    continue
                seen.add(key)
            out[Move(x, y, r, sp)] = (_path(parent, s) + ["HD"]) if paths else None
    return out


def find_path(rows, piece: str, move: Move, rules: Rules | None = None, spawn=None):
    parent = _search(rows, piece, rules or Rules(), spawn)
    s = (move.x, move.y, move.r, move.spin)
    return (_path(parent, s) + ["HD"]) if s in parent else None
