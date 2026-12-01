"""solver.pc(PC 모양 고정 모델) 테스트. 값은 '이 7피스 모양으로 PC에 도달 가능한 큐의 비율'이며 제한 없는 PC율이 아니다."""
import json
from pathlib import Path

import pytest

from core import fumen
from solver import discover, pathfind, pc

ROOT = Path(__file__).resolve().parents[2]
DISC = ROOT / "solver" / "discovered_builds.json"
# four.lol PCO 첫 bag 모양 후보(위에서 아래). 표준 PCO인지는 UNVERIFIED
PCO_TOP = ["IJJJ____SS", "IOOJ___SST", "IOOL__ZZTT", "ILLL___ZZT"]


def pco_fumen():
    return discover.encode_fumen(PCO_TOP[::-1])


def test_tail_clears_to_empty_and_height_cap():
    assert () in pc._tail_moves((0b1111110000,), "I")      # I 가로로 마지막 줄을 채워 빈 보드
    assert () not in pc._tail_moves((0b1111110000,), "O")
    assert pc._fill((0b1111110000,), ("I",)) and not pc._fill((0b1111110000,), ("O",))
    tall = (0b1,) * 4
    assert all(len(nr) <= pc.MAX_H for p in "IOTSZLJ" for nr in pc._tail_moves(tall, p))


def test_unsupported_when_not_seven_pieces():
    with pytest.raises(pathfind.Unsupported):
        pc.shape_coverage(discover.encode_fumen(["IIII______"]))


def test_pco_candidate_values_are_stable():
    v = pc.shape_coverage(pco_fumen())
    assert v["standard"] == pytest.approx(0.30595238095238086, abs=1e-12)
    assert v["mirror_union"] == pytest.approx(0.5317460317460317, abs=1e-12)
    assert v["standard"] <= v["mirror_union"] <= 1


def test_sampled_cross_check_has_no_mismatch():
    xc = pc.xcheck(pco_fumen(), 20, seed=11)
    assert xc["n"] == 20 and xc["mismatches"] == 0 and xc["dp_hits"] == xc["independent_hits"]


def test_hole_multisets_geometry():
    # 구멍 12칸 = I 3개를 가로로 못 놓지만 세로 I 3개(열 0..2 중 높이 4)는 가능: I,I,I 한 조합
    cells = {(x, y) for x in range(3) for y in range(4)}
    assert discover._hole_multisets(cells) >= 1
    assert discover._tilings({(x, y) for y in range(2) for x in range(4)} | {(4, 0)}) == []


def test_stored_pc_entries():
    if not DISC.exists():
        pytest.skip("discovered_builds.json missing")
    pcs = [b for b in json.loads(DISC.read_text(encoding="utf-8"))["builds"] if b["family"] == "pc"]
    assert len(pcs) >= 3
    for b in pcs:
        r = b["coverage"]["report"]
        assert r["method"] == "pc_shape_dp" and r["cross_check"]["exhaustive"] is False
        assert r["cross_check"]["mismatches"] == 0 and r["cross_check"]["n"] >= 100
        assert "제한 없는 PC율이 아니" in b["coverage"]["basis"]
        fm = b["fumen"]["pages"][0]
        assert fumen.encode(fumen.decode(fm)) == fm
        v = pc.shape_coverage(fm)
        assert v == r["values"] and b["coverage"]["value"] == v["mirror_union"]
