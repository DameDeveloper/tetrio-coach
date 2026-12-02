"""보드 평가: 특징 추출 + 선형 가중치 + 항목별 기여도 분해.

보드 = 행 마스크 시퀀스(rows[0]=바닥 행, bit x = 열 x, 10열). docs/SCHEMA.md 좌표 규약과 동일.
T-슬롯 검출은 패턴 휴리스틱이다(미검증). 최종 스핀 판정은 core의 lock()이 한다.
"""

import json
from operator import mul as _mul
from pathlib import Path

W = 10
FULL = (1 << W) - 1
_WEIGHTS_PATH = Path(__file__).with_name("weights.json")
_cache: dict = {}


def load_weights(path=None) -> dict:
    key = str(path or _WEIGHTS_PATH)
    if key not in _cache:
        _cache[key] = json.loads(Path(key).read_text(encoding="utf-8"))
    return _cache[key]


def heights(rows) -> list:
    h = [0] * W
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


def _cell(rows, x, y):
    return 0 <= x < W and 0 <= y < len(rows) and (rows[y] >> x) & 1


def _filled(rows, x, y):
    # 벽/바닥은 채워진 것으로 본다
    return x < 0 or x >= W or y < 0 or (y < len(rows) and (rows[y] >> x) & 1)


def _build_tables():
    n = 1 << W
    cols = [tuple(c for c in range(W) if (r >> c) & 1) for r in range(n)]
    rt, lr, one = [], [], []
    for r in range(n):
        w = 1 | (r << 1) | (1 << (W + 1))
        rt.append(0 if r == FULL else ((w ^ (w >> 1)) & ((1 << (W + 1)) - 1)).bit_count())
        left = ((r << 1) | 1) & FULL
        right = (r >> 1) | (1 << (W - 1))
        lr.append(left & right)
        miss = FULL & ~r
        one.append(miss.bit_length() - 1 if miss and not miss & (miss - 1) else -1)
    return cols, rt, lr, one


# 행 마스크(10비트) 하나로 정해지는 값의 표: 켜진 열 목록, 행 전이 수(가득 찬 줄은 0), 양옆이 막힌 열, 정확히 한 칸만 빈 줄의 열(없으면 -1)
_COLS, _RT, _LR, _ONE = _build_tables()


def _tslot_counts(rows, n):
    """(tsd, tst, exempt|None). tslots()와 같은 계산(빈 슬롯이 없으면 exempt 세트를 만들지 않는다)."""
    tsd = tst = 0
    exempt = None
    one = _ONE
    for y in range(n):
        c = one[rows[y]]
        if c < 0:  # 정확히 한 칸만 빈 줄만 후보
            continue
        miss = 1 << c
        if y + 1 < n and 1 <= c <= W - 2:
            x = c - 1
            if (FULL & ~rows[y + 1]) == (7 << x):
                L, R = _cell(rows, x, y + 2), _cell(rows, x + 2, y + 2)
                if L != R and not _cell(rows, c, y + 2) and not any(_cell(rows, c, yy) for yy in range(y + 3, n)):
                    tsd += 1
                    if exempt is None:
                        exempt = set()
                    exempt.add((x if L else x + 2, y + 1))
        if y + 2 < n and (FULL & ~rows[y + 2]) == miss and not any(_cell(rows, c, yy) for yy in range(y + 3, n)):
            mid = FULL & ~rows[y + 1]
            for d in (-1, 1):
                if 0 <= c + d < W and mid == (miss | (1 << (c + d))):
                    tst += 1
                    if exempt is None:
                        exempt = set()
                    exempt.add((c + d, y + 1))
    return tsd, tst, exempt


def tslots(rows) -> dict:
    """TSD/TST 준비 패턴 개수. 휴리스틱(미검증): T가 아래를 향한 TSD, 옆을 향한 TST.

    TSD: 줄 y는 열 x+1만 비고 줄 y+1은 x..x+2만 빈다(한쪽 오버행). TST: 3줄이 열 c만 비고 가운데 줄은 nub 열도 빈다.
    """
    tsd, tst, exempt = _tslot_counts(rows, len(rows))
    return {"tsd": tsd, "tst": tst, "exempt": exempt if exempt is not None else set()}


def _height_terms(h):
    """열 높이 -> (bumpiness, bumpiness_sq, edge_well, mid_well). 가장 깊은 우물 열(깊이>=2)은 울퉁불퉁함에서 제외."""
    d = [b - a for a, b in zip(h, h[1:])]  # d[i] = h[i+1]-h[i]
    well_col, well_depth = None, 1  # 깊이 1 이하는 우물이 아니다(동률이면 가장 왼쪽 열)
    if max(d) >= 2 or min(d) <= -2:
        for c in range(W):
            if c == 0:
                dd = d[0]
            elif c == W - 1:
                dd = -d[W - 2]
            else:
                dd = d[c] if d[c] < -d[c - 1] else -d[c - 1]
            if dd > well_depth:
                well_col, well_depth = c, dd
    if well_col is not None:
        hh = h[:well_col] + h[well_col + 1:]
        d = [b - a for a, b in zip(hh, hh[1:])]
        depth = min(well_depth, 4)
        return (sum(map(abs, d)), sum(map(_mul, d, d)),
                depth if well_col in (0, W - 1) else 0, 0 if well_col in (0, W - 1) else depth)
    return (sum(map(abs, d)), sum(map(_mul, d, d)), 0, 0)


def _row_values(rows):
    """clean 보드(rows)만으로 정해지는 특징 -> (holes, hole_cover, overhang, height_excess, jeopardy, bumpiness,
    bumpiness_sq, row_transitions, edge_well, mid_well, tsd, tst, maxh). 아래 features()가 이 값을 dict로 묶는다."""
    n = len(rows)
    h = [0] * W
    covered = 0
    sealed_n = over_n = rt = 0
    over_cells = None
    sealed_top = None  # 열 -> 가장 위쪽 밀폐 구멍의 y
    st_mask = 0
    cols, rtt, lrt = _COLS, _RT, _LR
    for y in range(n - 1, -1, -1):
        r = rows[y]
        rt += rtt[r]
        new = r & ~covered
        if new:
            y1 = y + 1
            for c in cols[new]:
                h[c] = y1
        ec = covered & ~r
        if ec:
            sealed = ec & lrt[r]
            if sealed:
                sealed_n += sealed.bit_count()
                ns = sealed & ~st_mask
                if ns:
                    if sealed_top is None:
                        sealed_top = {}
                    for c in cols[ns]:
                        sealed_top[c] = y
                    st_mask |= ns
            over = ec ^ sealed
            if over:
                over_n += over.bit_count()
                if over_cells is None:
                    over_cells = []
                for c in cols[over]:
                    over_cells.append((c, y))
        covered |= r
    maxh = max(h)
    cover_n = 0
    if sealed_top:
        for c, yh in sealed_top.items():  # 구멍 위에 쌓인 칸 수(열당 상한 6)
            cover_n += min(6, sum((rows[yy] >> c) & 1 for yy in range(yh + 1, n)))

    tsd = tst = 0
    if n >= 2:
        tsd, tst, exempt = _tslot_counts(rows, n)
        if over_cells and exempt:
            over_n -= sum(1 for c in over_cells if c in exempt)

    ht = _height_terms(h)
    return (sealed_n, cover_n, over_n if over_n > 0 else 0, maxh - 6 if maxh > 6 else 0, maxh - 14 if maxh > 14 else 0,
            ht[0], ht[1], rt, ht[2], ht[3], tsd, tst, maxh)


def features(rows, hold=None, queue=(), b2b=0, clean=False) -> dict:
    """상태 특징. hold/queue는 대문자 피스 문자, queue는 넥스트(앞 5개만 사용).

    clean=True면 rows가 이미 10비트 마스크·끝 빈 행 없음임을 가정한다(빔서치 핫패스). 기본은 방어적으로 정리한다.
    """
    if not clean:
        rows = [r & FULL for r in rows]
        while rows and rows[-1] == 0:
            rows.pop()
    holes, cover, over, hex_, jeo, bump, bump_sq, rt, edge, mid, tsd, tst, maxh = _row_values(rows)
    t_av = hold == "T" or "T" in tuple(queue)[:5]
    return {
        "holes": holes,
        "hole_cover": cover,
        "overhang": over,
        "height_excess": hex_,
        "jeopardy": jeo,
        "bumpiness": bump,
        "bumpiness_sq": bump_sq,
        "row_transitions": rt,
        "edge_well": edge,
        "mid_well": mid,
        # T가 홀드/넥스트5에 없으면 t_avail_factor로 감쇠 (value()에서 적용)
        "tsd_ready": min(tsd, 2),
        "tst_ready": min(tst, 1),
        "hold_t": 1 if hold == "T" else 0,
        "hold_i": 1 if hold == "I" else 0,
        "b2b_level": min(max(b2b, 0), 3),
        "_t_avail": 1 if t_av else 0,
        "_max_height": maxh,
    }


_T_TERMS = ("tsd_ready", "tst_ready")


def contributions(f: dict, w: dict = None) -> dict:
    """항목별 기여 = 가중치 × 특징값 (T-슬롯 항목은 T 보유 여부로 감쇠)."""
    w = w or load_weights()
    fac = 1.0 if f.get("_t_avail", 1) else w["t_avail_factor"]
    out = {}
    for k, wk in w["state"].items():
        v = f.get(k, 0) * wk
        out[k] = v * fac if k in _T_TERMS else v
    return out


def value(f: dict, w: dict = None) -> float:
    """contributions()의 합과 같은 값을 dict 생성 없이 계산 (빔서치 핫패스)."""
    w = w or load_weights()
    st = w["state"]
    fac = 1.0 if f.get("_t_avail", 1) else w["t_avail_factor"]
    total = 0.0
    for k, wk in st.items():
        total += f.get(k, 0) * wk * (fac if k in _T_TERMS else 1.0)
    return total


_ROW_KEYS = ("holes", "hole_cover", "overhang", "height_excess", "jeopardy", "bumpiness", "bumpiness_sq",
             "row_transitions", "edge_well", "mid_well")
_STATE_ORDER = _ROW_KEYS + ("tsd_ready", "tst_ready", "hold_t", "hold_i", "b2b_level")
_ROW_CACHE_MAX = 200000


def fast_ok(w: dict) -> bool:
    """cached_value()가 value()와 비트 단위로 같은 합산 순서를 보장하는 가중치 구성인가."""
    return tuple(w["state"]) == _STATE_ORDER


def row_terms(cache: dict, w: dict, rows) -> tuple:
    """보드(rows)만으로 정해지는 평가항 (base, tsd_ready*w, tst_ready*w). 결과는 cache에 저장한다."""
    v = _row_values(rows)
    st = w["state"]
    base = 0.0
    for x, k in zip(v, _ROW_KEYS):  # _row_values의 앞 10개가 _ROW_KEYS 순서
        base += x * st[k]
    p = (base, min(v[10], 2) * st["tsd_ready"], min(v[11], 1) * st["tst_ready"])
    if len(cache) > _ROW_CACHE_MAX:
        cache.clear()
    cache[rows] = p
    return p


def cached_value(cache: dict, w: dict, rows, hold, t_av: bool, b2b: int) -> float:
    """value(features(rows, hold, queue, b2b, True), w)와 같은 값. 보드(rows)만으로 정해지는 항은 cache에 저장한다.

    rows는 clean(10비트 마스크, 끝 빈 행 없음) 튜플. fast_ok(w)가 참일 때만 사용(합산 순서를 value()와 동일하게 유지).
    """
    p = cache.get(rows)
    if p is None:
        p = row_terms(cache, w, rows)
    st = w["state"]
    fac = 1.0 if t_av else w["t_avail_factor"]
    total = p[0]
    total += p[1] * fac
    total += p[2] * fac
    total += (1 if hold == "T" else 0) * st["hold_t"]
    total += (1 if hold == "I" else 0) * st["hold_i"]
    total += (b2b if 0 < b2b < 3 else (3 if b2b >= 3 else 0)) * st["b2b_level"]
    return total


def reward_features(lines: int, spin: str, attack: float, b2b_before: int, b2b_after: int, pc: bool = False) -> dict:
    """이동 1회의 보상 특징. 인자는 core lock() 결과 필드를 그대로 넘기면 된다.

    b2b 카운터(engine 확정): -1=비활성, 0=체인 시작(보너스 없음), >=1=연속. b2b_before는 락 전, b2b_after는 락 후 값.
    """
    clear = lines > 0
    special = spin in ("mini", "full") or lines >= 4
    return {
        "attack": attack,
        "b2b_keep": 1 if clear and special and b2b_after >= 1 else 0,
        "b2b_break": min(max(b2b_before, 0), 4) if clear and not special and b2b_before >= 1 else 0,
        "plain_single": 1 if lines == 1 and spin == "none" else 0,
        "plain_double": 1 if lines == 2 and spin == "none" else 0,
        "pc": 1 if pc else 0,
    }


def reward(rf: dict, w: dict = None) -> float:
    w = w or load_weights()
    return sum(rf.get(k, 0) * wk for k, wk in w["reward"].items())


def evaluate(rows, hold=None, queue=(), b2b=0, w: dict = None) -> dict:
    w = w or load_weights()
    f = features(rows, hold, queue, b2b)
    c = contributions(f, w)
    return {"value": sum(c.values()), "features": f, "contrib": c}  # == value(f, w)


def explain_gap(contrib_best: dict, contrib_mine: dict, w: dict = None) -> list:
    """최선 후 상태 대비 내 상태의 항목별 손실 → 태그 목록 (gain 대비 min_share 이상 항목만)."""
    w = w or load_weights()
    diff = {k: contrib_best.get(k, 0) - contrib_mine.get(k, 0) for k in sorted(set(contrib_best) | set(contrib_mine))}
    total = sum(v for v in diff.values() if v > 0)
    if total <= 0:
        return []
    tags = []
    for k, v in sorted(diff.items(), key=lambda kv: (-kv[1], kv[0])):
        if v / total >= w["tags"]["min_share"]:
            t = w["tags"]["map"].get(k, "other")
            if t not in tags:
                tags.append(t)
    return tags
