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


def test_seed_queue_matches_replay():
    """결함7(시드->큐): 실제 리플레이(samples/my_replays, G2)의 frame-0 full.bag == Park-Miller 7-bag(seed) 앞 7개,
    호환 레이어(simulate_ttrm)의 배치 수가 대부분의 라운드에서 endcontext piecesplaced 와 같다. 폴더가 없으면 skip."""
    import json
    from pathlib import Path

    from core.queue import generate_queue

    files = sorted((Path(__file__).resolve().parents[2] / "samples" / "my_replays").glob("*.ttrm"))
    if not files:
        pytest.skip("samples/my_replays/*.ttrm 없음 (G2 대기)")
    rounds = same = 0
    for f in files:
        raw = json.loads(f.read_text(encoding="utf-8"))
        for rd in raw["replay"]["rounds"]:
            for e in rd:
                ev = e["replay"]["events"]
                full = next((x for x in ev if x["type"] == "full"), None)
                if not full:
                    continue
                bag = [str(b).upper() for b in full["data"]["game"]["bag"]]
                seed = (e["replay"]["options"] or {}).get("seed")
                assert generate_queue(seed, len(bag)) == bag, (f.name, e["username"])
        sims = bs.simulate_ttrm(str(f))
        want = [e["replay"]["results"]["stats"]["piecesplaced"] for rd in raw["replay"]["rounds"] for e in rd]
        assert len(sims) == len(want)
        for s_, w in zip(sims, want):
            rounds += 1
            same += s_["total_pieces"] == w
    assert same / rounds >= 0.9, (same, rounds)


def test_ige_handler_crossing_attacks():
    """passthrough zero: incoming garbage is cancelled by our unacknowledged outgoing attacks (G2, p06 R1)."""
    from core._replay_frame import IGEHandler

    h = IGEHandler()
    h.send(7, 3)
    h.send(7, 2)
    assert h.receive(7, 0, 1, 4) == 0  # 3 + 1 of the second cancel it all
    assert h.receive(7, 1, 2, 2) == 1  # iid 1 already acked/gone; remaining outgoing = 1 line of iid 2
    assert h.receive(9, 0, 1, 5) == 5  # unknown player: nothing to cancel


def test_end_snapshot_garbage_multiplier_is_unwound():
    """G2 long rounds (ln_02 R6 ...): the end event's garbagemultiplier is the value AFTER growth (1 + 0.008/60 per frame past 10800);
    the round must start from the base value, not the end value."""
    from core.replay import _extract_round

    end_opts = {"garbagemultiplier": 1 + 0.008 / 60 * 1769, "garbageincrease": 0.008, "garbagemargin": 10800, "seed": 1}
    entry = {"username": "x", "replay": {"options": {}, "events": [
        {"frame": 0, "type": "full", "data": {"game": {"bag": list("IJLOSTZ"), "falling": {"type": "I", "x": 0, "y": 0, "hy": 0}}}},
        {"frame": 12569, "type": "end", "data": {"options": end_opts}}]}}
    assert _extract_round(entry, 0, "t").rules.garbage_multiplier == 1.0
