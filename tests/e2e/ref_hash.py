"""replay_compare 문서의 mine/bot 배치(cells)로 위치별 보드를 독립 계산한다 (core/ 를 import 하지 않음).

보드 모델: 행 마스크(bit x = 열 x, rows[0]=바닥) 40행. 배치 셀을 채우고 가득 찬 행 제거. garbage_events 는
piece_index = k 인 이벤트는 0-based k번째 락 직후 도착(docs/SCHEMA.md): 위치 k+1 상태에 포함. 모든 행을 n칸 올리고 아래 n행을 hole_x 만 빈 행으로 채움.
gridHash = 행 0..39 각각 16비트 little-endian 2바이트를 이어 FNV-1a 32bit(8자리 hex) — webui testmode 계약.
출력: {"mine":[{"rows":[...],"hash":".."}...], "bot":[...]}  (위치 0..len)
"""
import json
import sys

W, H = 10, 40
FULL = (1 << W) - 1


def fnv1a(bs):
    h = 0x811C9DC5
    for b in bs:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def hash_rows(rows):
    bs = []
    for y in range(H):
        m = rows[y] if y < len(rows) else 0
        bs += [m & 255, (m >> 8) & 255]
    return fnv1a(bs)


def boards(doc, side):
    ev = {}
    for e in doc.get("garbage_events", []):
        ev.setdefault(e["piece_index"], []).append(e)
    rows = [0] * H
    pls = doc[side]
    out = [{"rows": list(rows), "hash": hash_rows(rows)}]
    for p in range(len(pls)):
        for x, y in pls[p]["cells"]:
            assert 0 <= x < W and 0 <= y < H and not rows[y] >> x & 1, (side, p, x, y)  # 겹침/범위 위반은 즉시 실패
            rows[y] |= 1 << x
        keep = [m for m in rows if m != FULL]
        rows = keep + [0] * (H - len(keep))
        for e in ev.get(p, []):  # 락 직후 도착
            n = min(e["lines"], H)
            rows = [FULL & ~(1 << e["hole_x"])] * n + rows[: H - n]
        out.append({"rows": list(rows), "hash": hash_rows(rows)})
    return out


if __name__ == "__main__":
    doc = json.load(open(sys.argv[1], encoding="utf-8"))
    print(json.dumps({s: boards(doc, s) for s in ("mine", "bot")}))
