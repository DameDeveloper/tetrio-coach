"""solver.movegen(빠른 구현) vs core(기준 구현: reachable/apply_lock_rows) 차분 테스트."""
import random

from core import movegen as cmg
from core import pieces as cp
from core.state import apply_lock_rows
from solver import bits, movegen

from .test_bits_vs_core import random_rows


def cellset(piece, x, y, r):
    return frozenset(cp.cells(piece, x, y, r))


def ref_cells(rows, piece, spin_none_only=False):
    out = set()
    for mv in cmg.reachable(rows, piece, None, dedupe_cells=True):
        if spin_none_only and mv.spin != "none":
            continue
        out.add(cellset(piece, mv.x, mv.y, mv.r))
    return out


def test_tier1_subset_of_reachable():
    rng = random.Random(3)
    for _ in range(120):
        rows = random_rows(rng, 10)
        for p in cp.PIECES:
            t1 = {cellset(p, x, y, r) for x, y, r, _, _ in bits.drop_placements(rows, p)}
            assert t1 <= ref_cells(rows, p), (p, rows)


def test_gate_soundness_tier1_exact_when_gate_off():
    """needs_tier2가 False인 보드에서는 tier1 칸 집합 == reachable 칸 집합이어야 한다."""
    rng = random.Random(5)
    checked = 0
    for _ in range(600):
        rows = random_rows(rng, 9)
        if movegen.needs_tier2(rows):
            continue
        checked += 1
        for p in cp.PIECES:
            t1 = {cellset(p, x, y, r) for x, y, r, _, _ in bits.drop_placements(rows, p)}
            assert t1 == ref_cells(rows, p), (p, rows)
    assert checked > 50  # 게이트가 항상 켜져 있어 시험이 비는 것을 방지


def test_full_mode_matches_core_locks():
    rng = random.Random(9)
    for _ in range(60):
        rows = random_rows(rng, 8)
        for p in cp.PIECES:
            for x, y, r, spin, nr, lines, tier in movegen.placements(rows, p, mode="full"):
                new, _, lr = apply_lock_rows(rows, None, p, (x, y, r), spin, -1, -1)
                new = list(new)
                while new and new[-1] == 0:
                    new.pop()
                assert tuple(new) == nr and lr.lines == lines, (p, x, y, r)


def test_auto_equals_full_on_cell_sets():
    rng = random.Random(21)
    for _ in range(150):
        rows = random_rows(rng, 10)
        for p in cp.PIECES:
            a = {cellset(p, x, y, r) for x, y, r, *_ in movegen.placements(rows, p, mode="auto")}
            f = {cellset(p, x, y, r) for x, y, r, *_ in movegen.placements(rows, p, mode="full")}
            assert a == f, (p, rows)
