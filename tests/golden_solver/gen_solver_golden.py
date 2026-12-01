"""Python -> JS 동일성 골든 생성기 (Python이 정답). 출력: tests/golden_solver/solver_golden.json

사용: python tests/golden_solver/gen_solver_golden.py [--quick] [--out PATH]
골든 메타에 weights.json / beam.py / evaluate.py / bits.py / movegen.py sha256을 기록한다. 해시가 어긋나면 JS 테스트가
명시적으로 실패한다(solver 코드가 바뀌면 재생성 + JS 재검증 필요). 갱신은 리드 승인 절차를 따른다.
float는 IEEE754 big-endian 16자리 hex로 저장해 비트 단위로 비교한다. 시간 안전장치(time_ms)는 매우 크게 둬 비결정성을 제거한다.
"""
import argparse
import hashlib
import json
import random
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.queue import generate_queue  # noqa: E402
from core.rules import Rules  # noqa: E402
from solver import beam, bits, bot, evaluate as ev, movegen, tune  # noqa: E402

BIG_MS = 10 ** 9
FILES = ["solver/weights.json", "solver/beam.py", "solver/evaluate.py", "solver/bits.py", "solver/movegen.py"]


def hx(v):
    return struct.pack(">d", float(v)).hex()


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def n_(v):
    return "n" if v is None else str(v)


def root_line(r):
    m = r["move"]
    leaf = r["leaf"]
    lf = "none" if leaf is None else ",".join(map(str, leaf["rows"])) + f"/{leaf['hold'] or '-'}/{leaf['q']}/{leaf['b2b']}/{leaf['combo']}"
    cells = ";".join(f"{c[0]},{c[1]}" for c in m["cells"])
    return "|".join([str(r["idx"]), m["piece"], n_(m["x"]), n_(m["y"]), n_(m["r"]), cells, str(int(bool(m["hold"]))), m["spin"],
                     str(m["lines"]), hx(m["attack"]), str(m["b2b"]), str(m["combo"]), str(int(bool(m["pc"]))),
                     hx(r["value"]), str(int(bool(r["forced"]))), lf])


def summarize(res):
    lines = [root_line(r) for r in res["roots"]]
    return {"n_roots": len(lines), "nodes": res["nodes"], "truncated": res["truncated"],
            "hash": hashlib.sha256("\n".join(lines).encode()).hexdigest(), "top": lines[:5]}


def rules_dict(rules):
    d = dict(rules.__dict__)
    if d.get("b2b_charging") is not None:
        d["b2b_charging"] = list(d["b2b_charging"])
    return d


def prof_of(name_or_dict):
    p = dict(beam.PROFILES[name_or_dict] if isinstance(name_or_dict, str) else name_or_dict)
    p["time_ms"] = BIG_MS
    return p


def ghost_case(cid, seed, profile, pieces, rules, w, garbage=True):
    prof = prof_of(profile)
    queue = generate_queue(seed, pieces + 20, "7-bag")
    gs = tune.garbage_schedule(seed, pieces) if garbage else []
    ctx = beam.Context(rules, w, prof)
    steps = []
    orig = beam.search

    def rec(ctx_, rows, hold, b2b, combo, queue_, q, force=None):
        res = orig(ctx_, rows, hold, b2b, combo, queue_, q, force)
        steps.append({"rows": list(rows), "hold": hold, "b2b": b2b, "combo": combo, "q": q, **summarize(res)})
        return res

    beam.search = rec
    try:
        pls, _evals, info = bot.ghost_run(ctx, queue, gs, pieces)
    finally:
        beam.search = orig
    keys = ("piece", "x", "y", "r", "hold", "spin", "lines", "b2b", "combo", "pc", "garbage_in", "heights", "holes")
    return {"id": cid, "kind": "ghost", "seed": seed, "profile": prof, "pieces": pieces, "queue": queue, "garbage": gs,
            "rules": rules_dict(rules), "steps": steps,
            "placements": [{**{k: p[k] for k in keys}, "cells": p["cells"], "attack": hx(p["attack"])} for p in pls], "info": info}


def force_case(cid, seed, profile, pieces, rules, w):
    """내 수를 강제 루트로 주는 hints 경로. 매 단계 강제 수 = (step % 4)번째 후보, 7번째마다 이동 생성에 없는 합성 칸."""
    prof = prof_of(profile)
    queue = generate_queue(seed, pieces + 20, "7-bag")
    ctx = beam.Context(rules, w, prof)
    from core.state import apply_lock_rows
    rows, garb, hold, b2b, combo, q = (), [], None, -1, -1, 0
    steps = []
    for i in range(pieces):
        free = beam.search(ctx, rows, hold, b2b, combo, queue, q)
        if not free["roots"]:
            break
        pick = free["roots"][i % 4 if len(free["roots"]) > 4 else 0]["move"]
        cells = [list(c) for c in pick["cells"]]
        synth = (i % 7 == 6)
        if synth:
            cells = [[x, y + 1] for x, y in cells]
        force = {"piece": pick["piece"], "cells": cells, "hold": bool(pick["hold"]), "spin": pick["spin"],
                 "x": pick["x"], "y": pick["y"] + (1 if synth else 0), "r": pick["r"]}
        res = beam.search(ctx, rows, hold, b2b, combo, queue, q, force=force)
        steps.append({"rows": list(rows), "hold": hold, "b2b": b2b, "combo": combo, "q": q, "force": force, **summarize(res)})
        # 상태 진행은 자유 탐색의 선택 수가 아니라 pick(진짜 합법 수)으로
        piece, hu = pick["piece"], pick["hold"]
        rows2, garb, lr = apply_lock_rows(rows, garb, piece, (pick["x"], pick["y"], pick["r"]), pick["spin"], b2b, combo, rules)
        nh, nq = hold, q + 1
        if hu:
            nh, nq = (queue[q], q + 2) if hold is None else (queue[q], q + 1)
        rows, hold, q, b2b, combo = tuple(rows2), nh, nq, lr.b2b, lr.combo
    return {"id": cid, "kind": "force", "profile": prof, "queue": queue, "rules": rules_dict(rules), "steps": steps}


def rand_rows(rng):
    h = rng.randint(1, 14)
    rows = []
    for _ in range(h):
        kind = rng.random()
        if kind < 0.15:
            rows.append(bits.FULL & ~(1 << rng.randrange(10)))
        else:
            rows.append(rng.getrandbits(10) & rng.getrandbits(10) | (rng.getrandbits(10) if kind > 0.9 else 0))
    rows = [r & bits.FULL for r in rows]
    while rows and rows[-1] == 0:
        rows.pop()
    return tuple(rows)


def unit_cases(w, rules, ghost_rows, n=400):
    rng = random.Random(4242)
    boards = [tuple(r) for r in ghost_rows] + [rand_rows(rng) for _ in range(n)]
    boards = list(dict.fromkeys(boards))
    out = []
    pcs = "IOTSZLJ"
    for rows in boards:
        f = ev.features(rows, None, (), 0, True)
        item = {"rows": list(rows), "features": f}
        hold = rng.choice([None, "T", "I", "O"])
        b2b = rng.randint(-1, 5)
        tav = rng.random() < 0.5
        item["cv"] = {"hold": hold, "b2b": b2b, "tav": tav, "v": hx(ev.cached_value({}, w, rows, hold, tav, b2b))}
        queue = [rng.choice(pcs) for _ in range(5)]
        fv = ev.features(rows, hold, queue, b2b, True)
        item["val"] = {"hold": hold, "b2b": b2b, "queue": queue, "v": hx(ev.value(fv, w)), "tav": fv["_t_avail"]}
        item["moves"] = {}
        for p in pcs:
            if len(rows) <= 17:
                item["moves"][p + "1"] = sorted([[x, y, r, list(nr), li] for x, y, r, nr, li in bits.drop_placements(rows, p)])
            if len(rows) <= 12:  # tier2는 비싸므로 낮은 보드만 (집합 비교)
                pl = movegen.placements(rows, p, rules, "auto")
                item["moves"][p + "a"] = sorted([[x, y, r, s, list(nr), li, t] for x, y, r, s, nr, li, t in pl])
        if len(out) >= 30:  # 크기 절약: 앞 30개만 목록 전체, 나머지는 canonical JSON의 sha256
            item["moves"] = {k: hashlib.sha256(json.dumps(v, separators=(",", ":")).encode()).hexdigest() for k, v in item["moves"].items()}
        out.append(item)
    rf_cases = []
    for _ in range(400):
        lines = rng.randint(0, 4)
        spin = rng.choice(["none", "none", "mini", "full"])
        attack = rng.choice([0, 1, 2, 4, 5, 6, 7.5, 3.25, 10, rng.random() * 9])
        b1, b2 = rng.randint(-1, 6), rng.randint(-1, 6)
        pc = rng.random() < 0.1
        rf = ev.reward_features(lines, spin, attack, b1, b2, pc)
        rf_cases.append({"in": [lines, spin, attack, b1, b2, pc], "rf": rf, "reward": hx(ev.reward(rf, w))})
    lock_cases = []
    for _ in range(100):
        rows = rand_rows(rng)
        p = rng.choice(pcs)
        pl = bits.drop_placements(rows, p) if len(rows) < 17 else []
        for x, y, r, nr, li in pl[:3]:
            cells = bits.cells_of(p, x, y, r)
            nr2, l2 = bits.lock_cells(rows, cells)
            lock_cases.append({"rows": list(rows), "cells": [list(c) for c in cells], "out": [list(nr2), l2]})
    return {"boards": out, "reward": rf_cases, "lock_cells": lock_cases}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=str(Path(__file__).with_name("solver_golden.json")))
    a = ap.parse_args()
    w = ev.load_weights()
    base = Rules()
    variants = {
        "league": base,
        "classic": base.with_(combo_table="classic guideline", b2b_chaining=True, b2b_charging=None),
        "mult13": base.with_(garbage_multiplier=1.3, rounding="none"),
    }
    q = a.quick
    ghosts = []
    for s in (1, 2, 3) if q else (1, 2, 3, 4, 5, 6, 7, 8):
        ghosts.append(ghost_case(f"fast_s{s}", s, "fast", 12 if q else 40, base, w))
    for s in (11, 12) if q else (11, 12, 13, 14):
        ghosts.append(ghost_case(f"prune_s{s}", s, "fast_prune", 12 if q else 40, base, w))
    ghosts.append(ghost_case("xdedupe_s21", 21, {**beam.PROFILES["fast"], "xdedupe": True, "margin": 40}, 10 if q else 30, base, w))
    ghosts.append(ghost_case("stage2_s22", 22, {**beam.PROFILES["fast"], "stage2": {"width": 24, "root_margin": 10, "max_nodes": 2500}}, 10 if q else 30, base, w))
    ghosts.append(ghost_case("tight_s23", 23, {"width": 8, "depth": 5, "max_nodes": 900, "tier2_depth": 1}, 20 if q else 60, base, w))
    ghosts.append(ghost_case("tier2deep_s24", 24, {"width": 10, "depth": 5, "max_nodes": 2500, "tier2_depth": 3}, 8 if q else 20, base, w))
    ghosts.append(ghost_case("classic_s25", 25, "fast", 10 if q else 30, variants["classic"], w))
    ghosts.append(ghost_case("mult13_s26", 26, "fast", 10 if q else 30, variants["mult13"], w))
    if not q:
        ghosts.append(ghost_case("default_s31", 31, "default", 6, base, w))
        ghosts.append(ghost_case("default_s32", 32, "default", 6, base, w))
    forces = [force_case(f"force_s{s}", s, "fast", 10 if q else 28, base, w) for s in ((41,) if q else (41, 42, 43))]
    forces.append(force_case("force_prune_s44", 44, "fast_prune", 10 if q else 28, base, w))
    rows_seen = [tuple(st["rows"]) for g in ghosts for st in g["steps"]]
    units = unit_cases(w, base, rows_seen, 60 if q else 400)
    doc = {"schema": "solver_golden/1", "python": sys.version.split()[0],
           "hashes": {f: sha(f) for f in FILES}, "profiles": beam.PROFILES, "weights_version": w["version"],
           "ghosts": ghosts, "forces": forces, "units": units}
    Path(a.out).write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    print("wrote", a.out, Path(a.out).stat().st_size, "bytes;", sum(len(g["steps"]) for g in ghosts), "ghost steps")


if __name__ == "__main__":
    main()
