"""합성 목업 생성기 (개발/테스트 전용, stdlib + 레포 core).

!! 목업 !!  큐·좌표·spin·공격은 core(Python 규칙 엔진)로 계산하므로 형식과 규칙 계산은 실제와 같지만,
"내 플레이"는 노이즈 섞인 탐욕 정책, "봇"은 노이즈 없는 탐욕 정책일 뿐이다 (실제 리플레이/solver 결과가 아님).
G1(규칙 검증) 확정 전 엔진 값이 바뀌면 이 파일을 다시 돌려 JSON 을 재생성한다.
사용: python webapp/mock/gen_mock.py   ->  replay_compare.mock.json (고정 seed, 결정적)
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import Board, Rules, apply_lock_rows, generate_queue, reachable  # noqa: E402
from core.board import add_garbage_rows  # noqa: E402
from core.pieces import cells  # noqa: E402

QUEUE_SEED = 123456
MAX_PIECES = 44
RULES = Rules()  # replay_compare/1 에 rules 필드가 없으므로 JS 도 기본값(makeRules())을 쓴다


def _num(v):
    return int(v) if float(v) == int(v) else round(float(v), 9)


def evaluate(rows, garb):
    b = Board(rows, garb)
    hs = b.column_heights()
    bump = sum(abs(hs[i] - hs[i + 1]) for i in range(9))
    return round(-(0.5 * sum(hs) / 10 + 4 * b.holes() + 0.6 * bump), 2)


def choose(rows, garb, idx, hold, b2b, combo, queue, rng, noise):
    """현재 상태에서 (현재 피스 | 홀드/다음 피스) x 도달 가능한 배치 중 하나를 고른다. 없으면 None."""
    cur = queue[idx]
    alt = hold if hold else queue[idx + 1]
    options = []
    for use_hold, piece in ((False, cur), (True, alt)):
        for mv in sorted(reachable(rows, piece, RULES, dedupe_cells=True), key=lambda m: (m.x, m.y, m.r, m.spin)):
            r2, g2, res = apply_lock_rows(rows, garb, piece, mv.pose, mv.spin, b2b, combo, RULES)
            score = evaluate(r2, g2) + 3 * res.attack + 1.0 * res.lines + rng.random() * noise
            options.append((score, use_hold, piece, mv, r2, g2, res))
    if not options:
        return None
    options.sort(key=lambda o: -o[0])
    return options[0] if noise == 0 else rng.choice(options[:max(1, int(noise * 6))])


def placement(pick):
    _, use_hold, piece, mv, r2, g2, res = pick
    return {'piece': piece, 'x': mv.x, 'y': mv.y, 'r': mv.r, 'cells': [list(c) for c in sorted(cells(piece, mv.x, mv.y, mv.r))],
            'hold': use_hold, 'spin': res.spin, 'lines': res.lines, 'attack': _num(res.attack), 'b2b': res.b2b,
            'combo': res.combo, 'pc': res.pc, 'holes': Board(r2, g2).holes()}


def run(queue, garbage, rng, noise):
    rows, garb, idx, hold, out, evals, pre = [], [], 0, None, [], [], []
    b2b, combo = -1, -1
    gmap = {e['piece_index']: e for e in garbage}
    for n in range(MAX_PIECES):
        if idx >= len(queue) - 2:
            break
        state = (list(rows), list(garb), idx, hold, b2b, combo)
        pick = choose(rows, garb, idx, hold, b2b, combo, queue, rng, noise)
        if pick is None:
            break
        pre.append(state)
        _, use_hold, piece, mv, r2, g2, res = pick
        cur = queue[idx]
        if use_hold:
            if hold:
                hold, idx = cur, idx + 1
            else:
                hold, idx = cur, idx + 2
        else:
            idx += 1
        rows, garb, b2b, combo = r2, g2, res.b2b, res.combo
        if n in gmap:  # piece_index=k: k번째(0-based) 락 직후 도착 (core.replay 규약). placement 의 holes/garbage_in/eval 에 반영한다
            rows, garb, _ = add_garbage_rows(rows, garb, gmap[n]['lines'], gmap[n]['hole_x'])
        pl = placement(pick)
        pl['holes'] = Board(rows, garb).holes()
        if n in gmap:
            pl['garbage_in'] = gmap[n]['lines']
        out.append(pl)
        evals.append({'value': evaluate(rows, garb), 'features': {'holes': pl['holes'], 'height': len(rows)}})
    return out, evals, pre


def main():
    queue = generate_queue(QUEUE_SEED, 80)
    garbage = [{'piece_index': 12, 'lines': 2, 'hole_x': 4}, {'piece_index': 26, 'lines': 3, 'hole_x': 7}]
    mine, ev_mine, pre_mine = run(queue, garbage, random.Random(1), 0.8)
    bot, ev_bot, _ = run(queue, garbage, random.Random(2), 0.0)
    for i, p in enumerate(mine):
        p['t'] = int(i * 520 + (i % 5) * 70)
        p['frame'] = int(p['t'] * 60 / 1000)
    n = min(len(ev_mine), len(ev_bot))
    allg = [(ev_bot[i]['value'] - ev_mine[i]['value'], i) for i in range(1, n)]
    step = max(1, n // 4)  # 구간별 최대 1개 -> 분기점이 한쪽에 몰리지 않게
    gains = [max(allg[k:k + step]) for k in range(0, len(allg), step) if allg[k:k + step]]
    div = []
    for gain, i in sorted(gains, key=lambda x: x[1]):
        prev_holes = mine[i - 1]['holes'] if i else 0
        rows0, garb0, idx0, hold0, b2b0, combo0 = pre_mine[i]  # 내 상태에서 탐욕 최선수 (best 는 내 보드 기준이어야 힌트/연습에 쓸 수 있다)
        bp = choose(rows0, garb0, idx0, hold0, b2b0, combo0, queue, random.Random(0), 0.0)
        div.append({'index': i, 'gain': round(gain, 2), 'board_before': list(rows0),
                    'tags': ['hole_created'] if mine[i]['holes'] > prev_holes else ['low_eval'],
                    'contrib': {'holes': mine[i]['holes'] - prev_holes}, 'mine': mine[i], 'best': placement(bp), 'alternatives': [],
                    'severity': 'high' if gain > 6 else 'mid' if gain > 3 else 'low', 'note': 'mock'})
    doc = {
        'schema': 'replay_compare/1',
        'mock': 'SYNTHETIC: 규칙 계산은 core 엔진, 플레이어/봇은 탐욕 정책 (webapp/mock/gen_mock.py). 실제 리플레이 아님',
        'source': {'file': 'mock.ttrm', 'round': 1, 'player': 'mock-player', 'seed': QUEUE_SEED, 'queue_source': 'seed'},
        'generator': {'tool': 'gen_mock.py', 'version': '1', 'weights_version': 'none', 'params': {}, 'seed': QUEUE_SEED},
        'queue': queue, 'garbage_events': garbage, 'mine': mine, 'bot': bot,
        'bot_policy': {'garbage': 'inject_by_piece_index'},
        'bot_info': {'engine': 'mock-greedy', 'width': 1, 'lookahead': 1, 'time_budget_ms': 0, 'weights_version': 'none'},
        'eval': {'mine': ev_mine, 'bot': ev_bot}, 'bot_hints': [], 'divergence': div,
        'bot_level': {'attack_per_piece': 0.35, 'tier': 'A', 'tier_attack_per_piece': 0.365, 'basis': 'mock', 'verified': False},
        'summary': {'mine': {'attack': sum(p['attack'] for p in mine), 'holes': mine[-1]['holes']},
                    'bot': {'attack': sum(p['attack'] for p in bot), 'holes': bot[-1]['holes']}},
    }
    out = Path(__file__).with_name('replay_compare.mock.json')
    out.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(out, len(mine), len(bot), [d['index'] for d in div], 'spins', sum(p['spin'] != 'none' for p in mine + bot),
          'attack', doc['summary'])


if __name__ == '__main__':
    main()
