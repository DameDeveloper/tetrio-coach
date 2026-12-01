"""pathfind/coverage 테스트. 가능하면 data/builds/builds.json의 fumen을 쓰고, 없으면 skip."""
import json
from pathlib import Path

import pytest

from core import fumen
from core.board import fits
from core.movegen import reachable
from core.pieces import cells as pcells
from core.queue import generate_queue
from solver import coverage, pathfind

BUILDS = Path(__file__).resolve().parents[2] / "data" / "builds" / "builds.json"


def get(bid):
    if not BUILDS.exists():
        pytest.skip("builds.json missing")
    for b in json.loads(BUILDS.read_text(encoding="utf-8"))["builds"]:
        if b["id"] == bid:
            return b
    pytest.skip(f"{bid} not in builds.json")


def fumen_from_rows(rows_top_first):
    """위에서 아래 문자열 -> 색칠 fumen 한 페이지"""
    colors = list(reversed(rows_top_first))
    return fumen.encode([{"colors": colors, "under": None, "op": None, "comment": "", "flags": {"lock": True, "mirror": False, "colorize": True, "rise": False}}])


def test_decompose_and_dag_on_hand_diagram():
    # O 두 개를 바닥에 나란히: 어느 순서든 가능, 둘 다 O라 큐에 O가 필요
    fm = fumen_from_rows(["OOOO______", "OOOO______"])
    tg = pathfind.build_targets(fm, 0, mirror=True)
    assert tg["k"] == 2 and tg["pieces"] == {"O": 2}
    m = coverage.Model(tg["standard"] + tg["mirror"])
    # 단순 계산: 앞 3개 큐 피스 안에 O가 2개 있어야 하는데 7-bag에는 O가 한 개뿐 -> 0
    assert coverage.coverage_exact(m) == 0.0


def test_exact_matches_enumeration_and_published_gamushiro():
    b = get("tki")
    tg = pathfind.build_targets(b["fumen"]["pages"][0], 0)
    m = coverage.Model(tg["standard"] + tg["mirror"])
    ok, n = coverage.enumerate_bag(m)
    assert abs(ok / n - coverage.coverage_exact(m)) < 1e-12 and n == 5040
    g = get("gamushiro-stacking")
    item = coverage.compute_build(g)
    assert item["method"] == "exact_dp" and abs(item["values"]["mirror_union"] - 1.0) < 1e-9  # 출처 서술: 거울 병용 시 100%


def test_unsupported_is_reported_not_computed():
    item = coverage.compute_build({"id": "x", "fumen": {"pages": ["v115@broken"]}, "coverage": {}})
    assert item["method"] == "unsupported" and item["value"] is None and item["reason"]
    item2 = coverage.compute_build({"id": "y", "fumen": {"pages": []}, "coverage": {}})
    assert item2["method"] == "unsupported"


def test_find_build_path_is_legal():
    b = get("tki")
    tg = pathfind.build_targets(b["fumen"]["pages"][0], 0)
    ts = tg["standard"] + tg["mirror"]
    m = coverage.Model(ts)
    q = generate_queue(1, 500, "7-bag")
    hits, wins, offs = coverage.queue_windows(m, q)
    assert hits and wins
    path = pathfind.find_build_path(ts, q[offs[0]:], max_queue=m.k + 1)
    assert path is not None
    t = next(x for x in ts if x.name == path["variant"])
    rows = list(t.gray)
    n_place = 0
    for st in path["steps"]:
        if st["action"] != "place":
            continue
        cells = [tuple(c) for c in st["cells"]]
        assert all(not ((rows[y] >> x) & 1) if y < len(rows) else True for x, y in cells)
        keyset = {frozenset(pcells(st["piece"], mv.x, mv.y, mv.r)) for mv in reachable(tuple(rows), st["piece"])}
        assert frozenset(cells) in keyset
        for x, y in cells:
            while len(rows) <= y:
                rows.append(0)
            rows[y] |= 1 << x
        n_place += 1
    assert n_place == t.k


def test_enumeration_matches_dp_for_every_model_variant():
    # hold/no-hold x standard/mirror-union, k=4 diagram (steps 5) and a k=7 build (steps 8, bag 2 weighted)
    tg = pathfind.build_targets(fumen_from_rows(["IIII______"] * 4), 0)
    for ts, hold in ((tg["standard"], True), (tg["standard"] + tg["mirror"], True), (tg["standard"] + tg["mirror"], False)):
        m = coverage.Model(ts, hold=hold)
        steps = m.k + (1 if hold else 0)
        assert abs(coverage.enumerate_exact(m, steps) - coverage.coverage_exact(m, steps)) < 1e-12
    item = coverage.compute_build(get("gamushiro-stacking"))
    assert item["k"] == 7 and item["cross_check"]["matches_dp"]


def test_ambiguous_diagram_is_unsupported(monkeypatch):
    monkeypatch.setattr(pathfind, "MAX_VARIANTS", 1)
    item = coverage.compute_build({"id": "amb", "fumen": {"pages": [fumen_from_rows(["IIII______"] * 4)]}, "coverage": {}})
    assert item["method"] == "unsupported" and item["value"] is None and "ambiguous" in item["reason"]


def test_report_format():
    rep = coverage.build_report([get("gamushiro-stacking")], ids=["gamushiro-stacking"])
    assert rep["schema"] == "coverage_report/1"
    it = rep["items"][0]
    assert {"build_id", "method", "k", "value", "values", "assumptions", "caveats", "published"} <= set(it)
    assert {"standard", "mirror_union", "mirror_union_harddrop_only", "mirror_union_no_hold", "first_bag_skip", "first_bag_skip_mirror_union"} == set(it["values"])
