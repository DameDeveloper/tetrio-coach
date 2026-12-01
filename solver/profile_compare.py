"""compare 실행 시간 프로파일(개발 도구, compare.py/beam.py는 import만 하고 수정하지 않는다).

python -m solver.profile_compare [FILE_OR_DIR ...] [--profile fast|default] [--player NAME] [--max-rounds N] [--reps 1] [--out result.json]
입력이 없으면 tests/fixtures의 오라클 스트림(합성 ttrm)으로 돈다 -> 결과 `data_kind:"synthetic"`(실제 리플레이가 아니다).
라운드마다 cProfile로 잰 값: 초, 노드/s, 캐시 적중률, tier1(`bits.drop_placements`)/tier2(`core.movegen.reachable`) 호출 수와 누적 시간 비중, `evaluate` 누적 비중.
파일 이름/플레이어 이름은 출력하지 않는다(파일은 입력 순서 번호). cProfile 오버헤드로 절대 시간은 부풀려지므로 비중과 비율을 본다(프로파일 없는 실측 시간 `wall_s`를 따로 낸다).
"""
import argparse
import cProfile
import json
import pstats
import sys
import time
from pathlib import Path

from core.replay import extract_rounds

from . import beam
from .compare import build_replay_compare

ROOT = Path(__file__).resolve().parents[1]


def _synthetic(n=2):
    """가장 긴 합성 케이스 n개(가비지 있는 것 우선)를 ttrm dict로"""
    sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
    from check_replay import to_ttrm
    cases = json.loads((ROOT / "tests/fixtures/frames/frames.json").read_text(encoding="utf-8"))["cases"]
    order = sorted(range(len(cases)), key=lambda i: (cases[i]["garbage"] is None, -len(cases[i]["locks"])))
    return [to_ttrm(cases[i]) for i in order[:n]]


def _files(args):
    out = []
    for a in args:
        p = Path(a)
        out += sorted(p.glob("*.ttrm")) if p.is_dir() else [p]
    return out


def _stat(st, suffix, name):
    """pstats에서 (파일 접미사, 함수명)이 일치하는 항목의 (호출 수, 누적 시간) 합"""
    n, ct = 0, 0.0
    for (fn, _ln, f), (_cc, nc, _tt, cum, _c) in st.stats.items():
        if f == name and fn.replace("\\", "/").endswith(suffix):
            n += nc
            ct += cum
    return n, ct


def profile_round(path, player, idx, profile, reps=1):
    walls = []
    for _ in range(reps):  # 프로파일 없는 실측(반복). 비중용 cProfile 실행은 1회
        t = time.perf_counter()
        build_replay_compare(path, player, idx, None, None, profile)
        walls.append(time.perf_counter() - t)
    wall = sorted(walls)[len(walls) // 2]
    pr = cProfile.Profile()
    pr.enable()
    res = build_replay_compare(path, player, idx, None, None, profile)
    pr.disable()
    st = pstats.Stats(pr)
    total = st.total_tt
    bi = res["bot_info"]
    t1n, t1t = _stat(st, "solver/bits.py", "drop_placements")
    t2n, t2t = _stat(st, "core/movegen.py", "reachable")
    ft = max(_stat(st, "solver/evaluate.py", f)[1] for f in ("features", "cached_value", "value", "reward"))  # 서로 중첩이라 합하지 않고 최대(하한)
    pieces = max(len(res["bot"]), 1)
    return {"wall_s": round(wall, 2), "wall_s_reps": [round(w, 2) for w in walls], "profiled_s": round(total, 2), "pieces": len(res["bot"]), "wall_s_per_100": round(wall / pieces * 100, 2),
            "nodes": bi["nodes"], "nodes_per_s_wall": round(bi["nodes"] / wall) if wall else None,
            "cache_hit_rate": round(bi["cache_hits"] / max(bi["cache_hits"] + bi["cache_misses"], 1), 3),
            "tier1_calls": t1n, "tier2_calls": t2n, "tier2_share_calls": round(t2n / max(t1n + t2n, 1), 3),
            "tier1_cum_frac": round(t1t / total, 3) if total else None, "tier2_cum_frac": round(t2t / total, 3) if total else None,
            "evaluate_cum_frac": round(ft / total, 3) if total else None,
            "max_height_bot": res["summary"]["bot"]["max_height"], "queue_check": res["source"]["queue_check"], "truncated": bi["truncated"]}


def _job(a):
    f, ri, player, profile, reps = a
    return profile_round(f, player, ri, profile, reps)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m solver.profile_compare")
    ap.add_argument("inputs", nargs="*")
    ap.add_argument("--profile", default="fast", choices=sorted(beam.PROFILES))
    ap.add_argument("--player", default="")
    ap.add_argument("--max-rounds", type=int, default=3, help="파일당 라운드 수 상한(조건에 맞는 앞쪽 라운드부터)")
    ap.add_argument("--min-pieces", type=int, default=0)
    ap.add_argument("--max-pieces", type=int, default=10**9)
    ap.add_argument("--reps", type=int, default=1, help="실측(wall) 반복 수(중앙값 사용)")
    ap.add_argument("--procs", type=int, default=1, help="병렬 프로세스(>1이면 서로 부하를 주므로 절대 시간 해석 주의)")
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    files = _files(a.inputs) or _synthetic()
    jobs = []
    for fi, f in enumerate(files):
        n = 0
        for ri, r in enumerate(extract_rounds(f, a.player)):
            if n >= a.max_rounds:
                break
            if a.min_pieces <= len(r.placements) <= a.max_pieces:
                jobs.append((f, ri, a.player, a.profile, a.reps, fi))
                n += 1
    if a.procs > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(a.procs) as ex:
            res = list(ex.map(_job, [j[:5] for j in jobs]))
    else:
        res = [_job(j[:5]) for j in jobs]
    rows = []
    for j, r in zip(jobs, res):
        r.update(file=j[5], round=j[1])
        rows.append(r)
    synthetic = not a.inputs
    out = {"schema": "profile_compare/1", "profile": a.profile, "procs": a.procs, "reps": a.reps, "data_kind": "synthetic" if synthetic else "replays",
           "rounds": rows}
    text = json.dumps(out, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
