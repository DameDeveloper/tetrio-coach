"""solver.bits(빠른 구현) vs core(기준 구현) 차분 테스트. core의 reachable/apply_lock이 생기면 자동 확장된다."""
import random

from core import board as cb
from core import pieces as cp
from solver import bits

HIGH = 30  # 스택 위 충분히 높은 y에서 core.drop_y로 하드드롭 오라클을 만든다


def random_rows(rng, max_h=12):
    cols = [rng.randint(0, max_h) for _ in range(10)]
    rows = []
    for y in range(max(cols)):
        m = 0
        for x in range(10):
            if y < cols[x]:
                m |= 1 << x
        rows.append(m)
    # 구멍/가비지 무작위 추가 (일부 줄은 가득 차지 않게)
    for i in range(len(rows)):
        if rng.random() < 0.3:
            rows[i] &= ~(1 << rng.randint(0, 9))
        if rows[i] == bits.FULL:
            rows[i] &= ~(1 << rng.randint(0, 9))
    while rows and rows[-1] == 0:
        rows.pop()
    return tuple(rows)


def core_drop_set(rows, piece):
    out = {}
    for r in range(4):
        for x in range(-3, 13):
            if not cb.fits(rows, piece, x, HIGH, r):
                continue
            y = cb.drop_y(rows, piece, x, HIGH, r)
            out[frozenset(cp.cells(piece, x, y, r))] = (x, y, r)
    return out


def test_tier1_matches_core_drop():
    rng = random.Random(7)
    for _ in range(400):
        rows = random_rows(rng)
        for p in cp.PIECES:
            ref = core_drop_set(rows, p)
            mine = {}
            for x, y, r, nr, lines in bits.drop_placements(rows, p):
                mine[frozenset(bits.cells_of(p, x, y, r))] = (x, y, r)
            assert set(mine) == set(ref), (p, rows)


def test_lock_matches_manual_clear():
    rng = random.Random(11)
    for _ in range(200):
        rows = random_rows(rng, 8)
        for p in "IOTSZLJ":
            for x, y, r, nr, lines in bits.drop_placements(rows, p):
                full = list(rows) + [0] * 6
                for cx, cy in bits.cells_of(p, x, y, r):
                    full[cy] |= 1 << cx
                kept = [m for m in full if m != bits.FULL]
                while kept and kept[-1] == 0:
                    kept.pop()
                assert tuple(kept) == nr
                assert lines == sum(1 for m in full if m == bits.FULL)
