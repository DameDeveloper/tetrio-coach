"""replay_compare/1 문서의 합법성 독립 검증기 (core/, solver/ 를 import 하지 않음).

검증 항목 (각 위반을 문자열로 반환):
  - 큐/홀드 소비: placement.piece 가 큐·홀드 규칙으로 계산한 실제 사용 피스와 일치, 피스 순서가 원본 큐와 동일
  - 배치 셀: 4칸, 범위 내, 현재 보드와 겹치지 않음, (x,y,r) 의 fumen 셀 정의와 일치(cells 필드가 있으면)
  - 도달성: 스폰에서 좌/우/소프트드롭/CW/CCW/180(SRS+ 킥)만으로 그 자리에 도달 가능하고 더 내려갈 수 없음(바닥 고정)
  - 라인클리어: placement.lines 가 보드 계산과 일치
  - 가비지: garbage_events.piece_index=k 는 0-based k번째 락 '직후' 도착(docs/SCHEMA.md 규약, 정본 core.replay) -> 배치 k+1 직전에 주입
가정(미검증): 스폰 위치 = 3x3 박스 원점 (3,19)(O 는 x=4), 즉 y=20~21 행. 보드가 높게 쌓이지 않으면 결과에 영향 없음.
락 딜레이/회전 횟수 제한은 모델링하지 않는다(= 도달 가능성의 상한). 스핀/공격량은 core 의 몫이라 여기서 재검증하지 않는다.
"""
import json
from collections import deque
from pathlib import Path

W, H = 10, 40
FULL = (1 << W) - 1
SRC = json.loads((Path(__file__).resolve().parents[1] / "golden_rules" / "sources" / "srs_wall_kicks.json").read_text(encoding="utf-8"))


def _tbl(t):
    return {(int(k[0]), int(k[1])): [tuple(v) for v in vs] for k, vs in t.items()}


JLSTZ = _tbl(SRC["jlstz_srs"]["table"])          # tetris.wiki SRS 표 (공개 문서)
I_KICK = _tbl(SRC["i_srs_plus"]["table"])         # harddrop SRS+ I 표 (공개 문서)
K180 = {(0, 2): [(0, 1), (1, 1), (-1, 1), (1, 0), (-1, 0)], (2, 0): [(0, -1), (-1, -1), (1, -1), (-1, 0), (1, 0)],
        (1, 3): [(1, 0), (1, 2), (1, 1), (0, 2), (0, 1)], (3, 1): [(-1, 0), (-1, 2), (-1, 1), (0, 2), (0, 1)]}
I180 = {(0, 2): [(0, 1)], (1, 3): [(1, 0)], (2, 0): [(0, -1)], (3, 1): [(-1, 0)]}  # triangle SRS+ (문서 미확인)
BOX = {"I": 4, "O": 2, "T": 3, "S": 3, "Z": 3, "L": 3, "J": 3}
SPAWN = {"I": [(0, 2), (1, 2), (2, 2), (3, 2)], "O": [(0, 0), (1, 0), (0, 1), (1, 1)],
         "T": [(0, 1), (1, 1), (2, 1), (1, 2)], "S": [(0, 1), (1, 1), (1, 2), (2, 2)],
         "Z": [(0, 2), (1, 2), (1, 1), (2, 1)], "L": [(0, 1), (1, 1), (2, 1), (2, 2)],
         "J": [(0, 1), (1, 1), (2, 1), (0, 2)]}
FU = {"I": [(0, 0), (-1, 0), (1, 0), (2, 0)], "T": [(0, 0), (-1, 0), (1, 0), (0, 1)], "O": [(0, 0), (1, 0), (0, 1), (1, 1)],
      "L": [(0, 0), (-1, 0), (1, 0), (1, 1)], "J": [(0, 0), (-1, 0), (1, 0), (-1, 1)], "S": [(0, 0), (-1, 0), (0, 1), (1, 1)],
      "Z": [(0, 0), (1, 0), (0, 1), (-1, 1)]}


def box_cells(p, r, ox, oy):
    n, cells = BOX[p], SPAWN[p]
    for _ in range(r):
        cells = [(y, n - 1 - x) for x, y in cells]
    return tuple(sorted((ox + x, oy + y) for x, y in cells))


def fumen_cells(p, r, x, y):
    out = []
    for dx, dy in FU[p]:
        if r == 1: dx, dy = dy, -dx
        elif r == 2: dx, dy = -dx, -dy
        elif r == 3: dx, dy = -dy, dx
        out.append((x + dx, y + dy))
    return tuple(sorted(out))


def _kicks(p, a, b):
    if p == "O":
        return []
    if (a - b) % 4 == 2:
        return (I180 if p == "I" else K180)[(a, b)]
    return (I_KICK if p == "I" else JLSTZ)[(a, b)]


def _free(rows, cells):
    return all(0 <= x < W and 0 <= y < H and not (y < len(rows) and rows[y] >> x & 1) for x, y in cells)


def reachable_locks(rows, p):
    """스폰에서 도달 가능한 '고정 가능'(더 못 내려가는) 자세들의 셀 집합."""
    ox0 = 4 if p == "O" else 3
    start = (ox0, 19, 0)
    if not _free(rows, box_cells(p, 0, ox0, 19)):
        return set()
    seen, q, locks = {start}, deque([start]), set()

    def push(s):
        if s not in seen:
            seen.add(s)
            q.append(s)

    while q:
        ox, oy, r = q.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1)):
            if _free(rows, box_cells(p, r, ox + dx, oy + dy)):
                push((ox + dx, oy + dy, r))
        if not _free(rows, box_cells(p, r, ox, oy - 1)):
            locks.add(box_cells(p, r, ox, oy))
        for d in (1, 3, 2):
            r2 = (r + d) % 4
            for kx, ky in [(0, 0)] + _kicks(p, r, r2):
                if _free(rows, box_cells(p, r2, ox + kx, oy + ky)):
                    push((ox + kx, oy + ky, r2))
                    break
    return locks


def validate_side(doc, side):
    errs = []
    queue, pls = doc["queue"], doc[side]
    ev = {}
    for e in doc.get("garbage_events", []):
        ev.setdefault(e["piece_index"], []).append(e)
    rows = [0] * H
    idx, hold = 0, None
    for p, pl in enumerate(pls):
        tag = f"{side}[{p}]"
        for e in ev.get(p - 1, []):  # k = p-1 번째 락 직후 도착한 가비지
            n = min(e["lines"], H)
            rows = [FULL & ~(1 << e["hole_x"])] * n + rows[: H - n]
        # 큐/홀드 소비
        if idx >= len(queue):
            errs.append(f"{tag}: 큐 소진"); break
        cur = queue[idx]
        if pl.get("hold"):
            if hold is None:
                if idx + 1 >= len(queue):
                    errs.append(f"{tag}: 홀드 후 다음 피스 없음"); break
                hold, cur, idx = cur, queue[idx + 1], idx + 2
            else:
                hold, cur, idx = cur, hold, idx + 1
        else:
            idx += 1
        if pl["piece"] != cur:
            errs.append(f"{tag}: 사용 피스 {pl['piece']} != 큐/홀드 규칙상 {cur}")
            continue
        cells = tuple(sorted(map(tuple, pl["cells"])))
        if len(set(cells)) != 4:
            errs.append(f"{tag}: cells 4칸 아님"); continue
        if "x" in pl and fumen_cells(cur, pl["r"], pl["x"], pl["y"]) != cells:
            errs.append(f"{tag}: (x,y,r) 의 fumen 셀과 cells 불일치")
        if not _free(rows, cells):
            errs.append(f"{tag}: 범위 밖이거나 보드와 겹침"); continue
        if cells not in reachable_locks(rows, cur):
            errs.append(f"{tag}: 스폰에서 도달 불가 또는 공중 자세(더 내려갈 수 있음) {cur} {list(cells)}")
        for x, y in cells:
            rows[y] |= 1 << x
        full = [y for y in range(H) if rows[y] == FULL]
        if "lines" in pl and pl["lines"] != len(full):
            errs.append(f"{tag}: lines {pl['lines']} != 계산 {len(full)}")
        keep = [m for m in rows if m != FULL]
        rows = keep + [0] * (H - len(keep))
    return errs


def validate_replay_compare(doc, sides=("mine", "bot")):
    errs = []
    if doc.get("schema") != "replay_compare/1":
        errs.append("schema != replay_compare/1")
    for s in sides:
        errs += validate_side(doc, s)
    return errs
