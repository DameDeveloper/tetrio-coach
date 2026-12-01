"""Rotation with kicks and spin detection. Derived from triangle.js (MIT, (c) 2025 halp) semantics, including its spin-mode quirks."""
from __future__ import annotations

from .board import fits, occupied
from .kicks import kick_tests
from .pieces import ROT_SHIFT
from .rules import Rules

_T_MODES = ("all", "all-mini", "all-mini+", "all+", "T-spins", "T-spins+")
# T corners relative to pivot: (dx, dy, front-for-rotations)
_CORNERS = ((-1, 1, (3, 0)), (1, 1, (0, 1)), (1, -1, (1, 2)), (-1, -1, (2, 3)))
_SCORE = {"none": 0, "mini": 1, "full": 2}


def rotate(rows, piece: str, pose, direction: int, rules: Rules | None = None):
    """direction: 1=CW, -1=CCW, 2=180. Returns ((x,y,r), kick_index) or None. kick_index 0 = no kick, i+1 = i-th kick."""
    rules = rules or Rules()
    x, y, r = pose
    d = direction % 4
    if d == 0 or (d == 2 and not rules.allow180):
        return None
    rt = (r + d) % 4
    sx, sy = ROT_SHIFT[piece][(r, rt)]
    bx, by = x + sx, y + sy
    if fits(rows, piece, bx, by, rt):
        return (bx, by, rt), 0
    for i, (dx, dy) in enumerate(kick_tests(rules.kickset, piece, r, rt)):
        if fits(rows, piece, bx + dx, by + dy, rt):
            return (bx + dx, by + dy, rt), i + 1
    return None


def _t_spin(rows, pose, from_r: int, kick_index: int, rules: Rules) -> str:
    x, y, r = pose
    if fits(rows, "T", x, y - 1, r):  # still able to fall: not a spin
        return "none"
    corners = front = 0
    for dx, dy, fr in _CORNERS:
        if occupied(rows, x + dx, y + dy):
            corners += 1
            if r in fr:
                front += 1
    if corners < 3:
        return "none"
    spin = "mini" if front != 2 else "full"
    if kick_index > 0:
        kdx, kdy = kick_tests(rules.kickset, "T", from_r, r)[kick_index - 1]
        fin_tst = (((from_r, r) in ((2, 3), (0, 3)) and (kdx, kdy) == (1, -2)) or
                   ((from_r, r) in ((2, 1), (0, 1)) and (kdx, kdy) == (-1, -2)))
        if fin_tst:
            spin = "full"
    return spin


def _immobile(rows, piece, pose) -> bool:
    x, y, r = pose
    return not (fits(rows, piece, x - 1, y, r) or fits(rows, piece, x + 1, y, r) or
                fits(rows, piece, x, y + 1, r) or fits(rows, piece, x, y - 1, r))


def _max(a: str, b: str) -> str:
    return b if _SCORE[b] >= _SCORE[a] else a


def detect_spin(rows, piece: str, pose, from_r: int, kick_index: int, rules: Rules | None = None) -> str:
    """Call right after a rotation. `rows` = board before lock. Returns "none" | "mini" | "full"."""
    rules = rules or Rules()
    mode = rules.spin_mode
    if mode == "none":
        return "none"
    if mode not in ("T-spins", "T-spins+", "all", "all-mini", "all+", "all-mini+", "mini-only"):
        raise ValueError(f"unsupported spin_mode: {mode}")
    is_t = piece == "T"
    ts = _t_spin(rows, pose, from_r, kick_index, rules) if (is_t and mode in _T_MODES) else None  # None == JS `false`
    allspin = _immobile(rows, piece, pose) if mode not in ("T-spins",) else False
    base = ts or "none"
    if mode == "T-spins":
        return base
    if mode == "T-spins+":
        return _max(base, ("mini" if is_t else "none") if allspin else "none")
    if mode == "all":
        return ts or ("full" if allspin else "none")
    if mode == "all-mini":
        return ts or ("mini" if allspin else "none")
    if mode == "all+":
        return _max(base, ("mini" if is_t else "full") if allspin else "none")
    if mode == "all-mini+":
        return _max(base, "mini" if allspin else "none")
    # mini-only
    return "mini" if ts == "full" else _max(base, "mini" if allspin else "none")
