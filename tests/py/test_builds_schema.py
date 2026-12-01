"""data/builds/builds.json 스키마·출처 검증 (docs/SCHEMA.md `builds/1`).

qa 독립 구현: researcher의 검증기와 별개로 작성해 교차 검증한다. 파일이 아직 없으면 skip.
validate_builds()는 오류 문자열 리스트를 돌려준다(빈 리스트 = 통과).
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BUILDS = ROOT / "data" / "builds" / "builds.json"

CATEGORIES = {"opener", "midgame", "pc", "combo", "stacking", "defense"}
DIFFICULTY = {"easy", "medium", "hard", "expert"}
STATUS = {"verified", "partial", "unverified"}
COV_KIND = {"published", "computed", "none"}
TEXT_KEYS = ("summary_ko", "strengths_ko", "weaknesses_ko", "counters_ko")
FUMEN_RE = re.compile(r"^[vd](115|110)@\S+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def validate_builds(doc):
    errs = []
    if not isinstance(doc, dict) or doc.get("schema") != "builds/1":
        return ['schema != "builds/1"']
    builds = doc.get("builds")
    if not isinstance(builds, list) or not builds:
        return ["builds must be a non-empty list"]
    ids = [b.get("id") for b in builds if isinstance(b, dict)]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errs.append(f"duplicate ids: {sorted(map(str, dup))}")
    idset = set(ids)
    for b in builds:
        if not isinstance(b, dict):
            errs.append("build entry is not an object")
            continue
        i = b.get("id", "?")
        e = lambda m: errs.append(f"[{i}] {m}")  # noqa: E731
        if not isinstance(b.get("id"), str) or not re.fullmatch(r"[a-z0-9][a-z0-9\-]*", b.get("id", "")):
            e("id must be kebab-case string")
        if not (isinstance(b.get("names"), list) and b["names"] and all(isinstance(n, str) and n for n in b["names"])):
            e("names must be non-empty list of strings")
        if b.get("category") not in CATEGORIES:
            e(f"bad category {b.get('category')!r}")
        if not (b.get("difficulty") in DIFFICULTY or b.get("difficulty") is None):
            e(f"bad difficulty {b.get('difficulty')!r}")
        if b.get("status") not in STATUS:
            e(f"bad status {b.get('status')!r}")
        mem = b.get("memorization")
        legacy = True  # 출처가 명시하지 않은 값은 모든 status에서 null 허용(지어내기 금지; researcher 합의)
        if not ((mem is None and legacy) or (isinstance(mem, int) and not isinstance(mem, bool) and 1 <= mem <= 5)):
            e("memorization must be int 1..5")
        if not ((b.get("mirror") is None and legacy) or isinstance(b.get("mirror"), bool)):
            e("mirror must be bool")
        # fumen
        fu = b.get("fumen")
        if not isinstance(fu, dict) or not isinstance(fu.get("pages"), list) or not isinstance(fu.get("verified"), bool):
            e("fumen{pages[],verified} malformed")
        else:
            for p in fu["pages"]:
                if not (isinstance(p, str) and FUMEN_RE.match(p)):
                    e(f"fumen page not a fumen string: {str(p)[:30]!r}")
            if b.get("status") == "verified" and not (fu["pages"] and fu["verified"]):
                e("status=verified requires fumen pages and fumen.verified=true")
        # coverage
        cov = b.get("coverage")
        if not isinstance(cov, dict) or cov.get("kind") not in COV_KIND:
            e("coverage.kind malformed")
        else:
            v = cov.get("value")
            if cov["kind"] == "none" and v is not None:
                e("coverage.kind=none but value set")
            if v is not None:
                if not (isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1):
                    e("coverage.value must be 0..1 (fraction)")
                if not cov.get("source") or not cov.get("basis"):
                    e("coverage.value requires source and basis")
            if cov["kind"] == "computed" and cov.get("computed") in (None, False, {}):
                e("coverage.kind=computed requires coverage.computed")
        # output
        out = b.get("output")
        if not isinstance(out, dict) or "attack_lines" not in out or "kind" not in out:
            e("output{attack_lines,kind} malformed")
        elif out["attack_lines"] is not None and not (isinstance(out["attack_lines"], (int, float)) and out["attack_lines"] >= 0):
            e("output.attack_lines must be number>=0 or null")
        # text
        tx = b.get("text")
        if not isinstance(tx, dict):
            e("text missing")
        else:
            for k in TEXT_KEYS:
                if tx.get(k) is None and k != "summary_ko":
                    continue
                if not isinstance(tx.get(k), str) or not tx[k].strip():
                    e(f"text.{k} missing/empty")
                elif len(tx[k]) > 400:
                    e(f"text.{k} longer than 400 chars")
        # sources: 레거시(legacy_ref) 외에는 출처 필수
        src = b.get("sources")
        if not isinstance(src, list):
            e("sources must be a list")
        else:
            if not src and not b.get("legacy_ref"):
                e("non-legacy build requires at least one source")
            for s in src:
                if not (isinstance(s, dict) and isinstance(s.get("url"), str) and s["url"].startswith(("http://", "https://"))):
                    e(f"bad source url: {s!r}"[:80])
                    continue
                if s.get("kind") == "legacy" and s.get("accessed") is None:
                    continue  # 기존 dict의 ref(실재 미확인) — 접속일 없음이 정상
                if not (isinstance(s.get("accessed"), str) and DATE_RE.match(s["accessed"])):
                    e(f"source.accessed must be YYYY-MM-DD: {s['url']}")
        if b.get("status") in ("verified", "partial"):
            if not b.get("sources"):
                e("verified/partial requires sources")
            elif not any(isinstance(x, dict) and x.get("claims") for x in b["sources"]):
                e("verified/partial requires at least one source with non-empty claims")
        # 참조 무결성
        for k in ("followups", "prereqs"):
            for ref in b.get(k, []) or []:
                if ref not in idset:
                    e(f"{k} references unknown id {ref!r}")
    return errs


def _minimal():
    return {"schema": "builds/1", "builds": [{
        "id": "tki", "names": ["TKI"], "category": "opener", "difficulty": "easy", "status": "unverified",
        "memorization": 2, "mirror": True, "fumen": {"pages": [], "verified": False},
        "coverage": {"kind": "none", "value": None},
        "output": {"attack_lines": 4, "kind": "TSD"},
        "text": {k: "x" for k in TEXT_KEYS}, "sources": [], "legacy_ref": "TKI",
        "followups": [], "prereqs": []}]}


def test_validator_accepts_minimal():
    assert validate_builds(_minimal()) == []


def test_unknown_values_may_be_null_but_summary_required():
    d = _minimal()
    b = d["builds"][0]
    b.update(difficulty=None, memorization=None, mirror=None)
    b["text"].update(strengths_ko=None, weaknesses_ko=None, counters_ko=None)
    assert validate_builds(d) == []
    b["text"]["summary_ko"] = None
    assert any("summary_ko" in e for e in validate_builds(d))


@pytest.mark.parametrize("mutate,needle", [
    (lambda d: d.update(schema="builds/2"), "schema"),
    (lambda d: d["builds"][0].update(category="x"), "category"),
    (lambda d: d["builds"][0].update(memorization=6), "memorization"),
    (lambda d: d["builds"][0].update(legacy_ref=None), "requires at least one source"),
    (lambda d: d["builds"][0]["coverage"].update(kind="published", value=0.5), "source and basis"),
    (lambda d: d["builds"][0]["coverage"].update(kind="published", value=62, source="u", basis="b"), "0..1"),
    (lambda d: d["builds"][0]["fumen"].update(pages=["not-fumen"]), "fumen string"),
    (lambda d: d["builds"][0].update(status="verified"), "verified"),
    (lambda d: d["builds"][0].update(status="partial", sources=[{"url": "https://x", "accessed": "2026-01-01", "claims": []}]), "non-empty claims"),
    (lambda d: d["builds"][0].update(followups=["nope"]), "unknown id"),
    (lambda d: d["builds"][0]["text"].update(summary_ko="가" * 401), "400"),
    (lambda d: d["builds"].append(dict(d["builds"][0])), "duplicate"),
    (lambda d: d["builds"][0].update(sources=[{"url": "ftp://x", "accessed": "2026-01-01"}]), "source url"),
    (lambda d: d["builds"][0].update(sources=[{"url": "https://x", "accessed": "yesterday"}]), "accessed"),
])
def test_validator_rejects(mutate, needle):
    d = _minimal()
    mutate(d)
    errs = validate_builds(d)
    assert errs and any(needle in e for e in errs), errs


@pytest.mark.skipif(not BUILDS.exists(), reason="data/builds/builds.json 아직 없음 (researcher 산출물)")
def test_real_builds_json_valid():
    doc = json.loads(BUILDS.read_text(encoding="utf-8"))
    errs = validate_builds(doc)
    assert not errs, "\n".join(errs[:30])


@pytest.mark.skipif(not BUILDS.exists(), reason="builds.json 없음")
def test_legacy_builds_preserved():
    """기존 15개 빌드가 모두 이전되어 있고(삭제 금지) legacy 출력 보존용 이름이 일치."""
    import golden_lib as g
    want = json.loads(g.GOLDEN_A.read_text(encoding="utf-8"))["build_api"]["names"]
    doc = json.loads(BUILDS.read_text(encoding="utf-8"))
    have = {b.get("legacy_ref") for b in doc["builds"]} | {n for b in doc["builds"] for n in b.get("names", [])}
    assert not [n for n in want if n not in have], "legacy 빌드 누락"
