"""Board = bit-mask rows (rows[0] = bottom, bit x = column x) + garbage mask. Pure functions take plain row sequences."""
from __future__ import annotations

from .pieces import HEIGHT, PIECES, SHAPES, WIDTH

FULL = (1 << WIDTH) - 1


def fits(rows, piece: str, x: int, y: int, r: int) -> bool:
    n = len(rows)
    for dx, dy in SHAPES[piece][r]:
        cx, cy = x + dx, y + dy
        if cx < 0 or cx >= WIDTH or cy < 0 or cy >= HEIGHT:
            return False
        if cy < n and (rows[cy] >> cx) & 1:
            return False
    return True


def drop_y(rows, piece: str, x: int, y: int, r: int) -> int:
    while fits(rows, piece, x, y - 1, r):
        y -= 1
    return y


def occupied(rows, x: int, y: int) -> bool:
    """Out of bounds counts as occupied (walls/floor), above the stack as empty."""
    if x < 0 or x >= WIDTH or y < 0 or y >= HEIGHT:
        return True
    return y < len(rows) and bool((rows[y] >> x) & 1)


def add_garbage_rows(rows, garb, lines: int, hole_x: int):
    """Push `lines` garbage rows from below. Returns (rows, garb, topout)."""
    row = FULL & ~(1 << hole_x)
    nr = [row] * lines + list(rows)
    ng = [row] * lines + list(garb)
    ng += [0] * (len(nr) - len(ng))
    return nr[:HEIGHT], ng[:HEIGHT], any(nr[HEIGHT:])


def trim(rows):
    rows = list(rows)
    while rows and rows[-1] == 0:
        rows.pop()
    return rows


class Board:
    """Mutable convenience wrapper. `rows` may be passed as any int sequence (tuple ok); stored as a list, trailing empty rows trimmed."""

    __slots__ = ("rows", "garb")

    def __init__(self, rows=(), garb=None):
        self.rows = list(rows)
        self.garb = list(garb) if garb is not None else [0] * len(self.rows)
        if len(self.garb) < len(self.rows):
            self.garb += [0] * (len(self.rows) - len(self.garb))
        self._trim()

    def _trim(self):
        while self.rows and self.rows[-1] == 0:
            self.rows.pop()
        del self.garb[len(self.rows):]

    @staticmethod
    def from_rows(rows, garb=None) -> "Board":
        return Board(rows, garb)

    @staticmethod
    def from_strings(lines: list[str]) -> "Board":
        """Top-to-bottom strings, 10 chars: '.' or ' ' or '_' empty, 'X' garbage, anything else a piece cell."""
        rows, garb = [], []
        for s in reversed(lines):
            s = s.ljust(WIDTH, ".")
            m = g = 0
            for x, ch in enumerate(s[:WIDTH]):
                if ch not in ". _":
                    m |= 1 << x
                    if ch == "X":
                        g |= 1 << x
            rows.append(m); garb.append(g)
        return Board(rows, garb)

    def to_strings(self, top: int | None = None) -> list[str]:
        n = max(len(self.rows), top or 0)
        out = []
        for y in range(n - 1, -1, -1):
            m = self.rows[y] if y < len(self.rows) else 0
            g = self.garb[y] if y < len(self.garb) else 0
            out.append("".join(("X" if (g >> x) & 1 else "#") if (m >> x) & 1 else "." for x in range(WIDTH)))
        return out

    def to_tuple(self) -> tuple[int, ...]:
        return tuple(self.rows)

    def copy(self) -> "Board":
        b = Board.__new__(Board)
        b.rows, b.garb = self.rows[:], self.garb[:]
        return b

    def height(self) -> int:
        return len(self.rows)

    def column_heights(self) -> list[int]:
        hs = [0] * WIDTH
        for y in range(len(self.rows) - 1, -1, -1):
            m = self.rows[y]
            for x in range(WIDTH):
                if not hs[x] and (m >> x) & 1:
                    hs[x] = y + 1
        return hs

    def holes(self) -> int:
        n, seen, holes = len(self.rows), 0, 0
        for y in range(n - 1, -1, -1):
            holes += bin(~self.rows[y] & seen & FULL).count("1")
            seen |= self.rows[y]
        return holes

    def fits(self, piece: str, x: int, y: int, r: int) -> bool:
        return fits(self.rows, piece, x, y, r)

    def drop_y(self, piece: str, x: int, y: int, r: int) -> int:
        return drop_y(self.rows, piece, x, y, r)

    def add_garbage(self, lines: int, hole_x: int) -> bool:
        """Returns False on top-out (something pushed above HEIGHT)."""
        self.rows, self.garb, out = add_garbage_rows(self.rows, self.garb, lines, hole_x)
        self._trim()
        return not out

    def __eq__(self, o):
        return isinstance(o, Board) and self.rows == o.rows

    def __repr__(self):
        return "Board(%r)" % (self.rows,)
