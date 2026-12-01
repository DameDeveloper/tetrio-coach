"""legality.py(독립 합법성 검증기)의 자기 점검 + 목업/솔버 출력 검증 훅.

양성: 합법 배치, 회전(킥)으로만 닿는 TSD 홈, 홀드 소비. 음성: 허공/도달 불가 밀어넣기/피스 불일치/겹침/lines 불일치/셀 불일치.
"""
import json
from pathlib import Path

import pytest

import legality as L

ROOT = Path(__file__).resolve().parents[2]


def pl(piece, cells, hold=False, lines=0, x=None, y=None, r=None):
    d = {"piece": piece, "cells": [list(c) for c in cells], "hold": hold, "lines": lines}
    if x is not None:
        d.update(x=x, y=y, r=r)
    return d


def doc(queue, mine, garbage=None):
    return {"schema": "replay_compare/1", "queue": queue, "mine": mine, "bot": [], "garbage_events": garbage or []}


O_FLAT = [(0, 0), (1, 0), (0, 1), (1, 1)]


def test_valid_hard_drop():
    assert L.validate_side(doc(["O"], [pl("O", O_FLAT, x=0, y=0, r=0)]), "mine") == []


def test_floating_piece_rejected():
    errs = L.validate_side(doc(["O"], [pl("O", [(0, 5), (1, 5), (0, 6), (1, 6)])]), "mine")
    assert any("도달 불가 또는 공중" in e for e in errs)


def test_piece_must_match_queue():
    errs = L.validate_side(doc(["T"], [pl("O", O_FLAT)]), "mine")
    assert any("!= 큐/홀드 규칙상 T" in e for e in errs)


def test_hold_consumption():
    # 큐 [O,T,I]: 1번째 홀드 -> O 보관, T 사용 / 2번째 홀드 -> O 꺼내 사용 (큐 인덱스 +1)
    t_cells = list(L.box_cells("T", 0, 0, -1))  # 바닥 위 T
    o_cells = [(3, 0), (4, 0), (3, 1), (4, 1)]
    ok = doc(["O", "T", "I"], [pl("T", t_cells, hold=True), pl("O", o_cells, hold=True)])
    assert L.validate_side(ok, "mine") == []
    bad = doc(["O", "T", "I"], [pl("O", o_cells, hold=True)])  # 홀드했는데 O 를 그대로 사용
    assert any("큐/홀드 규칙상 T" in e for e in L.validate_side(bad, "mine"))


def test_overlap_and_oob_rejected():
    two = doc(["O", "O"], [pl("O", O_FLAT), pl("O", O_FLAT)])
    assert any("겹침" in e for e in L.validate_side(two, "mine"))
    oob = doc(["O"], [pl("O", [(9, 0), (10, 0), (9, 1), (10, 1)])])
    assert any("범위 밖" in e for e in L.validate_side(oob, "mine"))


def test_lines_mismatch_and_cell_mismatch():
    # 바닥 행 x0..5 를 O 3개로 채운 뒤 4번째로 한 줄 못 만드는데 lines=1 주장
    errs = L.validate_side(doc(["O"], [pl("O", O_FLAT, lines=1)]), "mine")
    assert any("lines 1 != 계산 0" in e for e in errs)
    errs = L.validate_side(doc(["O"], [pl("O", O_FLAT, x=5, y=5, r=0)]), "mine")
    assert any("fumen 셀과 cells 불일치" in e for e in errs)


def test_unreachable_under_roof_rejected_but_vertical_i_reachable():
    # 2줄 높이 지붕(열 9 만 열림): 폭 2 인 O 는 들어갈 수 없어 지붕 아래(0,0)는 도달 불가, 세로 I 는 열 9 로 내려갈 수 있다.
    # (참고: 1줄 지붕이면 세로 I 를 열 9 에 넣고 회전 킥으로 가로 I 를 지붕 아래로 밀어 넣을 수 있어 도달 가능 — 규칙상 합법)
    rows = [0] * L.H
    rows[2] = rows[3] = 0b0111111111
    assert tuple(sorted(O_FLAT)) not in L.reachable_locks(rows, "O")
    assert L.box_cells("I", 1, 7, 0) in L.reachable_locks(rows, "I")
    errs = L.validate_side({"schema": "replay_compare/1", "queue": ["O"], "mine": [pl("O", O_FLAT)], "bot": [],
                            "garbage_events": []}, "mine")  # 빈 보드: 합법
    assert errs == []


def test_one_row_roof_tuck_by_rotation_is_legal():
    rows = [0] * L.H
    rows[1] = 0b0111111111
    assert L.box_cells("I", 0, 0, -2) in L.reachable_locks(rows, "I")


def test_kick_only_reachable_tsd_slot():
    rows = [1023 & ~(1 << 4), 1023 & ~0b111000, 0b1111] + [0] * (L.H - 3)
    assert L.box_cells("T", 2, 3, 0) in L.reachable_locks(rows, "T")


def test_garbage_event_applied_after_lock_k():
    """규약: piece_index=k 가비지는 k번째 락(0-based) 직후 도착 -> 배치 k+1 은 가비지가 올라온 보드에 놓인다."""
    base = [pl("O", O_FLAT, x=0, y=0, r=0)]
    ev = [{"piece_index": 0, "lines": 1, "hole_x": 5}]
    ok = doc(["O", "O"], base + [pl("O", [(2, 1), (3, 1), (2, 2), (3, 2)])], garbage=ev)  # 가비지 1줄 위(y=1)에 안착
    assert L.validate_side(ok, "mine") == []
    bad = doc(["O", "O"], base + [pl("O", [(2, 0), (3, 0), (2, 1), (3, 1)])], garbage=ev)  # 가비지 행(y=0)과 겹침
    assert any("겹침" in e for e in L.validate_side(bad, "mine"))


def test_mock_replay_compare_is_legal():
    """webapp/mock 은 '합성·규칙 검증 없음'이라 했지만 독립 검증기로 전 배치 합법임을 확인(목업 신뢰도)."""
    d = json.loads((ROOT / "webapp" / "mock" / "replay_compare.mock.json").read_text(encoding="utf-8"))
    assert L.validate_replay_compare(d) == []


def test_solver_output_legality_when_available():
    """solver.compare.build_replay_compare 가 생기고 이벤트 있는 리플레이가 있으면 합법성 검증(없으면 skip)."""
    compare = pytest.importorskip("solver.compare", reason="solver.compare 아직 없음")
    replays = sorted((ROOT / "samples" / "my_replays").glob("*.ttrm"))
    if not replays:
        pytest.skip("samples/my_replays/*.ttrm 없음 (G2 대기)")
    out = compare.build_replay_compare(str(replays[0]), "", 1, None, None)
    errs = L.validate_replay_compare(out)
    assert not errs, "\n".join(errs[:20])
