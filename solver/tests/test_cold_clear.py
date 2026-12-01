"""Cold Clear 어댑터: DLL이 없는 환경에서는 가짜 라이브러리로 파싱/합법성 검사/폴백만 검증한다."""
import ctypes

import pytest

from training import cold_clear_engine as cc


class FakeLib:
    def __init__(self, cells, hold=False):
        self.cells, self.hold = cells, hold

    def cc_default_options(self, buf): pass
    def cc_default_weights(self, buf): pass
    def cc_launch_async(self, o, w): return 1234
    def cc_destroy_async(self, h): pass
    def cc_add_next_piece_async(self, h, p): pass
    def cc_reset_async(self, h, field, b2b, combo): pass
    def cc_request_next_move(self, h, inc): pass

    def cc_poll_next_move(self, h, buf, plan, n):
        mv = cc._CCMove()
        mv.hold = self.hold
        for i, (x, y) in enumerate(self.cells):
            mv.expected_x[i], mv.expected_y[i] = x, y
        mv.movement_count = 2
        mv.movements[0], mv.movements[1] = int(cc.Movement.LEFT), int(cc.Movement.DROP)
        mv.nodes, mv.depth = 1000, 7
        ctypes.memmove(buf, ctypes.addressof(mv), ctypes.sizeof(mv))
        return 0


@pytest.fixture
def fake(monkeypatch):
    def install(cells, hold=False):
        monkeypatch.setattr(cc, "_LIB", FakeLib(cells, hold))
        monkeypatch.setattr(cc, "_AVAILABLE", True)
    return install


def test_unavailable_returns_none():
    assert not cc.is_available()
    assert cc.suggest([], list("TIOSZLJ")) is None


def test_parse_move_roundtrip():
    mv = cc._CCMove()
    for i in range(4):
        mv.expected_x[i], mv.expected_y[i] = i, 0
    mv.movement_count = 1
    mv.movements[0] = int(cc.Movement.DROP)
    d = cc.parse_move(bytes(mv))
    assert d["cells"] == [(0, 0), (1, 0), (2, 0), (3, 0)] and d["movements"] == ["DROP"] and d["hold"] is False


def test_suggest_accepts_legal_move(fake):
    fake([(3, 0), (4, 0), (5, 0), (6, 0)])  # I 평평하게 바닥
    r = cc.suggest([], list("IOTSZLJ"))
    assert r and r["piece"] == "I" and r["engine"] == "coldclear" and r["cells"] == [(3, 0), (4, 0), (5, 0), (6, 0)]


def test_suggest_rejects_illegal_move(fake):
    fake([(3, 5), (4, 5), (5, 5), (6, 5)])  # 공중에 뜬 배치: 도달해도 안착하지 않으므로 reachable에 없다
    assert cc.suggest([], list("IOTSZLJ")) is None
    fake([(0, 0), (1, 0), (2, 0), (9, 3)])  # 연결되지 않은 칸
    assert cc.suggest([], list("IOTSZLJ")) is None


def test_hold_uses_next_piece_when_hold_empty(fake):
    fake([(3, 0), (4, 0), (4, 1), (5, 0)], hold=True)  # T (queue[1]을 홀드 후 사용)
    r = cc.suggest([], ["I", "T", "O", "S", "Z", "L", "J"])
    assert r and r["piece"] == "T" and r["hold"] is True


def test_selftest_blocks_init_on_bad_abi(monkeypatch, fake):
    fake([(3, 5), (4, 5), (5, 5), (6, 5)])
    assert cc._selftest() is False
