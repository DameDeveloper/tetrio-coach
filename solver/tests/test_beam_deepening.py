"""반복 심화/가지치기 옵션 테스트(기본 프로파일 출력은 변하지 않아야 한다)."""
from core.queue import generate_queue
from core.rules import Rules

from solver import beam, evaluate as ev

BASE = {"width": 8, "depth": 5, "max_nodes": 1500, "tier2_depth": 1, "time_ms": 60000}
DEEP = dict(BASE, margin=12.0, xdedupe=True, stage2={"width": 16, "root_margin": 8.0, "max_nodes": 1500})
QUEUE = generate_queue(7, 30, "7-bag")


def run(prof, rows=(), hold=None):
    ctx = beam.Context(Rules(), ev.load_weights(), prof)
    return beam.search(ctx, rows, hold, 0, 0, QUEUE, 0)


def key(res):
    return [(r["idx"], round(r["value"], 9), r["move"]["cells"]) for r in res["roots"]]


def test_determinism():
    assert key(run(DEEP)) == key(run(DEEP))


def test_pruning_off_equals_old_output():
    off = dict(BASE, margin=None, xdedupe=False, stage2=None)
    assert key(run(off)) == key(run(BASE))


def test_deepening_never_worse_than_stage1():
    a, b = run(BASE), run(dict(BASE, stage2={"width": 16, "root_margin": 8.0, "max_nodes": 1500}))
    assert b["roots"][0]["value"] >= a["roots"][0]["value"] - 1e-9


def test_incomplete_stage2_falls_back_to_stage1():
    a = run(BASE)
    b = run(dict(BASE, stage2={"width": 16, "root_margin": 8.0, "max_nodes": 1}))
    assert key(a) == key(b)


def test_forced_root_survives_pruning():
    first = run(DEEP)["roots"][-1]["move"]
    ctx = beam.Context(Rules(), ev.load_weights(), dict(DEEP, margin=0.5))
    res = beam.search(ctx, (), None, 0, 0, QUEUE, 0, force={"piece": first["piece"], "cells": first["cells"], "hold": first["hold"], "spin": first["spin"]})
    assert any(r["forced"] for r in res["roots"])


def test_fast_prune_profile_is_fast_plus_margin():
    p = dict(beam.PROFILES["fast_prune"])
    assert p.pop("margin") == 30
    assert p == beam.PROFILES["fast"]
