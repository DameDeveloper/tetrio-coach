"""봇 가중치 좌표 탐색(개발 도구, 결정적). 합성 7-bag 시드 + 고정 가비지 스케줄로 점수를 측정한다.

사용: python -m solver.tune evaluate [--weights solver/weights.json] [--seeds 1 2 3] [--pieces 50] [--profile fast]
      python -m solver.tune search --out new_weights.json [--sweeps 1] [--procs 4]
점수 = 총 공격 - 0.5*최종 구멍 - 3*max(0, 최종 최고 높이-10) - 30*(사망). 합성 데이터 기준이며 실제 리플레이 성능을 보장하지 않는다.
"""
import argparse
import copy
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core.queue import generate_queue
from core.rules import Rules

from . import beam, bot, evaluate as ev

TUNE_PROFILE = {"width": 10, "depth": 5, "max_nodes": 2500, "tier2_depth": 1, "time_ms": 20000}
TRAIN_SEEDS = (11, 23, 37, 41, 53, 67, 71, 89, 97, 113, 127, 139)
HOLDOUT_SEEDS = (101, 202, 303, 404, 505, 606, 707, 808)
SEARCH_KEYS = [("reward", "attack"), ("reward", "b2b_keep"), ("reward", "plain_single"), ("reward", "plain_double"),
               ("state", "holes"), ("state", "overhang"), ("state", "bumpiness"), ("state", "height_excess"),
               ("state", "tsd_ready"), ("state", "tst_ready"), ("state", "edge_well"), ("state", "row_transitions"),
               ("state", "b2b_level"), ("state", "hold_t")]


def garbage_schedule(seed, pieces):
    """고정 규칙 가비지: 7피스마다 1~3줄, 구멍 열은 시드에서 결정."""
    import random
    r = random.Random(seed * 7919)
    return [{"piece_index": i, "lines": r.randint(1, 3), "hole_x": r.randint(0, 9)} for i in range(6, pieces - 1, 7)]


def run_seed(args):
    w, seed, pieces, prof = args
    ctx = beam.Context(Rules(), w, prof)
    q = generate_queue(seed, pieces + 20, "7-bag")
    pls, evs, info = bot.ghost_run(ctx, q, garbage_schedule(seed, pieces), pieces)
    atk = sum(p["attack"] for p in pls)
    dead = info["dead_at"] is not None
    holes = pls[-1]["holes"] if pls else 0
    h = max(pls[-1]["heights"]) if pls else 0
    score = atk - 0.5 * holes - 3 * max(0, h - 10) - 30 * dead
    return {"seed": seed, "attack": atk, "pieces": len(pls), "dead": dead, "holes": holes, "max_h": h, "score": score}


def evaluate_weights(w, seeds, pieces=50, prof=None, pool=None):
    prof = prof or TUNE_PROFILE
    jobs = [(w, s, pieces, prof) for s in seeds]
    res = list(pool.map(run_seed, jobs)) if pool else [run_seed(j) for j in jobs]
    return res, sum(r["score"] for r in res) / len(res)


def table(res):
    n = sum(r["pieces"] for r in res)
    return {"attack_per_piece": round(sum(r["attack"] for r in res) / max(n, 1), 3), "deaths": sum(r["dead"] for r in res),
            "avg_holes": round(sum(r["holes"] for r in res) / len(res), 2), "avg_max_h": round(sum(r["max_h"] for r in res) / len(res), 2),
            "score": round(sum(r["score"] for r in res) / len(res), 3)}


def search(base, sweeps, procs, pieces):
    best = copy.deepcopy(base)
    with ProcessPoolExecutor(procs) as pool:
        _, cur = evaluate_weights(best, TRAIN_SEEDS, pieces, pool=pool)
        print("start", cur, file=sys.stderr)
        for sw in range(sweeps):
            for sect, key in SEARCH_KEYS:
                for mult in (0.5, 1.6):
                    cand = copy.deepcopy(best)
                    cand[sect][key] = round(cand[sect][key] * mult, 4)
                    _, sc = evaluate_weights(cand, TRAIN_SEEDS, pieces, pool=pool)
                    if sc > cur + 1e-9:
                        best, cur = cand, sc
                        print(f"sweep{sw} {sect}.{key} x{mult} -> {cur:.3f}", file=sys.stderr)
    return best, cur


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m solver.tune")
    ap.add_argument("cmd", choices=["evaluate", "search"])
    ap.add_argument("--weights", default=str(Path(__file__).with_name("weights.json")))
    ap.add_argument("--pieces", type=int, default=40)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--sweeps", type=int, default=1)
    ap.add_argument("--out", default="")
    ap.add_argument("--profile", default="tune")
    a = ap.parse_args(argv)
    w = json.load(open(a.weights, encoding="utf-8"))
    prof = TUNE_PROFILE if a.profile == "tune" else beam.PROFILES[a.profile]
    if a.cmd == "evaluate":
        with ProcessPoolExecutor(a.procs) as pool:
            for name, seeds in (("train", TRAIN_SEEDS), ("holdout", HOLDOUT_SEEDS)):
                res, _ = evaluate_weights(w, seeds, a.pieces, prof, pool)
                print(name, json.dumps(table(res)))
        return 0
    best, sc = search(w, a.sweeps, a.procs, a.pieces)
    if a.out:
        json.dump(best, open(a.out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print("best train score", sc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
