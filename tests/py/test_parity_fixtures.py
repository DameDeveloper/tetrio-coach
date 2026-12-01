"""Python 규칙 엔진(core.api.run_op)을 parity_fixture/1 픽스처로 검증한다.

픽스처 위치:
  tests/fixtures/parity/*.json   engine 생성(src: oracle|hand|replay)
  tests/golden_rules/*.json      qa 독립 수제 케이스(출처 주석 필수, src:"hand")
JS 쪽은 tests/js/parity.test.mjs가 같은 파일을 읽어 runOp(op, in)과 비교한다.
op이 아직 구현되지 않았으면(예외 메시지에 'unsupported op') skip.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DIRS = [ROOT / "tests" / "fixtures" / "parity", ROOT / "tests" / "golden_rules"]
SRC_OK = {"hand", "oracle", "replay", "qa-ref"}  # qa-ref: qa 독립 참조 구현으로 탐색/계산한 케이스


def is_subset(want, got):
    """want 의 모든 키/값이 got 에 있음(dict 는 키 부분집합, list 는 길이·원소 모두 일치). golden_rules 의 match:"subset" 용."""
    if isinstance(want, dict):
        return isinstance(got, dict) and all(k in got and is_subset(v, got[k]) for k, v in want.items())
    if isinstance(want, list):
        return isinstance(got, list) and len(want) == len(got) and all(is_subset(a, b) for a, b in zip(want, got))
    return want == got


def _files():
    return sorted(f for d in DIRS if d.exists() for f in d.glob("*.json"))


def _cases():
    out = []
    for f in _files():
        doc = json.loads(f.read_text(encoding="utf-8"))
        for c in doc.get("cases", []):
            out.append(pytest.param(f.name, c, id=f"{f.parent.name}/{f.stem}:{c.get('id')}"))
    return out


def test_fixture_files_well_formed():
    files = _files()
    if not files:
        pytest.skip("픽스처 없음 (engine 산출물 대기)")
    for f in files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        assert doc.get("schema") == "parity_fixture/1", f.name
        assert isinstance(doc.get("suite"), str) and doc["suite"], f.name
        ids = [c.get("id") for c in doc["cases"]]
        assert len(ids) == len(set(ids)), f"{f.name}: 중복 id"
        for c in doc["cases"]:
            assert {"id", "op", "in", "out", "src"} <= set(c), f"{f.name}:{c.get('id')}"
            assert c["src"] in SRC_OK, f"{f.name}:{c['id']} src={c['src']!r}"
            if f.parent.name == "golden_rules":
                assert c["src"] in ("hand", "qa-ref") and c.get("note"), f"{f.name}:{c['id']} 수제 케이스는 note(출처) 필수"
                assert c.get("grade") in ("V-source", "ref-match", "V-hand"), f"{f.name}:{c['id']} grade 필수"
                if c["grade"] == "V-source":
                    assert c.get("sources") and all(u.startswith("https://") for u in c["sources"]) and c.get("accessed"), \
                        f"{f.name}:{c['id']} V-source 는 출처 URL 과 접속일 필수"


@pytest.mark.parametrize("fname,case", _cases())
def test_python_engine_matches_fixture(fname, case):
    api = pytest.importorskip("core.api", reason="core/ 아직 없음")
    try:
        got = api.run_op(case["op"], case["in"])
    except Exception as e:  # noqa: BLE001
        if "unsupported op" in str(e):
            pytest.skip(f"op {case['op']} 미구현")
        raise
    got = json.loads(json.dumps(got))
    if case.get("match") == "subset":
        assert is_subset(case["out"], got), f"{fname}:{case['id']}\nwant(subset)={case['out']}\n got={got}"
    else:
        assert got == case["out"], f"{fname}:{case['id']}"
