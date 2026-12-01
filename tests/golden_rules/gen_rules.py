"""qa 독립 수제 규칙 케이스 생성기 (engine 구현/픽스처를 보지 않고 작성).

출처(케이스 note에 약식 표기):
 [G]  Tetris Guideline SRS 킥 테이블 (JLSTZ 90도) — tetris.wiki/Super_Rotation_System 계열 공개 표준.
      이 세션에서 tetris.wiki 접속 불가(DNS 차단)라 직접 열람은 못 함 -> 기억 기반 + [T]와 교차확인. 등급 V-hand.
 [T]  triangle.js(@haelp/teto 4.2.8, MIT) 소스: src/engine/utils/kicks/data.ts("SRS+"), utils/damageCalc, engine/index.ts
      (#detectSpinFromCorners, #isTSpinKick). 사양 참조로만 사용(코드 복사 없음). 등급 ref-match.
좌표: 보드 y=0 바닥, rows[0]=바닥 행, bit x=열 x. pose=(x,y,r) fumen 피벗 규약(tetris-fumen getBlocks와 동일 정의).
기대값은 (a) 사람이 ASCII 보드로 설계한 시나리오 + (b) 아래 독립 SRS 참조 구현으로 산출, 모두 생성 시 자체 검증.
실행: python tests/golden_rules/gen_rules.py  (결정적; 출력은 tests/golden_rules/*.json)
"""
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent
W = 10

# ---- fumen 셀 정의(tetris-fumen getPieces/rotate*와 동일): (dx,dy) y-up ----
FU = {
    "I": [(0, 0), (-1, 0), (1, 0), (2, 0)], "T": [(0, 0), (-1, 0), (1, 0), (0, 1)],
    "O": [(0, 0), (1, 0), (0, 1), (1, 1)], "L": [(0, 0), (-1, 0), (1, 0), (1, 1)],
    "J": [(0, 0), (-1, 0), (1, 0), (-1, 1)], "S": [(0, 0), (-1, 0), (0, 1), (1, 1)],
    "Z": [(0, 0), (1, 0), (0, 1), (-1, 1)],
}


def fumen_cells(p, r, x, y):
    out = []
    for dx, dy in FU[p]:
        if r == 1: dx, dy = dy, -dx
        elif r == 2: dx, dy = -dx, -dy
        elif r == 3: dx, dy = -dy, dx
        out.append((x + dx, y + dy))
    return sorted(out)


# ---- SRS 박스 모델 (y-up, 박스 원점 = 좌하단) ----
BOX = {"I": 4, "O": 2, "T": 3, "S": 3, "Z": 3, "L": 3, "J": 3}
SPAWN = {
    "I": [(0, 2), (1, 2), (2, 2), (3, 2)], "O": [(0, 0), (1, 0), (0, 1), (1, 1)],
    "T": [(0, 1), (1, 1), (2, 1), (1, 2)], "S": [(0, 1), (1, 1), (1, 2), (2, 2)],
    "Z": [(0, 2), (1, 2), (1, 1), (2, 1)], "L": [(0, 1), (1, 1), (2, 1), (2, 2)],
    "J": [(0, 1), (1, 1), (2, 1), (0, 2)],
}


def box_cells(p, r, ox, oy):
    n = BOX[p]
    cells = SPAWN[p]
    for _ in range(r):
        cells = [(y, n - 1 - x) for x, y in cells]  # CW 회전(y-up)
    return sorted((ox + x, oy + y) for x, y in cells)


def to_pose(p, r, cells):
    """셀 집합을 같은 r의 fumen pose(x,y)로 변환 (r 고정이므로 유일)."""
    for x in range(-4, 14):
        for y in range(-4, 30):
            if fumen_cells(p, r, x, y) == sorted(cells):
                return {"x": x, "y": y, "r": r}
    raise AssertionError((p, r, cells))


# ---- 킥 표 (y-up). [G]=JLSTZ 90도, [T]=SRS+ I 90도 및 180도 ----
JLSTZ_90 = {
    (0, 1): [(-1, 0), (-1, 1), (0, -2), (-1, -2)], (1, 0): [(1, 0), (1, -1), (0, 2), (1, 2)],
    (1, 2): [(1, 0), (1, -1), (0, 2), (1, 2)], (2, 1): [(-1, 0), (-1, 1), (0, -2), (-1, -2)],
    (2, 3): [(1, 0), (1, 1), (0, -2), (1, -2)], (3, 2): [(-1, 0), (-1, -1), (0, 2), (-1, 2)],
    (3, 0): [(-1, 0), (-1, -1), (0, 2), (-1, 2)], (0, 3): [(1, 0), (1, 1), (0, -2), (1, -2)],
}
I_90 = {  # SRS+ ([T] data.ts i_kicks 를 y 반전)
    (0, 1): [(1, 0), (-2, 0), (-2, -1), (1, 2)], (1, 0): [(-1, 0), (2, 0), (-1, -2), (2, 1)],
    (1, 2): [(-1, 0), (2, 0), (-1, 2), (2, -1)], (2, 1): [(-2, 0), (1, 0), (-2, 1), (1, -2)],
    (2, 3): [(2, 0), (-1, 0), (2, 1), (-1, -2)], (3, 2): [(1, 0), (-2, 0), (1, 2), (-2, -1)],
    (3, 0): [(1, 0), (-2, 0), (1, -2), (-2, 1)], (0, 3): [(-1, 0), (2, 0), (2, -1), (-1, 2)],
}
K180 = {  # SRS+ 180도 JLSTZ ([T])
    (0, 2): [(0, 1), (1, 1), (-1, 1), (1, 0), (-1, 0)], (2, 0): [(0, -1), (-1, -1), (1, -1), (-1, 0), (1, 0)],
    (1, 3): [(1, 0), (1, 2), (1, 1), (0, 2), (0, 1)], (3, 1): [(-1, 0), (-1, 2), (-1, 1), (0, 2), (0, 1)],
}
I_180 = {(0, 2): [(0, 1)], (1, 3): [(1, 0)], (2, 0): [(0, -1)], (3, 1): [(-1, 0)]}


# ---- 공개 문서 표와 대조 (tests/golden_rules/sources/srs_wall_kicks.json: 2026-11-30 접속 문서에서 파싱) ----
SRC = json.loads((OUT / "sources" / "srs_wall_kicks.json").read_text(encoding="utf-8"))


def _doc(tbl):
    return {(int(k[0]), int(k[1])): [tuple(v) for v in vs] for k, vs in tbl.items()}


assert _doc(SRC["jlstz_srs"]["table"]) == JLSTZ_90, "JLSTZ 표가 tetris.wiki SRS 표와 다름"
assert _doc(SRC["i_srs_plus"]["table"]) == I_90, "I 표가 harddrop SRS+ 표와 다름"
URL_SRS = "https://tetris.wiki/Super_Rotation_System"
URL_SRSPLUS = "https://harddrop.com/wiki/SRS (SRS+ section)"
URL_TSPIN = "https://tetris.wiki/T-Spin"
URL_TETRIO = "https://tetris.wiki/TETR.IO"
ACCESSED = "2026-11-30"


def kicks_for(p, a, b):
    if p == "O":
        return []
    if (a - b) % 4 == 2:
        return (I_180 if p == "I" else K180)[(a, b)]
    return (I_90 if p == "I" else JLSTZ_90)[(a, b)]


# ---- ASCII 보드 ----
def board(*lines_top_down):
    """위->아래 문자열(10칸, '#'=채움). 반환: rows[0]=바닥 정수 마스크 리스트."""
    rows = []
    for s in reversed(lines_top_down):
        s = s.replace(" ", "")
        assert len(s) == W, s
        rows.append(sum(1 << x for x, c in enumerate(s) if c == "#"))
    return rows


def occ(rows, x, y):
    if x < 0 or x >= W or y < 0:
        return True
    return y < len(rows) and bool(rows[y] >> x & 1)


def rotate_ref(rows, p, r, ox, oy, direction):
    """독립 SRS 참조: 박스 원점 (ox,oy)의 피스를 회전. 반환 (r2, ox2, oy2, kick_index) 또는 None."""
    r2 = (r + {1: 1, -1: 3, 2: 2}[direction]) % 4
    for i, (dx, dy) in enumerate([(0, 0)] + kicks_for(p, r, r2)):
        cells = box_cells(p, r2, ox + dx, oy + dy)
        if not any(occ(rows, x, y) for x, y in cells):
            return r2, ox + dx, oy + dy, i
    return None


def pose_of(p, r, ox, oy):
    return to_pose(p, r, box_cells(p, r, ox, oy))


def kick_case(cid, rows, p, r, ox, oy, direction, note, expect, src="hand"):
    """expect=(kick_index|None(실패), (dx,dy)|None) — 사람이 적은 기대값. 참조 구현과 일치해야 생성된다."""
    res = rotate_ref(rows, p, r, ox, oy, direction)
    if expect is not None:
        assert (res[3] if res else None) == expect[0], (cid, res, expect)
        if expect[1] is not None:
            assert (res[1] - ox, res[2] - oy) == expect[1], (cid, res, expect)
    out = ({"pose": None, "kick_index": -1} if res is None else
           {"pose": pose_of(p, res[0], res[1], res[2]), "kick_index": res[3]})
    return {"id": cid, "op": "kick", "match": "subset", "src": src, "note": note,
            "in": {"rows": rows, "piece": p, "pose": pose_of(p, r, ox, oy), "dir": direction, "rules": {"kickset": "SRS+"}}, "out": out}


def spin_case(cid, rows, p, r, ox, oy, from_r, kidx, expect, note, mode="T-spins"):
    assert not any(occ(rows, x, y) for x, y in box_cells(p, r, ox, oy)), cid
    return {"id": cid, "op": "spin", "match": "subset", "src": "hand", "note": note,
            "in": {"rows": rows, "piece": p, "pose": pose_of(p, r, ox, oy), "from_r": from_r, "kick_index": kidx,
                   "rules": {"kickset": "SRS+", "spin_mode": mode}},
            "out": {"spin": expect}}


def place_case(cid, rows, p, r, ox, oy, spin_in, b2b, combo, lines, b2b_after, combo_after, attack, note, rules=None, extra=None):
    cells = box_cells(p, r, ox, oy)
    assert not any(occ(rows, x, y) for x, y in cells), cid
    nr = list(rows)
    h = max([y for _, y in cells] + [len(nr) - 1]) + 1
    nr += [0] * (h - len(nr))
    for x, y in cells:
        nr[y] |= 1 << x
    full = [y for y in range(len(nr)) if nr[y] == (1 << W) - 1]
    assert len(full) == lines, (cid, full)  # 사람이 적은 줄 수와 참조 계산 일치
    after = [v for y, v in enumerate(nr) if y not in full]
    while after and after[-1] == 0:
        after.pop()
    out = {"lines": lines, "spin": spin_in, "b2b": b2b_after, "combo": combo_after, "attack": attack,
           "pc": not any(after), "cleared_rows": full, "rows": after}
    out.update(extra or {})
    inp = {"rows": rows, "piece": p, "pose": pose_of(p, r, ox, oy), "spin": spin_in, "b2b": b2b, "combo": combo}
    if rules is not None:
        inp["rules"] = rules
    return {"id": cid, "op": "place", "match": "subset", "src": "hand", "note": note, "in": inp, "out": out}


def attack_case(cid, lines, spin_v, piece, b2b, combo, pc, attack, note, rules=None):
    inp = {"lines": lines, "spin": spin_v, "piece": piece, "b2b": b2b, "combo": combo, "pc": pc}
    if rules is not None:
        inp["rules"] = rules
    return {"id": cid, "op": "attack", "match": "subset", "src": "hand", "note": note, "in": inp, "out": {"attack": attack}}


def flat(*holes):
    return "".join("." if i in holes else "#" for i in range(10))


NOCHARGE = {"b2b_charging": None}  # surge 비활성(리그 기본)을 명시해 기본값 의존을 줄임
B = board
EMPTY = []


def build():
    kick, spin, place, attack = [], [], [], []

    # ---- kick: JLSTZ 90도 [G]/[T] ----
    kick += [
        kick_case("T-cw-open-no-kick", EMPTY, "T", 0, 3, 0, 1, "[G] 열린 필드: 킥 없음", (0, None)),
        kick_case("T-ccw-open-no-kick", EMPTY, "T", 0, 3, 0, -1, "[G] 열린 필드: 킥 없음", (0, None)),
        kick_case("T-3to0-first-kick-left", B("..........", "....#.....", ".........."), "T", 3, 2, 0, 1,
                  "[G] L->0: 제자리(4,1) 막힘 -> 첫 킥 (-1,0)", (1, (-1, 0))),
        kick_case("T-0to1-second-kick", [0, 0, 0b11000], "T", 0, 3, 2, 1,
                  "[G] 0->R: 제자리 (4,2) 막힘, 첫 킥 (-1,0) 은 (3,2) 막힘 -> 둘째 킥 (-1,+1)", (2, (-1, 1))),
        kick_case("J-cw-all-blocked", [1023, 1023 & ~7, 1023 & ~1, 1023], "J", 0, 0, 0, -1,
                  "[G] 모든 킥 실패 -> pose null, kick_index -1", (None, None)),
    ]
    # I 피스 SRS+ [T]
    kick += [
        kick_case("I-0to1-open", [0] * 6, "I", 0, 3, 0, 1, "[T] SRS+ I 0->R 열린 필드: 킥 없음", (0, None)),
        kick_case("I-flat-on-floor-cw", [0] * 6, "I", 0, 3, -2, 1,
                  "[T] 스폰 행(y=0)의 I 를 CW: R 열이 바닥 아래로 나가 앞의 3개 킥 실패, 4번째 (+1,+2) 성공", (4, (1, 2))),
        kick_case("I-R-left-wall-ccw-srsplus-order", [0] * 6, "I", 1, -2, 1, -1,
                  "[T] R 열 x=0 에서 CCW->0: SRS+ 1->0 첫 킥 (-1,0) 은 벽 밖, 둘째 (+2,0) 성공 => kick_index 2 (표준 SRS 는 (+2,0) 이 첫 킥이므로 1)", (2, (2, 0))),
        kick_case("I-3to0-right-wall", [0] * 6, "I", 3, 7, 1, 1,
                  "[T] L 열 x=8 에서 CW->0: SRS+ 3->0 첫 킥 (+1,0)=박스 x=8 -> 셀 x=8..11 벽 밖, 둘째 (-2,0) 성공", (2, (-2, 0))),
    ]
    # 180도 [T]
    kick += [
        kick_case("T-180-open", EMPTY, "T", 0, 3, 0, 2, "[T] 180: 열린 필드 킥 없음", (0, None)),
        kick_case("L-180-first-kick-up", B("..........", "..........", "...#......"), "L", 0, 3, 0, 2,
                  "[T] 180 0->2: 제자리 막힘(3,0) -> 첫 킥 (0,+1)", (1, (0, 1))),
        kick_case("L-180-second-kick", B("...#......", "..........", "...#......"), "L", 0, 3, 0, 2,
                  "[T] 180 0->2: 첫 킥 (0,+1) 도 막힘(3,2) -> 둘째 (+1,+1)", (2, (1, 1))),
        kick_case("I-180-floor-kick-up", [0] * 4, "I", 0, 3, -2, 2,
                  "[T] I 180 0->2 는 킥 1개 (0,+1)", None),
    ]
    # TST/Fin 4번째 킥: 시드 고정 탐색 (생성 시 참조 구현으로 검증; 사람이 읽기 어려운 무작위 보드)
    rnd = random.Random(20260101)
    found = {}
    for _ in range(300000):
        rows = [rnd.getrandbits(10) for _ in range(5)]
        for (a, b, d) in ((0, 1, 1), (0, 3, -1), (2, 1, -1), (2, 3, 1)):
            if (a, b) in found:
                continue
            ox, oy = rnd.randint(0, 7), rnd.randint(0, 2)
            if any(occ(rows, x, y) for x, y in box_cells("T", a, ox, oy)):
                continue
            res = rotate_ref(rows, "T", a, ox, oy, d)
            if res and res[3] == 4:
                found[(a, b)] = (rows, ox, oy, d)
        if len(found) == 4:
            break
    assert len(found) == 4, found
    for (a, b), (rows, ox, oy, d) in sorted(found.items()):
        kick.append(kick_case(f"T-4th-kick-{a}to{b}", rows, "T", a, ox, oy, d,
                              "[G][T] 4번째 킥(TST/Fin 킥)이 필요한 보드(시드 20260101 탐색, 독립 참조 구현으로 검증)", (4, None), src="qa-ref"))

    # ---- spin ----
    tsd_board = B("####......", "###...####", "####.#####")
    mini_board = B("...#......", "###...####", "####.#####")
    spin += [
        spin_case("T-down-3corner-full", tsd_board, "T", 2, 3, 0, 1, 1, "full",
                  "[G][T] TSD 홈: T 아래향, 점유 모서리 (3,0)(5,0)(3,2), 앞쪽(아래) 두 모서리 모두 점유 -> full"),
        spin_case("T-up-3corner-mini", mini_board, "T", 0, 3, 0, 3, 0, "mini",
                  "[G][T] T 윗향: 점유 모서리 (3,0)(5,0)(3,2) 중 앞쪽(위)은 (3,2) 하나 -> mini"),
        spin_case("T-2corners-none", B("..........", "###...####", "####.#####"), "T", 2, 3, 0, 1, 0, "none",
                  "[G] 모서리 2개 -> none"),
        spin_case("T-0corners-none", EMPTY, "T", 0, 3, 0, 1, 0, "none", "[G] 모서리 0개 -> none"),
        spin_case("L-same-3corners-none", tsd_board, "L", 0, 3, 0, 1, 0, "none",
                  "[T] 기본 규칙(T-spins)에서 T 이외 피스는 spin 없음"),
        spin_case("T-floor-counts-as-corner-mini", [0, 0b1000], "T", 0, 3, -1, 3, 0, "mini",
                  "[G] 바닥 아래(y<0)는 점유로 계산: 뒤쪽 모서리 2개(바닥) + 앞쪽 (3,1) 1개 = 3 -> mini"),
        spin_case("T-wall-counts-as-corner-mini", [0, 0, 0b10], "T", 1, -1, 0, 0, 0, "mini",
                  "[G] 벽 밖(x<0) 점유: T 오른쪽향 x=0, 뒤쪽 모서리 2개(벽) + 앞쪽 (1,2) 1개 = 3 -> mini"),
    ]
    rows_f3 = [0b0000100000, 0, 0b0000101000]  # r3 박스(3,0): 뒤쪽 (5,0),(5,2) + 앞쪽 (3,2)
    rows_f1 = [0b0000001000, 0, 0b0000101000]  # r1 박스(3,0): 뒤쪽 (3,0),(3,2) + 앞쪽 (5,2)
    spin += [
        spin_case("T-r3-3corner-1front-mini", rows_f3, "T", 3, 3, 0, 0, 0, "mini", "[T] 앞쪽 1개 + 뒤쪽 2개: 킥 없음 -> mini"),
        spin_case("T-r3-4th-kick-from0-full", rows_f3, "T", 3, 3, 0, 0, 4, "full", "[T] 0->L 4번째 킥((+1,-2)) -> full 승격(TST/Fin)"),
        spin_case("T-r3-4th-kick-from2-full", rows_f3, "T", 3, 3, 0, 2, 4, "full", "[T] 2->L 4번째 킥((+1,-2)) -> full"),
        spin_case("T-r3-3rd-kick-stays-mini", rows_f3, "T", 3, 3, 0, 0, 3, "mini", "[T] 승격은 4번째 킥 한정: 3번째는 mini 유지"),
        spin_case("T-r1-4th-kick-from0-full", rows_f1, "T", 1, 3, 0, 0, 4, "full", "[T] 0->R 4번째 킥((-1,-2)) -> full"),
        spin_case("T-r1-4th-kick-from2-full", rows_f1, "T", 1, 3, 0, 2, 4, "full", "[T] 2->R 4번째 킥((-1,-2)) -> full"),
        spin_case("T-r1-no-kick-mini", rows_f1, "T", 1, 3, 0, 0, 0, "mini", "[T] 킥 없이 도착 -> mini"),
    ]

    # ---- place: 라인클리어/공격/b2b/콤보 (b2b/combo 는 락 전 값 입력, 락 후 값 출력; -1=없음) ----
    place += [
        place_case("single-flat", B("#.........", flat(3, 4, 5, 6)), "I", 0, 3, -2, "none", -1, -1, 1, -1, 0, 0,
                   "[T] single: 공격 0, combo 첫 클리어 0, b2b 불변", NOCHARGE),
        place_case("quad-starts-b2b-chain", B("#.........", *([flat(9)] * 4)), "I", 1, 7, 0, "none", -1, -1, 4, 0, 0, 4,
                   "[T] quad 4, b2b -1 -> 0(체인 시작, 보너스 없음)", NOCHARGE),
        place_case("quad-b2b-bonus", B("#.........", *([flat(9)] * 4)), "I", 1, 7, 0, "none", 0, -1, 4, 1, 0, 5,
                   "[T] b2b 0 -> 1: 보너스 +1 => 5", NOCHARGE),
        place_case("single-breaks-b2b", B("#.........", flat(3, 4, 5, 6)), "I", 0, 3, -2, "none", 3, -1, 1, -1, 0, 0,
                   "[T] 비 b2b 클리어는 체인을 끊음(-1), surge 없음", NOCHARGE),
        place_case("no-clear-resets-combo-keeps-b2b", [0], "T", 0, 3, 0, "none", 2, 4, 0, 2, -1, 0,
                   "[T] 줄 없음: combo -1, b2b 유지", NOCHARGE),
        place_case("tsd-full", tsd_board, "T", 2, 3, 0, "full", -1, -1, 2, 0, 0, 4, "[T] TSD 공격 4, b2b 시작", NOCHARGE),
        place_case("tsd-b2b-bonus", tsd_board, "T", 2, 3, 0, "full", 0, -1, 2, 1, 0, 5, "[T] TSD + b2b 보너스 1 => 5", NOCHARGE),
        place_case("tsd-combo1", tsd_board, "T", 2, 3, 0, "full", -1, 0, 2, 0, 1, 5, "[T] 콤보 1: 4*1.25=5 (multiplier)", NOCHARGE),
        place_case("tsd-combo2", tsd_board, "T", 2, 3, 0, "full", -1, 1, 2, 0, 2, 6, "[T] 콤보 2: 4*1.5=6", NOCHARGE),
        place_case("mini-single", mini_board, "T", 0, 3, 0, "mini", -1, -1, 1, 0, 0, 0, "[T] mini single 공격 0, 그러나 b2b 체인 시작", NOCHARGE),
    ]

    # ---- attack 표 [T] garbageData (b2b/combo 는 락 전 값) ----
    for l, v in ((1, 0), (2, 1), (3, 2), (4, 4)):
        attack.append(attack_case(f"plain-{l}", l, "none", "I", -1, -1, False, v, "[T] single0/double1/triple2/quad4", NOCHARGE))
    for l, sp, v in ((1, "full", 2), (2, "full", 4), (3, "full", 6), (1, "mini", 0), (2, "mini", 1), (0, "full", 0), (0, "mini", 0)):
        attack.append(attack_case(f"t-{sp}-{l}", l, sp, "T", -1, -1, False, v, "[T] tspin single2/double4/triple6, mini single0/double1, 줄 없음 0", NOCHARGE))
    attack += [
        attack_case("b2b-minus1-no-bonus", 4, "none", "I", -1, -1, False, 4, "[T] b2b -1 보너스 없음", NOCHARGE),
        attack_case("b2b-1-bonus", 4, "none", "I", 0, -1, False, 5, "[T] 락 후 b2b==1 보너스 +1", NOCHARGE),
        attack_case("tst-b2b", 3, "full", "T", 0, -1, False, 7, "[T] TST 6 + b2b 1", NOCHARGE),
        attack_case("tsd-combo-pre0", 2, "full", "T", -1, 0, False, 5, "[T] 락 후 combo 1: 4*1.25", NOCHARGE),
        attack_case("tsd-combo-pre1", 2, "full", "T", -1, 1, False, 6, "[T] 락 후 combo 2: 4*1.5", NOCHARGE),
    ]

    # ---- 보강: O/S/Z pose 모호성 회피(목적지 r 고정), 비T 이동불가/가능 스핀(all-mini), TSS/TST place, b2b chaining/charging ----
    kick += [
        kick_case("S-0to1-second-kick", [0, 0, 0b110000], "S", 0, 3, 2, 1,
                  "[G] S 0->R: 제자리 (5,2) 막힘, 첫 킥 (-1,0) 은 (4,2) 막힘 -> 둘째 (-1,+1)", (2, (-1, 1))),
        kick_case("Z-0to3-second-kick", [0, 0, 0b11000], "Z", 0, 3, 2, -1,
                  "[G] Z 0->L: 제자리 (3,2) 막힘, 첫 킥 (+1,0) 은 (4,2) 막힘 -> 둘째 (+1,+1)", (2, (1, 1))),
    ]
    # L r0 박스 (3,0): (3,1),(4,1),(5,1),(5,2) 만 비운 통 -> 상하좌우 이동 불가
    pit = [1023, 1023 & ~(0b111000), 1023 & ~(0b100000), 1023]
    assert not any(occ(pit, x, y) for x, y in box_cells("L", 0, 3, 0))
    spin += [
        spin_case("L-immobile-all-mini", pit, "L", 0, 3, 0, 3, 0, "mini",
                  "[T][doc] all-mini: T 이외 피스는 이동 불가(immobile)일 때 Mini-Spin", mode="all-mini"),
        spin_case("L-mobile-all-mini-none", EMPTY, "L", 0, 3, 0, 3, 0, "none",
                  "[T][doc] all-mini: 이동 가능하면 spin 없음", mode="all-mini"),
        spin_case("L-immobile-T-spins-mode-none", pit, "L", 0, 3, 0, 3, 0, "none",
                  "[T] 기본 T-spins 모드에서는 비T 피스는 이동 불가여도 none", mode="T-spins"),
    ]
    tss = B("####......", "###...####", "####.####.")
    tst = B("#.........", "####.#####", "###..#####", "####.#####")
    place += [
        place_case("tss-full", tss, "T", 2, 3, 0, "full", -1, -1, 1, 0, 0, 2, "[T] TSS: 공격 2, b2b 시작(0)", NOCHARGE),
        place_case("tst-full", tst, "T", 3, 3, 0, "full", -1, -1, 3, 0, 0, 6, "[T] TST: 공격 6, b2b 시작(0)", NOCHARGE),
        place_case("tst-b2b-bonus", tst, "T", 3, 3, 0, "full", 0, -1, 3, 1, 0, 7, "[T] TST + b2b 보너스 1 => 7", NOCHARGE),
    ]
    CH = {"b2b_chaining": True, "b2b_charging": None}
    for pre, want in ((0, 5), (1, 5), (2, 6), (6, 6), (7, 7), (22, 7), (23, 8)):
        attack.append(attack_case(f"b2b-chaining-quad-streak{pre + 2}", 4, "none", "I", pre, -1, False, want,
                                  f"[doc] Quad(4) + chaining 추가 줄: 연속 {pre + 2}회째(락 후 b2b={pre + 1})", CH))
    CHG = {"b2b_chaining": False, "b2b_charging": [3, 3]}
    place += [
        place_case("charging-plus1-no-surge", B("#.........", *([flat(9)] * 4)), "I", 1, 7, 0, "none", 3, -1, 4, 4, 0, 5,
                   "[doc] charging: b2b 중 공격마다 +1 (Quad 4+1=5), surge 는 끊길 때만", CHG, {"surge": 0}),
        place_case("charging-break-streak4-surge4", B("#.........", flat(3, 4, 5, 6)), "I", 0, 3, -2, "none", 3, -1, 1, -1, 0, 4,
                   "[doc] b2b 연속 4회째(락 전 b2b=3)에서 Single 로 끊으면 surge 4 (시작 4줄, 비 QP)", CHG, {"surge": 4}),
        place_case("charging-break-streak8-surge8", B("#.........", flat(3, 4, 5, 6)), "I", 0, 3, -2, "none", 7, -1, 1, -1, 0, 8,
                   "[doc] 연속 8회째(락 전 b2b=7)에서 끊으면 surge 8 (4 + 레벨당 +1)", CHG, {"surge": 8}),
        place_case("charging-break-streak3-no-surge", B("#.........", flat(3, 4, 5, 6)), "I", 0, 3, -2, "none", 2, -1, 1, -1, 0, 0,
                   "[doc] 연속 3회째(락 전 b2b=2)는 아직 충전 전: surge 없음", CHG, {"surge": 0}),
    ]
    # 올클리어: 보너스 크기는 게임 옵션(pc.garbage)이라 규칙을 명시해 검증 (기본값 10 은 엔진 폴백 = 미검증)
    attack += [
        attack_case("pc-single-explicit-5", 1, "none", "I", -1, -1, True, 5, "[T] pc 보너스는 옵션 pc.garbage(여기선 5) 로 가산", {"b2b_charging": None, "pc_garbage": 5}),
    ]

    # ---- 등급/출처 부여 ----
    for c in kick:
        pc = c["in"]["piece"]
        is180 = "180" in c["id"]
        if is180:
            grade, urls = "ref-match", []
        else:
            grade, urls = "V-source", [URL_SRSPLUS] if pc == "I" else [URL_SRS]
        c["grade"], c["sources"] = grade, urls
    SPIN_SRC = {"T-down-3corner-full", "T-up-3corner-mini", "T-2corners-none", "T-0corners-none", "T-floor-counts-as-corner-mini",
                "T-wall-counts-as-corner-mini", "T-r3-3corner-1front-mini", "T-r3-4th-kick-from0-full", "T-r3-4th-kick-from2-full",
                "T-r3-3rd-kick-stays-mini", "T-r1-4th-kick-from0-full", "T-r1-4th-kick-from2-full", "T-r1-no-kick-mini"}
    for c in spin:
        if c["id"] in SPIN_SRC:
            c["grade"], c["sources"] = "V-source", [URL_TSPIN]
        elif c["id"] in ("L-immobile-all-mini", "L-mobile-all-mini-none"):
            c["grade"], c["sources"] = "V-source", [URL_TETRIO]
        else:
            c["grade"], c["sources"] = "ref-match", []
    for c in place + attack:
        i = c["id"]
        if i.startswith(("b2b-chaining", "charging")):
            c["grade"], c["sources"] = "V-source", [URL_TETRIO]
        elif i in ("tsd-combo1", "tsd-combo2", "tsd-combo-pre0", "tsd-combo-pre1"):
            c["grade"], c["sources"] = "V-source", [URL_TETRIO]  # multiplier: base*(1+0.25x)
        else:
            c["grade"], c["sources"] = "ref-match", []
    for c in place + attack:
        if c["grade"] == "V-source":
            c["note"] += " (문서 근거는 가산분/surge 규칙; 기본 공격표 값(Quad 4, TSD 4 등)은 문서 표를 못 구해 ref-match)"
    return {"kick": kick, "spin": spin, "place": place, "attack": attack}


def main():
    docs = build()
    for name, cases in docs.items():
        ids = [c["id"] for c in cases]
        assert len(ids) == len(set(ids)), name
        for c in cases:
            c["accessed"] = ACCESSED if c["grade"] == "V-source" else None
        (OUT / f"rules_{name}.json").write_text(
            json.dumps({"schema": "parity_fixture/1", "suite": f"qa_rules_{name}", "cases": cases}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8")
        print(name, len(cases))


if __name__ == "__main__":
    main()
