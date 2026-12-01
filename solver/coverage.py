"""커버리지 계산기.

정의(표준): 홀드 1개, 큐 전체를 아는 완전 정보(클레어보얀트), slack 0, 거울 합집합.
 - 빌드 = fumen 한 페이지에 그려진 k개 피스. 큐 앞에서부터 현재 피스를 (A)배치 (B)빈 홀드에 보관 (C)홀드와 교환 후 홀드 피스를 배치
   중 하나로 소비하며, k개를 DAG 순서대로 모두 놓으면 성공. slack 0 = 빌드 밖 피스는 홀드에만 둘 수 있으므로 최대 k+1개 큐 피스를 본다.
 - 7-bag: 첫 피스부터 bag 경계(7)마다 남은 피스 중 균등. 상태 = (가능한 (변형,집합,홀드) 프런티어, 현재 bag 남은 피스, 남은 단계) 메모이제이션으로 정확 계산.
 - 1 bag(k+1 <= 7) 빌드는 5,040 순열 전수 열거로 교차검증한다(enumerate_bag).
도달성: 'reach' = core.reachable(터크/스핀/소프트드롭 포함), 'drop' = 하드드롭만.
"""

import itertools
import json
from functools import lru_cache

from . import pathfind

PIECES = "IOTSZLJ"


class Model:
    def __init__(self, targets, mode="reach", hold=True, skip=False):
        self.t = targets
        self.hold = hold
        self.skip = skip  # True: 빌드 밖 피스는 다른 곳에 두고 건너뛴다(첫 bag 구성률 정의)
        self.k = targets[0].k
        self.by = []  # variant -> {S: {piece: [S']}}
        for t in targets:
            m = {}
            for S, es in t.edges.items():
                d = {}
                for j, nd in es:
                    if mode == "reach" or nd == "drop":
                        d.setdefault(t.pl[j]["piece"], []).append(S | (1 << j))
                m[S] = d
            self.by.append(m)
        self.full = [t.full for t in targets]

    def start(self):
        return frozenset((vi, 0, "") for vi in range(len(self.t)))

    def step(self, F, p):
        """-> (새 프런티어, 성공 여부)"""
        out = set()
        for vi, S, h in F:
            d = self.by[vi].get(S, {})
            if self.skip:
                out.add((vi, S, h))
            for S2 in d.get(p, ()):
                if S2 == self.full[vi]:
                    return None, True
                out.add((vi, S2, h))
            if self.hold:
                if h == "":
                    out.add((vi, S, p))
                elif h != p:
                    for S2 in d.get(h, ()):
                        if S2 == self.full[vi]:
                            return None, True
                        out.add((vi, S2, p))
        return frozenset(out), False


def coverage_exact(model, steps=None):
    """7-bag 큐에서의 정확 커버리지 확률."""
    steps = steps if steps is not None else model.k + (1 if model.hold else 0)
    full_bag = frozenset(PIECES)

    @lru_cache(maxsize=None)
    def rec(F, rem, left):
        if left == 0 or not F:
            return 0.0
        tot = 0.0
        for p in sorted(rem):
            F2, ok = model.step(F, p)
            if ok:
                tot += 1.0
            else:
                r2 = rem - {p}
                tot += rec(F2, r2 or full_bag, left - 1)
        return tot / len(rem)

    return rec(model.start(), full_bag, steps)


def enumerate_bag(model, steps=None):
    """첫 bag 5,040 순열 전수 열거(교차검증). steps <= 7일 때만 의미가 있다."""
    steps = steps if steps is not None else model.k + (1 if model.hold else 0)
    if steps > 7:
        raise ValueError("enumeration is limited to one bag")
    ok_n = 0
    for perm in itertools.permutations(PIECES):
        F, ok = model.start(), False
        for p in perm[:steps]:
            F, ok = model.step(F, p)
            if ok or not F:
                break
        ok_n += 1 if ok else 0
    return ok_n, 5040


def enumerate_exact(model, steps=None):
    """7-bag 큐 앞 `steps`개(<= 9)를 전수 열거해 정확한 확률을 구한다(DP 교차검증, 8개 이상은 둘째 bag까지 확률 가중).
    -> Fraction이 아닌 float. steps <= 7이면 enumerate_bag과 같은 5,040 순열이다."""
    steps = steps if steps is not None else model.k + (1 if model.hold else 0)
    if steps > 9:
        raise ValueError("enumeration is limited to 9 queue pieces")

    def dfs(F, rem, left):
        tot = 0.0
        for p in sorted(rem):
            F2, ok = model.step(F, p)
            if ok:
                tot += 1.0
            elif F2 and left > 1:
                r2 = rem - {p}
                tot += dfs(F2, r2 or frozenset(PIECES), left - 1)
        return tot / len(rem)

    return dfs(model.start(), frozenset(PIECES), steps)


def queue_windows(model, queue, steps=None):
    """실제 큐의 모든 시작 오프셋에서 성공 여부 -> (hits, windows, hit_offsets)"""
    steps = steps if steps is not None else model.k + (1 if model.hold else 0)
    hits, offs, wins = 0, [], 0
    for s in range(0, len(queue) - steps + 1):
        wins += 1
        F, ok = model.start(), False
        for p in queue[s:s + steps]:
            F, ok = model.step(F, p)
            if ok or not F:
                break
        if ok:
            hits += 1
            offs.append(s)
    return hits, wins, offs


def models_for(tg, mode="reach", hold=True, mirror=True):
    ts = tg["standard"] + (tg["mirror"] if mirror else [])
    return Model(ts, mode, hold)


def compute_build(b, page=0, rules=None, cross_check=True):
    """builds.json 항목 하나 -> coverage_report item. 지원 불가는 method="unsupported" + reason."""
    item = {"build_id": b["id"], "status": b.get("status"), "fumen_page": page,
            "published": {"value": (b.get("coverage") or {}).get("value"), "basis": (b.get("coverage") or {}).get("basis"),
                          "source": (b.get("coverage") or {}).get("source")}}
    pages = (b.get("fumen") or {}).get("pages") or []
    if not pages:
        item.update(method="unsupported", reason="no fumen", value=None)
        return item
    try:
        tg = pathfind.build_targets(pages[0], page, rules, mirror=True)
    except pathfind.Unsupported as e:
        item.update(method="unsupported", reason=str(e), value=None)
        return item
    k = tg["k"]
    if k is None:
        item.update(method="unsupported", reason="variants have different piece counts", value=None)
        return item
    steps = k + 1
    std = Model(tg["standard"])
    uni = Model(tg["standard"] + tg["mirror"])
    v_std = coverage_exact(std)
    v_uni = coverage_exact(uni)
    v_drop = coverage_exact(Model(tg["standard"] + tg["mirror"], mode="drop"))
    v_nohold = coverage_exact(Model(tg["standard"] + tg["mirror"], hold=False), steps=k)
    v_bag_std = coverage_exact(Model(tg["standard"], skip=True), steps=7)
    v_bag_uni = coverage_exact(Model(tg["standard"] + tg["mirror"], skip=True), steps=7)
    mirror_ok = (b.get("requires") or {}).get("mirror_ok")
    item.update({
        "method": "exact_dp", "k": k, "pieces": tg["pieces"], "variants": {"standard": len(tg["standard"]), "mirror": len(tg["mirror"])},
        "value": v_uni if mirror_ok is not False else v_std,
        "values": {"standard": v_std, "mirror_union": v_uni, "mirror_union_harddrop_only": v_drop, "mirror_union_no_hold": v_nohold,
                   "first_bag_skip": v_bag_std, "first_bag_skip_mirror_union": v_bag_uni},
        "n_queues": 5040 if steps <= 7 else None,
        "assumptions": {"hold": 1, "mirror": mirror_ok is not False, "slack": 0, "preview": "full", "reach": "core.reachable",
                        "steps": steps, "scope": "fumen page %d pieces only (finisher pieces not drawn are not required)" % page},
        "caveats": [],
    })
    if tg["full_rows"]:
        item["caveats"].append(f"{tg['full_rows']} full row(s) in target: mid-build line clears are not simulated")
    if tg["info"].get("pages", 1) > 1:
        item["caveats"].append("multi-page fumen: only the selected page is the target")
    if cross_check and steps <= 9:
        v_enum = enumerate_exact(uni, steps)
        item["cross_check"] = {"enumerated": v_enum, "matches_dp": abs(v_enum - v_uni) < 1e-9}
        if steps <= 7:
            n_ok, n = enumerate_bag(uni)
            item["cross_check"].update(enumerated_ok=n_ok, of=n)
    pub = item["published"]["value"]
    if pub is not None:
        item["delta_vs_published"] = round(item["value"] - pub, 4)
    return item


def user_queue_rates(b, queues, page=0):
    """사용자 리플레이 큐들에서의 가능 비율: 모든 오프셋 / bag 경계(offset%7==0) 두 가지."""
    tg = pathfind.build_targets(b["fumen"]["pages"][0], page, None, mirror=True)
    m = Model(tg["standard"] + tg["mirror"])
    steps = tg["k"] + 1
    tot = {"all": [0, 0], "bag_aligned": [0, 0]}
    for q in queues:
        h, w, offs = queue_windows(m, q, steps)
        tot["all"][0] += h
        tot["all"][1] += w
        al = [o for o in offs if o % 7 == 0]
        tot["bag_aligned"][0] += len(al)
        tot["bag_aligned"][1] += len([o for o in range(0, len(q) - steps + 1) if o % 7 == 0])
    return {k: {"hits": v[0], "windows": v[1], "rate": round(v[0] / v[1], 4) if v[1] else None} for k, v in tot.items()}


def build_report(builds, ids=None, statuses=("verified", "partial"), page=0, progress=None, queues=None):
    items = []
    sel = [b for b in builds if (not ids or b["id"] in ids) and (ids or b.get("status") in statuses)]
    for n, b in enumerate(sel):
        if progress:
            progress(n / max(len(sel), 1), b["id"])
        it = compute_build(b, page)
        if queues and it.get("method") == "exact_dp":
            it["user_queues"] = user_queue_rates(b, queues, page)
        items.append(it)
    return {"schema": "coverage_report/1", "generator": {"tool": "solver", "version": "p3-0"}, "items": items}


def main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser(prog="python -m solver coverage")
    ap.add_argument("--builds", default="data/builds/builds.json")
    ap.add_argument("--ids", nargs="*", default=None)
    ap.add_argument("--out", default="")
    ap.add_argument("--page", type=int, default=0)
    ap.add_argument("--progress", action="store_true")
    ap.add_argument("--ttrm", default="", help="사용자 리플레이: 이 파일 라운드들의 큐에서 가능 비율을 user_queues로 추가")
    ap.add_argument("--player", default="")
    a = ap.parse_args(argv)
    queues = None
    if a.ttrm:
        from core.replay import extract_rounds
        queues = [r.queue for r in extract_rounds(a.ttrm, a.player) if r.queue and r.queue_check != "no_events"]
    d = json.load(open(a.builds, encoding="utf-8"))
    cb = (lambda f, s: print(f"[{f * 100:5.1f}%] {s}", file=sys.stderr)) if a.progress else None
    rep = build_report(d["builds"], a.ids, page=a.page, progress=cb, queues=queues)
    text = json.dumps(rep, ensure_ascii=False, indent=1)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
    else:
        print(text)
