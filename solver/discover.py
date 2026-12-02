"""새 빌드 후보 발굴(결정적 시드 탐색). 계열: tsd(아래 설명), tst(3줄 슬롯, 아래 enumerate_tst_stacks), dt(TSD->TST 시뮬레이션 프로브, 커버리지 null), pc(10x4 피복 + 줄 제거 시뮬레이션 DAG, solver.pc).

[TSD 계열]

방법: 빈 필드에서 T를 뺀 5~6개 피스(서로 다른 피스)를 무작위 순서로 하드드롭 배치한다(줄 제거 없음, 높이 <= MAX_H, 덮인 빈칸 <= MAX_HOLES).
완성된 스택 위에서 T가 core.reachable로 T-스핀 더블/트리플(spin == "full")을 낼 수 있는 것만 남긴다 -> 출력 종류(TSD/TST).
모양(거울 포함)이 data/builds/builds.json과 같거나 서로 같으면 버린다. 남은 후보를 solver.coverage의 정확 DP로 점수를 매기고
상위 후보만 compute_build(교차검증 포함)로 확정한다. 교차검증이 일치하지 않는 후보는 쓰지 않는다.
후보는 검토되지 않은 것이다: `verified:false`는 "solver가 계산했다"는 뜻이지 플레이 가치의 검증이 아니다.
"""

import collections
import hashlib
import json
import time
from pathlib import Path

from core import fumen as _fumen
from core.movegen import reachable
from core.pieces import cells as piece_cells
from core.rules import Rules

from . import bits, coverage, pathfind, pc

ROOT = Path(__file__).resolve().parents[1]
BUILDS_PATH = ROOT / "data" / "builds" / "builds.json"
OUT_JSON = Path(__file__).with_name("discovered_builds.json")
OUT_REPORT = Path(__file__).with_name("discovery_report.md")

TIME_MS = 240_000     # 안전장치일 뿐, 발동하면 truncated=true
MAX_H = 4
MAX_NODES = 400_000   # 탐색 노드 상한(결정성 보장)
PIECES_NO_T = "IOSZLJ"
GENERATORS = {"tsd": "discover.tsd-slot.v1", "tst": "discover.tst-slot.v1", "dt": "discover.dt-probe.v2", "pc": "discover.pc-tiling.v1"}
MIN_COVERAGE = 0.30   # 이보다 낮은 후보는 쓰지 않는다
N_OUT = 5             # 확정(compute_build)할 후보 수 상한
SCORE_POOL = 60       # 정확 DP 점수를 매길 후보 수 상한
# TST 계열: 3줄 슬롯 + 같은 피스 최대 2개(2 bag) + 최대 8피스(k+1=9 = 열거 교차검증 상한) + 높이 5
TST_H = 5
TST_MAX_PIECES = 8
TST_NODES = 200_000        # 슬롯(T 위치)마다의 노드 상한
TST_MIN_COVERAGE = 1e-4    # 8피스라 커버리지가 매우 낮다: 사실상 0 초과만 요구
TST_N_OUT = 3
TST_SCORE_POOL = 20
DT_MAX_LIST = 5
DT_MAX_H = 4          # TSD 두 줄을 TST 스택의 몇 번째 줄 아래(0~DT_MAX_H)에 끼워 넣는지
DT_N_ENTRIES = 3
# PC 계열: 10x4 피복(같은 피스 최대 2개, 정확 열거 47,700개) 중 고정 간격 표본 -> 하드드롭 전용 빠른 점수 -> 상위만 전체 DAG(tier2) + 열거 교차검증
PC_SAMPLE = 200
PC_POOL = 8
PC_N_OUT = 4
PC_MIN_COVERAGE = 1e-3


def _placements(piece, h=MAX_H):
    """높이 h 안에 들어가는 모든 서로 다른 칸 집합 배치 -> [(x, y, r, frozenset(cells))]"""
    seen, out = set(), []
    for r in range(4):
        for x in range(-2, 12):
            for y in range(-2, h):
                cs = frozenset(piece_cells(piece, x, y, r))
                if cs not in seen and all(0 <= cx < 10 and 0 <= cy < h for cx, cy in cs):
                    seen.add(cs)
                    out.append((x, y, r, cs))
    return sorted(out, key=lambda t: sorted(t[3]))


def _rows_of(cellset):
    rows = [0] * (max(y for _, y in cellset) + 1)
    for x, y in cellset:
        rows[y] |= 1 << x
    return tuple(rows)


def enumerate_stacks(max_nodes=MAX_NODES, max_extra=2):
    """T-스핀 더블 슬롯(T가 아래를 향함, 열 c)을 고정하고 그 아래 두 줄(16칸)을 서로 다른 피스(T 제외)로 정확 피복한다.
    피복이 끝나면 위쪽(줄 2 이상)에 피스를 최대 max_extra개 더 얹는다. 피스 총수는 5~6. 결정적(고정 순서) 탐색이며 노드 수로 제한된다.
    -> generator of (placements[(piece,x,y,r,cells)], nodes_used_counter)"""
    pl = {p: _placements(p) for p in PIECES_NO_T}
    nodes = [0]

    def rec(req, forb, covered, used, chosen):
        nodes[0] += 1
        if nodes[0] > max_nodes:
            return
        todo = req - covered
        if todo:
            c0 = min(todo, key=lambda c: (c[1], c[0]))
            for p in PIECES_NO_T:
                if p in used:
                    continue
                for x, y, r, cs in pl[p]:
                    if c0 in cs and not (cs & covered) and not (cs & forb):
                        yield from rec(req, forb, covered | cs, used | {p}, chosen + [(p, x, y, r, cs)])
            return
        yield from rec2(covered, used, chosen, forb, "", 0)

    def rec2(covered, used, chosen, forb, last, n):
        nodes[0] += 1
        if nodes[0] > max_nodes:
            return
        if len(chosen) >= 5:
            yield chosen
        if n >= max_extra or len(chosen) >= 6:
            return
        for p in PIECES_NO_T:
            if p in used or p <= last:  # 추가 피스는 피스 이름 순서로만 얹어 순열 중복을 피한다
                continue
            for x, y, r, cs in pl[p]:
                if min(cy for _, cy in cs) >= 2 and not (cs & covered) and not (cs & forb):
                    yield from rec2(covered | cs, used | {p}, chosen + [(p, x, y, r, cs)], forb, p, n + 1)

    for c in range(1, 9):
        req = frozenset([(x, 0) for x in range(10) if x != c] + [(x, 1) for x in range(10) if abs(x - c) > 1])
        forb = frozenset([(c, 0), (c - 1, 1), (c, 1), (c + 1, 1)])
        for chosen in rec(req, forb, frozenset(), frozenset(), []):
            yield chosen, nodes[0]
        if nodes[0] > max_nodes:
            return


def _may_tspin(rows):
    """값싼 필요조건: 인접한 두 줄의 칸 수가 합쳐 16~17(T가 줄당 1~2칸을 채워 두 줄을 완성할 수 있는 경우)."""
    c = [bin(r).count("1") for r in rows]
    return any(a >= 7 and b >= 7 and a + b in (16, 17) for a, b in zip(c, c[1:]))


def t_outputs(rows, rules=None):
    """스택 위에서 T가 만들 수 있는 T-스핀 종류 집합. 필터가 두 줄 완성 조건이라 사실상 {"TSD"}다."""
    rules = rules or Rules()
    out = set()
    if not _may_tspin(rows):
        return out
    for m in reachable(rows, "T", rules, dedupe_cells=True):
        if m.spin != "full":
            continue
        _, lines = bits.lock_cells(rows, piece_cells("T", m.x, m.y, m.r))
        if lines in (2, 3):
            out.add("TSD" if lines == 2 else "TST")
    return out


def layout_rows(pls):
    """placements -> fumen 색 행(아래부터, 10자)"""
    n = max(y for *_, cs in pls for _, y in cs) + 1
    g = [["_"] * 10 for _ in range(n)]
    for p, *_, cs in pls:
        for x, y in cs:
            g[y][x] = p
    return ["".join(r) for r in g]


def encode_fumen(colors, comment=""):
    return _fumen.encode([{"colors": colors, "under": None, "op": None, "comment": comment,
                           "flags": {"lock": True, "mirror": False, "colorize": True, "rise": False}}])


def mirror_colors(colors):
    return ["".join(pathfind.MIRROR_PIECE.get(c, c) for c in r[::-1]) for r in colors]


def keys(colors):
    """-> (색 키, 모양 키), 각각 거울 중 작은 쪽(거울 동치). 모양 키는 색을 무시한 칸 점유."""
    def occ(cs):
        return "|".join(r.translate({ord(c): "#" for c in "XIOTSZLJ"}) for r in cs)
    a, b = colors, mirror_colors(colors)
    return min("|".join(a), "|".join(b)), min(occ(a), occ(b))


def existing_keys(builds):
    ck, sk, fs = set(), set(), set()
    for b in builds:
        for fm in (b.get("fumen") or {}).get("pages") or []:
            fs.add(fm)
            try:
                pages = _fumen.decode(fm)
            except Exception:
                continue
            for pg in pages:
                cols = pg.get("colors")
                if cols:
                    c, s = keys([r.ljust(10, "_")[:10] for r in cols])
                    ck.add(c)
                    sk.add(s)
    return ck, sk, fs


def search(builds, max_nodes=MAX_NODES, time_ms=TIME_MS):
    """-> (후보 목록, stats). 후보 = {colors, kinds, order, key}. 열거 순서가 고정이라 같은 입력이면 같은 결과다."""
    ck, sk, _ = existing_keys(builds)
    t0 = time.time()
    seen, cands = set(), []
    st = {"stacks": 0, "tsd_stacks": 0, "dup_existing": 0, "dup_self": 0, "truncated": False, "nodes": 0}
    for chosen, nodes in enumerate_stacks(max_nodes):
        st["nodes"] = nodes
        if (time.time() - t0) * 1000 > time_ms:
            st["truncated"] = True
            break
        st["stacks"] += 1
        # 칸 집합 순서와 무관하게 하드드롭 순서로 놓을 수 있는지는 coverage가 판정한다(도달 불가면 value 0)
        cs = set().union(*(t[4] for t in chosen))
        rows = _rows_of(cs)
        kinds = t_outputs(rows)
        if not kinds:
            continue
        st["tsd_stacks"] += 1
        colors = layout_rows(chosen)
        c, sh = keys(colors)
        if c in ck or sh in sk:
            st["dup_existing"] += 1
            continue
        if sh in seen:
            st["dup_self"] += 1
            continue
        seen.add(sh)
        # 대표 방향은 거울 중 사전순으로 작은 쪽(결정적)
        rep = min(colors, mirror_colors(colors), key=lambda x: "|".join(x))
        cands.append({"family": "tsd", "colors": rep, "kinds": sorted(kinds), "order": sorted(t[0] for t in chosen), "key": sh})
    if st["nodes"] >= max_nodes:
        st["truncated"] = True
    st["candidates"] = len(cands)
    return cands, st


def tst_slots():
    """T가 세로로 서서 줄 0~2를 모두 지나는 배치(= TST 슬롯). 3칸 막대의 열이 4 이하인 것만(좌우 거울은 같은 후보로 본다)."""
    out = []
    for x, y, r, cs in _placements("T", TST_H):
        if {cy for _, cy in cs} == {0, 1, 2}:
            col = next(c for c in range(10) if sum((c, yy) in cs for yy in range(3)) == 3)
            if col <= 4:
                out.append((col, cs))
    return out


def enumerate_tst_stacks(st, max_nodes=TST_NODES):
    """T 슬롯을 고정하고 줄 0~2의 나머지 26칸을 T 제외 피스(같은 피스 최대 2개)로 정확 피복한다(7피스는 줄 3+ 칸이 정확히 2개).
    7피스이면 줄 3 이상에만 놓인 피스 1개를 더 얹을 수 있다(8피스, 지붕). 고정 순서 열거, 슬롯마다 노드 상한.
    -> generator of (placements, col). st["tst_nodes"]에 노드 합, st["tst_slots_truncated"]에 상한에 닿은 슬롯 수."""
    pl = {p: _placements(p, TST_H) for p in PIECES_NO_T}
    for col, tcells in tst_slots():
        req = frozenset((x, y) for y in range(3) for x in range(10)) - tcells
        nodes = [0]

        def roof(covered, cnt, chosen):
            for p in PIECES_NO_T:
                if cnt.get(p, 0) >= 2:
                    continue
                for x, y, r, cs in pl[p]:
                    if min(cy for _, cy in cs) >= 3 and not (cs & covered) and not (cs & tcells):
                        nodes[0] += 1
                        yield chosen + [(p, x, y, r, cs)]

        def rec(covered, cnt, chosen):
            nodes[0] += 1
            if nodes[0] > max_nodes:
                return
            todo = req - covered
            if not todo:
                if len(chosen) == TST_MAX_PIECES:
                    yield chosen
                elif len(chosen) == TST_MAX_PIECES - 1 and len(covered - req) == 2:
                    yield chosen
                    yield from roof(covered, cnt, chosen)
                return
            if len(chosen) >= TST_MAX_PIECES:
                return
            c0 = min(todo, key=lambda c: (c[1], c[0]))
            for p in PIECES_NO_T:
                if cnt.get(p, 0) >= 2:
                    continue
                for x, y, r, cs in pl[p]:
                    if c0 in cs and not (cs & covered) and not (cs & tcells):
                        c2 = covered | cs
                        if len(c2 - req) <= 6:
                            yield from rec(c2, {**cnt, p: cnt.get(p, 0) + 1}, chosen + [(p, x, y, r, cs)])

        for chosen in rec(frozenset(), {}, []):
            yield chosen, col
        st["tst_nodes"] = st.get("tst_nodes", 0) + nodes[0]
        if nodes[0] > max_nodes:
            st["tst_slots_truncated"] = st.get("tst_slots_truncated", 0) + 1


def tst_outputs(rows, rules=None):
    """스택 위에서 T가 줄 3개를 지우는 T-스핀(core.reachable spin=="full")을 낼 수 있는지 -> {"TST"} 또는 빈 집합."""
    rules = rules or Rules()
    for m in reachable(rows, "T", rules, dedupe_cells=True):
        if m.spin == "full" and bits.lock_cells(rows, piece_cells("T", m.x, m.y, m.r))[1] == 3:
            return {"TST"}
    return set()


def search_tst(builds, st=None, time_ms=TIME_MS, max_nodes=TST_NODES):
    """TST 후보. 값싼 필요조건(슬롯 열 위 줄 3/4에 칸이 있음 = 세로 T가 위에서 그냥 떨어질 수 없음)을 통과한 스택만 core.reachable로 확인한다.
    -> (후보, stats). 이 필요조건 때문에 열거는 완전하지 않다(다른 킥 경로의 TST는 놓칠 수 있음)."""
    ck, sk, _ = existing_keys(builds)
    st = st if st is not None else {}
    t0 = time.time()
    seen, cands = set(), []
    st.update(tst_stacks=0, tst_spin_stacks=0, tst_dup_existing=0, tst_dup_self=0, tst_truncated=False)
    for chosen, col in enumerate_tst_stacks(st, max_nodes):
        if (time.time() - t0) * 1000 > time_ms:
            st["tst_truncated"] = True
            break
        st["tst_stacks"] += 1
        cs = set().union(*(t[4] for t in chosen))
        if (col, 3) not in cs and (col, 4) not in cs:
            continue
        rows = _rows_of(cs)
        if not tst_outputs(rows):
            continue
        st["tst_spin_stacks"] += 1
        colors = layout_rows(chosen)
        c, sh = keys(colors)
        if c in ck or sh in sk:
            st["tst_dup_existing"] += 1
            continue
        if c in seen:  # 같은 모양이라도 피스 배정이 다르면 커버리지가 달라 색 키로만 중복 제거한다
            st["tst_dup_self"] += 1
            continue
        seen.add(c)
        rep = min(colors, mirror_colors(colors), key=lambda x: "|".join(x))
        cands.append({"family": "tst", "colors": rep, "kinds": ["TST"], "order": sorted(t[0] for t in chosen), "key": sh})
    if st.get("tst_slots_truncated"):
        st["tst_truncated"] = True
    st["tst_candidates"] = len(cands)
    return cands, st


def dt_sequence(rows, rules=None):
    """보드에서 TSD(spin full, 2줄) 다음, 줄이 지워진 보드에서 TST(spin full, 3줄)가 이어지는지 core 규칙으로 시뮬레이션한다.
    -> None 또는 (rows_after_tsd, tsd_move, tst_move)"""
    rules = rules or Rules()
    for m in reachable(rows, "T", rules, dedupe_cells=True):
        if m.spin != "full":
            continue
        nr, lines = bits.lock_cells(rows, piece_cells("T", m.x, m.y, m.r))
        if lines != 2:
            continue
        for m2 in reachable(nr, "T", rules, dedupe_cells=True):
            if m2.spin == "full" and bits.lock_cells(nr, piece_cells("T", m2.x, m2.y, m2.r))[1] == 3:
                return nr, m, m2
    return None


def dt_probe(tst_cands, max_list=None, rules=None, max_h=DT_MAX_H):
    """DT 정확 열거는 불가능하다(TSD 바닥 16칸 + TST 26칸 >= 42칸 = 최소 11피스인데 교차검증 상한은 k+1=9).
    TST 후보 스택의 0~max_h번째 줄 사이에 TSD 두 줄(슬롯 열 c=1..8, T가 아래/위를 향하는 두 모양)을 끼워 넣고 TSD -> TST 순서가 시뮬레이션으로
    이어지는 보드만 모은다. TSD가 끼운 두 줄만 지워 원래 TST 스택으로 돌아와야 한다.
    (예전 프로브는 두 줄을 항상 맨 아래에 깔아 T가 들어갈 길이 없었다: TST 스택은 슬롯 열 위(줄 3/4)가 막혀 있고 나머지 열은 줄 2까지 차 있어
    바닥 TSD 슬롯으로 내려갈 수 없다. 끼워 넣는 높이를 바꾸면 TSD 슬롯이 TST 스택의 빈 열 쪽에서 열린다.)
    피스 분해와 커버리지는 없다(끼운 줄은 회색 칸). -> (probed, found 목록(정렬됨, max_list 있으면 앞 max_list개), found 총수)"""
    probed, found = 0, []
    for cand in tst_cands:
        stack = [r.ljust(10, "_")[:10] for r in cand["colors"]]
        srows = _rows_of({(x, y) for y, r in enumerate(stack) for x, ch in enumerate(r) if ch != "_"})
        for h in range(0, min(len(srows), max_h) + 1):
            for c in range(1, 9):
                a, b = bits.FULL & ~(1 << c), bits.FULL & ~(7 << (c - 1))
                for ori, pair in enumerate(((a, b), (b, a))):  # 0: T가 아래를 향함, 1: 위를 향함
                    probed += 1
                    res = dt_sequence(srows[:h] + pair + srows[h:], rules)
                    if not res or res[0] != srows:
                        continue
                    gray = ["".join("X" if (m >> x) & 1 else "_" for x in range(10)) for m in pair]
                    colors = stack[:h] + gray + stack[h:]
                    found.append({"family": "dt", "c": c, "h": h, "tsd_up": bool(ori), "stack_key": cand["key"],
                                  "fumen": encode_fumen(colors, "solver.discover dt probe"),
                                  "coverage": None, "output": {"kind": "DT", "sequence": ["TSD", "TST"]},
                                  "note": "TSD then TST verified by core.reachable/bits.lock_cells simulation (TSD clears only the inserted 2 rows); no piece decomposition or coverage (needs >= 11 pieces + 2 T)"})
    found.sort(key=lambda d: (d["h"], d["stack_key"], d["c"], d["tsd_up"]))
    return probed, found[:max_list], len(found)


def dt_diverse(found, n):
    """스택(stack_key)마다 가장 앞선 것 하나씩 -> 앞 n개(결정적)"""
    seen, out = set(), []
    for d in found:
        if d["stack_key"] not in seen:
            seen.add(d["stack_key"])
            out.append(d)
    return out[:n]


def pc_colors(til):
    """피복 [(piece, cells)] -> fumen 색 행(아래부터 4줄)"""
    g = [["_"] * 10 for _ in range(4)]
    for p, cs in til:
        for x, y in cs:
            g[y][x] = p
    return ["".join(r) for r in g]


def mirror_tiling(til):
    return [(pathfind.MIRROR_PIECE[p], frozenset((9 - x, y) for x, y in cs)) for p, cs in til]


def pc_item(til, rules=None):
    """피복 하나 -> coverage_report 비슷한 항목(표준+거울 DAG, 줄 제거 시뮬레이션, 큐 11개까지 정확 DP + 열거 교차검증)."""
    k = len(til)
    std = [pc.PCTarget(til, rules)]
    mir = [pc.PCTarget(mirror_tiling(til), rules)]
    uni = coverage.Model(std + mir)
    v_uni = coverage.coverage_exact(uni)
    v_enum = pc.enumerate_queues(uni, k + 1)
    return {"method": "exact_dp_pc_tiling", "k": k, "pieces": dict(sorted(collections.Counter(p for p, _ in til).items())),
            "value": v_uni,
            "values": {"standard": coverage.coverage_exact(coverage.Model(std)), "mirror_union": v_uni,
                       "mirror_union_harddrop_only": coverage.coverage_exact(coverage.Model(std + mir, mode="drop")),
                       "mirror_union_no_hold": coverage.coverage_exact(coverage.Model(std + mir, hold=False), steps=k)},
            "assumptions": {"hold": 1, "mirror": True, "slack": 0, "preview": "full", "reach": "core.reachable", "steps": k + 1,
                            "line_clears": "simulated (solver.pc.PCTarget)",
                            "scope": "this single 10-piece tiling (+ mirror); other PC tilings and PCs longer than 10 pieces are not counted"},
            "cross_check": {"enumerated": v_enum, "matches_dp": abs(v_enum - v_uni) < 1e-9, "steps": k + 1},
            "caveats": ["lower bound: one tiling + mirror only", "fumen is a filled 10x4 rectangle; same-color neighbours are ambiguous, the exact decomposition is in report.tiling"],
            "tiling": [{"piece": p, "cells": sorted([x, y] for x, y in cs)} for p, cs in til]}


def search_pc(builds, st, time_ms=TIME_MS):
    """PC 후보. 10x4를 피스 10개(같은 종류 최대 2)로 정확 피복하는 모든 방법을 고정 순서로 열거(47,700개)하고 고정 간격 표본 PC_SAMPLE개를
    하드드롭 간선만 쓰는 빠른 DAG(줄 제거 포함)로 점수 매긴 뒤 상위 PC_POOL개를 tier2 포함 전체 DAG로 다시 점수 매긴다.
    -> ([(value, til)] 점수순, stats). 열거는 전체지만 점수는 표본이라 최선의 PC 피복을 보장하지 않는다."""
    ck, _, _ = existing_keys(builds)
    t0 = time.time()
    til = list(pc.enumerate_tilings())
    st.update(pc_tilings=len(til), pc_truncated=False, pc_sampled=0, pc_fast_positive=0)
    stride = max(1, len(til) // PC_SAMPLE)
    fast, seen = [], set()
    for i in range(0, len(til), stride):
        if (time.time() - t0) * 1000 > time_ms:
            st["pc_truncated"] = True
            break
        t = til[i]
        c, _ = keys(pc_colors(t))
        if c in ck or c in seen:
            continue
        seen.add(c)
        st["pc_sampled"] += 1
        v = coverage.coverage_exact(coverage.Model([pc.PCTarget(t, tier2=False), pc.PCTarget(mirror_tiling(t), tier2=False)]))
        if v > 0:
            fast.append((v, i))
    st["pc_fast_positive"] = len(fast)
    fast.sort(key=lambda t: (-t[0], t[1]))
    pool = []
    for _, i in fast[:PC_POOL]:
        t = til[i]
        uni = coverage.Model([pc.PCTarget(t), pc.PCTarget(mirror_tiling(t))])
        pool.append((coverage.coverage_exact(uni), i))
    pool.sort(key=lambda t: (-t[0], t[1]))
    return [(v, til[i]) for v, i in pool], st


def pc_finalize(pool, n_out=PC_N_OUT, min_cov=PC_MIN_COVERAGE):
    """점수 순으로 열거 교차검증(pc_item)을 통과한 것만 확정 -> (entries, rejected)"""
    entries, rejected = [], []
    for v, t in pool:
        if len(entries) >= n_out:
            break
        if v < min_cov:
            continue
        colors = pc_colors(t)
        fm = encode_fumen(colors, "solver.discover pc")
        if _fumen.decode(fm)[0]["colors"] != colors:
            rejected.append((fm, "fumen round-trip mismatch"))
            continue
        item = pc_item(t)
        if item["cross_check"]["matches_dp"] is not True or item["value"] < min_cov:
            rejected.append((fm, "cross-check mismatch"))
            continue
        c, _ = keys(colors)
        entries.append(make_entry({"family": "pc", "colors": colors, "kinds": ["PC"], "key": c}, item, fm))
    return entries, rejected


def make_dt_entry(d):
    cid = "disc-dt-" + hashlib.sha1(d["fumen"].encode()).hexdigest()[:8]
    return {
        "id": cid, "family": "dt", "generator": {"id": GENERATORS["dt"], "tool": "solver.discover"},
        "names": [f"Discovered {cid[5:]}"], "name_ko": None, "category": "opener",
        "phase": {"bag": None, "stage": "opening"},
        "fumen": {"pages": [d["fumen"]], "verified": False, "source": "solver.discover", "page_count": 1,
                  "note": "회색 칸은 TSD 두 줄(피스 분해 없음), 색 칸은 TST 스택. 시뮬레이션 프로브이며 외부 출처 없음"},
        "variants": [], "mirror": None,
        "requires": {"pieces_any": None, "first_n": None, "hold_needed": None, "mirror_ok": True,
                     "note": "T 2개 + 11피스 이상 필요(정확 열거 불가). 피스 요구량을 계산하지 않았다"},
        "coverage": {"value": None, "kind": "none", "basis": None, "source": None, "verified": False, "computed": None, "assumptions": None,
                     "report": {"method": "unsupported", "value": None,
                                "reason": "DT needs >= 11 pieces + 2 T (k+1 >= 13): beyond the enumeration cross-check limit and mid-build line clears are not simulated by solver.pathfind"}},
        "output": {"attack_lines": None, "kind": "DT", "sequence": ["TSD", "TST"], "pc": False, "b2b_after": None,
                   "pc_chance": None, "t_spin_kinds": ["TSD", "TST"]},
        "difficulty": None, "memorization": None, "memorization_basis": None,
        "rating": {"tier_hint": None, "source": "editorial"},
        "followups": [], "prereqs": [], "tags": ["discovered", "unreviewed", "dt"],
        "text": {"summary_ko": "solver.discover 프로브가 찾은 미검토 DT 모양. TSD 후 TST가 이어지는 것을 core 규칙 시뮬레이션으로만 확인했고 커버리지는 계산하지 못했다(null). 플레이 가치는 검토되지 않았다.",
                 "strengths_ko": None, "weaknesses_ko": None, "counters_ko": None},
        "sources": [{"url": "https://github.com/DameDeveloper/tetrio-coach", "title": "solver.discover (this repository)",
                     "accessed": None, "kind": "tool", "claims": [], "note": "discovered by solver.discover; unreviewed"}],
        "status": "unverified", "legacy_ref": None,
        "execution": {"soft_drop": None, "note": None, "source": None},
        "audience": {"level": None, "note": None, "source": None},
        "conflicts": [], "warnings": [],
    }


def cheap_score(cand):
    fm = encode_fumen(cand["colors"])
    try:
        tg = pathfind.build_targets(fm, 0, None, mirror=True)
    except pathfind.Unsupported:
        return None
    if tg["k"] is None:
        return None
    return coverage.coverage_exact(coverage.Model(tg["standard"] + tg["mirror"]))


def make_entry(cand, item, fumen_str):
    pcs = sorted(p for p, n in item["pieces"].items() for _ in range(n))  # 같은 피스 중복(TST)은 개수만큼
    fam = cand["family"]
    is_pc = fam == "pc"
    kinds = cand["kinds"]
    cid = "disc-" + ("" if fam == "tsd" else fam + "-") + hashlib.sha1(cand["key"].encode()).hexdigest()[:8]  # tsd id는 기존 그대로
    return {
        "id": cid, "family": fam, "generator": {"id": GENERATORS[fam], "tool": "solver.discover"},
        "names": [f"Discovered {cid[5:]}"], "name_ko": None, "category": "opener",
        "phase": {"bag": 1, "stage": "opening"},  # PC는 bag 1에서 시작해 둘째 bag 앞쪽까지 쓴다
        "fumen": {"pages": [fumen_str], "verified": False, "source": "solver.discover", "page_count": 1,
                  "note": "solver.discover가 생성한 색칠 도해(fumen 한 페이지). 외부 출처 없음"},
        "variants": [], "mirror": None,
        "requires": {"pieces_any": [{"pieces": pcs}], "first_n": None, "hold_needed": True, "mirror_ok": True,
                     "note": ("10피스 전부(같은 피스는 개수만큼)가 필요하고 큐 11개(홀드 1) 안에서 쌓아야 한다" if is_pc
                              else "도해의 피스들(T 제외, 같은 피스는 개수만큼)이 모두 필요. 마무리 T는 요구하지 않음")},
        "coverage": {"value": item["value"], "kind": "computed",
                     "basis": ("solver.pc exact DP (line clears simulated) mirror_union, hold 1, full preview, slack 0, this one 10-piece tiling only; spans 2 bags (11 queue pieces)" if is_pc
                               else "solver.coverage exact_dp mirror_union, hold 1, full preview, slack 0, fumen page 0 pieces only")
                      + ("; 같은 색 칸의 모든 분해를 변형으로 합집합(도해보다 넓을 수 있음); 2 bag에 걸침" if fam == "tst" else ""),
                     "source": "computed", "verified": False, "computed": item["value"],
                     "assumptions": item["assumptions"],
                     "report": {"method": item["method"], "k": item["k"], "values": item["values"],
                                "cross_check": item["cross_check"], "caveats": item["caveats"],
                                **({"tiling": item["tiling"]} if is_pc else {})}},
        "output": {"attack_lines": None, "kind": kinds[0], "sequence": [kinds[0]], "pc": is_pc, "b2b_after": None,
                   "pc_chance": None, "t_spin_kinds": [] if is_pc else kinds},
        "difficulty": None, "memorization": None, "memorization_basis": None,
        "rating": {"tier_hint": None, "source": "editorial"},
        "followups": [], "prereqs": [], "tags": ["discovered", "unreviewed"] + [k.lower() for k in kinds],
        "text": {"summary_ko": ("solver.discover가 찾은 미검토 PC 후보. 10x4를 피스 10개로 채우는 한 가지 피복(+거울)을 줄 제거를 시뮬레이션해 큐 11개(홀드 1, 완전 정보) 안에서 "
                                "쌓을 수 있는 확률(하한)만 계산했다. 플레이 가치는 검토되지 않았고 실제 TETR.IO와의 일치는 UNVERIFIED." if is_pc else
                                "solver.discover가 탐색으로 찾은 미검토 후보. 도해 스택 위에서 T가 " + "/".join(kinds)
                                + "을 낼 수 있음을 core 규칙으로 확인했을 뿐, 플레이 가치·후속 연결은 검토되지 않았다."),
                 "strengths_ko": None, "weaknesses_ko": None, "counters_ko": None},
        "sources": [{"url": "https://github.com/DameDeveloper/tetrio-coach", "title": "solver.discover (this repository)",
                     "accessed": None, "kind": "tool", "claims": [], "note": "discovered by solver.discover; unreviewed"}],
        "status": "unverified", "legacy_ref": None,
        "execution": {"soft_drop": None, "note": None, "source": None},
        "audience": {"level": None, "note": None, "source": None},
        "conflicts": [], "warnings": [],
    }


def finalize(cands, n_out=N_OUT, min_cov=MIN_COVERAGE, pool=SCORE_POOL, max_score=None):
    """후보 점수(앞 max_score개, 열거 순서) -> 상위 pool개를 compute_build로 확정, 교차검증 일치 + min_cov 이상만 -> (entries, rejected, 점수 통과 수)"""
    scored = []
    for c in cands[:max_score]:
        v = cheap_score(c)
        if v is not None and v >= min_cov:
            scored.append((v, c))
    scored.sort(key=lambda t: (-t[0], t[1]["key"]))
    entries, rejected = [], []
    for v, c in scored[:pool]:
        if len(entries) >= n_out:
            break
        fm = encode_fumen(c["colors"], "solver.discover")
        # 왕복 검사: decode한 색 행이 입력과 같아야 한다
        if _fumen.decode(fm)[0]["colors"] != c["colors"]:
            rejected.append((c["key"], "fumen round-trip mismatch"))
            continue
        item = coverage.compute_build({"id": "tmp", "status": "unverified", "fumen": {"pages": [fm]}, "requires": {"mirror_ok": True},
                                       "coverage": {}})
        cc = item.get("cross_check") or {}
        if item.get("method") != "exact_dp" or cc.get("matches_dp") is not True:
            rejected.append((c["key"], "not exact_dp / cross-check mismatch"))
            continue
        entries.append(make_entry(c, item, fm))
    return entries, rejected, len(scored)


def run(builds_path=BUILDS_PATH, max_nodes=MAX_NODES, time_ms=TIME_MS, n_out=N_OUT, tst_nodes=TST_NODES, tst_n_out=TST_N_OUT):
    builds = json.loads(Path(builds_path).read_text(encoding="utf-8"))["builds"]
    t0 = time.time()
    cands, st = search(builds, max_nodes, time_ms)
    t1 = time.time()
    entries, rejected, n_scored = finalize(cands, n_out)
    t2 = time.time()
    st.update(search_s=round(t1 - t0, 1), finalize_s=round(t2 - t1, 1), rejected=len(rejected), scored_ge_min=n_scored,
              existing_builds=len(builds))
    # TST
    tcands, _ = search_tst(builds, st, time_ms, tst_nodes)
    t3 = time.time()
    tentries, trej, tn = finalize(tcands, tst_n_out, TST_MIN_COVERAGE, SCORE_POOL, TST_SCORE_POOL)
    t4 = time.time()
    st.update(tst_search_s=round(t3 - t2, 1), tst_finalize_s=round(t4 - t3, 1), tst_rejected=len(trej), tst_scored_ge_min=tn)
    # DT (시뮬레이션 프로브)
    probed, dts_all, n_dt = dt_probe(tcands)
    dts = dt_diverse(dts_all, DT_MAX_LIST)
    dentries = [make_dt_entry(d) for d in dts[:DT_N_ENTRIES]]
    # 대체 경로: TSD 후보 스택 자체 위에서 TSD 다음 TST가 이어지는지
    n_dt_tsd = sum(1 for c in cands if dt_sequence(_rows_of({(x, y) for y, r in enumerate(c["colors"]) for x, ch in enumerate(r) if ch != "_"})))
    t5 = time.time()
    st.update(dt_probed=probed, dt_sequences=n_dt, dt_from_tsd_candidates=len(cands), dt_from_tsd_found=n_dt_tsd, dt_s=round(t5 - t4, 1))
    # PC
    pool, _ = search_pc(builds, st, time_ms)
    pentries, prej = pc_finalize(pool)
    st.update(pc_rejected=len(prej), pc_pool=len(pool), pc_s=round(time.time() - t5, 1), total_s=round(time.time() - t0, 1))
    return {"schema": "builds/1", "generator": {"tool": "solver.discover", "version": "d3", "max_nodes": max_nodes,
                                                "families": GENERATORS},
            "note": "unreviewed candidates; verified:false means computed by solver, not that the build is good play",
            "stats": st, "builds": entries + tentries + pentries + dentries, "dt_probe": dts}


def report_md(doc):
    st = doc["stats"]
    L = ["# discovery_report (solver.discover)", "",
         "검토되지 않은 후보다. `verified:false`와 `coverage.source:\"computed\"`는 solver가 계산했다는 뜻이며 플레이 가치나 후속 연결은 검토하지 않았다.", "",
         "## 계열별 요약", "",
         f"- TSD: 열거 노드 {st['nodes']}(상한 {MAX_NODES}), 난수 없음(고정 순서 열거), 후보 스택 {st['stacks']}, T-스핀 가능 {st['tsd_stacks']}, "
         f"기존 빌드와 중복 {st['dup_existing']}, 자체 중복 {st['dup_self']}, 후보 {st['candidates']}, "
         f"커버리지 {MIN_COVERAGE:.0%} 이상 {st['scored_ge_min']}, 거절 {st['rejected']}, truncated={st['truncated']}",
         f"- TST: 슬롯 노드 {st['tst_nodes']}(슬롯당 상한 {TST_NODES}, 상한에 닿은 슬롯 {st.get('tst_slots_truncated', 0)}), 스택 {st['tst_stacks']}, "
         f"TST 가능 {st['tst_spin_stacks']}, 기존 중복 {st['tst_dup_existing']}, 자체 중복 {st['tst_dup_self']}, 후보 {st['tst_candidates']}, "
         f"커버리지 {TST_MIN_COVERAGE} 이상 {st['tst_scored_ge_min']}, 거절 {st['tst_rejected']}, truncated={st['tst_truncated']}",
         f"- DT: 정확 열거 불가(아래 한계). TST 후보 x TSD 두 줄 삽입 위치(높이 0~{DT_MAX_H}) x 슬롯 열 x 방향 {st['dt_probed']}개를 시뮬레이션해 TSD->TST가 이어지는 보드 {st['dt_sequences']}개"
         f"(스택 종류별 대표 {len(doc.get('dt_probe') or [])}개는 `dt_probe`, 앞 {DT_N_ENTRIES}개는 커버리지 null인 builds 항목). TSD 후보 {st['dt_from_tsd_candidates']}개 스택 자체에서 TST가 이어지는 것 {st['dt_from_tsd_found']}개",
         f"- PC: 10x4 피복(같은 피스 최대 2개) 열거 {st['pc_tilings']}개, 고정 간격 표본 {st['pc_sampled']}개를 하드드롭 DAG로 점수(양수 {st['pc_fast_positive']}개), 상위 {st['pc_pool']}개를 전체 DAG로 재점수 후 "
         f"열거 교차검증 통과 {sum(1 for b in doc['builds'] if b['family'] == 'pc')}개 확정, 거절 {st['pc_rejected']}, truncated={st['pc_truncated']}",
         f"- 소요: TSD 탐색 {st['search_s']}s + 확정 {st['finalize_s']}s, TST 탐색 {st['tst_search_s']}s + 확정 {st['tst_finalize_s']}s, DT {st['dt_s']}s, PC {st['pc_s']}s, 합계 {st['total_s']}s", "",
         "| id | family | 출력 | 피스 | mirror_union | standard | drop-only | no-hold | 열거 일치 | fumen |", "|---|---|---|---|---|---|---|---|---|---|"]
    for b in doc["builds"]:
        r = b["coverage"]["report"]
        if r["method"] == "unsupported":
            continue
        v = r["values"]
        L.append(f"| {b['id']} | {b['family']} | {b['output']['kind']} | {''.join(b['requires']['pieces_any'][0]['pieces'])} (k={r['k']}) | "
                 f"{v['mirror_union']:.4f} | {v['standard']:.4f} | {v['mirror_union_harddrop_only']:.4f} | {v['mirror_union_no_hold']:.4f} | "
                 f"{r['cross_check']['matches_dp']} | `{b['fumen']['pages'][0]}` |")
    n = {f: sum(1 for b in doc["builds"] if b["family"] == f) for f in GENERATORS}
    L += ["", f"TSD 후보 {n['tsd']}개 (요구 3개 이상: {'충족' if n['tsd'] >= 3 else '미달'}), TST 후보 {n['tst']}개, PC 후보 {n['pc']}개, DT(커버리지 null) {n['dt']}개.", ""]
    if doc.get("dt_probe"):
        L += ["## DT 프로브 (TSD 두 줄을 TST 스택 사이에 끼운 보드, 시뮬레이션만)", "", "| 삽입 높이 h | 슬롯 열 c | T 방향 | 출력 | fumen |", "|---|---|---|---|---|"]
        L += [f"| {d['h']} | {d['c']} | {'위' if d['tsd_up'] else '아래'} | TSD -> TST | `{d['fumen']}` |" for d in doc["dt_probe"]]
        L.append("")
    L += ["## 한계",
          "- TSD: T가 아래를 향한 TSD 슬롯(아래 두 줄 16칸을 T 제외 서로 다른 피스로 피복, 위에 최대 2피스)만 열거한다.",
          "- TST: 세로 T가 줄 0~2를 지나는 슬롯(막대 열 0~4, 나머지는 거울)을 고정하고 나머지 26칸을 같은 피스 최대 2개(2 bag)로 피복(7피스, 또는 줄 3 이상의 지붕 피스 1개를 더해 8피스). "
          "슬롯 열 위 줄 3/4에 칸이 있는 스택만 core.reachable로 검사하므로 다른 킥 경로의 TST는 놓칠 수 있다. 8피스라 커버리지가 낮다(0 초과 하한만 둠). "
          "T 피스는 요구하지 않으므로 실제 성공률은 이보다 낮다.",
          "- DT: TSD 두 줄(16칸) + TST 26칸으로 최소 11피스 + T 2개(k+1>=13)라 정확 열거·커버리지를 만들 수 없다(coverage null). 프로브는 TSD가 끼운 두 줄만 지워 TST 스택으로 돌아오는 보드만 센다. "
          "예전 프로브(0개)의 원인: TSD 두 줄을 항상 TST 스택 맨 아래에 깔았는데, TST 스택은 슬롯 열 위(줄 3/4)가 막혀 있고 다른 열은 줄 2까지 차 있어 T가 바닥 슬롯에 들어갈 수 없었다.",
          "- PC: 4줄 PC는 피복(10x4 직사각형을 피스 10개로) + 줄 제거를 시뮬레이션하는 순서 DAG(solver.pc.PCTarget)로 정확 계산한다(큐 11개, 홀드 1, 완전 정보). 후보는 피복 하나(+거울)이므로 같은 PC를 만드는 다른 피복, 10피스 초과 PC(예: 15피스 6줄)는 세지 않는 하한이다. "
          "피복은 열거 전체(47,700)지만 점수는 고정 간격 표본이라 최선의 PC 피복이라는 보장이 없다. 높이 4 제한(칸이 있는 줄 수 <= 4)은 10피스 PC에 대해 정확하다.",
          "- 출력 종류는 도해 스택 위에서 T가 해당 T-스핀(core.reachable의 spin==full, 2/3줄)을 낼 수 있다는 사실뿐이다. 공격량·B2B·후속은 계산하지 않았다.",
          "- 커버리지는 하한 성격(fumen 한 배치 모양+거울, 홀드 1, 완전 정보, slack 0)이며 공개 수치와 같은 양이 아니다.",
          "- researcher 승격 전에는 `data/builds/builds.json`에 들어가지 않는다."]
    return chr(10).join(L) + chr(10)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="python -m solver.discover")
    ap.add_argument("--builds", default=str(BUILDS_PATH))
    ap.add_argument("--max-nodes", type=int, default=MAX_NODES)
    ap.add_argument("--time-ms", type=int, default=TIME_MS)
    ap.add_argument("--n", type=int, default=N_OUT)
    ap.add_argument("--out", default=str(OUT_JSON))
    ap.add_argument("--report", default=str(OUT_REPORT))
    a = ap.parse_args(argv)
    doc = run(a.builds, a.max_nodes, a.time_ms, a.n)
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(a.report).write_text(report_md(doc), encoding="utf-8")
    print(json.dumps(doc["stats"]), len(doc["builds"]), "candidates", len(doc["dt_probe"]), "dt probes")


if __name__ == "__main__":
    main()
