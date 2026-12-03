"""봇 난이도 다이얼(개발 도구, 결정적): 탐색 예산 + 실수 확률로 봇 강도를 단계화한다.

사용: python -m solver.levels measure --levels all --seeds 24 --pieces 150 --procs 4 --out m.json
      python -m solver.levels measure --levels L2,L5 --source replays --dir samples/my_replays --pieces 150
APP = 총 공격 / 놓은 피스 수(피스당 공격). APM/(PPS*60)와 같은 값이라 PPS(속도)는 이 단위를 바꾸지 않아 다루지 않는다.
실수 모델: 피스마다 시드 고정 난수로 확률 p에 탐색 결과 대신 현재 피스의 합법 배치(홀드 없음)를 균등 무작위로 둔다.
(차선 상위 k개 중 선택하는 방식은 APP를 거의 못 낮춰 쓰지 않는다: README 참조.)
수치는 합성/리플레이 큐를 빈 보드의 봇에 입력한 시뮬레이션이며 TETR.IO 실제 플레이와의 등가는 UNVERIFIED. 앱/UI/분석에는 연결돼 있지 않다.
"""
import argparse
import hashlib
import json
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core.board import add_garbage_rows
from core.rules import Rules
from core.state import apply_lock_rows

from . import bench, beam, bot

LEVELS_VERSION = "levels/1"

# beam.PROFILES는 건드리지 않고 여기서만 쓰는 프로파일(bench와 같이 dict를 beam.Context에 넘긴다)
PROFILES = {
    "fast_prune": beam.PROFILES["fast_prune"],
    "fast": beam.PROFILES["fast"],
    "fast_t2": {**beam.PROFILES["fast"], "tier2_depth": 2},
    "default": beam.PROFILES["default"],
}

# name: 이름, base: 프로파일, p: 피스당 무작위 합법 수 확률
LEVELS = [
    {"name": "L1", "base": "fast_prune", "p": 0.11},
    {"name": "L2", "base": "fast_prune", "p": 0.07},
    {"name": "L3", "base": "fast_prune", "p": 0.03},
    {"name": "L4", "base": "fast", "p": 0.0},
    {"name": "L5", "base": "fast_t2", "p": 0.0},
    {"name": "L6", "base": "default", "p": 0.0},
]
# 병합한 레벨(150피스 x 24시드에서 이웃과 잡음 안에서 구분 안 됨): p=0.055(APP 0.366)는 L2/L3 사이, deep(0.611)은 L6(0.587) 위

# 측정 결과(고정값, 실시간 측정 아님): 레벨 -> app(레벨 평균 APP), ci(부트스트랩 95%), deaths(24런 중 사망 수; APP는 죽기 전까지 피스 기준), cpu(s/피스).
# harness bench/1, 합성 periodic 가비지, 시드 5000~5023, 150피스, w1, Rules() 리그 기본값, --procs 4. UNVERIFIED(실제 TETR.IO와 등가 아님).
MEASURED = {"date": "2026-12-03", "harness": "bench/1", "levels_version": LEVELS_VERSION, "levels": {
    "L1": {"app": 0.238, "ci": [0.204, 0.269], "deaths": 21, "cpu": 0.083},
    "L2": {"app": 0.326, "ci": [0.286, 0.366], "deaths": 7, "cpu": 0.069},
    "L3": {"app": 0.405, "ci": [0.385, 0.427], "deaths": 0, "cpu": 0.064},
    "L4": {"app": 0.453, "ci": [0.436, 0.471], "deaths": 0, "cpu": 0.092},
    "L5": {"app": 0.539, "ci": [0.516, 0.564], "deaths": 0, "cpu": 0.287},
    "L6": {"app": 0.587, "ci": [0.552, 0.623], "deaths": 0, "cpu": 0.429},
}}


def level_by_name(name):
    for l in LEVELS:
        if l["name"] == name:
            return l
    raise ValueError(f"unknown level {name!r}")


def level_rng(name, queue, garbage, pieces):
    """레벨별 실수용 난수 -> (rng, digest). 문자열 시드라 프로세스와 무관하게 결정적. 벤치와 앱이 같은 시나리오에서 같은 실수를 내도록 한 곳에서만 만든다."""
    digest = hashlib.sha256(json.dumps([queue, garbage, pieces]).encode()).hexdigest()[:12]
    return random.Random(f"{LEVELS_VERSION}|{name}|{digest}"), digest


def play(ctx, queue, garbage_events, n_pieces, rng, p, progress=None, evals=None):
    """bot.ghost_run과 같은 진행(같은 헬퍼 사용)에 실수 훅만 더한 드라이버. p=0이면 ghost_run과 같은 배치. -> (placements, info)
    ctx.cancel이 set이면 beam.Cancelled, progress(frac, stage)는 피스마다 호출, evals가 list면 ghost_run과 같은 상태 평가를 append한다(기본 None=기존 동작)."""
    by_idx = {}
    for g in garbage_events or []:
        by_idx.setdefault(g["piece_index"], []).append(g)
    rows, garb, hold, b2b, combo, q = (), [], None, -1, -1, 0
    out, dead_at = [], None
    for i in range(n_pieces):
        if ctx.cancel is not None and ctx.cancel.is_set():
            raise beam.Cancelled()
        if progress:
            progress(i / max(n_pieces, 1), bot.STAGE_BOT)
        res = beam.search(ctx, rows, hold, b2b, combo, queue, q)
        if not res["roots"]:
            dead_at = i
            break
        if p > 0 and rng.random() < p:  # 분기마다 난수 소비량이 같도록 p>0일 때만 뽑는다
            piece0 = queue[q]
            legal = [m for m in ctx.moves(rows, piece0, False) if len(m[4]) <= beam.MAX_ROWS]
            m = legal[rng.randrange(len(legal))] if legal else None
            mv = {"piece": piece0, "x": m[0], "y": m[1], "r": m[2], "spin": m[3], "hold": False} if m else res["roots"][0]["move"]
        else:
            mv = res["roots"][0]["move"]
        piece, pose, hu = mv["piece"], (mv["x"], mv["y"], mv["r"]), mv["hold"]
        rows2, garb2, lr = apply_lock_rows(rows, garb, piece, pose, mv["spin"], b2b, combo, ctx.rules)
        nh, nq = hold, q + 1
        if hu:
            nh, nq = (queue[q], q + 2) if hold is None else (queue[q], q + 1)
        rows, garb, hold, q, b2b, combo = tuple(rows2), garb2, nh, nq, lr.b2b, lr.combo
        gin, topped = 0, False
        for g in by_idx.get(i, []):
            rows, garb, top = add_garbage_rows(rows, garb, g["lines"], g["hole_x"])
            rows = tuple(rows)
            gin += g["lines"]
            topped = topped or top
        out.append(bot.placement_from_lock(piece, pose, hu, lr, rows, gin))
        if evals is not None:
            evals.append(bot.eval_state(ctx, rows, hold, queue[q:q + 5], b2b))
        if topped:
            dead_at = i + 1
            break
    return out, {"dead_at": dead_at, "pieces": len(out)}


def run_scenario(job):
    """bench.run_scenario와 같은 형식의 런 dict(bench.summarize에 그대로 넣을 수 있음)."""
    w, lv, sc = job
    ctx = beam.Context(Rules(), w, PROFILES[lv["base"]])
    rng, digest = level_rng(lv["name"], sc["queue"], sc["garbage"], sc["pieces"])
    t0 = time.process_time()
    pls, info = play(ctx, sc["queue"], sc["garbage"], sc["pieces"], rng, lv["p"])
    cpu = time.process_time() - t0
    n = len(pls)
    atk = sum(x["attack"] for x in pls)
    run = {"id": sc["id"], "label": sc["label"], "pieces_target": sc["pieces"], "pieces": n, "dead": info["dead_at"] is not None,
           "attack": atk, "app": atk / n if n else 0.0, "holes": pls[-1]["holes"] if pls else 0,
           "max_h": max(pls[-1]["heights"]) if pls else 0, "peak_h": max((max(x["heights"]) for x in pls), default=0),
           "tspins": sum(1 for x in pls if x["spin"] in ("full", "mini") and x["lines"] > 0),
           "b2b_clears": sum(1 for x in pls if x["lines"] > 0 and x["b2b"] >= 1),
           "max_combo": max((x["combo"] for x in pls), default=-1), "pcs": sum(1 for x in pls if x["pc"]),
           "cpu_s": cpu, "cpu_s_per_piece": cpu / n if n else 0.0, "digest": digest}
    h = sc["human"]
    if h:
        pp = h.get("per_piece")
        same = sum(pp[:n]) / n if pp and n else h["attack"] / sc["pieces"]
        run["human"] = {key: v for key, v in h.items() if key != "per_piece"}
        run["human"].update(app=h["attack"] / sc["pieces"], app_same=same)
    return run


def run_levels(w, levels, scenarios, procs, log=sys.stderr):
    """레벨별로 순서대로(한 번에 한 레벨만 병렬) 실행. -> {name: runs}"""
    out = {}
    for lv in levels:
        jobs = [(w, lv, s) for s in scenarios]
        if procs <= 1:
            runs = [run_scenario(j) for j in jobs]
        else:
            with ProcessPoolExecutor(procs) as pool:
                runs = [f.result() for f in [pool.submit(run_scenario, j) for j in jobs]]
        out[lv["name"]] = runs
        s = bench.summarize(runs)["all"]
        print(f"{lv['name']} app={s['app_mean']:.3f} {s['app_ci95']} deaths={s['deaths']} cpu={s['cpu_s_per_piece']:.3f}", file=log, flush=True)
    return out


# ---------- 매핑 ----------

def _table():
    return sorted(((v["app"], name) for name, v in MEASURED["levels"].items()), key=lambda t: t[0])


def level_for_attack_per_piece(x):
    """측정된 레벨 APP 중 x에 가장 가까운 레벨 이름(동률이면 낮은 레벨). 합성 시뮬레이션 APP 기준(UNVERIFIED)."""
    return min(_table(), key=lambda t: (abs(t[0] - x), t[0]))[1]


def tier_app(tier, path=None):
    """티어 벤치마크 JSON의 평균 APM/(PPS*60)."""
    path = Path(path) if path else Path(__file__).resolve().parents[1] / "training" / "models" / "tier_benchmarks_all.json"
    v = json.loads(path.read_text(encoding="utf-8"))[tier]
    return v["apm"]["mean"] / (v["pps"]["mean"] * 60)


def tier_to_level(tier, path=None):
    """티어 -> 가장 가까운 레벨. 티어 APP가 높을수록 같거나 높은 레벨(단조). 시뮬레이션 APP를 실제 티어 APP에 대응시킨 것일 뿐
    실제 TETR.IO 플레이와의 등가는 UNVERIFIED. 가장 높은 레벨보다 높은 티어는 최고 레벨로 clamp된다."""
    return level_for_attack_per_piece(tier_app(tier, path))


# ---------- CLI ----------

def cmd_measure(a):
    names = [l["name"] for l in LEVELS] if a.levels == "all" else a.levels.split(",")
    levels = [level_by_name(n) for n in names]
    w = json.loads(Path(a.weights).read_bytes().decode("utf-8"))
    if a.source == "synthetic":
        scs = bench.synthetic_scenarios(a.seeds_list or [5000 + i for i in range(a.seeds)], a.pieces, "periodic")
    else:
        scs = bench.replay_scenarios(a.dir, a.pieces)
        if scs and a.labels:
            scs = [x for x in scs if x["label"] in a.labels.split(",")]
        if not scs:
            print(f"{a.dir} 없음/비어 있음", file=sys.stderr)
            return 2
    res = run_levels(w, levels, scs, a.procs)
    out = {"meta": {"harness": bench.HARNESS_VERSION, "levels_version": LEVELS_VERSION, "source": a.source, "pieces": a.pieces,
                    "n_scenarios": len(scs), "levels": levels, "profiles": PROFILES},
           "summary": {n: bench.summarize(r) for n, r in res.items()}, "runs": res}
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{'level':5} {'base':10} {'p':>5} {'APP':>6} {'CI95':>15} {'dead':>4} {'cpu':>6}")
    for lv in levels:
        s = out["summary"][lv["name"]]
        for lab, t in (s.get("by_label") or {"all": s["all"]}).items():
            ci = t["app_ci95"]
            extra = f" human={t['human_app_mean']:.3f}" if "human_app_mean" in t else ""
            print(f"{lv['name']:5} {lv['base']:10} {lv['p']:5.3f} {t['app_mean']:6.3f} {ci[0]:.3f}~{ci[1]:.3f} {t['deaths']:4d} {t['cpu_s_per_piece']:6.3f} [{lab} n={t['n_runs']}]{extra}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m solver.levels")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("--levels", default="all", help="all 또는 L1,L2,...")
    m.add_argument("--source", choices=["synthetic", "replays"], default="synthetic")
    m.add_argument("--weights", default=str(Path(__file__).with_name("weights.json")))
    m.add_argument("--pieces", type=int, default=150)
    m.add_argument("--seeds", type=int, default=24)
    m.add_argument("--seeds-list", type=int, nargs="*", default=None, help="지정하면 --seeds 무시")
    m.add_argument("--dir", default="samples/my_replays")
    m.add_argument("--labels", default="", help="리플레이 라벨 필터(예: ln,mid)")
    m.add_argument("--procs", type=int, default=4)
    m.add_argument("--out", default="")
    return cmd_measure(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
