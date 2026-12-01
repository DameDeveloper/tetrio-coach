"""기존 기능 회귀: parse_local_ttrm / compute_aggregates_v2 / generate_full_feedback / build_patterns.

골든(tests/golden/regression_a.json)은 ML 비활성 기준. 갱신은 리드 승인 필수.
"""
import json

import pytest

import golden_lib as g

GOLDEN = json.loads(g.GOLDEN_A.read_text(encoding="utf-8"))


def _roundtrip(o):
    return json.loads(json.dumps(o, ensure_ascii=False, default=str))


@pytest.mark.parametrize("name,path,user", g.TTRM_CASES, ids=[c[0] for c in g.TTRM_CASES])
def test_ttrm_case_matches_golden(no_ml, name, path, user):
    got = _roundtrip(g.compute_ttrm_case(name, path, user))
    want = GOLDEN["ttrm"][name]
    assert got["parse"] == want["parse"]
    assert got["agg"] == want["agg"]
    assert got["feedback"]["coach"] == want["feedback"]["coach"]
    assert got["feedback"]["roadmap"] == want["feedback"]["roadmap"]


def test_deterministic_two_runs(no_ml):
    a = _roundtrip(g.compute_all())
    b = _roundtrip(g.compute_all())
    assert a == b


@pytest.mark.parametrize("name", list(g.PLACEMENT_CASES))
def test_placement_cases_match_golden(no_ml, name):
    base = GOLDEN["ttrm"]["sample_replay"]["agg"]
    got = _roundtrip(g.compute_placement_cases(base)[name])
    assert got == GOLDEN["placements"][name]


def _is_superset(actual, want):
    """actual이 want의 모든 키/값을 포함(추가 키는 허용). DB 이전 시 필드 추가를 허용하기 위함."""
    if isinstance(want, dict):
        return isinstance(actual, dict) and all(k in actual and _is_superset(actual[k], v) for k, v in want.items())
    return actual == want


def test_build_api_legacy_compatible():
    got = _roundtrip(g.compute_build_api())
    want = GOLDEN["build_api"]
    assert got["names"][:len(want["names"])] == want["names"]  # 기존 빌드 삭제/순서변경 금지
    assert got["tier_recs"] == want["tier_recs"]
    assert got["tier_table"] == want["tier_table"]
    for gb, wb in zip(got["builds"], want["builds"]):
        assert _is_superset(gb, wb), wb["name"]
    for n, wi in want["info"].items():
        assert (got["info"][n] is None) == (wi is None), n
        if wi is not None:
            assert _is_superset(got["info"][n], wi), n


def test_error_paths():
    tc = g._app()
    with pytest.raises(FileNotFoundError):
        tc.parse_local_ttrm(str(g.INPUTS / "does_not_exist.ttrm"))
    with pytest.raises(ValueError):
        tc.parse_local_ttrm(str(g.INPUTS / "broken.ttrm"))
    for f in ("no_rounds.ttrm", "empty_rounds.ttrm"):
        with pytest.raises(ValueError):
            tc.parse_local_ttrm(str(g.INPUTS / f))


def test_aggregates_empty():
    assert g._app().compute_aggregates_v2([]) == {}


def test_no_network_during_regression(no_ml):
    """conftest의 네트워크 차단이 실제로 동작하는지(회귀 경로가 외부 호출을 하면 실패해야 함)."""
    import socket
    with pytest.raises(RuntimeError):
        socket.create_connection(("example.com", 80), timeout=1)
