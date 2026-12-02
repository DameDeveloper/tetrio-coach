"""봇 강도 측정 도구(개발 도구, 결정적). 긴 합성 런/실제 리플레이 시나리오에서 봇 APP를 재고 사람 APP와 비교한다.

사용: python -m solver.bench run --source synthetic --pieces 300 --n-seeds 24 --garbage periodic --out a.json
      python -m solver.bench run --source replays --dir samples/my_replays --pieces 150
      python -m solver.bench compare a.json b.json      (같은 시나리오 집합끼리만 비교, 대응 쌍 통계)
APP = 총 공격 / 놓은 피스 수. 합성 7-bag + 합성 가비지 / 리플레이 큐+상대 가비지 기준이며 실제 TETR.IO 성능이 아니다(UNVERIFIED).
결과 JSON에서 cpu_s 필드만 실행마다 달라진다(strip_timing으로 제거 후 비교). 닉네임은 어떤 출력에도 쓰지 않는다(익명 id만).
"""
import argparse
import hashlib
import json
import math
import os
import random
import statistics
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core.queue import generate_queue
from core.rules import Rules

from . import beam, bot

HARNESS_VERSION = "bench/1"
BOOT_N = 2000
BOOT_SEED = 20261202
LABELS = ("top", "mid", "ln")
MIN_REPLAY_PIECES = 30
Z_POWER = 1.96 + 0.8416  # 양측 알파 0.05, 검정력 80%


# ---------- 시나리오 ----------

def garbage_schedule(seed, pieces, every=7, lo=1, hi=3):
    """tune.garbage_schedule과 같은 규칙(기본값 동일), 간격/줄 수만 설정 가능."""
    r = random.Random(seed * 7919)
    return [{"piece_index": i, "lines": r.randint(lo, hi), "hole_x": r.randint(0, 9)} for i in range(every - 1, pieces - 1, every)]


def synthetic_scenarios(seeds, pieces, garbage="periodic", every=7, lo=1, hi=3):
    out = []
    for s in seeds:
        g = garbage_schedule(s, pieces, every, lo, hi) if garbage == "periodic" else []
        out.append({"id": f"s{s}", "label": "synthetic", "pieces": pieces, "queue": generate_queue(s, pieces + 20, "7-bag"),
                    "garbage": g, "human": None})
    return out


def replay_scenarios(dirpath, pieces, min_pieces=MIN_REPLAY_PIECES, player=""):
    """파일명 접두(top_/mid_/ln_)만 라벨로 쓰고 id는 정렬 순번(p01..)+라운드+항목 순번. 디렉터리가 없거나 비면 None."""
    from core.replay import extract_rounds
    files = sorted(Path(dirpath).glob("*.ttrm")) if dirpath and Path(dirpath).is_dir() else []
    if not files:
        return None
    out, skipped = [], 0
    for fi, f in enumerate(files):
        label = next((l for l in LABELS if f.name.startswith(l + "_")), "other")
        who = player
        if label in ("top", "mid") and not player:
            # top_/mid_ 파일명에 든 닉네임의 항목만 사람 기준으로 쓴다(상대 항목 제외). 메모리에서만 비교하고 출력하지 않는다.
            stem = f.stem.lower()
            hit = {r.source["player"] for r in extract_rounds(f, "") if len(r.source["player"]) >= 3 and r.source["player"].lower() in stem}
            if len(hit) != 1:
                skipped += 1
                continue
            who = next(iter(hit))
        seen = {}
        for r in extract_rounds(f, who):
            n = min(len(r.placements), pieces)
            if r.queue_check != "match" or n < min_pieces or len(r.queue) < n + 10:
                continue
            if any(d["kind"] == "stat_mismatch" and d["stat"] == "piecesplaced" for d in r.drift):
                continue
            rd = r.source["round"]
            k = seen[rd] = seen.get(rd, 0) + 1
            pls = r.placements[:n]
            hum = {"attack": sum(p["attack"] for p in pls), "holes": pls[-1]["holes"], "max_h": max(pls[-1]["heights"]),
                   "tspins": sum(1 for p in pls if p["spin"] in ("full", "mini") and p["lines"] > 0), "pcs": sum(1 for p in pls if p["pc"]),
                   "per_piece": [p["attack"] for p in pls]}
            out.append({"id": f"p{fi + 1:02d}r{rd}e{k}", "label": label, "pieces": n, "queue": list(r.queue),
                        "garbage": [e for e in r.garbage_events if e["piece_index"] < n - 1], "human": hum})
    if skipped:
        print(f"주인 항목을 특정하지 못해 건너뛴 top_/mid_ 파일: {skipped}개", file=sys.stderr)
    return out


# ---------- 실행 ----------

def run_scenario(job):
    w, prof, sc = job
    ctx = beam.Context(Rules(), w, prof)
    t0 = time.process_time()
    pls, _evs, info = bot.ghost_run(ctx, sc["queue"], sc["garbage"], sc["pieces"])
    cpu = time.process_time() - t0
    n = len(pls)
    atk = sum(p["attack"] for p in pls)
    run = {"id": sc["id"], "label": sc["label"], "pieces_target": sc["pieces"], "pieces": n, "dead": info["dead_at"] is not None,
           "attack": atk, "app": atk / n if n else 0.0, "holes": pls[-1]["holes"] if pls else 0,
           "max_h": max(pls[-1]["heights"]) if pls else 0, "peak_h": max((max(p["heights"]) for p in pls), default=0),
           "tspins": sum(1 for p in pls if p["spin"] in ("full", "mini") and p["lines"] > 0),
           "b2b_clears": sum(1 for p in pls if p["lines"] > 0 and p["b2b"] >= 1),
           "max_combo": max((p["combo"] for p in pls), default=-1), "pcs": sum(1 for p in pls if p["pc"]),
           "cpu_s": cpu, "cpu_s_per_piece": cpu / n if n else 0.0}
    run["digest"] = hashlib.sha256(json.dumps([sc["queue"], sc["garbage"], sc["pieces"]]).encode()).hexdigest()[:12]
    h = sc["human"]
    if h:  # 봇이 죽어 짧아졌으면 사람도 같은 앞 n 피스만(app_same). app은 전체 창
        pp = h.get("per_piece")
        same = sum(pp[:n]) / n if pp and n else h["attack"] / sc["pieces"]
        run["human"] = {k: v for k, v in h.items() if k != "per_piece"}
        run["human"].update(app=h["attack"] / sc["pieces"], app_same=same)
    return run


def run_all(w, prof, scenarios, procs, log=sys.stderr):
    jobs = [(w, prof, s) for s in scenarios]
    if procs <= 1:
        res = []
        for i, j in enumerate(jobs):
            res.append(run_scenario(j))
            print(f"[{i + 1}/{len(jobs)}] {res[-1]['id']} app={res[-1]['app']:.3f}", file=log, flush=True)
        return res
    with ProcessPoolExecutor(procs) as pool:
        futs = [pool.submit(run_scenario, j) for j in jobs]
        res = []
        for i, f in enumerate(futs):  # 제출 순서대로 모아 결과 순서를 고정
            res.append(f.result())
            print(f"[{i + 1}/{len(jobs)}] {res[-1]['id']} app={res[-1]['app']:.3f}", file=log, flush=True)
    return res


# ---------- 통계 ----------

def bootstrap_ci(xs, n_boot=BOOT_N, seed=BOOT_SEED, alpha=0.05):
    """평균의 부트스트랩 백분위 신뢰구간(고정 시드, 결정적)."""
    xs = list(xs)
    if not xs:
        return (float("nan"), float("nan"))
    r = random.Random(seed)
    n = len(xs)
    means = sorted(sum(r.choices(xs, k=n)) / n for _ in range(n_boot))
    return (means[int(n_boot * alpha / 2)], means[min(n_boot - 1, int(n_boot * (1 - alpha / 2)))])


def sign_test_p(diffs):
    """동률 제외 양측 정확 이항 검정(p=0.5)."""
    pos, neg = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def mdd(sd, n):
    """대응 차이 sd와 n에서 80% 검정력으로 잡히는 최소 평균 차이(정규 근사)."""
    return Z_POWER * sd / math.sqrt(n) if n > 0 else float("nan")


def paired(a, b):
    """b - a 대응 통계."""
    d = [y - x for x, y in zip(a, b)]
    n = len(d)
    sd = statistics.stdev(d) if n > 1 else float("nan")
    lo, hi = bootstrap_ci(d)
    return {"n": n, "mean_diff": sum(d) / n if n else float("nan"), "ci95": [lo, hi], "sd_diff": sd,
            "sign_p": sign_test_p(d), "wins_b": sum(x > 0 for x in d), "wins_a": sum(x < 0 for x in d), "mdd80": mdd(sd, n)}


def _r(x, k=4):
    return round(x, k) if isinstance(x, float) and math.isfinite(x) else x


def summarize(runs):
    def agg(rs):
        apps = [r["app"] for r in rs]
        n = len(rs)
        lo, hi = bootstrap_ci(apps)
        s = {"n_runs": n, "app_mean": sum(apps) / n, "app_ci95": [lo, hi], "app_std": statistics.stdev(apps) if n > 1 else float("nan"),
             "app_pooled": sum(r["attack"] for r in rs) / max(sum(r["pieces"] for r in rs), 1),
             "deaths": sum(r["dead"] for r in rs), "survival_pieces_mean": sum(r["pieces"] for r in rs) / n,
             "avg_holes": sum(r["holes"] for r in rs) / n, "avg_max_h": sum(r["max_h"] for r in rs) / n,
             "avg_peak_h": sum(r["peak_h"] for r in rs) / n, "tspins_per_run": sum(r["tspins"] for r in rs) / n,
             "b2b_clears_per_run": sum(r["b2b_clears"] for r in rs) / n, "max_combo_mean": sum(r["max_combo"] for r in rs) / n,
             "pcs_total": sum(r["pcs"] for r in rs), "cpu_s_per_piece": sum(r["cpu_s"] for r in rs) / max(sum(r["pieces"] for r in rs), 1)}
        if all("human" in r for r in rs):
            hap = [r["human"]["app_same"] for r in rs]
            s["human_app_mean"] = sum(hap) / n  # 봇이 놓은 피스 구간과 같은 구간
            s["human_app_ci95"] = list(bootstrap_ci(hap))
            s["human_app_full_window_mean"] = sum(r["human"]["app"] for r in rs) / n
            s["bot_minus_human"] = paired(hap, apps)
        return json.loads(json.dumps(s), parse_float=lambda x: _r(float(x)))
    out = {"all": agg(runs)}
    labels = sorted({r["label"] for r in runs})
    if labels != ["synthetic"]:
        out["by_label"] = {l: agg([r for r in runs if r["label"] == l]) for l in labels}
    return out


def strip_timing(res):
    """실행마다 달라지는 CPU 시간 필드를 제거한 사본(결정성 비교용)."""
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if k not in ("cpu_s", "cpu_s_per_piece")}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x
    return clean(res)


# ---------- 비교 ----------

COMPARE_KEYS = ("harness", "source", "pieces", "garbage", "rules")


def compare(a, b):
    """같은 시나리오 집합의 두 결과를 대응 비교. 호환되지 않으면 ValueError."""
    ma, mb = a["meta"], b["meta"]
    for k in COMPARE_KEYS:
        if ma.get(k) != mb.get(k):
            raise ValueError(f"비교 불가: meta.{k} 다름 ({ma.get(k)!r} vs {mb.get(k)!r})")
    sa = [(r["id"], r["pieces_target"], r.get("digest")) for r in a["runs"]]
    sb = [(r["id"], r["pieces_target"], r.get("digest")) for r in b["runs"]]
    if sa != sb:
        raise ValueError(f"비교 불가: 시나리오 집합이 다름 (a {len(sa)}개, b {len(sb)}개, 공통 {len(set(sa) & set(sb))}개)")
    if not sa:
        raise ValueError("비교 불가: 시나리오가 없음")
    pa, pb = [r["app"] for r in a["runs"]], [r["app"] for r in b["runs"]]
    out = {"n": len(sa), "a": {"weights": ma["weights_version"], "profile": ma["profile"], "app_mean": sum(pa) / len(pa)},
           "b": {"weights": mb["weights_version"], "profile": mb["profile"], "app_mean": sum(pb) / len(pb)}, "app": paired(pa, pb),
           "deaths_diff": sum(r["dead"] for r in b["runs"]) - sum(r["dead"] for r in a["runs"])}
    ca = sum(r.get("cpu_s", 0) for r in a["runs"]) / max(sum(r["pieces"] for r in a["runs"]), 1)
    cb = sum(r.get("cpu_s", 0) for r in b["runs"]) / max(sum(r["pieces"] for r in b["runs"]), 1)
    out["cpu_s_per_piece"] = {"a": ca, "b": cb}
    return json.loads(json.dumps(out), parse_float=lambda x: _r(float(x)))


# ---------- CLI ----------

def default_out(name):
    return Path(tempfile.gettempdir()) / "tetrio_coach_bench_out" / name  # 저장소 밖(추적/ignore 걱정 없음)


def build_scenarios(a):
    if a.source == "synthetic":
        seeds = a.seeds or [5000 + i for i in range(a.n_seeds)]
        return synthetic_scenarios(seeds, a.pieces, a.garbage, a.garbage_every, 1, a.garbage_max)
    sc = replay_scenarios(a.dir, a.pieces, a.min_pieces)
    if sc is None:
        print(f"{a.dir} 없음/비어 있음: 리플레이 시나리오를 건너뜀", file=sys.stderr)
    return sc


def cmd_run(a):
    scs = build_scenarios(a)
    if not scs:
        return 2
    wpath = Path(a.weights)
    raw = wpath.read_bytes()
    w = json.loads(raw.decode("utf-8"))
    prof = beam.PROFILES[a.profile]
    meta = {"harness": HARNESS_VERSION, "weights_version": w.get("version"), "weights_sha256": hashlib.sha256(raw).hexdigest()[:12],
            "profile": a.profile, "profile_params": prof, "source": a.source, "pieces": a.pieces, "rules": dict(Rules().__dict__),
            "garbage": ({"mode": a.garbage, "every": a.garbage_every, "lines": [1, a.garbage_max]} if a.source == "synthetic"
                        else {"mode": "replay"}), "n_scenarios": len(scs)}
    if a.source == "synthetic":
        meta["seeds"] = [int(s["id"][1:]) for s in scs]
    runs = run_all(w, prof, scs, a.procs)
    res = {"meta": meta, "runs": runs, "summary": summarize(runs)}
    out = Path(a.out) if a.out else default_out(f"{a.source}_{a.profile}_{a.pieces}p_{len(scs)}n_{a.garbage if a.source == 'synthetic' else 'replay'}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res["summary"], indent=1, ensure_ascii=False))
    print(f"saved {out}", file=sys.stderr)
    return 0


def cmd_compare(a):
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    try:
        print(json.dumps(compare(load(a.a), load(a.b)), indent=1, ensure_ascii=False))
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m solver.bench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--source", choices=["synthetic", "replays"], default="synthetic")
    r.add_argument("--weights", default=str(Path(__file__).with_name("weights.json")))
    r.add_argument("--profile", default="fast", choices=sorted(beam.PROFILES))
    r.add_argument("--pieces", type=int, default=150)
    r.add_argument("--n-seeds", type=int, default=24)
    r.add_argument("--seeds", type=int, nargs="*", default=None, help="지정하면 --n-seeds 무시")
    r.add_argument("--garbage", choices=["none", "periodic"], default="periodic")
    r.add_argument("--garbage-every", type=int, default=7)
    r.add_argument("--garbage-max", type=int, default=3)
    r.add_argument("--dir", default="samples/my_replays")
    r.add_argument("--min-pieces", type=int, default=MIN_REPLAY_PIECES, help="리플레이 라운드 최소 길이")
    r.add_argument("--procs", type=int, default=min(8, os.cpu_count() or 1))
    r.add_argument("--out", default="")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    a = ap.parse_args(argv)
    return cmd_run(a) if a.cmd == "run" else cmd_compare(a)


if __name__ == "__main__":
    sys.exit(main())
