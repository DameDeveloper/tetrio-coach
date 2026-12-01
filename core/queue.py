"""TETR.IO piece queue: Park-Miller RNG + 7-bag (ref-match: triangle.js; replay-verified G2: frame-0 bag == generated first 7 in 140/140 league rounds)."""
from __future__ import annotations

_MOD = 2147483647
_BAG = "ZLOSIJT"  # initial order before shuffle


class ParkMillerRNG:
    def __init__(self, seed: int):
        self.value = int(seed) % _MOD
        if self.value <= 0:
            self.value += _MOD - 1

    def next(self) -> int:
        self.value = (16807 * self.value) % _MOD
        return self.value

    def next_float(self) -> float:
        return (self.next() - 1) / (_MOD - 1)

    def shuffle(self, arr: list) -> list:
        for i in range(len(arr) - 1, 0, -1):
            r = int(self.next_float() * (i + 1))
            arr[i], arr[r] = arr[r], arr[i]
        return arr


class BagGenerator:
    def __init__(self, seed: int, bagtype: str = "7-bag"):
        if bagtype not in ("7-bag", "14-bag"):
            raise ValueError(f"unsupported bagtype: {bagtype}")
        self.rng = ParkMillerRNG(seed)
        self.n = 2 if bagtype == "14-bag" else 1

    def next_bag(self) -> list[str]:
        return self.rng.shuffle(list(_BAG) * self.n)


def generate_queue(seed: int, n: int, bagtype: str = "7-bag") -> list[str]:
    g = BagGenerator(seed, bagtype)
    q: list[str] = []
    while len(q) < n:
        q.extend(g.next_bag())
    return q[:n]
