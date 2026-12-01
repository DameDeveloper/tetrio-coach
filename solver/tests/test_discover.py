"""solver.discover 테스트: 재현성, fumen 왕복, 기존 빌드와의 중복 제거, 저장된 후보 검증."""
import importlib.util
import json
from pathlib import Path

import pytest

from core import fumen
from solver import coverage, discover, pathfind

ROOT = Path(__file__).resolve().parents[2]
BUILDS = ROOT / "data" / "builds" / "builds.json"
DISC = ROOT / "solver" / "discovered_builds.json"


def load_builds():
    if not BUILDS.exists():
        pytest.skip("builds.json missing")
    return json.loads(BUILDS.read_text(encoding="utf-8"))["builds"]


def load_disc():
    if not DISC.exists():
        pytest.skip("discovered_builds.json missing")
    return json.loads(DISC.read_text(encoding="utf-8"))


def test_search_is_reproducible():
    b = load_builds()
    c1, s1 = discover.search(b)
    c2, s2 = discover.search(b)
    assert [c["key"] for c in c1] == [c["key"] for c in c2] and c1
    assert [c["colors"] for c in c1] == [c["colors"] for c in c2]
    assert {k: v for k, v in s1.items()} == {k: v for k, v in s2.items()}


def test_every_candidate_has_tspin_output_and_roundtrips():
    cands, _ = discover.search(load_builds())
    for c in cands[:10]:
        assert c["kinds"] == ["TSD"]
        fm = discover.encode_fumen(c["colors"], "x")
        assert fumen.decode(fm)[0]["colors"] == c["colors"]
        assert "T" not in "".join(c["colors"])


def test_stored_candidates_are_complete_and_consistent():
    doc = load_disc()
    assert doc["schema"] == "builds/1" and len(doc["builds"]) >= 3
    ids = [b["id"] for b in doc["builds"]]
    assert len(set(ids)) == len(ids)
    for b in doc["builds"]:
        assert b["status"] == "unverified" and b["fumen"]["verified"] is False and b["coverage"]["verified"] is False
        assert b["coverage"]["kind"] == "computed" and b["coverage"]["source"] == "computed"
        assert b["sources"][0]["note"].startswith("discovered by solver.discover")
        if b["family"] == "pc":  # PC는 test_pc.py가 따로 검증(T 포함, 모양 고정 모델)
            continue
        r = b["coverage"]["report"]
        assert r["method"] == "exact_dp" and r["cross_check"]["matches_dp"] is True
        assert b["coverage"]["value"] == r["values"]["mirror_union"] >= (discover.TST_MIN_COVERAGE if b.get("family") == "tst" else discover.MIN_COVERAGE)
        fm = b["fumen"]["pages"][0]
        pg = fumen.decode(fm)[0]
        assert fumen.encode(fumen.decode(fm)) == fm  # 왕복
        assert discover.encode_fumen(pg["colors"], pg["comment"]) == fm
        assert "T" not in "".join(pg["colors"])


def test_stored_candidate_coverage_recomputes():
    b = load_disc()["builds"][0]
    item = coverage.compute_build({"id": b["id"], "status": "unverified", "fumen": b["fumen"], "requires": {"mirror_ok": True}, "coverage": {}})
    assert item["method"] == "exact_dp" and item["cross_check"]["matches_dp"] is True
    assert item["values"] == b["coverage"]["report"]["values"]


def test_discovered_doc_passes_builds_validator():
    spec = importlib.util.spec_from_file_location("validate_builds", ROOT / "data" / "builds" / "validate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.validate(load_disc()) == []


def test_not_in_existing_builds_and_dedupe_by_shape_and_mirror():
    builds = load_builds()
    ck, sk, fs = discover.existing_keys(builds)
    doc = load_disc()
    for b in doc["builds"]:
        pg = fumen.decode(b["fumen"]["pages"][0])[0]
        c, s = discover.keys(pg["colors"])
        assert c not in ck and s not in sk and b["fumen"]["pages"][0] not in fs
    # 후보 하나를 기존 빌드로 넣으면 그 모양과 거울 모양이 모두 탐색에서 빠진다
    cands, _ = discover.search(builds)
    victim = cands[0]
    fake = {"id": "x", "fumen": {"pages": [discover.encode_fumen(discover.mirror_colors(victim["colors"]))]}}
    cands2, st2 = discover.search(builds + [fake])
    assert victim["key"] not in {c["key"] for c in cands2}
    assert st2["dup_existing"] > 0 and len(cands2) == len(cands) - 1


# ---- 계열(family): TST / DT ----

def _rows_from_fumen(fm):
    pg = fumen.decode(fm)[0]
    return discover._rows_of({(x, y) for y, r in enumerate(pg["colors"]) for x, ch in enumerate(r.ljust(10, "_")[:10]) if ch != "_"})


def test_every_stored_build_has_family_and_generator():
    doc = load_disc()
    fams = {b["family"] for b in doc["builds"]}
    assert fams <= {"tsd", "tst", "pc"} and "tsd" in fams
    for b in doc["builds"]:
        assert b["generator"]["id"] == discover.GENERATORS[b["family"]]
        assert b["output"]["kind"] == {"tsd": "TSD", "tst": "TST", "pc": "PC"}[b["family"]]
        assert b["id"].startswith({"tst": "disc-tst-", "pc": "disc-pc-"}.get(b["family"], "disc-"))
        # 중복 피스(TST)는 개수만큼 반복되어 k와 맞는다
        assert len(b["requires"]["pieces_any"][0]["pieces"]) == b["coverage"]["report"]["k"]
    assert sum(1 for b in doc["builds"] if b["family"] == "tsd") >= 3


def test_stored_tst_candidates_really_clear_three_lines():
    tst = [b for b in load_disc()["builds"] if b["family"] == "tst"]
    assert tst, "no TST candidate stored"
    from core.movegen import reachable
    from core.pieces import cells as piece_cells
    from core.rules import Rules
    for b in tst:
        rows = _rows_from_fumen(b["fumen"]["pages"][0])
        full_moves = [m for m in reachable(rows, "T", Rules(), dedupe_cells=True) if m.spin == "full"]
        cleared = []
        for m in full_moves:
            cs = piece_cells("T", m.x, m.y, m.r)
            grid = list(rows) + [0] * 5
            for x, y in cs:
                grid[y] |= 1 << x
            cleared.append(sum(1 for y in {y for _, y in cs} if grid[y] == 0b1111111111))
        assert 3 in cleared, b["id"]
        assert discover.tst_outputs(rows) == {"TST"}
        r = b["coverage"]["report"]
        assert r["method"] == "exact_dp" and r["cross_check"]["matches_dp"] is True and r["values"]["mirror_union"] > 0


def test_tst_search_bounded_is_deterministic(monkeypatch):
    slots = [s for s in discover.tst_slots() if s[0] == 4]
    monkeypatch.setattr(discover, "tst_slots", lambda: slots)
    b = load_builds()
    runs = []
    for _ in range(2):
        st = {}
        c, st = discover.search_tst(b, st, max_nodes=4000)
        runs.append(([x["key"] for x in c], [x["colors"] for x in c], dict(st)))
    assert runs[0] == runs[1] and runs[0][2]["tst_nodes"] > 0 and runs[0][2]["tst_stacks"] > 0


def test_dt_sequence_requires_tsd_then_tst_and_probe_is_honest():
    # TSD 후보 스택 위에서는 TSD 다음 TST가 이어지지 않는다 -> None (시뮬레이션이 아무거나 통과시키지 않음)
    tsd = next(b for b in load_disc()["builds"] if b["family"] == "tsd")
    assert discover.dt_sequence(_rows_from_fumen(tsd["fumen"]["pages"][0])) is None
    doc = load_disc()
    assert doc["stats"]["dt_sequences"] >= len(doc["dt_probe"])
    for d in doc["dt_probe"]:  # 있으면 모두 재시뮬레이션으로 확인되고 커버리지를 주장하지 않는다
        assert d["family"] == "dt" and d["coverage"] is None
        rows = _rows_from_fumen(d["fumen"])
        res = discover.dt_sequence(rows)
        assert res is not None and res[0] != rows
