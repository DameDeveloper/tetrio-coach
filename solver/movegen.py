"""이동 생성: tier1(하드드롭, 비트 연산) + tier2(core.movegen.reachable, 터크·스핀·소프트드롭).

placements()는 보드에 덮인 '옆이 열린 빈칸'(오버행)이 없고 쌓인 높이가 낮으면 tier1만 쓴다. 이 조건에서는 tier1이
reachable과 칸 집합이 동일함을 tests/test_movegen_vs_core.py가 확인한다. 그 외에는 core.reachable을 쓴다.
"""

from core import movegen as _core_mg
from core.pieces import cells
from core.rules import Rules

from . import bits

FULL = bits.FULL
SAFE_HEIGHT = 17  # 이 높이를 넘으면 스폰/좌우 이동 경로가 막힐 수 있어 tier2로 확인한다


def needs_tier2(rows) -> bool:
    """true면 하드드롭만으로는 도달 가능 배치를 다 못 구한다(오버행 아래 빈칸이 옆으로 열려 있거나 너무 높음)."""
    if len(rows) > SAFE_HEIGHT:
        return True
    covered = 0
    for y in range(len(rows) - 1, -1, -1):
        r = rows[y]
        ec = ~r & covered & FULL
        if ec:
            left = ((r << 1) | 1) & FULL
            right = (r >> 1) | (1 << 9)
            if ec & ~(left & right):
                return True
        covered |= r
    return False


def placements(rows, piece, rules: Rules | None = None, mode: str = "auto"):
    """-> [(x, y, r, spin, new_rows, lines, tier)]. mode: auto | fast(tier1만) | full(항상 tier2).

    tier1 항목은 spin='none'. tier2는 core.reachable(dedupe_cells=True) 결과(같은 칸·스핀이면 가장 낮은 r).
    """
    rows = tuple(rows)
    if mode == "fast" or (mode == "auto" and not needs_tier2(rows)):
        return [(x, y, r, "none", nr, lines, 1) for x, y, r, nr, lines in bits.drop_placements(rows, piece)]
    out = []
    for mv in _core_mg.reachable(rows, piece, rules, dedupe_cells=True):
        nr, lines = bits.lock_cells(rows, cells(piece, mv.x, mv.y, mv.r))
        out.append((mv.x, mv.y, mv.r, mv.spin, nr, lines, 2))
    return out
