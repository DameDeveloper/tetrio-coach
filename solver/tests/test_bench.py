"""solver.bench 테스트: 작은 파라미터(짧은 런, 시드 3개, fast 프로파일). 합성 수치이며 실제 TETR.IO 성능이 아니다."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from solver import bench, tune  # noqa: E402

ARGS = ["run", "--source", "synthetic", "--pieces", "12", "--n-seeds", "3", "--procs", "1"]


def _run(tmp_path, name, extra=()):
    out = tmp_path / name
    assert bench.main(ARGS + ["--out", str(out), *extra]) == 0
    return json.loads(out.read_text(encoding="utf-8"))


def test_determinism_and_meta(tmp_path):
    a, b = _run(tmp_path, "a.json"), _run(tmp_path, "b.json")
    assert bench.strip_timing(a) == bench.strip_timing(b)
    m = a["meta"]
    assert m["harness"] == bench.HARNESS_VERSION and m["profile"] == "fast" and m["pieces"] == 12
    assert m["seeds"] == [5000, 5001, 5002] and m["garbage"]["mode"] == "periodic" and m["rules"] and m["weights_version"]
    assert all(r["cpu_s_per_piece"] > 0 and r["pieces"] == 12 for r in a["runs"])


def test_garbage_schedule_matches_tune():
    assert bench.garbage_schedule(5, 40) == tune.garbage_schedule(5, 40)
    assert bench.synthetic_scenarios([1], 20, "none")[0]["garbage"] == []


def test_bootstrap_ci_sanity():
    xs = [0.30, 0.35, 0.40, 0.45, 0.50, 0.32, 0.41, 0.38]
    lo, hi = bench.bootstrap_ci(xs)
    assert (lo, hi) == bench.bootstrap_ci(xs)  # 고정 시드 -> 결정적
    assert min(xs) <= lo < sum(xs) / len(xs) < hi <= max(xs)
    assert bench.bootstrap_ci([0.4] * 5) == (0.4, 0.4)


def test_compare_math():
    a = [0.30, 0.32, 0.31, 0.35, 0.33, 0.30, 0.34, 0.32]
    b = [x + 0.05 for x in a]
    p = bench.paired(a, b)
    assert p["mean_diff"] == pytest.approx(0.05) and p["wins_b"] == 8 and p["wins_a"] == 0
    assert p["sign_p"] == pytest.approx(2 / 256) and p["ci95"][0] > 0
    # 동일 차이 -> sd 0 -> MDD 0; 차이 sd를 알면 2.8*sd/sqrt(n)
    assert p["mdd80"] == pytest.approx(0.0, abs=1e-9)
    c = bench.paired([0, 0, 0, 0], [0.1, -0.1, 0.1, -0.1])
    assert c["sign_p"] == 1.0
    assert c["mdd80"] == pytest.approx(bench.Z_POWER * c["sd_diff"] / 2)
    assert bench.sign_test_p([0, 0]) == 1.0


def _res(apps, ids=None, **meta):
    m = {"harness": bench.HARNESS_VERSION, "source": "synthetic", "pieces": 10, "garbage": {"mode": "none"}, "rules": {}, "weights_version": "w",
         "profile": "fast"}
    m.update(meta)
    ids = ids or [f"s{i}" for i in range(len(apps))]
    return {"meta": m, "runs": [{"id": i, "pieces_target": 10, "pieces": 10, "app": x, "dead": False, "cpu_s": 1.0} for i, x in zip(ids, apps)]}


def test_compare_ok_and_refusals():
    r = bench.compare(_res([0.3, 0.4, 0.5]), _res([0.4, 0.5, 0.6]))
    assert r["app"]["mean_diff"] == pytest.approx(0.1) and r["n"] == 3
    with pytest.raises(ValueError, match="시나리오 집합"):
        bench.compare(_res([0.3, 0.4]), _res([0.3, 0.4], ids=["s0", "s9"]))
    x = _res([0.3, 0.4])
    x["runs"][0]["digest"] = "other"
    with pytest.raises(ValueError, match="시나리오 집합"):  # id는 같지만 큐/가비지 해시가 다름
        bench.compare(_res([0.3, 0.4]), x)
    with pytest.raises(ValueError, match="meta.pieces"):
        bench.compare(_res([0.3]), _res([0.3], pieces=20))
    with pytest.raises(ValueError, match="meta.garbage"):
        bench.compare(_res([0.3]), _res([0.3], garbage={"mode": "periodic"}))


def test_compare_cli_refusal(tmp_path, capsys):
    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    pa.write_text(json.dumps(_res([0.3])), encoding="utf-8")
    pb.write_text(json.dumps(_res([0.3], pieces=20)), encoding="utf-8")
    assert bench.main(["compare", str(pa), str(pb)]) == 2
    assert "비교 불가" in capsys.readouterr().err


def test_replays_missing_dir_skips(tmp_path, capsys):
    assert bench.replay_scenarios(tmp_path / "nope", 20) is None
    assert bench.main(["run", "--source", "replays", "--dir", str(tmp_path / "nope"), "--out", str(tmp_path / "x.json")]) == 2
    assert not (tmp_path / "x.json").exists() and "건너뜀" in capsys.readouterr().err


def test_replay_output_anonymized(tmp_path, capsys, monkeypatch):
    import core.replay as cr
    from check_replay import to_ttrm
    nick = "SecretNickXyz"
    cases = json.loads((ROOT / "tests" / "fixtures" / "frames" / "frames.json").read_text(encoding="utf-8"))["cases"]
    rec = cr.extract_rounds(to_ttrm(cases[3]))[0]
    rec.queue_check = "match"  # 합성 fixture는 offset이라 필터를 통과시키려고 덮어씀
    rec.source["player"] = nick
    monkeypatch.setattr(cr, "extract_rounds", lambda f, player="": [rec])
    d = tmp_path / "reps"
    d.mkdir()
    (d / f"top_{nick}.ttrm").write_text("{}", encoding="utf-8")
    out = tmp_path / "o.json"
    assert bench.main(["run", "--source", "replays", "--dir", str(d), "--pieces", "14", "--min-pieces", "10", "--procs", "1", "--out", str(out)]) == 0
    cap = capsys.readouterr()
    blob = out.read_text(encoding="utf-8") + cap.out + cap.err
    assert nick not in blob and str(d) not in blob
    res = json.loads(out.read_text(encoding="utf-8"))
    r0 = res["runs"][0]
    assert r0["id"] == "p01r1e1" and r0["label"] == "top" and r0["human"]["app"] == pytest.approx(r0["human"]["attack"] / 14)
    assert r0["human"]["app_same"] == pytest.approx(r0["human"]["app"])  # 봇이 안 죽었으면 같은 창
    assert res["summary"]["by_label"]["top"]["bot_minus_human"]["n"] == 1
