"""
테트리스 빌드/오프닝 패턴 데이터베이스.

출처: harddrop.com/wiki/Opener, four.lol, howtotetris.com
상위 랭커들이 실전에서 사용하는 주요 빌드를 포괄적으로 수록.
"""

import json as _json
from pathlib import Path as _Path


def _builds_path() -> _Path:
    try:
        from _paths import get_base_dir
        return get_base_dir() / 'data' / 'builds' / 'builds.json'
    except ImportError:
        return _Path(__file__).resolve().parent.parent / 'data' / 'builds' / 'builds.json'


def load_builds_v1() -> dict:
    """data/builds/builds.json(builds/1) 전체 문서를 읽는다."""
    return _json.loads(_builds_path().read_text(encoding='utf-8'))


def _to_legacy(b: dict) -> dict:
    """builds/1 항목 -> 기존 dict 형태(키 순서·값 동일). legacy 블록이 없는 신규 항목은 None."""
    lg = b.get('legacy')
    if not lg:
        return None
    t = b['text']
    return {
        'name': b['legacy_ref'], 'full_name': lg['full_name'],
        'category': lg['category'], 'bag': lg['bag'],
        'description': t['summary_ko'], 'attack': lg['attack'],
        'output_lines': lg['output_lines'], 'requirement': lg['requirement'],
        'coverage': lg['coverage'], 'difficulty': b['difficulty'], 'tier': lg['tier'],
        'strength': t['strengths_ko'], 'weakness': t['weaknesses_ko'],
        'counter': t['counters_ko'], 'ref': lg['ref'],
    }


_DOC = load_builds_v1()
# 신규(출처 확인 중) 항목은 builds/1 API(load_builds_v1)로만 노출한다: 기존 피드백 출력 불변을 위해
# BUILD_DATABASE/get_all_builds는 기존 15개 항목만 유지.
BUILD_DATABASE = [d for d in map(_to_legacy, _DOC['builds']) if d]

# 랭크별 추천 빌드
TIER_RECOMMENDATIONS = _DOC['tier_recommendations']


def detect_4wide(placements: list[dict], start: int = 0, window: int = 15) -> bool:
    if len(placements) < start + 5:
        return False
    for begin in range(start, min(start + window, len(placements) - 4)):
        combo_streak = sum(1 for p in placements[begin:begin+10] if p.get('lines', p.get('lines_cleared', 0)) > 0)
        if combo_streak >= 4:
            return True
    return False


def detect_opener_tspin(placements: list[dict], max_pieces: int = 10) -> dict | None:
    tspins = []
    for p in placements[:max_pieces]:
        if p.get('tspin', p.get('is_tspin')) and p.get('piece') == 't':
            tspins.append({
                'index': p.get('i', p.get('index', 0)),
                'lines': p.get('lines', p.get('lines_cleared', 0)),
            })
    if not tspins:
        return None
    first = tspins[0]
    if first['index'] <= 7 and first['lines'] == 2:
        if len(tspins) >= 2 and tspins[1]['lines'] == 3:
            return {'name': 'DT Cannon', 'confidence': 0.8}
        return {'name': 'TKI', 'confidence': 0.6}
    if first['index'] <= 7 and first['lines'] == 1:
        if len(tspins) >= 2 and tspins[1]['lines'] == 3:
            return {'name': 'Hachispin', 'confidence': 0.7}
    return {'name': 'Unknown TSpin Opener', 'confidence': 0.3}


def detect_perfect_clear(placements: list[dict], max_pieces: int = 12) -> bool:
    return any(p.get('allclear', p.get('is_allclear')) for p in placements[:max_pieces])


def analyze_build_usage(placements: list[dict]) -> list[dict]:
    detected = []
    if detect_perfect_clear(placements):
        detected.append({'name': 'PCO', 'phase': 'opener', 'confidence': 0.9})
    opener = detect_opener_tspin(placements)
    if opener:
        detected.append({**opener, 'phase': 'opener'})
    if detect_4wide(placements):
        detected.append({'name': '4-wide', 'phase': 'midgame', 'confidence': 0.7})
    for i in range(7, len(placements) - 1):
        if placements[i].get('piece') in ('s', 'z'):
            for j in range(i + 1, min(i + 4, len(placements))):
                lines = placements[j].get('lines', placements[j].get('lines_cleared', 0))
                if (placements[j].get('tspin', placements[j].get('is_tspin')) and lines == 2):
                    detected.append({'name': 'STSD', 'phase': 'midgame', 'confidence': 0.5, 'at_piece': i})
                    break
    return detected


def get_build_info(name: str) -> dict | None:
    for b in BUILD_DATABASE:
        if b['name'].lower() == name.lower():
            return b
    return None


def get_recommendations_for_tier(tier: str) -> list[dict]:
    names = TIER_RECOMMENDATIONS.get(tier, TIER_RECOMMENDATIONS.get('A', []))
    return [b for b in BUILD_DATABASE if b['name'] in names]


def get_all_builds() -> list[dict]:
    return BUILD_DATABASE
