"""training.board_simulator(호환 레이어, core 호출) 계약 + 구 결함 재발 방지.

원래 결함 7종(docs/BUILD_LAB_PLAN.md §1)의 규칙 단위 검증은 core.api 기준 golden_rules 로 이전:
 결함1 T-Spin(마지막 동작=회전, Mini) -> rules_spin.json / rules_place.json
 결함3 180도 킥 / 결함4 I 킥(SRS+ 순서) -> rules_kick.json (I-R-left-wall-ccw-srsplus-order, L-180-*)
 결함5 공격량 -> rules_attack.json
 결함2(last_kick_used), 결함6(가비지 상승 충돌), 결함7(시드->큐)은 프레임/리플레이 층: G2(실제 리플레이) 전까지 UNVERIFIED.
"""
import pytest

from training import board_simulator as bs

KEYS = {"i", "frame", "piece", "x", "y", "r", "hold", "lines", "tspin", "combo", "b2b", "allclear",
        "heights", "holes", "bumpiness", "queue"}


def _ev(frame, key):
    return {"type": "keydown", "frame": frame, "data": {"key": key, "subframe": 0}}


def _full(piece, x, y, r=0, bag="tosz" * 4):
    return {"type": "full", "data": {"game": {"falling": {"type": piece, "x": x, "y": y, "r": r}, "bag": list(bag)}}}


def test_compat_placement_keys_and_types():
    pls = bs.simulate_round([_full("i", 3, 38), _ev(1, "hardDrop")], 1)
    assert pls and set(pls[0]) == KEYS
    assert pls[0]["piece"] == "i" and pls[0]["tspin"] is False and isinstance(pls[0]["tspin"], bool)
    assert len(pls[0]["queue"]) == 5 and len(pls[0]["heights"]) == 10


def test_rotate180_now_kicks_at_floor():
    """구 결함3(180도 킥 없음): 바닥의 I를 180도 회전하면 킥으로 성공해야 한다."""
    pls = bs.simulate_round([_full("i", 3, 38), _ev(1, "rotate180"), _ev(2, "hardDrop")], 1)
    assert pls[0]["r"] == 2


def test_no_events_no_placements():
    assert bs.simulate_round([], 1) == []


@pytest.mark.skip(reason="결함7: 시드->큐 일치는 이벤트 있는 실제 리플레이(samples/my_replays) 필요 — UNVERIFIED (G2)")
def test_seed_queue_matches_replay():
    pass
