"""기존 training/board_simulator.py의 알려진 결함 재현 (docs/BUILD_LAB_PLAN.md §1의 7종).

각 테스트는 '올바른 동작'을 단언하고, 현재 결함 때문에 실패하므로 xfail(strict=True).
결함이 고쳐져 XPASS가 되면 strict 때문에 실패하므로 마커를 제거하라(= 수정 확인 신호).
새 core/ 엔진 검증은 parity/golden_rules 쪽에서 한다 (여기는 레거시 모듈 전용).
"""
import inspect
import re

import pytest

from training import board_simulator as bs


def _ev(frame, key):
    return {"type": "keydown", "frame": frame, "data": {"key": key, "subframe": 0}}


def _full(piece, x, y, r=0, bag="itoszlj" * 2):
    return {"type": "full", "data": {"game": {"falling": {"type": piece, "x": x, "y": y, "r": r}, "bag": list(bag)}}}


@pytest.mark.xfail(strict=True, reason="결함1: 마지막 동작/Mini 미확인 + 피스 자신의 칸·라인클리어 후 보드로 모서리 판정")
def test_bug1_tspin_requires_last_move_rotation():
    """회전 없이 hard drop한 T가 T-Spin으로 판정된다.
    T(r=0)는 중심 (1,38) 기준 위쪽 두 모서리가 피스 자신의 칸이라 항상 '점유'로 세어져,
    아래 모서리 하나만 막혀 있어도 3모서리가 되어 T-Spin이 된다. 올바른 규칙: 회전 없이 놓았으므로 T-Spin 아님."""
    b = bs.Board()
    b.grid[39][0] = "g"
    res = b.place("t", 0, 37, 0)
    assert res["tspin"] is False


@pytest.mark.xfail(strict=True, reason="결함2: last_kick_used 비교가 항상 False (kick 적용 후 비교)")
def test_bug2_last_kick_used_computed_before_assignment():
    """정적 검사: 킥 여부 비교는 `cx, cy, cr = k` 대입 *전에* 이뤄져야 한다."""
    src = inspect.getsource(bs.simulate_round)
    for key in ("rotateCW", "rotateCCW"):
        m = re.search(r"key == '%s':(.*?)(?=elif key ==)" % key, src, re.S)
        block = m.group(1)
        assert block.index("last_kick_used") < block.index("cx, cy, cr = k"), key


@pytest.mark.xfail(strict=True, reason="결함3: 180도 회전은 킥을 시도하지 않음")
def test_bug3_rotate180_has_kicks():
    """바닥에 놓인 I(r0)를 180도 회전: 제자리에선 바닥에 막히지만 킥(위로)으로 성공해야 한다.
    (TETR.IO SRS+는 180 킥 테이블이 있음 — 공개 문서/triangle.js 소스로 재확인 필요: 현재 V-hand 수준)"""
    ev = [_full("i", 3, 38), _ev(1, "rotate180"), _ev(2, "hardDrop")]
    pls = bs.simulate_round(ev, 1)
    assert pls and pls[0]["r"] == 2


@pytest.mark.xfail(strict=True, reason="결함5: place()가 공격량(attack)을 계산/반환하지 않음")
def test_bug5_place_reports_attack():
    b = bs.Board()
    for x in range(10):
        if x not in (3, 4, 5, 6):
            b.grid[39][x] = "g"
    res = b.place("i", 3, 38, 0)  # 단일 라인 클리어
    assert "attack" in res


@pytest.mark.xfail(strict=True, reason="결함6: 가비지 상승 시 현재 낙하 피스와의 충돌을 처리하지 않음")
def test_bug6_garbage_rise_does_not_overlap_falling_piece(monkeypatch):
    """바닥 근처 피스가 가비지에 파묻힌 채 고정되면 안 된다(밀어올리거나 종료해야 함)."""
    seen = []
    orig = bs.Board.place

    def spy(self, pc, x, y, r):
        seen.append(self.fits(pc, x, y, r))
        return orig(self, pc, x, y, r)

    monkeypatch.setattr(bs.Board, "place", spy)
    ev = [_full("o", 4, 38),
          {"type": "ige", "data": {"data": {"type": "garbage", "amt": 4, "x": 0}}},
          _ev(1, "hardDrop")]
    bs.simulate_round(ev, 1)
    assert seen and all(seen)


@pytest.mark.skip(reason="결함7: 시드→큐가 TETR.IO와 일치하는지 미검증 — 이벤트 있는 실제 리플레이(samples/my_replays) 필요 (UNVERIFIED)")
def test_bug7_seed_queue_matches_replay():
    pass
