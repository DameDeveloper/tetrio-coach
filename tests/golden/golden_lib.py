"""회귀 골든 계산 로직. 테스트와 gen_golden.py가 공유한다.

골든 A = ML 비활성(training.ml_model import 실패)로 고정. 골든 B = sklearn 사용 가능 시(선택).
골든 갱신은 리드 승인 필수 (docs/TESTING.md).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
INPUTS = Path(__file__).resolve().parent / "inputs"
GOLDEN_A = Path(__file__).resolve().parent / "regression_a.json"
GOLDEN_B = Path(__file__).resolve().parent / "regression_b_ml.json"

# (케이스 이름, 파일, 사용자명 인자)
TTRM_CASES = [
    ("sample_replay", ROOT / "sample_replay.ttrm", "창호"),
    ("detail_league", INPUTS / "detail_league.ttrm", ""),
    ("legacy_loss_fallback", INPUTS / "legacy_loss_fallback.ttrm", "ChallengerX"),
    ("messy_minimal", INPUTS / "messy_minimal.ttrm", ""),
]

# analyze_build_usage 입력(소문자 피스, 기존 simulator 형식)
def _pl(piece, lines=0, tspin=False, allclear=False):
    return {"piece": piece, "lines": lines, "tspin": tspin, "allclear": allclear}

PLACEMENT_CASES = {
    "empty": [],
    "tki_like": [_pl("i"), _pl("o"), _pl("t", 2, True), _pl("l"), _pl("j"), _pl("s"), _pl("z"), _pl("i", 4)],
    "dt_cannon_like": [_pl("l"), _pl("s"), _pl("t", 2, True), _pl("j"), _pl("t", 3, True), _pl("i")],
    "hachispin_like": [_pl("t", 1, True), _pl("o"), _pl("t", 3, True)],
    "pco_like": [_pl(p) for p in "iolj"] + [_pl("t", 4, False, True)],
    "four_wide": [_pl("i", 1), _pl("o", 1), _pl("t", 1), _pl("l", 1), _pl("j", 1), _pl("s")],
    "stsd_midgame": [_pl(p) for p in "iolsztj"] + [_pl("s"), _pl("o"), _pl("t", 2, True), _pl("i")],
    "unknown_tspin": [_pl("t", 3, True), _pl("o")],
    "alt_keys": [{"piece": "t", "is_tspin": True, "lines_cleared": 2, "i": 3}, {"piece": "o", "is_allclear": True}],
}


def _app():
    import tetrio_coach as tc  # conftest가 tkinter 스텁을 먼저 주입
    return tc


def _norm_parse(parsed):
    parsed = json.loads(json.dumps(parsed, ensure_ascii=False, default=str))
    parsed["filepath"] = Path(parsed["filepath"]).name  # 환경 의존 경로 제거
    return parsed


def _feedback(agg, user, placements, label):
    from training.feedback_generator import generate_full_feedback
    coach, road = generate_full_feedback(agg, user, placements, label)
    return {"coach": coach, "roadmap": road}


def compute_ttrm_case(name, path, user):
    tc = _app()
    parsed = tc.parse_local_ttrm(str(path), user)
    agg = tc.compute_aggregates_v2(parsed["rounds"])
    return {
        "parse": _norm_parse(parsed),
        "agg": agg,
        "feedback": _feedback(agg, user or "tester", None, name),
    }


def compute_placement_cases(base_agg):
    from training.build_patterns import analyze_build_usage
    out = {}
    for name, pls in PLACEMENT_CASES.items():
        out[name] = {
            "detect": analyze_build_usage(pls),
            "feedback": _feedback(base_agg, "창호", pls, "placements:" + name),
        }
    return out


def compute_build_api():
    """build_patterns 공개 API의 현재 결과. researcher가 DB 이전 후에도 레거시 키는 불변이어야 한다."""
    from training import build_patterns as bp
    builds = bp.get_all_builds()
    names = [b["name"] for b in builds]
    return {
        "names": names,
        "builds": json.loads(json.dumps(builds, ensure_ascii=False)),
        "info": {n: bp.get_build_info(n) for n in names + ["tki", "없는빌드"]},
        "tier_recs": {t: [b["name"] for b in bp.get_recommendations_for_tier(t)]
                      for t in list(bp.TIER_RECOMMENDATIONS) + ["??"]},
        "tier_table": bp.TIER_RECOMMENDATIONS,
    }


def compute_all():
    cases = {n: compute_ttrm_case(n, p, u) for n, p, u in TTRM_CASES}
    base = cases["sample_replay"]["agg"]
    return {
        "meta": {"note": "골든 A: ML 비활성. 갱신은 리드 승인 필수."},
        "ttrm": cases,
        "placements": compute_placement_cases(base),
        "build_api": compute_build_api(),
    }


def compute_ml_all():
    """골든 B: sklearn 사용 시 feedback만."""
    import sklearn
    out = {"meta": {"sklearn": sklearn.__version__, "python": sys.version.split()[0]}, "feedback": {}}
    for name, path, user in TTRM_CASES:
        tc = _app()
        parsed = tc.parse_local_ttrm(str(path), user)
        agg = tc.compute_aggregates_v2(parsed["rounds"])
        out["feedback"][name] = _feedback(agg, user or "tester", None, name)
    return out


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
