"""연습 화면 독립 모델 (core/ 미사용). 입력: JSON [{piece, rot, dx}] (피스별 CW 횟수와 좌우 탭 이동량) -> 매 락 후 보드 rows(40) + gridHash.
규약: 박스 원점 (3, 19)(O 는 x=4)에서 시작, CW rot 번 회전(열린 공간이라 킥 없음) 후 dx 만큼 한 칸씩 이동(막히면 정지), 하드 드롭, 가득 찬 행 제거.
gridHash = 행 0..39 각 16비트 little-endian 2바이트 FNV-1a 32bit (webui testmode 계약)."""
import json
import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")
from ref_hash import hash_rows, W, H, FULL  # noqa: E402

BOX = {"I": 4, "O": 2, "T": 3, "S": 3, "Z": 3, "L": 3, "J": 3}
SPAWN = {"I": [(0, 2), (1, 2), (2, 2), (3, 2)], "O": [(0, 0), (1, 0), (0, 1), (1, 1)], "T": [(0, 1), (1, 1), (2, 1), (1, 2)],
         "S": [(0, 1), (1, 1), (1, 2), (2, 2)], "Z": [(0, 2), (1, 2), (1, 1), (2, 1)], "L": [(0, 1), (1, 1), (2, 1), (2, 2)],
         "J": [(0, 1), (1, 1), (2, 1), (0, 2)]}


def cells(p, r, ox, oy):
    n, cs = BOX[p], SPAWN[p]
    for _ in range(r):
        cs = [(y, n - 1 - x) for x, y in cs]
    return [(ox + x, oy + y) for x, y in cs]


def free(rows, cs):
    return all(0 <= x < W and 0 <= y < H and not rows[y] >> x & 1 for x, y in cs)


def run(cmds):
    rows = [0] * H
    out = []
    for c in cmds:
        p, r = c["piece"], c["rot"] % 4
        ox, oy = (4 if p == "O" else 3), 19
        assert free(rows, cells(p, r, ox, oy)), "스폰 불가(모델 가정 위반)"
        d = 1 if c["dx"] > 0 else -1
        for _ in range(abs(c["dx"])):
            if free(rows, cells(p, r, ox + d, oy)):
                ox += d
        while free(rows, cells(p, r, ox, oy - 1)):
            oy -= 1
        for x, y in cells(p, r, ox, oy):
            rows[y] |= 1 << x
        keep = [m for m in rows if m != FULL]
        rows = keep + [0] * (H - len(keep))
        out.append({"rows": list(rows), "hash": hash_rows(rows)})
    return out


def _score(rows):
    hs = [next((y + 1 for y in range(H - 1, -1, -1) if rows[y] >> x & 1), 0) for x in range(W)]
    holes = sum(1 for x in range(W) for y in range(hs[x] - 1) if not rows[y] >> x & 1)
    bump = sum(abs(hs[i] - hs[i + 1]) for i in range(W - 1))
    return sum(hs) + 6 * holes + bump + 2 * max(hs)


def plan(history, piece):
    """모델 자신의 보드로 다음 수를 고르는 단순 휴리스틱(높이+구멍+요철). 페이지와 무관하므로 독립적이다."""
    rows = run(history)[-1]["rows"] if history else [0] * H
    best = None
    for rot in range(4):
        for dx in range(-5, 6):
            try:
                res = run(history + [{"piece": piece, "rot": rot, "dx": dx}])[-1]["rows"]
            except AssertionError:
                continue
            # dx 가 벽에서 잘려 같은 결과가 되는 중복은 첫 번째(|dx| 작은 쪽)만 의미 있음
            sc = _score(res)
            if best is None or sc < best[0] or (sc == best[0] and abs(dx) < abs(best[1]["dx"])):
                best = (sc, {"piece": piece, "rot": rot, "dx": dx})
    return best[1]


if __name__ == "__main__":
    arg = json.load(sys.stdin)
    print(json.dumps(plan(arg["history"], arg["piece"]) if isinstance(arg, dict) else run(arg)))
