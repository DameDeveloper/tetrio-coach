"""solver.levels 테스트: 짧은 런(fast_prune, 18피스). 수치는 합성 시뮬레이션이며 실제 TETR.IO 성능이 아니다."""
import json
from pathlib import Path

import pytest

from solver import bench, beam, bot, levels
from core.rules import Rules

ROOT = Path(__file__).resolve().parents[2]
W = json.loads((ROOT / "solver" / "weights.json").read_text(encoding="utf-8"))
TIERS = ["C", "B", "B+", "A", "A+", "S", "S+", "SS", "U", "X"]
SC = bench.synthetic_scenarios([5000], 18, "periodic")[0]


def _run(name, p, base="fast_prune"):
    return levels.run_scenario((W, {"name": name, "base": base, "p": p}, SC))


def test_zero_mistake_equals_ghost_run():
    ctx = beam.Context(Rules(), W, levels.PROFILES["fast_prune"])
    ref, _evs, _info = bot.ghost_run(ctx, SC["queue"], SC["garbage"], SC["pieces"])
    r = _run("L4", 0.0)
    assert r["attack"] == sum(x["attack"] for x in ref) and r["pieces"] == len(ref)
    got, _ = levels.play(beam.Context(Rules(), W, levels.PROFILES["fast_prune"]), SC["queue"], SC["garbage"], SC["pieces"], __import__("random").Random(1), 0.0)
    assert [(x["piece"], x["x"], x["y"], x["r"], x["hold"]) for x in got] == [(x["piece"], x["x"], x["y"], x["r"], x["hold"]) for x in ref]


def test_deterministic_and_mistakes_change_play():
    a, b = _run("L1", 0.3), _run("L1", 0.3)
    assert bench.strip_timing(a) == bench.strip_timing(b)
    assert bench.strip_timing(_run("L1", 1.0)) != bench.strip_timing(_run("L1", 0.0))


def test_level_table_sorted_by_measured_app():
    names = [l["name"] for l in levels.LEVELS]
    assert len(set(names)) == len(names) and set(names) == set(levels.MEASURED["levels"])
    apps = [levels.MEASURED["levels"][n]["app"] for n in names]
    assert apps == sorted(apps) and len(set(apps)) == len(apps)
    assert all(l["base"] in levels.PROFILES and 0 <= l["p"] < 1 for l in levels.LEVELS)
    assert all(levels.MEASURED["levels"][n]["ci"][0] <= levels.MEASURED["levels"][n]["app"] <= levels.MEASURED["levels"][n]["ci"][1] for n in names)


def test_mapping_monotonic():
    order = {l["name"]: i for i, l in enumerate(levels.LEVELS)}
    xs = [i / 200 for i in range(0, 200)]
    idx = [order[levels.level_for_attack_per_piece(x)] for x in xs]
    assert idx == sorted(idx)
    for n, v in levels.MEASURED["levels"].items():
        assert levels.level_for_attack_per_piece(v["app"]) == n
    t_idx = [order[levels.tier_to_level(t)] for t in TIERS]
    assert t_idx == sorted(t_idx) and t_idx[0] == 0 and t_idx[-1] == len(levels.LEVELS) - 1  # U/X는 최고 레벨로 clamp


def test_no_nicknames_in_source():
    d = ROOT / "samples" / "my_replays"
    stems = {t for f in d.glob("*.ttrm") for t in f.stem.lower().replace("-", "_").split("_")[1:] if len(t) >= 4 and not t.isdigit()} if d.is_dir() else set()
    text = (ROOT / "solver" / "levels.py").read_text(encoding="utf-8").lower()
    assert not [t for t in stems if t in text]


def test_play_cancel_progress_and_evals_match_ghost_run():
    import random
    import threading
    ev = threading.Event()
    ctx = beam.Context(Rules(), W, levels.PROFILES["fast_prune"], cancel=ev)
    ref, ref_evs, _ = bot.ghost_run(beam.Context(Rules(), W, levels.PROFILES["fast_prune"]), SC["queue"], SC["garbage"], 6)
    evs, fr = [], []
    got, _ = levels.play(ctx, SC["queue"], SC["garbage"], 6, random.Random(1), 0.0, lambda f, s: fr.append((f, s)), evs)
    assert got == ref and evs == ref_evs and fr[0] == (0.0, "bot") and len(fr) == 6
    ev.set()
    try:
        levels.play(ctx, SC["queue"], SC["garbage"], 6, random.Random(1), 0.0)
        raise AssertionError("not cancelled")
    except beam.Cancelled:
        pass


def test_unknown_level_and_shared_rng():
    with pytest.raises(ValueError, match="unknown level"):
        levels.level_by_name("L9")
    r1, d1 = levels.level_rng("L3", ["T", "I"], [], 10)
    r2, d2 = levels.level_rng("L3", ["T", "I"], [], 10)
    assert d1 == d2 and r1.random() == r2.random()  # 같은 입력 -> 같은 난수
    assert levels.level_rng("L2", ["T", "I"], [], 10)[0].random() != levels.level_rng("L3", ["T", "I"], [], 10)[0].random()
