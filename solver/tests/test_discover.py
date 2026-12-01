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
        r = b["coverage"]["report"]
        assert r["method"] == "exact_dp" and r["cross_check"]["matches_dp"] is True
        assert b["coverage"]["value"] == r["values"]["mirror_union"] >= discover.MIN_COVERAGE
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
