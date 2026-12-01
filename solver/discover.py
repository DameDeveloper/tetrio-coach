"""새 빌드 후보 발굴(결정적 시드 탐색).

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

from . import bits, coverage, pathfind

ROOT = Path(__file__).resolve().parents[1]
BUILDS_PATH = ROOT / "data" / "builds" / "builds.json"
OUT_JSON = Path(__file__).with_name("discovered_builds.json")
OUT_REPORT = Path(__file__).with_name("discovery_report.md")

TIME_MS = 240_000     # 안전장치일 뿐, 발동하면 truncated=true
MAX_H = 4
MAX_NODES = 400_000   # 탐색 노드 상한(결정성 보장)
PIECES_NO_T = "IOSZLJ"
MIN_COVERAGE = 0.30   # 이보다 낮은 후보는 쓰지 않는다
N_OUT = 5             # 확정(compute_build)할 후보 수 상한
SCORE_POOL = 60       # 정확 DP 점수를 매길 후보 수 상한


def _placements(piece):
    """높이 MAX_H 안에 들어가는 모든 서로 다른 칸 집합 배치 -> [(x, y, r, frozenset(cells))]"""
    seen, out = set(), []
    for r in range(4):
        for x in range(-2, 12):
            for y in range(-2, MAX_H):
                cs = frozenset(piece_cells(piece, x, y, r))
                if cs not in seen and all(0 <= cx < 10 and 0 <= cy < MAX_H for cx, cy in cs):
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
        cands.append({"colors": rep, "kinds": sorted(kinds), "order": sorted(t[0] for t in chosen), "key": sh})
    if st["nodes"] >= max_nodes:
        st["truncated"] = True
    st["candidates"] = len(cands)
    return cands, st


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
    pcs = sorted(item["pieces"])
    kinds = cand["kinds"]
    cid = "disc-" + hashlib.sha1(cand["key"].encode()).hexdigest()[:8]
    return {
        "id": cid, "names": [f"Discovered {cid[5:]}"], "name_ko": None, "category": "opener",
        "phase": {"bag": 1, "stage": "opening"},
        "fumen": {"pages": [fumen_str], "verified": False, "source": "solver.discover", "page_count": 1,
                  "note": "solver.discover가 생성한 색칠 도해(fumen 한 페이지). 외부 출처 없음"},
        "variants": [], "mirror": None,
        "requires": {"pieces_any": [{"pieces": pcs}], "first_n": None, "hold_needed": True, "mirror_ok": True,
                     "note": "도해의 피스들(T 제외)이 모두 필요. 마무리 T는 요구하지 않음"},
        "coverage": {"value": item["value"], "kind": "computed",
                     "basis": "solver.coverage exact_dp mirror_union, hold 1, full preview, slack 0, fumen page 0 pieces only",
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


def finalize(cands, n_out=N_OUT, min_cov=MIN_COVERAGE, pool=SCORE_POOL):
    """후보 점수 -> 상위 pool개를 compute_build로 확정, 교차검증 일치 + min_cov 이상만 -> (entries, rejected)"""
    scored = []
    for c in cands:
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


def run(builds_path=BUILDS_PATH, max_nodes=MAX_NODES, time_ms=TIME_MS, n_out=N_OUT):
    builds = json.loads(Path(builds_path).read_text(encoding="utf-8"))["builds"]
    t0 = time.time()
    cands, st = search(builds, max_nodes, time_ms)
    t1 = time.time()
    entries, rejected, n_scored = finalize(cands, n_out)
    st.update(search_s=round(t1 - t0, 1), finalize_s=round(time.time() - t1, 1), rejected=len(rejected), scored_ge_min=n_scored,
              existing_builds=len(builds))
    return {"schema": "builds/1", "generator": {"tool": "solver.discover", "version": "d1", "max_nodes": max_nodes},
            "note": "unreviewed candidates; verified:false means computed by solver, not that the build is good play",
            "stats": st, "builds": entries}


def report_md(doc):
    st = doc["stats"]
    L = ["# discovery_report (solver.discover)", "",
         "검토되지 않은 후보다. `verified:false`와 `coverage.source:\"computed\"`는 solver가 계산했다는 뜻이며 플레이 가치나 후속 연결은 검토하지 않았다.", "",
         f"- 열거 노드 {st['nodes']}(상한 {MAX_NODES}), 난수 없음(고정 순서 열거), 후보 스택 {st['stacks']}, T-스핀 가능 {st['tsd_stacks']}, "
         f"기존 빌드와 중복 {st['dup_existing']}, 자체 중복 {st['dup_self']}, 후보 {st['candidates']}, "
         f"커버리지 {MIN_COVERAGE:.0%} 이상 {st['scored_ge_min']}, 거절 {st['rejected']}, truncated={st['truncated']}",
         f"- 소요: 탐색 {st['search_s']}s + 확정(정확 DP + 교차검증) {st['finalize_s']}s", "",
         "| id | 출력 | 피스 | mirror_union | standard | drop-only | no-hold | 열거 일치 | fumen |", "|---|---|---|---|---|---|---|---|---|"]
    for b in doc["builds"]:
        r = b["coverage"]["report"]
        v = r["values"]
        L.append(f"| {b['id']} | {'/'.join(b['output']['t_spin_kinds'])} | {''.join(b['requires']['pieces_any'][0]['pieces'])} (k={r['k']}) | "
                 f"{v['mirror_union']:.4f} | {v['standard']:.4f} | {v['mirror_union_harddrop_only']:.4f} | {v['mirror_union_no_hold']:.4f} | "
                 f"{r['cross_check']['matches_dp']} | `{b['fumen']['pages'][0]}` |")
    L += ["", f"후보 {len(doc['builds'])}개 (요구 3개 이상: {'충족' if len(doc['builds']) >= 3 else '미달'}).", "",
          "## 한계", "- T가 아래를 향한 TSD 슬롯(아래 두 줄 16칸을 T 제외 서로 다른 피스로 피복, 위에 최대 2피스)만 열거한다. 다른 T-스핀 형태·PC 셋업·T 포함 빌드는 탐색하지 않으며 노드 상한에서 잘릴 수 있다.",
          "- 출력 종류는 도해 스택 위에서 T가 T-스핀 더블(core.reachable의 spin==full, 2줄)을 낼 수 있다는 사실뿐이다. 공격량·B2B·후속은 계산하지 않았다.",
          "- 커버리지는 하한 성격(fumen 한 배치 모양+거울, 홀드 1, 완전 정보, slack 0, 첫 bag)이며 공개 수치와 같은 양이 아니다.",
          "- researcher 승격 전에는 `data/builds/builds.json`에 들어가지 않는다."]
    return "\n".join(L) + "\n"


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
    print(json.dumps(doc["stats"]), len(doc["builds"]), "candidates")


if __name__ == "__main__":
    main()
