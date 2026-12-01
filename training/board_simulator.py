"""
ttrm 리플레이 -> 배치 시뮬레이터 (호환 레이어).

실제 로직은 core/ 패키지(규칙 엔진 + 리플레이 추출)로 이전되었다. 이 모듈은 기존 공개 함수
`simulate_round`, `simulate_ttrm`, `extract_features`와 CLI만 유지한다.

기존 대비 의도된 동작 변경 (core 기준):
  * T-Spin 판정: 마지막 동작이 회전 + 3코너 + Mini/Fin/TST 규칙. `tspin`은 spin != none (Mini 포함, 클리어 없는 스핀 포함).
  * SRS+ 킥/180도 킥/I 킥, 락 딜레이, 중력, 가비지 큐(상쇄/탱크), 공격량 계산, 시드->큐(Park-Miller 7-bag)가 core 기준.
  * 반환 dict의 `x, y, r`은 core 회전 상태 기준의 외곽 박스 좌상단(y-down 40행)이며 기존 표와 다르다. `piece`는 소문자.
  * 기존 `Board` 클래스는 삭제됨(외부 사용처 없음).
상태: 프레임 층은 실제 리플레이로 검증되지 않음(UNVERIFIED).
"""

import json
import sys
from pathlib import Path

if __package__ in (None, ""):  # `python training/board_simulator.py file.ttrm`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.board import Board as _Board  # noqa: E402
from core.pieces import HEIGHT  # noqa: E402
from core.replay import extract_rounds  # noqa: E402


def _legacy(i: int, p: dict) -> dict:
    xs = [c[0] for c in p["cells"]]
    ys = [c[1] for c in p["cells"]]
    b = _Board(p["rows_after"])
    heights = p["heights"]
    return {
        'i': i, 'frame': p["frame"], 'piece': p["piece"].lower(),
        'x': min(xs), 'y': HEIGHT - 1 - max(ys), 'r': p["r"],
        'hold': (p["hold_piece"] or '').lower() or None,
        'lines': p["lines"], 'tspin': p["spin"] != 'none',
        'combo': max(p["combo"], 0), 'b2b': max(p["b2b"], 0), 'allclear': p["pc"],
        'heights': heights, 'holes': p["holes"],
        'bumpiness': sum(abs(heights[k] - heights[k + 1]) for k in range(len(heights) - 1)),
        'queue': [q.lower() for q in p["next"]],
    }


def simulate_round(events: list[dict], seed: int) -> list[dict]:
    entry = {'replay': {'events': events, 'options': {'seed': seed}}}
    recs = extract_rounds({'replay': {'rounds': [[entry]]}})
    if not recs:
        return []
    return [_legacy(i, p) for i, p in enumerate(recs[0].placements)]


def simulate_ttrm(filepath: str) -> list[dict]:
    results = []
    for rec in extract_rounds(filepath):
        if not rec.placements:
            continue
        pls = [_legacy(i, p) for i, p in enumerate(rec.placements)]
        results.append({'round': rec.source['round'], 'username': rec.source['player'], 'seed': rec.source['seed'],
                        'placements': pls, 'total_pieces': len(pls)})
    return results


def extract_features(placements: list[dict]) -> dict:
    """배치 시퀀스에서 학습/평가용 특성 추출."""
    if not placements:
        return {}
    n = len(placements)
    lines = sum(p['lines'] for p in placements)
    tspins = sum(1 for p in placements if p['tspin'])
    quads = sum(1 for p in placements if p['lines'] >= 4)
    allclears = sum(1 for p in placements if p['allclear'])
    max_combo = max((p['combo'] for p in placements), default=0)
    max_b2b = max((p['b2b'] for p in placements), default=0)
    avg_height = sum(max(p['heights']) for p in placements) / n
    avg_holes = sum(p['holes'] for p in placements) / n
    avg_bump = sum(p['bumpiness'] for p in placements) / n

    # 오프닝 효율 (처음 10배치)
    opener = placements[:min(10, n)]
    opener_tspins = sum(1 for p in opener if p['tspin'])
    opener_lines = sum(p['lines'] for p in opener)

    # 수비력 (높은 보드에서의 클리어)
    high_board_clears = sum(1 for p in placements if max(p['heights']) >= 15 and p['lines'] > 0)

    return {
        'total_pieces': n,
        'total_lines': lines,
        'lines_per_piece': round(lines / n, 3),
        'total_tspins': tspins,
        'tspin_rate': round(tspins / n * 100, 2),
        'total_quads': quads,
        'total_allclears': allclears,
        'max_combo': max_combo,
        'max_b2b': max_b2b,
        'avg_max_height': round(avg_height, 1),
        'avg_holes': round(avg_holes, 1),
        'avg_bumpiness': round(avg_bump, 1),
        'opener_tspins': opener_tspins,
        'opener_lines': opener_lines,
        'high_board_clears': high_board_clears,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python board_simulator.py <ttrm_path>"); sys.exit(1)
    rounds = simulate_ttrm(sys.argv[1])
    print(f"시뮬레이션: {len(rounds)}개 엔트리")
    for rd in rounds:
        pls = rd['placements']
        f = extract_features(pls)
        print(f"  {rd['username']:15s} R{rd['round']}: {f.get('total_pieces',0):3d}pcs L={f.get('total_lines',0)} TS={f.get('total_tspins',0)} Q={f.get('total_quads',0)} Combo={f.get('max_combo',0)} B2B={f.get('max_b2b',0)}")
