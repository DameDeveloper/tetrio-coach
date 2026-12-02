"""비트 행 보드 위의 빠른 배치 연산. 모양 데이터는 core.pieces.SHAPES(fumen 피벗, y-up)에서 파생한다.

보드 = rows 시퀀스(rows[0]=바닥, bit x = 열 x). core.board의 rows와 동일 형식이다.
"""

from core.pieces import PIECES, SHAPES, WIDTH, cells as piece_cells

FULL = (1 << WIDTH) - 1


def _build():
    pre = {}
    for p in PIECES:
        seen = set()
        out = []
        for r in range(4):
            sh = SHAPES[p][r]
            key = tuple(sorted(sh))
            # 피벗이 달라도 칸이 같으면(O/S/Z/I의 180도 등) 같은 배치: 가장 낮은 r만 쓴다
            norm = tuple(sorted((dx - min(d[0] for d in sh), dy - min(d[1] for d in sh)) for dx, dy in sh))
            if norm in seen:
                continue
            seen.add(norm)
            minx = min(dx for dx, _ in sh)
            maxx = max(dx for dx, _ in sh)
            miny = min(dy for _, dy in sh)
            maxy = max(dy for _, dy in sh)
            cols = tuple(range(minx, maxx + 1))
            bottom = tuple(min(dy for dx, dy in sh if dx == c) for c in cols)  # 열별 최저 dy
            masks = [0] * (maxy - miny + 1)
            for dx, dy in sh:
                masks[dy - miny] |= 1 << (dx - minx)
            for x in range(-minx, WIDTH - maxx):
                out.append((x, r, x + minx, cols, bottom, tuple(m << (x + minx) for m in masks), miny, key))
        pre[p] = out
    return pre


PRE = _build()


def heights(rows):
    h = [0] * WIDTH
    seen = 0
    for y in range(len(rows) - 1, -1, -1):
        new = rows[y] & ~seen & FULL
        while new:
            b = new & -new
            h[b.bit_length() - 1] = y + 1
            new ^= b
        seen |= rows[y]
        if seen == FULL:
            break
    return h


def lock(rows, masks, y0):
    """masks를 바닥 행 y0에 OR 후 가득 찬 줄 제거. -> (new_rows tuple, lines)"""
    top = y0 + len(masks)
    nr = list(rows) + [0] * (top - len(rows)) if top > len(rows) else list(rows)
    for i, m in enumerate(masks):
        nr[y0 + i] |= m
    lines = 0
    for i in range(len(masks)):
        if nr[y0 + i] == FULL:
            lines += 1
    if lines:
        nr = [r for r in nr if r != FULL]
    while nr and nr[-1] == 0:
        nr.pop()
    return tuple(nr), lines


def drop_placements(rows, piece):
    """하드드롭 도달 배치(tier1): [(x, y, r, new_rows, lines), ...]. (x,y,r)=fumen 피벗.

    스폰 영역과 좌우 이동 경로가 비어 있다고 가정한다(최대 높이 약 18 이하). 호출자가 그 이상이면 reachable로 재검사.
    """
    h = heights(rows)
    out = []
    for x, r, c0, cols, bottom, masks, miny, _ in PRE[piece]:
        y = 0
        for i, c in enumerate(cols):
            v = h[c0 + i] - bottom[i]
            if v > y:
                y = v
        # y = 피벗 y. 최하단 행은 y+miny
        y0 = y + miny
        nr, lines = lock(rows, masks, y0)
        out.append((x, y, r, nr, lines))
    return out


def cells_of(piece, x, y, r):
    return tuple((x + dx, y + dy) for dx, dy in SHAPES[piece][r])


def lock_cells(rows, cells):
    """칸 목록(x,y)을 보드에 놓고 줄 제거. -> (new_rows tuple, lines). core 이동(Move)의 락 결과 계산용."""
    top = max(y for _, y in cells) + 1
    nr = list(rows) + [0] * (top - len(rows)) if top > len(rows) else list(rows)
    touched = set()
    for x, y in cells:
        nr[y] |= 1 << x
        touched.add(y)
    lines = sum(1 for y in touched if nr[y] == FULL)
    if lines:
        nr = [r for r in nr if r != FULL]
    while nr and nr[-1] == 0:
        nr.pop()
    return tuple(nr), lines


def all_placements(piece, h):
    """높이 h 안에 들어가는 모든 서로 다른 칸 집합 배치 -> [(x, y, r, frozenset(cells))] (정렬됨)"""
    seen, out = set(), []
    for r in range(4):
        for x in range(-2, 12):
            for y in range(-2, h):
                cs = frozenset(piece_cells(piece, x, y, r))
                if cs not in seen and all(0 <= cx < WIDTH and 0 <= cy < h for cx, cy in cs):
                    seen.add(cs)
                    out.append((x, y, r, cs))
    return sorted(out, key=lambda t: sorted(t[3]))
