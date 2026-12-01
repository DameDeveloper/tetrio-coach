"""Lock + line clear + counters/attack. Pure row-based function plus a small GameState wrapper."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

from .attack import evaluate_lock
from .board import FULL, Board
from .pieces import cells as piece_cells
from .rules import Rules


class Move(NamedTuple):
    x: int
    y: int
    r: int
    spin: str = "none"

    @property
    def pose(self):
        return (self.x, self.y, self.r)


@dataclass
class LockResult:
    cells: list
    lines: int
    spin: str
    attack: float
    attack_raw: float
    surge: int
    b2b: int
    combo: int
    pc: bool
    garbage_cleared: int
    cleared_rows: list = field(default_factory=list)
    attack_events: list = field(default_factory=list)

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["cells"] = [list(c) for c in self.cells]
        return d


def apply_lock_rows(rows, garb, piece: str, pose, spin: str, b2b: int, combo: int, rules: Rules | None = None):
    """Place the piece, clear lines, update b2b/combo, compute attack.
    rows/garb: row masks (garb may be None). b2b/combo: values before the lock (-1 = none).
    Returns (new_rows list, new_garb list, LockResult). Inputs are not modified. Does not check collisions."""
    rules = rules or Rules()
    x, y, r = pose
    cs = piece_cells(piece, x, y, r)
    rows = list(rows)
    garb = list(garb) if garb is not None else [0] * len(rows)
    garb += [0] * (len(rows) - len(garb))
    top = max(c[1] for c in cs)
    if top >= len(rows):
        n = top + 1 - len(rows)
        rows += [0] * n
        garb += [0] * n
    for cx, cy in cs:
        rows[cy] |= 1 << cx
    cleared = [i for i, m in enumerate(rows) if m == FULL]
    gcl = sum(1 for i in cleared if garb[i])
    if cleared:
        keep = [i for i in range(len(rows)) if rows[i] != FULL]
        rows = [rows[i] for i in keep]
        garb = [garb[i] for i in keep]
    while rows and rows[-1] == 0:
        rows.pop(); garb.pop()
    pc = not rows
    ev = evaluate_lock(len(cleared), spin, piece, b2b, combo, pc and bool(cleared), gcl, rules)
    res = LockResult(cells=cs, lines=len(cleared), spin=spin, attack=ev.attack, attack_raw=ev.attack_raw,
                     surge=ev.surge, b2b=ev.b2b, combo=ev.combo, pc=pc and bool(cleared), garbage_cleared=gcl,
                     cleared_rows=cleared, attack_events=ev.events)
    return rows, garb, res


@dataclass
class GameState:
    board: Board = field(default_factory=Board)
    hold: str | None = None
    b2b: int = -1
    combo: int = -1
    pieces_placed: int = 0

    def copy(self) -> "GameState":
        return GameState(self.board.copy(), self.hold, self.b2b, self.combo, self.pieces_placed)


def apply_lock(state: GameState, piece: str, move: Move, rules: Rules | None = None):
    """Non-mutating: returns (new GameState, LockResult)."""
    rows, garb, res = apply_lock_rows(state.board.rows, state.board.garb, piece, move.pose, move.spin,
                                      state.b2b, state.combo, rules)
    return GameState(Board(rows, garb), state.hold, res.b2b, res.combo, state.pieces_placed + 1), res
