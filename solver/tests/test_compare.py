"""compare/bot/divergence 종단 테스트(합성 ttrm = engine 오라클 스트림). 실제 사용자 리플레이가 아니므로 '봇 > 사람' 주장은 하지 않는다."""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
from check_replay import to_ttrm  # noqa: E402

from core.rules import Rules  # noqa: E402
from solver import beam, bot, evaluate as ev  # noqa: E402
from solver.compare import build_replay_compare  # noqa: E402
from solver.verify_compare import verify  # noqa: E402

CASES = json.loads((ROOT / "tests/fixtures/frames/frames.json").read_text(encoding="utf-8"))["cases"]


def short_case(garbage):
    cands = [(len(c["locks"]), i) for i, c in enumerate(CASES) if (c["garbage"] is not None) == garbage]
    return min(cands)[1]


def test_compare_schema_and_legality_with_garbage():
    i = short_case(True)
    res = build_replay_compare(to_ttrm(CASES[i]), "oracle", 0, None, None, "fast")
    assert res["schema"] == "replay_compare/1"
    assert res["source"]["queue_trust"] == "high" and res["bot_policy"]["garbage"] == "inject_by_piece_index"
    assert res["rules_source"] in ("replay_options", "default_fallback")
    assert len(res["mine"]) == len(res["bot"]) == len(res["bot_hints"]) == len(res["eval"]["mine"])
    rep = verify(res)
    assert rep["ok"], rep["errors"]
    assert rep["counts"]["bot_unreachable"] == 0


def test_hints_never_below_mine_and_forced_root_present():
    i = short_case(False)
    res = build_replay_compare(to_ttrm(CASES[i]), "oracle", 0, None, None, "fast")
    for h in res["bot_hints"]:
        assert h["value_mine"] is not None
        assert h["value_best"] >= h["value_mine"] - 1e-9
        if h["best_is_mine"]:
            assert abs(h["value_best"] - h["value_mine"]) < 1e-9
    for d in res["divergence"]:
        assert d["gain"] >= 3.0 and d["severity"] in ("low", "mid", "high") and d["tags"]
        assert len(d["alternatives"]) <= 3


def test_cancel_and_progress():
    i = short_case(False)
    ev_ = threading.Event()
    seen = []

    def cb(f, s):
        seen.append((f, s))
        if f > 0.1:
            ev_.set()

    with pytest.raises(beam.Cancelled):
        build_replay_compare(to_ttrm(CASES[i]), "oracle", 0, cb, ev_, "fast")
    assert seen and seen[0][1] == "start"


def test_no_events_uses_synthetic_queue():
    ttrm = {"replay": {"rounds": [[{"username": "nobody", "replay": {}}]]}}
    res = build_replay_compare(ttrm, "nobody", 0, None, None, "fast", synthetic_pieces=12)
    assert res["mine"] == [] and len(res["bot"]) == 12 and res["source"]["queue_trust"] == "low"
    assert verify(res)["ok"]


def test_bot_legal_under_nondefault_rules():
    rules = Rules(allow180=False, spin_mode="all")
    ctx = beam.Context(rules, ev.load_weights(), beam.PROFILES["fast"])
    from core.queue import generate_queue
    q = generate_queue(5, 60, "7-bag")
    pls, evs, info = bot.ghost_run(ctx, q, [{"piece_index": 3, "lines": 2, "hole_x": 4}], 16)
    res = {"schema": "replay_compare/1", "rules": dict(rules.__dict__), "queue": q, "garbage_events": [{"piece_index": 3, "lines": 2, "hole_x": 4}],
           "mine": [], "bot": pls, "bot_policy": {"garbage": "inject_by_piece_index"}}
    rep = verify(res)
    assert rep["ok"], rep["errors"]


def _run(seed, tmp, i):
    code = ("import sys, json; sys.path.insert(0, %r); sys.path.insert(0, %r)\n"
            "from check_replay import to_ttrm\nfrom solver.compare import build_replay_compare\n"
            "d = json.load(open(%r))['cases'][%d]\n"
            "r = build_replay_compare(to_ttrm(d), 'oracle', 0, None, None, 'fast')\n"
            "r['bot_info'].pop('elapsed_ms'); print(json.dumps(r, sort_keys=True))\n") % (
        str(ROOT), str(ROOT / "tests/fixtures"), str(ROOT / "tests/fixtures/frames/frames.json"), i)
    env = dict(os.environ, PYTHONHASHSEED=str(seed))
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True).stdout


def test_deterministic_across_hash_seeds(tmp_path):
    i = short_case(True)
    assert _run(1, tmp_path, i) == _run(2, tmp_path, i)


def test_bot_level_and_user_ahead():
    res = build_replay_compare(to_ttrm(CASES[short_case(False)]), "oracle", 0, None, None, "fast")
    bl = res["bot_level"]
    assert bl["attack_per_piece"] == ev.load_weights()["bot_level"]["attack_per_piece"] and bl["verified"] is False
    assert bl["tier"] == "A"  # 0.35 에 가장 가까운 티어(A=0.365), tier_benchmarks_all.json 에서 계산
    ahead = set(res["user_ahead"])
    assert ahead == {i for i, (m, b) in enumerate(zip(res["eval"]["mine"], res["eval"]["bot"])) if m["value"] >= b["value"]}
    for d in res["divergence"]:  # 분기점은 봇 최선수가 내 수보다 임계값 이상 높은 곳뿐
        h = res["bot_hints"][d["index"]]
        assert h["value_best"] - h["value_mine"] >= 3.0 - 1e-6 or "topout" in d["tags"]


def test_level_none_is_legacy_and_levels_wire():
    from solver import compare
    src = to_ttrm(CASES[short_case(False)])
    base = build_replay_compare(src, "oracle", 0, None, None, "fast")
    assert base["bot_level"]["attack_per_piece"] == ev.load_weights()["bot_level"]["attack_per_piece"] and "level" not in base["bot_level"] and "level" not in base["bot_info"]
    for lv, source in (("L4", "manual"), ("auto", "auto")):
        res = build_replay_compare(src, "oracle", 0, None, None, "fast", level=lv)
        name = "L4" if lv == "L4" else compare.auto_level(res["mine"])
        bl = res["bot_level"]
        assert bl["level"] == name and bl["level_source"] == source and bl["verified"] is False and bl["tier"]
        assert bl["attack_per_piece"] == compare.levels.MEASURED["levels"][name]["app"] and bl["mistake_rate"] == compare.levels.level_by_name(name)["p"]
        assert res["bot_info"]["level"] == name and res["bot_info"]["level_source"] == source
        assert len(res["eval"]["bot"]) == len(res["bot"]) and verify(res)["ok"]
        if name == "L4":  # L4 = fast 프로파일, p=0 -> 고스트런이 level=None 과 같은 배치/평가
            assert res["bot"] == base["bot"] and res["eval"]["bot"] == base["eval"]["bot"]
    with pytest.raises(ValueError):
        build_replay_compare(src, "oracle", 0, None, None, "fast", level="L9")


def test_auto_level_mapping():
    from solver import compare, levels
    mk = lambda n, app: [{"attack": app * n if i == 0 else 0} for i in range(n)]
    assert compare.auto_level(mk(compare.AUTO_MIN_PIECES - 1, 0.9)) == compare.AUTO_FALLBACK  # 피스가 적으면 APP를 믿지 않는다
    assert compare.auto_level([]) == compare.AUTO_FALLBACK
    for name, v in levels.MEASURED["levels"].items():
        assert compare.auto_level(mk(100, v["app"])) == name
    assert compare.auto_level(mk(100, 0.0)) == "L1" and compare.auto_level(mk(100, 2.0)) == "L6"
    assert compare.LEVEL_CHOICES == ("auto",) + tuple(l["name"] for l in levels.LEVELS)
