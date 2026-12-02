"""속도 최적화 회귀 테스트: 최적화 전 구현(참조)과 비트 단위로 같은 특징/탐색 결과를 내는지 확인한다."""
import hashlib
import json
import random

from core.queue import generate_queue
from core.rules import Rules

from solver import beam, bot, evaluate as ev, tune
from solver.evaluate import FULL, W, _cell

# --- 최적화 전 features/tslots 구현(참조, 느림) ---
def ref_tslots(rows) -> dict:
    """TSD/TST 준비 패턴 개수. 휴리스틱(미검증): T가 아래를 향한 TSD, 옆을 향한 TST.

    TSD: 줄 y는 열 x+1만 비고 줄 y+1은 x..x+2만 빈다(한쪽 오버행). TST: 3줄이 열 c만 비고 가운데 줄은 nub 열도 빈다.
    """
    n = len(rows)
    tsd = tst = 0
    exempt = set()  # 오버행 카운트에서 제외할 슬롯 캐비티 셀
    for y in range(n):
        miss = FULL & ~rows[y]
        if not miss or miss & (miss - 1):  # 정확히 한 칸만 빈 줄만 후보
            continue
        c = miss.bit_length() - 1
        if y + 1 < n and 1 <= c <= W - 2:
            x = c - 1
            if (FULL & ~rows[y + 1]) == (7 << x):
                L, R = _cell(rows, x, y + 2), _cell(rows, x + 2, y + 2)
                if L != R and not _cell(rows, c, y + 2) and not any(_cell(rows, c, yy) for yy in range(y + 3, n)):
                    tsd += 1
                    exempt.add((x if L else x + 2, y + 1))
        if y + 2 < n and (FULL & ~rows[y + 2]) == miss and not any(_cell(rows, c, yy) for yy in range(y + 3, n)):
            mid = FULL & ~rows[y + 1]
            for d in (-1, 1):
                if 0 <= c + d < W and mid == (miss | (1 << (c + d))):
                    tst += 1
                    exempt.add((c + d, y + 1))
    return {"tsd": tsd, "tst": tst, "exempt": exempt}


def ref_features(rows, hold=None, queue=(), b2b=0, clean=False) -> dict:
    """상태 특징. hold/queue는 대문자 피스 문자, queue는 넥스트(앞 5개만 사용).

    clean=True면 rows가 이미 10비트 마스크·끝 빈 행 없음임을 가정한다(빔서치 핫패스). 기본은 방어적으로 정리한다.
    """
    if not clean:
        rows = [r & FULL for r in rows]
        while rows and rows[-1] == 0:
            rows.pop()
    n = len(rows)
    # 한 번의 위->아래 순회로 열 높이와 구멍/오버행을 함께 구한다(heights()와 같은 결과).
    h = [0] * W
    covered = 0
    sealed_n = over_n = 0
    over_cells = []
    sealed_top = {}  # 열 -> 가장 위쪽 밀폐 구멍의 y
    rt = 0  # 행 전이 (벽은 채움). 가득 찬 줄은 제외
    for y in range(n - 1, -1, -1):
        r = rows[y]
        if r != FULL:
            w = 1 | (r << 1) | (1 << (W + 1))
            rt += ((w ^ (w >> 1)) & ((1 << (W + 1)) - 1)).bit_count()
        new = r & ~covered
        while new:
            b = new & -new
            h[b.bit_length() - 1] = y + 1
            new ^= b
        ec = ~r & covered & FULL
        if ec:
            left = ((r << 1) | 1) & FULL
            right = (r >> 1) | (1 << (W - 1))
            sealed = ec & left & right
            over = ec & ~sealed
            if sealed:
                sealed_n += sealed.bit_count()
                m = sealed
                while m:
                    b = m & -m
                    sealed_top.setdefault(b.bit_length() - 1, y)
                    m ^= b
            if over:
                over_n += over.bit_count()
                m = over
                while m:
                    b = m & -m
                    over_cells.append((b.bit_length() - 1, y))
                    m ^= b
        covered |= r
    maxh = max(h) if n else 0
    cover_n = 0
    for c, yh in sealed_top.items():  # 구멍 위에 쌓인 칸 수(열당 상한 6)
        cover_n += min(6, sum((rows[yy] >> c) & 1 for yy in range(yh + 1, n)))

    if n >= 2:
        slots = ref_tslots(rows)
        if over_cells and slots["exempt"]:
            over_n -= sum(1 for c in over_cells if c in slots["exempt"])
        tsd, tst = slots["tsd"], slots["tst"]
    else:
        tsd = tst = 0

    # 울퉁불퉁함: 가장 깊은 우물 열은 제외
    well_col, well_depth = None, 0
    for c in range(W):
        if c == 0:
            dd = h[1] - h[0]
        elif c == W - 1:
            dd = h[W - 2] - h[W - 1]
        else:
            dd = h[c - 1]
            if h[c + 1] < dd:
                dd = h[c + 1]
            dd -= h[c]
        if dd > well_depth:
            well_col, well_depth = c, dd
    hh = h
    if well_col is not None and well_depth >= 2:
        hh = h[:well_col] + h[well_col + 1:]
    else:
        well_col, well_depth = None, 0
    bump = bump_sq = 0
    for i in range(len(hh) - 1):
        d = hh[i + 1] - hh[i]
        bump += d if d >= 0 else -d
        bump_sq += d * d

    t_av = hold == "T" or "T" in tuple(queue)[:5]
    return {
        "holes": sealed_n,
        "hole_cover": cover_n,
        "overhang": over_n if over_n > 0 else 0,
        "height_excess": maxh - 6 if maxh > 6 else 0,
        "jeopardy": maxh - 14 if maxh > 14 else 0,
        "bumpiness": bump,
        "bumpiness_sq": bump_sq,
        "row_transitions": rt,
        "edge_well": min(well_depth, 4) if well_col in (0, W - 1) else 0,
        "mid_well": min(well_depth, 4) if well_col not in (None, 0, W - 1) else 0,
        # T가 홀드/넥스트5에 없으면 t_avail_factor로 감쇠 (value()에서 적용)
        "tsd_ready": min(tsd, 2),
        "tst_ready": min(tst, 1),
        "hold_t": 1 if hold == "T" else 0,
        "hold_i": 1 if hold == "I" else 0,
        "b2b_level": min(max(b2b, 0), 3),
        "_t_avail": 1 if t_av else 0,
        "_max_height": maxh,
    }




def _boards(n, seed):
    rnd = random.Random(seed)
    out = [()]
    for _ in range(n):
        h = rnd.randint(1, 20)
        dens = rnd.choice((0.3, 0.6, 0.85, 0.95))
        rows = [sum(1 << x for x in range(W) if rnd.random() < dens) for _ in range(h)]
        if rnd.random() < 0.5:  # 한 칸만 빈 줄(T-슬롯/우물 패턴 후보)을 섞는다
            for i in range(h):
                if rnd.random() < 0.4:
                    rows[i] = FULL & ~(1 << rnd.randrange(W))
        while rows and rows[-1] == 0:
            rows.pop()
        out.append(tuple(rows))
    return out


def test_features_and_tslots_match_reference():
    for rows in _boards(4000, 5):
        assert ev.features(rows, "T", ["I"], 2, True) == ref_features(rows, "T", ["I"], 2, True), rows
        t, rt = ev.tslots(rows), ref_tslots(rows)
        assert t == rt, rows


def test_cached_value_matches_value_on_random_boards():
    w = ev.load_weights()
    cache = {}
    for i, rows in enumerate(_boards(1500, 9)):
        hold, b2b = (None, "T", "I", "O")[i % 4], (-1, 0, 1, 2, 5)[i % 5]
        f = ref_features(rows, hold, ("L", "J") if i % 3 else (), b2b, True)
        assert ev.cached_value(cache, w, rows, hold, bool(f["_t_avail"]), b2b) == ev.value(f, w)


def _digest(profname, seed, pieces):
    prof = dict(beam.PROFILES["fast"] if profname == "fast" else tune.TUNE_PROFILE, time_ms=10 ** 7)
    ctx = beam.Context(Rules(), ev.load_weights(), prof)
    q = generate_queue(seed, pieces + 20, "7-bag")
    pls, evs, info = bot.ghost_run(ctx, q, tune.garbage_schedule(seed, pieces), pieces)
    return hashlib.sha256(json.dumps([pls, evs, info, ctx.nodes], sort_keys=True).encode()).hexdigest()[:16]


# 최적화 전 코드(커밋 64252d8)에서 구한 해시. 의도적으로 탐색 결과/가중치가 바뀌면 갱신한다.
GOLDEN = {('fast', 11): 'd890fe73b1487558', ('fast', 101): 'd7b1f68382566494', ('fast', 303): '19cf8444276e1647',
          ('tune', 11): 'ba71e6c7e5458a9d', ('tune', 101): 'd42d6ba7858de601', ('tune', 303): 'c57b1b4ea20ffbbb'}


def test_search_output_identical_to_pre_optimisation():
    for (profname, seed), h in GOLDEN.items():
        assert _digest(profname, seed, 14) == h, (profname, seed)
