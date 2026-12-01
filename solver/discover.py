"""새 빌드 후보 발굴(결정적 시드 탐색). 계열: tsd(아래 설명), tst(3줄 슬롯, 아래 enumerate_tst_stacks), dt(TSD->TST 시뮬레이션 프로브, 엔트리 없음). pc(7피스 모양 고정 PC 모델, solver.pc).

[TSD 계열]

방법: 빈 필드에서 T를 뺀 5~6개 피스(서로 다른 피스)를 무작위 순서로 하드드롭 배치한다(줄 제거 없음, 높이 <= MAX_H, 덮인 빈칸 <= MAX_HOLES).
완성된 스택 위에서 T가 core.reachable로 T-스핀 더블/트리플(spin == "full")을 낼 수 있는 것만 남긴다 -> 출력 종류(TSD/TST).
모양(거울 포함)이 data/builds/builds.json과 같거나 서로 같으면 버린다. 남은 후보를 solver.coverage의 정확 DP로 점수를 매기고
상위 후보만 compute_build(교차검증 포함)로 확정한다. 교차검증이 일치하지 않는 후보는 쓰지 않는다.
후보는 검토되지 않은 것이다: `verified:false`는 "solver가 계산했다"는 뜻이지 플레이 가치의 검증이 아니다.
"""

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
GENERATORS = {"tsd": "discover.tsd-slot.v1", "tst": "discover.tst-slot.v1", "dt": "discover.dt-probe.v1", "pc": "discover.pc-shape.v1"}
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
# PC 계열(solver.pc 모양 고정 모델): 구멍 12칸(3피스) 후보 중 고정 의사난수 순서로 PC_TILE_MAX개에만 정확 피복(7피스 각 1개)을 시도한다.
PC_TILE_MAX = 40_000
PC_TAIL_MIN = 1        # 구멍 12칸을 3피스로 피복하는 피스 종류 조합(최대 84) 수의 하한(기하 대리 점수)
PC_POOL = 16           # 정확 DP(pc.shape_coverage)를 돌릴 후보 수 상한
PC_N_OUT = 4
PC_MIN_COVERAGE = 0.01
PC_XCHECK_N = 300      # 후보당 교차검증 표본(고정 시드). 전수 일치가 아니다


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


def dt_probe(tst_cands, max_list=DT_MAX_LIST, rules=None):
    """DT 정확 열거는 불가능하다(TSD 바닥 16칸 + TST 26칸 >= 42칸 = 최소 11피스인데 교차검증 상한은 k+1=9).
    대신 TST 후보 스택 아래에 TSD 바닥 두 줄(슬롯 열 c=1..8)을 깔고 TSD -> TST 순서가 시뮬레이션으로 이어지는 보드만 모은다.
    피스 분해와 커버리지는 없다(바닥은 회색 칸). -> (probed, found 목록 앞 max_list개, found 총수)"""
    probed, found = 0, []
    for cand in tst_cands:
        stack = [r.ljust(10, "_")[:10] for r in cand["colors"]]
        srows = _rows_of({(x, y) for y, r in enumerate(stack) for x, ch in enumerate(r) if ch != "_"})
        for c in range(1, 9):
            base = (bits.FULL & ~(1 << c), bits.FULL & ~(7 << (c - 1)))
            probed += 1
            if dt_sequence(base + srows, rules):
                colors = ["".join("X" if (b >> x) & 1 else "_" for x in range(10)) for b in base] + stack
                found.append({"family": "dt", "c": c, "stack_key": cand["key"], "fumen": encode_fumen(colors, "solver.discover dt probe"),
                              "coverage": None, "output": {"kind": "DT", "sequence": ["TSD", "TST"]},
                              "note": "TSD then TST verified by core.reachable/bits.lock_cells simulation; no piece decomposition or coverage (needs >= 11 pieces + 2 T)"})
    found.sort(key=lambda d: (d["stack_key"], d["c"]))
    return probed, found[:max_list], len(found)


# ---------------- PC 계열 (solver.pc: 이 7피스 모양으로 PC에 도달 가능한 큐의 비율) ----------------
PIECES_ALL = "IOTSZLJ"
_PC_PL = {p: _placements(p, 4) for p in PIECES_ALL}
_FULL40 = (1 << 40) - 1
_NOT_LEFT = sum(1 << i for i in range(40) if i % 10 != 0)
_NOT_RIGHT = sum(1 << i for i in range(40) if i % 10 != 9)


def _regions_ok(comp):
    """남은 칸의 연결 영역이 모두 4의 배수 크기인가(7피스가 타일링하려면 필요)"""
    while comp:
        reg = comp & -comp
        while True:
            nr = (reg | ((reg << 1) & _NOT_LEFT) | ((reg >> 1) & _NOT_RIGHT) | (reg << 10) | (reg >> 10)) & comp
            if nr == reg:
                break
            reg = nr
        if bin(reg).count("1") % 4:
            return False
        comp &= ~reg
    return True


def _mask_cells(m):
    return {(i % 10, i // 10) for i in range(40) if (m >> i) & 1}


_BY_MIN = {}
for _p in PIECES_ALL:
    for _x, _y, _r, _cs in _PC_PL[_p]:
        _BY_MIN.setdefault((_p, min(_cs, key=lambda c: (c[1], c[0]))), []).append(_cs)


def _tilings(cellset):
    """cellset(28칸)을 I,O,T,S,Z,L,J 각 1개로 정확 피복하는 모든 방법 -> [[(piece, cells), ...]] (결정적 순서)"""
    out = []

    def rec(rem, used, chosen):
        if not rem:
            out.append(list(chosen))
            return
        c0 = min(rem, key=lambda c: (c[1], c[0]))
        for p in PIECES_ALL:
            if p in used:
                continue
            for cs in _BY_MIN.get((p, c0), ()):
                if cs <= rem:
                    chosen.append((p, cs))
                    rec(rem - cs, used | {p}, chosen)
                    chosen.pop()
    rec(frozenset(cellset), frozenset(), [])
    return out


def _hole_multisets(cellset):
    """구멍 12칸을 테트로미노 3개로 피복하는 서로 다른 피스 종류 조합(중복 허용, 정렬 튜플)의 수. 줄 제거/도달성은 보지 않는 기하 대리 점수"""
    found = set()

    def rec(rem, chosen):
        if not rem:
            found.add(tuple(sorted(chosen)))
            return
        c0 = min(rem, key=lambda c: (c[1], c[0]))
        for p in PIECES_ALL:
            for cs in _BY_MIN.get((p, c0), ()):
                if cs <= rem:
                    rec(rem - cs, chosen + [p])
    rec(frozenset(cellset), [])
    return len(found)


def pc_hole_sets():
    """구멍 12칸 = 서로 겹치지 않는 3개 테트로미노 합집합. 모든 줄에 구멍 >=1(줄 제거 없음), 남은 28칸 영역 크기 %4 == 0.
    -> 정렬된 비트마스크 목록 (40비트, 비트 y*10+x)"""
    masks = sorted({sum(1 << (cy * 10 + cx) for cx, cy in cs) for p in PIECES_ALL for _x, _y, _r, cs in _PC_PL[p]})
    row = (1 << 10) - 1
    uni = set()
    for i, a in enumerate(masks):
        for j in range(i + 1, len(masks)):
            b = masks[j]
            if a & b:
                continue
            ab = a | b
            for k in range(j + 1, len(masks)):
                c = masks[k]
                if ab & c:
                    continue
                u = ab | c
                if all((u >> (10 * r)) & row for r in range(4)):
                    uni.add(u)
    return sorted(u for u in uni if _regions_ok(_FULL40 & ~u))


def search_pc(builds, tile_max=PC_TILE_MAX, time_ms=TIME_MS):
    """-> (후보 목록, stats). 후보 = {family:"pc", colors, key, tail}. 구멍 집합 순서는 고정 해시 순서라 결정적."""
    ck, sk, _ = existing_keys(builds)
    t0 = time.time()
    holes = pc_hole_sets()
    order = sorted(holes, key=lambda u: ((u * 2654435761) & 0xFFFFFFFF, u))
    st = {"pc_hole_sets": len(holes), "pc_tile_tried": 0, "pc_tiled": 0, "pc_dup_existing": 0, "pc_dup_self": 0, "pc_tail_low": 0,
          "pc_truncated": False}
    seen, cands = set(), []
    for u in order[:tile_max]:
        if (time.time() - t0) * 1000 > time_ms:
            st["pc_truncated"] = True
            break
        st["pc_tile_tried"] += 1
        comp = _mask_cells(_FULL40 & ~u)
        tl = _tilings(comp)
        if not tl:
            continue
        st["pc_tiled"] += 1
        tail = _hole_multisets(_mask_cells(u))
        if tail < PC_TAIL_MIN:
            st["pc_tail_low"] += 1
            continue
        for pls in tl:  # 같은 점유의 다른 피복 방법: 거울 포함 점유 키 중복 제거 후 첫 번째만 유지
            colors = layout_rows([(p, 0, 0, 0, cs) for p, cs in pls])
            c, sh = keys(colors)
            if c in ck or sh in sk:
                st["pc_dup_existing"] += 1
                continue
            if sh in seen:
                st["pc_dup_self"] += 1
                continue
            seen.add(sh)
            rep = min(colors, mirror_colors(colors), key=lambda x: "|".join(x))
            cands.append({"family": "pc", "colors": rep, "key": sh, "tail": tail})
            break
    st["pc_candidates"] = len(cands)
    return cands, st


PC_BASIS = ("solver.pc 모양 고정 모델: 이 7피스 모양으로 PC(4줄, 10피스)에 도달 가능한 큐의 비율. 제한 없는 PC율이 아니며 공개 PC 수치와 같은 양이 아니다. "
            "7-bag 앞 11피스, 홀드 1, 완전 정보, slack 0, 거울 합집합, 모양 7피스 뒤 임의 3피스(core.reachable+줄 제거)")


def make_pc_entry(cand, vals, xc, fumen_str):
    cid = "disc-pc-" + hashlib.sha1(cand["key"].encode()).hexdigest()[:8]
    e = make_entry({"family": "tsd", "key": cand["key"], "kinds": ["PC"]},
                   {"pieces": {p: 1 for p in PIECES_ALL}, "value": vals["mirror_union"], "assumptions": {}, "method": "pc_shape_dp", "k": 7,
                    "values": vals, "cross_check": {}, "caveats": []}, fumen_str)
    e["id"] = cid
    e["family"] = "pc"
    e["generator"] = {"id": GENERATORS["pc"], "tool": "solver.discover"}
    e["names"] = [f"Discovered PC {cid[8:]}"]
    e["tags"] = ["discovered", "unreviewed", "pc"]
    e["requires"]["note"] = "7피스(I,O,T,S,Z,L,J 각 1개)가 모두 필요하고 이어서 임의 3피스로 PC를 마무리해야 한다"
    e["output"].update(kind="PC", sequence=["PC"], pc=True, t_spin_kinds=[])
    e["text"]["summary_ko"] = ("solver.discover가 탐색으로 찾은 미검토 PC 모양 후보. 이 7피스 모양으로 PC에 도달 가능한 큐의 비율을 계산했을 뿐 "
                               "제한 없는 PC율이 아니며 플레이 가치·후속 연결은 검토되지 않았다.")
    e["coverage"].update(value=vals["mirror_union"], computed=vals["mirror_union"], basis=PC_BASIS,
                         assumptions={"hold": 1, "mirror": True, "slack": 0, "preview": "full", "reach": "core.reachable", "steps": pc.PC_STEPS,
                                      "scope": "7-piece shape (no line clear) + any 3 pieces to a 4-line PC; NOT the unrestricted PC rate"})
    e["coverage"]["report"] = {"method": "pc_shape_dp", "k": 7, "values": vals,
                               "cross_check": {"kind": "sampled_independent_dfs", "exhaustive": False, "hole_piece_multisets": cand["tail"], **xc},
                               "caveats": ["표본 교차검증이며 전수 일치가 아니다", "후보 모양이 표준 PC 오프너인지는 UNVERIFIED"]}
    return e


def finalize_pc(cands, n_out=PC_N_OUT, pool=PC_POOL, xcheck_n=PC_XCHECK_N):
    """기하 점수 상위 pool개를 pc.shape_coverage(정확 DP)로 계산해 mirror_union 내림차순으로, 표본 교차검증 불일치 0 + PC_MIN_COVERAGE 이상인 n_out개를 확정
    -> (entries, rejected)"""
    entries, rejected, scored = [], [], []
    for c in sorted(cands, key=lambda c: (-c["tail"], c["key"]))[:pool]:
        fm = encode_fumen(c["colors"], "solver.discover")
        if _fumen.decode(fm)[0]["colors"] != c["colors"]:
            rejected.append((c["key"], "fumen round-trip mismatch"))
            continue
        try:
            vals = pc.shape_coverage(fm)
        except pathfind.Unsupported as e:
            rejected.append((c["key"], "unsupported: " + str(e)))
            continue
        if vals["mirror_union"] < PC_MIN_COVERAGE:
            rejected.append((c["key"], "coverage below minimum"))
            continue
        scored.append((vals["mirror_union"], c, vals, fm))
    scored.sort(key=lambda t: (-t[0], t[1]["key"]))
    for _v, c, vals, fm in scored:
        if len(entries) >= n_out:
            break
        xc = pc.xcheck(fm, xcheck_n)
        if xc["mismatches"]:
            rejected.append((c["key"], "cross-check mismatch"))
            continue
        entries.append(make_pc_entry(c, vals, xc, fm))
    return entries, rejected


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
    kinds = cand["kinds"]
    cid = "disc-" + ("" if fam == "tsd" else fam + "-") + hashlib.sha1(cand["key"].encode()).hexdigest()[:8]  # tsd id는 기존 그대로
    return {
        "id": cid, "family": fam, "generator": {"id": GENERATORS[fam], "tool": "solver.discover"},
        "names": [f"Discovered {cid[5:]}"], "name_ko": None, "category": "opener",
        "phase": {"bag": 1, "stage": "opening"},
        "fumen": {"pages": [fumen_str], "verified": False, "source": "solver.discover", "page_count": 1,
                  "note": "solver.discover가 생성한 색칠 도해(fumen 한 페이지). 외부 출처 없음"},
        "variants": [], "mirror": None,
        "requires": {"pieces_any": [{"pieces": pcs}], "first_n": None, "hold_needed": True, "mirror_ok": True,
                     "note": "도해의 피스들(T 제외, 같은 피스는 개수만큼)이 모두 필요. 마무리 T는 요구하지 않음"},
        "coverage": {"value": item["value"], "kind": "computed",
                     "basis": "solver.coverage exact_dp mirror_union, hold 1, full preview, slack 0, fumen page 0 pieces only"
                      + ("; 같은 색 칸의 모든 분해를 변형으로 합집합(도해보다 넓을 수 있음); 2 bag에 걸침" if fam == "tst" else ""),
                     "source": "computed", "verified": False, "computed": item["value"],
                     "assumptions": item["assumptions"],
                     "report": {"method": item["method"], "k": item["k"], "values": item["values"],
                                "cross_check": item["cross_check"], "caveats": item["caveats"]}},
        "output": {"attack_lines": None, "kind": kinds[0], "sequence": [kinds[0]], "pc": False, "b2b_after": None,
                   "pc_chance": None, "t_spin_kinds": kinds},
        "difficulty": None, "memorization": None, "memorization_basis": None,
        "rating": {"tier_hint": None, "source": "editorial"},
        "followups": [], "prereqs": [], "tags": ["discovered", "unreviewed"] + [k.lower() for k in kinds],
        "text": {"summary_ko": "solver.discover가 탐색으로 찾은 미검토 후보. 도해 스택 위에서 T가 " + "/".join(kinds)
                 + "을 낼 수 있음을 core 규칙으로 확인했을 뿐, 플레이 가치·후속 연결은 검토되지 않았다.",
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


def run(builds_path=BUILDS_PATH, max_nodes=MAX_NODES, time_ms=TIME_MS, n_out=N_OUT, tst_nodes=TST_NODES, tst_n_out=TST_N_OUT, pc_n_out=PC_N_OUT):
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
    # DT (시뮬레이션 프로브만)
    probed, dts, n_dt = dt_probe(tcands)
    # 대체 경로: TSD 후보 스택 자체 위에서 TSD 다음 TST가 이어지는지
    n_dt_tsd = sum(1 for c in cands if dt_sequence(_rows_of({(x, y) for y, r in enumerate(c["colors"]) for x, ch in enumerate(r) if ch != "_"})))
    t5 = time.time()
    st.update(dt_probed=probed, dt_sequences=n_dt, dt_from_tsd_candidates=len(cands), dt_from_tsd_found=n_dt_tsd, dt_s=round(t5 - t4, 1))
    # PC (모양 고정 모델, solver.pc)
    pcands, pst = search_pc(builds, time_ms=time_ms)
    t6 = time.time()
    pentries, prej = finalize_pc(pcands, pc_n_out)
    st.update(pst)
    st.update(pc="shape-fixed model (see README)", pc_search_s=round(t6 - t5, 1), pc_finalize_s=round(time.time() - t6, 1), pc_rejected=len(prej),
              pc_xcheck_n=PC_XCHECK_N, total_s=round(time.time() - t0, 1))
    return {"schema": "builds/1", "generator": {"tool": "solver.discover", "version": "d2", "max_nodes": max_nodes,
                                                "families": GENERATORS},
            "note": "unreviewed candidates; verified:false means computed by solver, not that the build is good play",
            "stats": st, "builds": entries + tentries + pentries, "dt_probe": dts}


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
         f"- DT: 정확 열거 불가(아래 한계). TST 후보 x 바닥 열 {st['dt_probed']}개를 시뮬레이션해 TSD->TST가 이어지는 보드 {st['dt_sequences']}개(목록은 `dt_probe`, 커버리지 없음). TSD 후보 {st['dt_from_tsd_candidates']}개 스택 자체에서 TST가 이어지는 것 {st['dt_from_tsd_found']}개",
         f"- PC(모양 고정 모델, `solver.pc`): 구멍 12칸 후보 {st['pc_hole_sets']}개 중 고정 의사난수 순서로 {st['pc_tile_tried']}개에 7피스 정확 피복 시도(상한 {PC_TILE_MAX}), "
         f"피복 가능 {st['pc_tiled']}, 기존 중복 {st['pc_dup_existing']}, 자체 중복 {st['pc_dup_self']}, 후보 {st['pc_candidates']}, 거절 {st['pc_rejected']}, truncated={st['pc_truncated']}",
         f"- 소요: TSD 탐색 {st['search_s']}s + 확정 {st['finalize_s']}s, TST 탐색 {st['tst_search_s']}s + 확정 {st['tst_finalize_s']}s, DT {st['dt_s']}s, 합계 {st['total_s']}s", "",
         "| id | family | 출력 | 피스 | mirror_union | standard | drop-only | no-hold | 열거 일치 | fumen |", "|---|---|---|---|---|---|---|---|---|---|"]
    for b in doc["builds"]:
        if b["family"] == "pc":
            continue
        r = b["coverage"]["report"]
        v = r["values"]
        L.append(f"| {b['id']} | {b['family']} | {'/'.join(b['output']['t_spin_kinds'])} | {''.join(b['requires']['pieces_any'][0]['pieces'])} (k={r['k']}) | "
                 f"{v['mirror_union']:.4f} | {v['standard']:.4f} | {v['mirror_union_harddrop_only']:.4f} | {v['mirror_union_no_hold']:.4f} | "
                 f"{r['cross_check']['matches_dp']} | `{b['fumen']['pages'][0]}` |")
    n_tsd = sum(1 for b in doc["builds"] if b["family"] == "tsd")
    n_pc = sum(1 for b in doc["builds"] if b["family"] == "pc")
    L += ["", f"TSD 후보 {n_tsd}개 (요구 3개 이상: {'충족' if n_tsd >= 3 else '미달'}), TST 후보 {len(doc['builds']) - n_tsd - n_pc}개, PC 후보 {n_pc}개.", ""]
    if n_pc:
        L += ["## PC 후보 (모양 고정 모델)", "",
              "**이 값은 \"이 7피스 모양으로 PC에 도달 가능한 큐의 비율\"이며 제한 없는 PC율이 아니다. 공개 PC 수치(PCO 92.46% 등)와 같은 양이라고 주장하지 않는다.** "
              "정의: 7피스 모양(줄 제거 없음, 28칸)을 빈 보드에 DAG 순서로 놓은 뒤 임의 3피스(core.reachable + 줄 제거)로 4줄 PC, 7-bag 앞 11피스, 홀드 1, 완전 정보, 거울 합집합. "
              "후보 모양이 표준 PC 오프너인지는 UNVERIFIED. 교차검증은 고정 시드 무작위 큐 표본에서 독립 DFS와 큐별로 비교한 것이며 **전수 일치가 아니다**(표본 크기는 표의 n).", "",
              "| id | 피스 | mirror_union | standard | 구멍 피스 조합 수 | 교차검증 n / 불일치 / 성공(DP,독립) | fumen |", "|---|---|---|---|---|---|---|"]
        for b in doc["builds"]:
            if b["family"] != "pc":
                continue
            r = b["coverage"]["report"]
            c = r["cross_check"]
            L.append(f"| {b['id']} | IOTSZLJ (k=7) + 3 | {r['values']['mirror_union']:.4f} | {r['values']['standard']:.4f} | {c['hole_piece_multisets']} | "
                     f"{c['n']} / {c['mismatches']} / {c['dp_hits']},{c['independent_hits']} | `{b['fumen']['pages'][0]}` |")
        L.append("")
    if doc.get("dt_probe"):
        L += ["## DT 프로브 (시뮬레이션만, builds 아님)", "", "| 바닥 열 c | 출력 | fumen |", "|---|---|---|"]
        L += [f"| {d['c']} | TSD -> TST | `{d['fumen']}` |" for d in doc["dt_probe"]]
        L.append("")
    L += ["## 한계",
          "- TSD: T가 아래를 향한 TSD 슬롯(아래 두 줄 16칸을 T 제외 서로 다른 피스로 피복, 위에 최대 2피스)만 열거한다.",
          "- TST: 세로 T가 줄 0~2를 지나는 슬롯(막대 열 0~4, 나머지는 거울)을 고정하고 나머지 26칸을 같은 피스 최대 2개(2 bag)로 피복(7피스, 또는 줄 3 이상의 지붕 피스 1개를 더해 8피스). "
          "슬롯 열 위 줄 3/4에 칸이 있는 스택만 core.reachable로 검사하므로 다른 킥 경로의 TST는 놓칠 수 있다. 8피스라 커버리지가 낮다(0 초과 하한만 둠). "
          "T 피스는 요구하지 않으므로 실제 성공률은 이보다 낮다.",
          "- DT: 바닥 TSD 16칸 + TST 26칸으로 최소 11피스(k+1=12)라 교차검증 상한(k+1<=9)을 넘어 정확 열거·커버리지를 만들 수 없다. 시뮬레이션 프로브만 제공하며 T 두 개와 11피스+가 필요하다.",
          "- PC: 4줄 PC 전체(10피스, k+1=11)는 5040 열거 교차검증 상한을 넘고 `solver.pathfind` DAG는 줄 제거를 시뮬레이션하지 않으므로, 7피스 모양 고정 모델(`solver.pc`)만 한다. "
          "모양 7피스는 줄 제거 없이 높이 4 안, 모든 줄에 빈칸이 있어야 하고 남은 12칸이 3피스로 피복되는 모양만 열거하며(구멍 집합은 고정 의사난수 순서로 상한까지), 이어지는 3피스에서만 줄 제거를 시뮬레이션한다. "
          "제한 없는 PC율이 아니며, 같은 모양의 다른 분해·덮인 빈칸이 있는 모양·모양 도중 줄 제거가 있는 PC는 찾지 않는다. 표본 교차검증은 전수 일치가 아니다.",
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
