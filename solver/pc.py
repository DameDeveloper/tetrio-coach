"""PC(퍼펙트 클리어) 정확 탐색기와 피복(tiling) 기반 PC 커버리지 모델.

[규칙] 빈 10xH 필드에서 시작, 줄 제거를 시뮬레이션하며(solver.movegen = tier1 하드드롭 + 오버행이면 core.reachable), 큐 앞에서부터
홀드 1개로 `total`개 이내 피스를 놓아 필드를 완전히 비우면 PC. 4줄 PC는 total=10, H=4(피스 칸이 y<H 밖이면 버린다).
H=4 제한은 정확하다: 필드 칸은 줄 사이를 이동하지 않고 40칸=4줄만 지울 수 있으므로 칸이 있는 줄이 5개가 되면 PC 불가.
total 초과(예: 15피스, 6줄) PC는 찾지 않는다 -> "total피스 이내 PC"이며 더 긴 PC는 하한에서 빠진다.

[피복 모델 PCTarget] 모든 PC는 10xH 직사각형의 피복이다(칸은 줄 사이를 이동하지 않고 지워진 줄만 사라진다). PCTarget은 피복 하나의
  배치 순서 DAG이며 줄 제거를 시뮬레이션한다(solver.pathfind.Target과 같은 인터페이스라 coverage.Model/coverage_exact가 그대로 쓴다).
  후보 하나 = 피복 하나(+거울)이므로 커버리지는 하한이다(같은 PC를 만드는 다른 피복, total 초과 PC는 세지 않음).
[solve] 피복 없이 큐에서 직접 줄 제거 포함 전수 탐색하는 독립 구현(테스트 교차검증용, 느리다: 부정 판정은 수십 초 걸릴 수 있어 max_nodes로 자른다).
"""

from functools import lru_cache

from core.movegen import reachable
from core.pieces import cells as piece_cells
from core.rules import Rules

from . import bits, movegen

TOTAL = 10   # 4줄 PC = 40칸 = 10피스
HEIGHT = 4
_RULES = Rules()


@lru_cache(maxsize=None)
def succ(rows, piece, height=HEIGHT):
    """rows에서 piece를 놓는 모든 서로 다른 결과 -> tuple[(new_rows, cells)] (cells는 놓은 칸). 칸이 y>=height이면 제외."""
    out, seen = [], set()
    for x, y, r, _spin, nr, _lines, _tier in movegen.placements(rows, piece, _RULES):
        cs = piece_cells(piece, x, y, r)
        if max(cy for _, cy in cs) >= height:
            continue
        key = (nr, frozenset(cs))
        if key not in seen:
            seen.add(key)
            out.append((nr, cs))
    return tuple(out)


def height_left(rows, t, height=HEIGHT):
    """t개를 놓은 뒤 rows 상태에서 앞으로 피스 칸이 올 수 있는 높이 상한. 지금까지 지운 줄 수 L=(4t-칸수)/10이고, 칸이 있었던 줄은 모두
    PC 전에 지워져야 하므로 (지운 줄 + 현재 줄) <= height 여야 한다(총 지운 줄은 height 이하) -> 새 피스 칸은 y < height - L."""
    return height - (4 * t - sum(bin(r).count("1") for r in rows)) // 10


def feasible(rows, t, total=TOTAL, height=HEIGHT):
    """셀 수 필요조건: 남은 칸이 4의 배수 피스로 줄 단위로 채워져야 한다. 앞으로 지울 줄 수 Lf는 현재 줄 수 R 이상, height-L 이하이고,
    그때 필요한 피스 수 (10*Lf - 칸수)/4 가 정수이며 total-t 이하여야 한다(정확한 필요조건, 충분조건은 아님)."""
    if not rows:
        return True
    c = sum(bin(r).count("1") for r in rows)
    lo, hi = len(rows), height - (4 * t - c) // 10
    return any((10 * lf - c) % 4 == 0 and (10 * lf - c) // 4 <= total - t for lf in range(lo, hi + 1))


class Budget(Exception):
    pass


def solve(queue, total=TOTAL, height=HEIGHT, hold=True, rows=(), hold_piece="", max_nodes=None):
    """큐 앞에서부터 total개 이내로 PC를 만드는 첫 해(결정적 순서) -> None 또는 [{"piece","cells","hold_swap","queue_index"}]. 정확(전수+메모).
    max_nodes를 넘기면 Budget 예외(= 모름, 불가능이 아님)."""
    n = len(queue)
    seen = set()

    def rec(rows, h, i, t, path):
        if i >= n or (rows, h, i) in seen:
            return None
        seen.add((rows, h, i))
        if max_nodes is not None and len(seen) > max_nodes:
            raise Budget()
        c = queue[i]
        opts = [(c, h, False)]  # (놓을 피스, 새 홀드, 교환 여부)
        if hold:
            if h == "":
                opts.append((None, c, False))  # 홀드에 보관만 한다
            elif h != c:
                opts.append((h, c, True))
        for piece, nh, swap in opts:
            if piece is None:
                r = rec(rows, nh, i + 1, t, path + [{"piece": None, "cells": (), "hold_swap": False, "queue_index": i}])
                if r:
                    return r
                continue
            if t + 1 > total:
                continue
            for nr, cs in succ(rows, piece, height_left(rows, t, height)):
                step = {"piece": piece, "cells": cs, "hold_swap": swap, "queue_index": i}
                if not nr:
                    return path + [step]
                if not feasible(nr, t + 1, total, height):
                    continue
                r = rec(nr, nh, i + 1, t + 1, path + [step])
                if r:
                    return r
        return None

    return rec(tuple(rows), hold_piece, 0, 0, [])


def enumerate_tilings(width=10, rows=4, per_type=2, max_nodes=None):
    """rows x 10 직사각형을 피스 10개(rows*10/4)로 정확 피복하는 모든 방법(같은 종류 최대 per_type개) -> generator of [(piece, cells(frozenset))].
    고정 순서(아래 줄 왼쪽 빈칸부터, 피스 IOTSZLJ 순)라 결정적이다. 모든 PC는 이런 피복이다(칸은 줄 사이를 이동하지 않으므로)."""
    from .discover import _placements
    byc = {}
    for p in "IOTSZLJ":
        for x, y, r, cs in _placements(p, rows):
            if max(cx for cx, _ in cs) < width:
                byc.setdefault(min(cs, key=lambda c: (c[1], c[0])), []).append((p, cs))
    n_pieces = width * rows // 4
    nodes = [0]

    def rec(covered, cnt, chosen):
        nodes[0] += 1
        if max_nodes is not None and nodes[0] > max_nodes:
            return
        if len(chosen) == n_pieces:
            yield list(chosen)
            return
        c0 = next((x, y) for y in range(rows) for x in range(width) if (x, y) not in covered)
        for p, cs in byc.get(c0, ()):
            if cnt.get(p, 0) < per_type and not cs & covered:
                cnt[p] = cnt.get(p, 0) + 1
                chosen.append((p, cs))
                yield from rec(covered | cs, cnt, chosen)
                chosen.pop()
                cnt[p] -= 1

    yield from rec(frozenset(), {}, [])


@lru_cache(maxsize=None)
def _drop_cells(comp, piece):
    return frozenset(frozenset(piece_cells(piece, x, y, r)) for x, y, r, _, _ in bits.drop_placements(comp, piece))


@lru_cache(maxsize=None)
def _all_cells(comp, piece, rules=None):
    return _drop_cells(comp, piece) | frozenset(frozenset(piece_cells(piece, m.x, m.y, m.r)) for m in reachable(comp, piece, rules or _RULES, dedupe_cells=True))


def enumerate_queues(model, steps):
    """7-bag 큐 앞 `steps`개(<= 11)를 가지치기 DFS로 전수 열거해 정확한 확률을 구한다(메모 없음: coverage.coverage_exact의 메모 DP 교차검증).
    coverage.enumerate_exact는 9개로 제한되어 있어 PC(11개)용으로 따로 둔다. 가지치기는 프런티어가 비면 그 아래 가중치를 0으로 하는 것뿐이다."""
    allp = frozenset("IOTSZLJ")

    def dfs(F, rem, left):
        tot = 0.0
        for p in sorted(rem):
            F2, ok = model.step(F, p)
            if ok:
                tot += 1.0
            elif F2 and left > 1:
                tot += dfs(F2, (rem - {p}) or allp, left - 1)
        return tot / len(rem)

    return dfs(model.start(), allp, steps)


class PCTarget:
    """PC 도해(직사각형 피복) 하나의 배치 순서 DAG. 줄 제거를 시뮬레이션한다: 가득 찬 줄은 지워지고 위 줄이 내려온다.
    pathfind.Target과 같은 인터페이스(edges[S]=[(j, needs)], pl, k, full)라 coverage.Model이 그대로 쓴다.
    좌표는 원래(줄 제거 전) 좌표다. 놓을 칸이 이미 지워진 줄에 있을 수 없고(그 줄은 가득 찼다), 지워진 줄 아래 개수만큼 내려서 core.reachable로 도달성을 본다."""

    def __init__(self, placements, rules=None, height=HEIGHT, name="", tier2=True):
        self.name = name
        self.pl = [{"piece": p, "cells": frozenset(cs)} for p, cs in placements]
        self.k = len(self.pl)
        self.full = (1 << self.k) - 1
        self.rules = rules or Rules()
        self.height = height
        self.tier2 = tier2  # False: 하드드롭 간선만(빠른 1차 점수용, 값이 하한)
        self.edges = {}
        self.full_rows = 0
        self._build()

    def _state(self, S):
        """-> (원래 좌표 점유 행, 지워진 줄 집합, 압축 보드)"""
        occ = [0] * self.height
        for j, p in enumerate(self.pl):
            if (S >> j) & 1:
                for x, y in p["cells"]:
                    occ[y] |= 1 << x
        cleared = [y for y in range(self.height) if occ[y] == bits.FULL]
        comp = tuple(r for y, r in enumerate(occ) if y not in cleared)
        while comp and comp[-1] == 0:
            comp = comp[:-1]
        return occ, cleared, comp

    def _reach(self, comp, piece, cs):
        """-> "drop" | "adv" | None. 하드드롭으로 안 되면 받침이 있는 경우에만 core.reachable을 부른다(전역 캐시)."""
        drop = _drop_cells(comp, piece)
        if cs in drop:
            return "drop"
        if not self.tier2 or not movegen.needs_tier2(comp):
            return None
        rests = any(y == 0 or (y - 1 < len(comp) and (comp[y - 1] >> x) & 1) for x, y in cs if (x, y - 1) not in cs)
        if rests and cs in _all_cells(comp, piece, self.rules):
            return "adv"
        return None

    def _build(self):
        todo, seen = [0], {0}
        while todo:
            S = todo.pop()
            occ, cleared, comp = self._state(S)
            es = []
            for j, p in enumerate(self.pl):
                if (S >> j) & 1:
                    continue
                if any(y in cleared or (occ[y] >> x) & 1 for x, y in p["cells"]):
                    continue
                cs = frozenset((x, y - sum(1 for c in cleared if c < y)) for x, y in p["cells"])
                nd = self._reach(comp, p["piece"], cs)
                if nd is None:
                    continue
                es.append((j, nd))
                if S | (1 << j) not in seen:
                    seen.add(S | (1 << j))
                    todo.append(S | (1 << j))
            self.edges[S] = es
