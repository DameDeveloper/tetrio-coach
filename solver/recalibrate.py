"""실제 리플레이 기준 가중치 재보정과 과적합 판정(개발 도구; weights.json은 건드리지 않고 후보 파일만 쓴다).

python -m solver.recalibrate samples/my_replays --out-dir DIR [--pieces 40] [--per-file 4] [--procs 8] [--sweeps 1] [--folds 5] [--test-files 3]
분할은 모두 파일 단위다(같은 파일의 라운드는 한 쪽에만 있다). 파일 순서는 파일 내용 해시로 고정해 이름/순서에 의존하지 않는다.
 1) test 파일 --test-files 개를 먼저 떼어 두고(마지막에 한 번만 사용), 나머지를 K-fold(파일 단위)로 나눈다.
 2) 각 fold: train(나머지 fold들)에서 좌표 탐색 -> validation fold에서 기준 가중치 대비 점수 차이를 쌍으로 기록.
 3) 최종 후보: train 전체(test 제외)에서 탐색 -> test에서 기준 대비 차이.
 4) 판정: validation(out-of-fold 합), test 각각에서 파일 단위 부트스트랩(파일을 복원추출, 파일 내 시나리오 평균)으로 평균 차이의 95% 구간.
    채택 가능 = validation과 test 구간 하한이 모두 0 초과이고 test 사망이 늘지 않음. 구간이 0을 걸치면 "판정 불가", 상한이 0 미만이면 "악화".
시나리오 = (큐, 가비지 스케줄) 앞 N피스, 빈 보드 시작(중반 보드 재구성 안 함). 점수는 solver.tune.run_seed(합성과 같은 식).
플레이어 이름은 쓰지 않는다(extract_rounds는 파일의 모든 플레이어 라운드를 낸다).
"""
import argparse
import copy
import hashlib
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core.replay import extract_rounds

from . import tune


def scenarios(dirpath, pieces, per_file):
    """-> {file_key: [(id, queue, garbage, human_attack)]}; file_key = 파일 내용 해시 앞 8자(이름 미사용)"""
    out = {}
    for f in sorted(Path(dirpath).glob("*.ttrm")):
        key = hashlib.sha1(f.read_bytes()).hexdigest()[:8]
        lst = []
        for ri, r in enumerate(extract_rounds(f, "")):
            if len(lst) >= per_file:
                break
            if r.queue_check != "match" or len(r.placements) < pieces or len(r.queue) < pieces + 10:
                continue
            if any(d["kind"] == "stat_mismatch" and d["stat"] == "piecesplaced" for d in r.drift):
                continue
            g = [e for e in r.garbage_events if e["piece_index"] < pieces - 1]
            human = sum(p.get("attack", 0) for p in r.placements[:pieces])
            lst.append((f"{key}r{ri}", list(r.queue), g, human))
        if lst:
            out[key] = lst
    return out


def run_all(pool, w, scs, pieces, prof):
    jobs = [(w, (sid, q, g), pieces, prof) for sid, q, g, _h in scs]
    return list(pool.map(tune.run_seed, jobs))


def mean_score(res):
    return sum(r["score"] for r in res) / len(res)


def search(pool, base, scs, pieces, prof, sweeps):
    best, cur = copy.deepcopy(base), mean_score(run_all(pool, base, scs, pieces, prof))
    for _ in range(sweeps):
        for sect, key in tune.SEARCH_KEYS:
            for mult in (0.5, 1.6):
                cand = copy.deepcopy(best)
                cand[sect][key] = round(cand[sect][key] * mult, 4)
                sc = mean_score(run_all(pool, cand, scs, pieces, prof))
                if sc > cur + 1e-9:
                    best, cur = cand, sc
                    print(f"  {sect}.{key} x{mult} -> {cur:.3f}", file=sys.stderr, flush=True)
    return best


def paired(pool, base, cand, scs, pieces, prof):
    """시나리오별 (파일키, 기준 결과, 후보 결과)"""
    rb, rc = run_all(pool, base, scs, pieces, prof), run_all(pool, cand, scs, pieces, prof)
    return [(s[0].split("r")[0], b, c) for s, b, c in zip(scs, rb, rc)]


def boot(rows, field="score", n=2000, seed=1):
    """파일 단위 부트스트랩: 파일별 평균 차이 -> 파일을 복원추출한 평균의 95% 구간"""
    per = {}
    for fk, b, c in rows:
        per.setdefault(fk, []).append(c[field] - b[field])
    d = [sum(v) / len(v) for v in per.values()]
    rng = random.Random(seed)
    ms = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(n))
    return {"files": len(d), "mean": round(sum(d) / len(d), 3), "ci95": [round(ms[int(n * .025)], 3), round(ms[int(n * .975)], 3)]}


def summarize(rows):
    n = len(rows)
    pcs = sum(r[1]["pieces"] for r in rows)
    out = {"scenarios": n}
    for who, i in (("base", 1), ("candidate", 2)):
        out[who] = {"attack_per_piece": round(sum(r[i]["attack"] for r in rows) / max(pcs, 1), 3), "deaths": sum(r[i]["dead"] for r in rows),
                    "avg_holes": round(sum(r[i]["holes"] for r in rows) / n, 2), "avg_max_h": round(sum(r[i]["max_h"] for r in rows) / n, 2),
                    "score": round(sum(r[i]["score"] for r in rows) / n, 3)}
    return out


def verdict(b):
    lo, hi = b["ci95"]
    return "improved" if lo > 0 else ("worse" if hi < 0 else "undecidable")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m solver.recalibrate")
    ap.add_argument("dir")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--pieces", type=int, default=40)
    ap.add_argument("--per-file", type=int, default=4)
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--sweeps", type=int, default=1)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--test-files", type=int, default=3)
    ap.add_argument("--weights", default=str(Path(__file__).with_name("weights.json")))
    a = ap.parse_args(argv)
    base = json.load(open(a.weights, encoding="utf-8"))
    prof = tune.TUNE_PROFILE
    sc = scenarios(a.dir, a.pieces, a.per_file)
    keys = sorted(sc)
    test_keys, rest = keys[:a.test_files], keys[a.test_files:]
    folds = [rest[i::a.folds] for i in range(a.folds)]

    def flat(ks):
        return [s for k in ks for s in sc[k]]

    print(f"files {len(keys)} scenarios {len(flat(keys))} test files {len(test_keys)} folds {[len(f) for f in folds]}", file=sys.stderr, flush=True)
    out = {"schema": "recalibrate/1", "pieces": a.pieces, "per_file": a.per_file, "sweeps": a.sweeps, "files": len(keys), "test_files": len(test_keys),
           "human_attack_per_piece": round(sum(s[3] for s in flat(keys)) / (a.pieces * len(flat(keys))), 3), "folds": []}
    oof = []
    with ProcessPoolExecutor(a.procs) as pool:
        for i, vk in enumerate(folds):
            tr = flat([k for j, f in enumerate(folds) if j != i for k in f])
            print(f"fold {i}: train {len(tr)} val {len(flat(vk))}", file=sys.stderr, flush=True)
            cand = search(pool, base, tr, a.pieces, prof, a.sweeps)
            rows = paired(pool, base, cand, flat(vk), a.pieces, prof)
            oof += rows
            out["folds"].append(summarize(rows))
        print("final", file=sys.stderr, flush=True)
        final = search(pool, base, flat(rest), a.pieces, prof, a.sweeps)
        test_rows = paired(pool, base, final, flat(test_keys), a.pieces, prof)
        train_rows = paired(pool, base, final, flat(rest), a.pieces, prof)
    out["validation_oof"] = {**summarize(oof), "score_diff_boot": boot(oof), "attack_diff_boot": boot(oof, "attack")}
    out["test"] = {**summarize(test_rows), "score_diff_boot": boot(test_rows), "attack_diff_boot": boot(test_rows, "attack")}
    out["train_final"] = summarize(train_rows)
    v, t = verdict(out["validation_oof"]["score_diff_boot"]), verdict(out["test"]["score_diff_boot"])
    worse = out["test"]["candidate"]["deaths"] > out["test"]["base"]["deaths"]
    out["verdict"] = "adoptable" if v == t == "improved" and not worse else ("worse" if "worse" in (v, t) or worse else "undecidable")
    out["verdict_parts"] = {"validation": v, "test": t}
    outd = Path(a.out_dir)
    outd.mkdir(parents=True, exist_ok=True)
    json.dump(final, open(outd / "weights.candidate.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    json.dump(out, open(outd / "recalibrate_result.json", "w", encoding="utf-8"), indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
