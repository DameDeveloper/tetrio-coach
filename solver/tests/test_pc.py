"""solver.pc 테스트: 독립 전수 탐색(solve)과 피복 DAG 모델(PCTarget)의 교차검증, 열거/DP 일치, 저장된 PC 후보 재계산."""
import json
import random
from pathlib import Path

import pytest

from core.movegen import reachable
from core.pieces import cells as piece_cells
from solver import coverage, discover, pc

ROOT = Path(__file__).resolve().parents[2]
DISC = ROOT / "solver" / "discovered_builds.json"


def _replay(path, total_height):
    """core 규칙만으로 해를 재생: 각 수가 core.reachable의 도달 가능한 칸 집합이고 줄 제거 후 보드가 비면 True (solver.bits를 쓰지 않는 독립 확인)."""
    rows = []
    for st in path:
        if st["piece"] is None:
            continue
        cs = {tuple(c) for c in st["cells"]}
        assert max(y for _, y in cs) < total_height
        assert any({tuple(c) for c in piece_cells(st["piece"], m.x, m.y, m.r)} == cs for m in reachable(tuple(rows), st["piece"]))
        g = list(rows) + [0] * (max(y for _, y in cs) + 1 - len(rows))
        for x, y in cs:
            assert not (g[y] >> x) & 1
            g[y] |= 1 << x
        rows = [r for r in g if r != 0b1111111111]
    return rows == []


def test_solve_known_trivial_cases():
    assert pc.solve("OOOOO", 5, 2) and not pc.solve("OOOO", 5, 2)  # 2x2 O 다섯 개 = 10x2 PC
    assert pc.solve("I" * 10, 10, 4)  # 세로 I 열 개 = 10x4 PC (마지막 피스에서 4줄 동시 제거)


def test_solve_path_replays_under_core_rules():
    path = pc.solve("OOOOO", 5, 2)
    assert _replay(path, 2)
    path = pc.solve("I" * 10, 10, 4)
    assert len(path) == 10 and _replay(path, 4)


def test_tiling_count_2_line_and_validity():
    til = list(pc.enumerate_tilings(rows=2, per_type=5))
    assert len(til) == 64  # 10x2를 테트로미노 5개로 채우는 방법(색 구분) 수: 이 구현의 열거값, 독립 출처 없음
    for t in til:
        cells = [c for _, cs in t for c in cs]
        assert len(cells) == 20 and len(set(cells)) == 20 and all(0 <= x < 10 and 0 <= y < 2 for x, y in cells)


def test_tiling_dag_model_matches_free_search_2line():
    """2줄 PC(5피스): 모든 피복의 합집합 DAG 모델 == 피복 없는 전수 탐색. 시드 고정 무작위 6피스열(중복 허용) 200개."""
    ts = [pc.PCTarget(t, height=2) for t in pc.enumerate_tilings(rows=2, per_type=5)]
    m = coverage.Model(ts)
    rng = random.Random(7)
    pos = 0
    for _ in range(200):
        q = "".join(rng.choice("IOTSZLJ") for _ in range(6))
        F, ok = m.start(), False
        for p in q:
            F, ok = m.step(F, p)
            if ok or not F:
                break
        assert ok == bool(pc.solve(q, 5, 2)), q
        pos += ok
    assert pos >= 5  # 양성 사례가 충분해야 교차검증이 의미 있다


def test_line_clear_is_simulated_in_dag():
    # 5개의 O(2줄 PC): 첫 줄이 다 차기 전에도 지워진 뒤에도 놓을 수 있는 순서 모두 DAG에 있다 -> 어느 O든 먼저 놓을 수 있음
    til = [("O", frozenset((x + dx, y) for dx in (0, 1) for y in (0, 1))) for x in range(0, 10, 2)]
    t = pc.PCTarget(til, height=2)
    assert len(t.edges[0]) == 5 and t.full in {S | (1 << j) for S, es in t.edges.items() for j, _ in es}
    assert coverage.coverage_exact(coverage.Model([t]), steps=5) == pytest.approx(0.0)  # 한 bag에 O는 하나라 5개 O는 불가
    assert pc.enumerate_queues(coverage.Model([t]), 5) == 0.0


def test_enumeration_matches_dp_2line_union():
    ts = [pc.PCTarget(t, height=2) for t in pc.enumerate_tilings(rows=2, per_type=5)]
    m = coverage.Model(ts)
    assert abs(pc.enumerate_queues(m, 6) - coverage.coverage_exact(m, steps=6)) < 1e-12


def test_height_and_feasibility_pruning_are_necessary_conditions():
    assert pc.height_left((), 0) == 4
    assert pc.height_left((0b11,), 3) == 3  # 12칸을 놓고 2칸이 남았다 = 한 줄을 지웠다 -> 앞으로는 높이 3까지만
    assert pc.feasible((), 0) and not pc.feasible((0b1,), 9)  # 1칸이 남고 피스 9개 -> 어떤 줄 수로도 4의 배수가 안 맞는다


def _load():
    if not DISC.exists():
        pytest.skip("discovered_builds.json missing")
    return json.loads(DISC.read_text(encoding="utf-8"))


def test_stored_pc_candidates():
    pcs = [b for b in _load()["builds"] if b["family"] == "pc"]
    assert len(pcs) >= 3, "PC candidates missing"
    for b in pcs:
        r = b["coverage"]["report"]
        assert r["method"] == "exact_dp_pc_tiling" and r["cross_check"]["matches_dp"] is True and r["cross_check"]["steps"] == 11
        assert b["coverage"]["value"] == r["values"]["mirror_union"] > 0 and b["coverage"]["computed"] == b["coverage"]["value"]
        assert b["status"] == "unverified" and b["fumen"]["verified"] is False and b["output"]["pc"] is True
        til = [(t["piece"], frozenset(tuple(c) for c in t["cells"])) for t in r["tiling"]]
        assert sorted(p for p, _ in til) == b["requires"]["pieces_any"][0]["pieces"] and len(til) == 10
        from core import fumen
        assert fumen.decode(b["fumen"]["pages"][0])[0]["colors"] == discover.pc_colors(til)


def test_stored_pc_candidate_recomputes():
    b = next(b for b in _load()["builds"] if b["family"] == "pc")
    r = b["coverage"]["report"]
    til = [(t["piece"], frozenset(tuple(c) for c in t["cells"])) for t in r["tiling"]]
    item = discover.pc_item(til)
    assert item["values"] == r["values"] and item["cross_check"]["matches_dp"] is True
