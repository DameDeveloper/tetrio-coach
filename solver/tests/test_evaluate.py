"""evaluate.py 단위 테스트 (손으로 만든 보드). 실행: python -m pytest solver/tests -q"""

from solver import evaluate as ev


def board(*lines):
    """위에서 아래로 쓴 문자열('X'=채움) → rows[0]=바닥 행."""
    return [sum(1 << x for x, ch in enumerate(s) if ch == "X") for s in reversed(lines)]


def test_empty_board():
    f = ev.features([])
    assert f["holes"] == 0 and f["_max_height"] == 0 and f["bumpiness"] == 0


def test_heights_and_excess():
    rows = board(*(["X........."] * 9))
    assert ev.heights(rows)[0] == 9 and ev.heights(rows)[1] == 0
    f = ev.features(rows)
    assert f["height_excess"] == 3 and f["jeopardy"] == 0


def test_jeopardy():
    rows = board(*(["X........."] * 16))
    assert ev.features(rows)["jeopardy"] == 2


def test_sealed_hole_and_cover():
    # 열1: 맨 아래가 비고 위 두 칸이 채워진 구멍. 양옆(열0, 열2)이 막혀야 sealed
    rows = board("XXX.......", "XXX.......", "X.X.......")
    f = ev.features(rows)
    assert f["holes"] == 1
    assert f["hole_cover"] == 2  # 구멍 위에 채워진 칸 2개


def test_overhang_not_hole():
    # 오른쪽이 열린 오버행 아래 빈칸은 hole이 아니라 overhang
    rows = board("XX........", "X.........")
    f = ev.features(rows)
    assert f["holes"] == 0 and f["overhang"] == 1


def test_bumpiness_ignores_deepest_well():
    flat_with_well = board(*(["XXXXXXXXX."] * 4))  # 평평 + 우측 끝 우물(깊이 4)
    f = ev.features(flat_with_well)
    assert f["bumpiness"] == 0 and f["edge_well"] == 4 and f["mid_well"] == 0
    mid = board(*(["XXXX.XXXXX"] * 4))
    f2 = ev.features(mid)
    assert f2["bumpiness"] == 0 and f2["mid_well"] == 4 and f2["edge_well"] == 0
    bumpy = board("X.X.X.X.X.", "X.X.X.X.X.")
    assert ev.features(bumpy)["bumpiness"] > 0


def test_tsd_slot_detected_and_exempt():
    # 클래식 TSD 슬롯: 왼쪽 오버행(열0 y2), 줄0은 열1만 빔, 줄1은 열0~2 빔
    rows = board(
        "X.........",   # y2: 오버행 (x=0)
        "...XXXXXXX",   # y1: 열0~2 비어 있음
        "X.XXXXXXXX",   # y0: 열1만 빔
    )
    f = ev.features(rows, hold="T")
    assert f["tsd_ready"] == 1
    # 오버행 아래 캐비티(열0,y1)는 overhang으로 세지 않는다
    assert f["overhang"] == 0
    # T 없으면 값이 감쇠
    f2 = ev.features(rows)
    w = ev.load_weights()
    assert ev.contributions(f, w)["tsd_ready"] > ev.contributions(f2, w)["tsd_ready"] > 0


def test_tsd_requires_single_overhang_and_open_column():
    both = board("X.X.......", "...XXXXXXX", "X.XXXXXXXX")
    assert ev.features(both)["tsd_ready"] == 0


def test_tst_slot_detected():
    # 3줄 TST: 열c=2가 3줄 모두 비고, nub 열1은 가운데 줄만 비어 있음 (오른쪽이 막힘)
    rows = board(
        "XX.XXXXXXX",  # y2: 열2만 빔
        "X..XXXXXXX",                      # y1: 열1,2 빔
        "XX.XXXXXXX",                      # y0: 열2만 빔
    )
    assert ev.features(rows, queue=["T"])["tst_ready"] == 1


def test_value_ranks_boards_sensibly():
    clean = board("XXXXXXXXX.", "XXXXXXXXX.")
    holey = board("XXXXXXXXX.", "XX.XXXXXX.", "XXXXXXXXX.")
    assert ev.evaluate(clean)["value"] > ev.evaluate(holey)["value"]
    tall = board(*(["XXXXXXXXX."] * 16))
    assert ev.evaluate(clean)["value"] > ev.evaluate(tall)["value"]


def test_contributions_sum_to_value():
    rows = board("XXX.X.....", "XX.XXXXXX.", "XXXXXXXXX.")
    r = ev.evaluate(rows, hold="T", b2b=2)
    assert abs(sum(r["contrib"].values()) - r["value"]) < 1e-9
    assert abs(ev.value(r["features"]) - r["value"]) < 1e-9


def test_reward_features():
    tsd = ev.reward_features(2, "full", 4, 0, 1)
    assert tsd["b2b_keep"] == 1 and tsd["plain_double"] == 0
    brk = ev.reward_features(1, "none", 0, 3, -1)
    assert brk["b2b_break"] == 3 and brk["plain_single"] == 1
    assert ev.reward(tsd) > ev.reward(brk)


def test_explain_gap_tags():
    bad = board("XXX.......", "XXX.......", "X.X.......")
    good = board("XXX.......", "XXX.......", "XXX.......")
    cb, cm = ev.evaluate(good)["contrib"], ev.evaluate(bad)["contrib"]
    assert "hole_created" in ev.explain_gap(cb, cm)


def test_cached_value_bit_identical_to_value():
    import random
    w = ev.load_weights()
    assert ev.fast_ok(w)
    rnd, cache = random.Random(7), {}
    for _ in range(2000):
        rows = [sum(1 << x for x in range(10) if rnd.random() < 0.6) for _ in range(rnd.randint(0, 14))]
        while rows and rows[-1] == 0:
            rows.pop()
        hold, q, b2b = rnd.choice([None, "T", "I", "O"]), "".join(rnd.choice("TIOSZLJ") for _ in range(6)), rnd.randint(-1, 6)
        f = ev.features(rows, hold, q, b2b, True)
        t_av = hold == "T" or "T" in q[:5]
        assert ev.cached_value(cache, w, tuple(rows), hold, t_av, b2b) == ev.value(f, w)
