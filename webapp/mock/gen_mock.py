"""합성 목업 생성기 (개발/테스트 전용, stdlib).

!! 규칙 검증 없음 !!  킥/T-spin/공격 규칙을 구현하지 않는다. 좌표·cells 는 스키마 모양만 맞춘 합성 값이며
engine 의 오라클과 무관하다. 화면 개발과 헤드리스 UI 테스트에만 쓴다.
사용: python webapp/mock/gen_mock.py   ->  replay_compare.mock.json 재생성 (seed 고정, 결정적)
"""
import json
import random
from pathlib import Path

W, H = 10, 40
# 스폰 형태(피벗=(0,0) 기준 상대 칸). 렌더링용 근사이며 SRS 오프셋과 다를 수 있다.
SHAPES = {
    'I': [(-1, 0), (0, 0), (1, 0), (2, 0)], 'O': [(0, 0), (1, 0), (0, 1), (1, 1)],
    'T': [(-1, 0), (0, 0), (1, 0), (0, 1)], 'S': [(-1, 0), (0, 0), (0, 1), (1, 1)],
    'Z': [(-1, 1), (0, 1), (0, 0), (1, 0)], 'L': [(-1, 0), (0, 0), (1, 0), (1, 1)],
    'J': [(-1, 1), (-1, 0), (0, 0), (1, 0)],
}


def rot(cells, r):
    for _ in range(r):
        cells = [(y, -x) for x, y in cells]  # 시계방향 (y-up)
    return cells


def fits(grid, cells):
    return all(0 <= x < W and 0 <= y < H and not grid[y][x] for x, y in cells)


def candidates(grid, piece):
    rots = {'O': [0], 'I': [0, 1], 'S': [0, 1], 'Z': [0, 1]}.get(piece, [0, 1, 2, 3])
    out = []
    for r in rots:
        rel = rot(SHAPES[piece], r)
        for px in range(-1, W + 2):
            y = H - 3
            if not fits(grid, [(px + dx, y + dy) for dx, dy in rel]):
                continue
            while fits(grid, [(px + dx, y - 1 + dy) for dx, dy in rel]):
                y -= 1
            out.append((r, px, y, [(px + dx, y + dy) for dx, dy in rel]))
    return out


def place(grid, piece, cells):
    g = [row[:] for row in grid]
    for x, y in cells:
        g[y][x] = piece
    full = [y for y in range(H) if all(g[y])]
    g = [row for y, row in enumerate(g) if y not in full] + [[0] * W for _ in full]
    return g, len(full)


def heights(g):
    return [next((y + 1 for y in range(H - 1, -1, -1) if g[y][x]), 0) for x in range(W)]


def holes(g):
    n = 0
    for x in range(W):
        seen = False
        for y in range(H - 1, -1, -1):
            if g[y][x]:
                seen = True
            elif seen:
                n += 1
    return n


def evaluate(g):
    hs = heights(g)
    bump = sum(abs(hs[i] - hs[i + 1]) for i in range(W - 1))
    return round(-(0.5 * sum(hs) / 10 + 4 * holes(g) + 0.6 * bump) , 2)


def mask_rows(g, n=22):
    return [sum(1 << x for x in range(W) if g[y][x]) for y in range(n)]


def add_garbage(g, lines, hole_x):
    row = [8 if x != hole_x else 0 for x in range(W)]
    return ([row[:] for _ in range(lines)] + g)[:H]


def run(queue, garbage, rng, noise, label):
    g = [[0] * W for _ in range(H)]
    idx, hold, out, evals = 0, None, [], []
    b2b, combo, atk_total = 0, 0, 0
    gmap = {e['piece_index']: e for e in garbage}
    n = 0
    while idx < len(queue) - 1 and n < 44:
        if n in gmap:
            g = add_garbage(g, gmap[n]['lines'], gmap[n]['hole_x'])
        cur = queue[idx]
        alt = hold if hold else queue[idx + 1]
        options = []
        for use_hold, piece in ((False, cur), (True, alt)):
            for r, px, y, cells in candidates(g, piece):
                g2, cl = place(g, piece, cells)
                options.append((evaluate(g2) + cl * 1.5 + rng.random() * noise, use_hold, piece, r, px, y, cells, g2, cl))
        if not options:
            break
        options.sort(key=lambda o: -o[0])
        pick = options[0] if noise == 0 else rng.choice(options[:max(1, int(noise * 6))])
        _, use_hold, piece, r, px, y, cells, g2, cl = pick
        if use_hold:
            if hold:
                hold, idx = cur, idx + 1
            else:
                hold, idx = cur, idx + 2
        else:
            idx += 1
        combo = combo + 1 if cl else 0
        b2b = b2b + 1 if cl == 4 else (0 if cl else b2b)
        atk = {0: 0, 1: 0, 2: 1, 3: 2, 4: 4}[cl] + (1 if cl and combo > 2 else 0)
        atk_total += atk
        g = g2
        out.append({'piece': piece, 'x': px, 'y': y, 'r': r, 'cells': [list(c) for c in cells], 'hold': use_hold,
                    'spin': 'none', 'lines': cl, 'attack': atk, 'b2b': b2b, 'combo': combo, 'pc': False,
                    'holes': holes(g)})
        evals.append({'value': evaluate(g), 'features': {'holes': holes(g), 'max_height': max(heights(g))}})
        n += 1
    return out, evals


def main():
    rng = random.Random(20240601)
    queue = []
    while len(queue) < 60:
        bag = list('IOTSZLJ')
        rng.shuffle(bag)
        queue += bag
    garbage = [{'piece_index': 12, 'lines': 2, 'hole_x': 4}, {'piece_index': 26, 'lines': 3, 'hole_x': 7}]
    mine, ev_mine = run(queue, garbage, random.Random(1), 0.8, 'mine')
    bot, ev_bot = run(queue, garbage, random.Random(2), 0.0, 'bot')
    for i, p in enumerate(mine):
        p['t'] = int(i * 520 + (i % 5) * 70)
        p['frame'] = int(p['t'] * 60 / 1000)
    div = []
    n = min(len(ev_mine), len(ev_bot))
    allg = [(ev_bot[i]['value'] - ev_mine[i]['value'], i) for i in range(1, n)]
    step = max(1, n // 4)  # 구간별 최대 1개 -> 분기점이 한쪽에 몰리지 않게
    gains = [max(allg[k:k + step]) for k in range(0, len(allg), step) if allg[k:k + step]]
    for gain, i in sorted(gains, key=lambda x: x[1]):
        prev_holes = mine[i - 1]['holes'] if i else 0
        div.append({'index': i, 'gain': round(gain, 2),
                    'tags': ['hole_created'] if mine[i]['holes'] > prev_holes else ['low_eval'],
                    'contrib': {'holes': mine[i]['holes'] - prev_holes},
                    'mine': mine[i], 'best': bot[i], 'alternatives': [],
                    'severity': 'high' if gain > 6 else 'mid' if gain > 3 else 'low',
                    'note': 'mock'})
    doc = {
        'schema': 'replay_compare/1',
        'mock': 'SYNTHETIC: 규칙 검증 없음. 화면 개발/UI 테스트 전용 (webapp/mock/gen_mock.py)',
        'source': {'file': 'mock.ttrm', 'round': 1, 'player': 'mock-player', 'seed': 0, 'queue_source': 'bag'},
        'generator': {'tool': 'gen_mock.py', 'version': '0', 'weights_version': 'none', 'params': {}, 'seed': 20240601},
        'queue': queue, 'garbage_events': garbage, 'mine': mine, 'bot': bot,
        'bot_policy': {'garbage': 'inject_by_piece_index'},
        'bot_info': {'engine': 'mock-greedy', 'width': 1, 'lookahead': 1, 'time_budget_ms': 0, 'weights_version': 'none'},
        'eval': {'mine': ev_mine, 'bot': ev_bot}, 'bot_hints': [], 'divergence': div,
        'summary': {'mine': {'attack': sum(p['attack'] for p in mine), 'holes': mine[-1]['holes']},
                    'bot': {'attack': sum(p['attack'] for p in bot), 'holes': bot[-1]['holes']}},
    }
    out = Path(__file__).with_name('replay_compare.mock.json')
    out.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(out, len(mine), len(bot), [d['index'] for d in div])


if __name__ == '__main__':
    main()
