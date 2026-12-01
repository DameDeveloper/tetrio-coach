"""fumen v115 codec (derived from the fumen v115 format as implemented in tetris-fumen (MIT, (c) 2019 knewjade); also used as differential oracle).

Page dict: {"colors": [10-char str per row, bottom-first, chars '_' IOTSZLJ X] | None (None = continue previous field),
            "under": 10-char garbage row below y=0 | None, "op": {"piece","x","y","r"} | None, "comment": str|None,
            "flags": {"lock","mirror","colorize","rise"}}
`colors` is the field *before* the page's op is applied. Coordinates are y-up / r 0..3 / fumen pivot (same as core).
"""
from __future__ import annotations

import re

from .pieces import PIECES, cells

_TABLE = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_COMMENT = ' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~'
_NUM = {"_": 0, "I": 1, "L": 2, "O": 3, "Z": 4, "T": 5, "J": 6, "S": 7, "X": 8}
_CHR = {v: k for k, v in _NUM.items()}
_ROT_ENC = {0: 2, 1: 1, 2: 0, 3: 3}
_ROT_DEC = {v: k for k, v in _ROT_ENC.items()}
W, TOP = 10, 23  # field rows y=0..22 plus one garbage row at y=-1
NB = (TOP + 1) * W
# (piece, r) -> (dx, dy) applied when *encoding* the position (negated when decoding)
_POS_ADJ = {("O", 3): (-1, 1), ("O", 2): (-1, 0), ("O", 0): (0, 1), ("I", 2): (-1, 0), ("I", 3): (0, 1),
            ("S", 0): (0, 1), ("S", 1): (1, 0), ("Z", 0): (0, 1), ("Z", 3): (-1, 0)}

_ESC_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789@*_+-./")


def _escape(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        if ch in _ESC_OK: out.append(ch)
        elif o < 256: out.append("%%%02X" % o)
        else: out.append("%%u%04X" % o)
    return "".join(out)


def _unescape(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        if s[i] == "%":
            if s[i + 1:i + 2] == "u" and len(s) >= i + 6:
                try:
                    out.append(chr(int(s[i + 2:i + 6], 16))); i += 6; continue
                except ValueError:
                    pass
            try:
                out.append(chr(int(s[i + 1:i + 3], 16))); i += 3; continue
            except ValueError:
                pass
        out.append(s[i]); i += 1
    return "".join(out)


class _Buf:
    def __init__(self, data=""):
        self.v = [_TABLE.index(c) for c in data]

    def poll(self, n):
        val = 0
        for k in range(n):
            if not self.v:
                raise ValueError("Unexpected fumen")
            val += self.v.pop(0) * 64 ** k
        return val


def _push(out: list, value: int, n: int = 1):
    for _ in range(n):
        out.append(value % 64); value //= 64


def _empty_field():
    return [[0] * W for _ in range(TOP)], [0] * W  # rows bottom-first (y=0..22), garbage row


def _copy(f):
    return [r[:] for r in f[0]], f[1][:]


def _fill(field, piece, x, y, r):
    for cx, cy in cells(piece, x, y, r):
        if 0 <= cx < W and 0 <= cy < TOP:
            field[0][cy][cx] = _NUM[piece]


def _clear(field):
    rows = [r for r in field[0] if not all(r)]
    field[0][:] = rows + [[0] * W for _ in range(TOP - len(rows))]


def _to_colors(field):
    rows = ["".join(_CHR[v] for v in r) for r in field[0]]
    while rows and rows[-1] == "_" * W:
        rows.pop()
    return rows, "".join(_CHR[v] for v in field[1])


def _from_colors(colors, under):
    rows = [[_NUM[c] for c in s.ljust(W, "_")[:W]] for s in colors] + [[0] * W for _ in range(TOP - len(colors))]
    return rows[:TOP], [_NUM[c] for c in (under or "_" * W).ljust(W, "_")[:W]]


def decode(fumen: str) -> list[dict]:
    s = fumen.split("&")[0]
    m = re.search(r"[vmd]115@", s)
    if not m:
        raise ValueError("v110 fumen is not supported" if re.search(r"[vmd]110@", s) else "Unsupported fumen version")
    buf = _Buf("".join(ch for ch in s[m.end():] if ch not in "? \t\r\n"))
    pages, field, repeat, last_comment = [], _empty_field(), -1, ""
    idx = 0
    while buf.v:
        cur = _copy(field)
        changed = True
        if repeat > 0:
            changed = False
            repeat -= 1
        else:
            n = 0
            changed = True
            while n < NB:
                d = buf.poll(2)
                diff, cnt = d // NB, d % NB
                if diff == 8 and cnt == NB - 1:
                    changed = False
                for _ in range(cnt + 1):
                    y = TOP - n // W - 1
                    x = n % W
                    if y >= 0: cur[0][y][x] += diff - 8
                    else: cur[1][x] += diff - 8
                    n += 1
            if not changed:
                repeat = buf.poll(1)
        a = buf.poll(3)
        ptype = a % 8; a //= 8
        rot = _ROT_DEC[a % 4]; a //= 4
        coord = a % NB; a //= NB
        rise, mirror, color, has_comment, lock = a % 2, (a // 2) % 2, (a // 4) % 2, (a // 8) % 2, 1 - (a // 16) % 2
        piece = _CHR[ptype]
        op = None
        if ptype != 0 and ptype != 8:
            x, y = coord % W, TOP - coord // W - 1
            ax, ay = _POS_ADJ.get((piece, rot), (0, 0))
            op = {"piece": piece, "x": x - ax, "y": y - ay, "r": rot}
        if has_comment:
            ln = buf.poll(2)
            txt = ""
            for _ in range((ln + 3) // 4):
                v = buf.poll(5)
                for _ in range(4):
                    txt += _COMMENT[v % 96] if v % 96 < len(_COMMENT) else "?"
                    v //= 96
            last_comment = _unescape(txt[:ln])
        colors, under = _to_colors(cur)
        pages.append({"colors": colors, "under": under, "op": op, "comment": last_comment,
                      "flags": {"lock": bool(lock), "mirror": bool(mirror), "colorize": bool(color), "rise": bool(rise)}})
        if lock:
            if op: _fill(cur, op["piece"], op["x"], op["y"], op["r"])
            _clear(cur)
            if rise:
                cur = ([cur[1][:]] + cur[0])[:TOP], [0] * W
            if mirror:
                cur = [r[::-1] for r in cur[0]], cur[1]  # garbage row is not mirrored (matches tetris-fumen)
        field = cur
        idx += 1
    return pages


def _encode_field(prev, cur):
    def diff(i):
        y = TOP - i // W - 1
        x = i % W
        a = cur[0][y][x] if y >= 0 else cur[1][x]
        b = prev[0][y][x] if y >= 0 else prev[1][x]
        return a - b + 8
    out, pd, cnt = [], diff(0), -1
    for i in range(NB):
        d = diff(i)
        if d != pd:
            _push(out, pd * NB + cnt, 2); cnt = 0; pd = d
        else:
            cnt += 1
    _push(out, pd * NB + cnt, 2)
    return not (pd == 8 and cnt == NB - 1), out


def encode(pages: list[dict]) -> str:
    buf: list[int] = []
    last_rep = -1
    prev = _empty_field()
    prev_comment: str | None = ""
    for i, pg in enumerate(pages):
        flags = {"lock": True, "colorize": i == 0, "mirror": False, "rise": False}
        flags.update(pg.get("flags") or {})
        cur = _from_colors(pg["colors"], pg.get("under")) if pg.get("colors") is not None else _copy(prev)
        changed, vals = _encode_field(prev, cur)
        if changed:
            buf += vals; last_rep = -1
        elif last_rep < 0 or buf[last_rep] == 63:
            buf += vals; buf.append(0); last_rep = len(buf) - 1
        else:
            buf[last_rep] += 1
        op = pg.get("op")
        cm = pg.get("comment")
        cc = cm if (cm is not None and (i != 0 or cm != "")) else None
        nxt = None
        if cc is not None and prev_comment != cc:
            nxt = cc; prev_comment = cc
        elif cm is None:
            prev_comment = None
        if op:
            piece, x, y, r = op["piece"], op["x"], op["y"], op["r"]
            ax, ay = _POS_ADJ.get((piece, r), (0, 0))
            x, y, rot, ptype = x + ax, y + ay, _ROT_ENC[r], _NUM[piece]
        else:
            x, y, rot, ptype = 0, 22, 0, 0
        v = int(not flags["lock"])
        for b in (nxt is not None, flags["colorize"], flags["mirror"], flags["rise"]):
            v = v * 2 + int(bool(b))
        v = ((v * NB + (TOP - y - 1) * W + x) * 4 + rot) * 8 + ptype
        _push(buf, v, 3)
        if nxt is not None:
            esc = _escape(nxt)
            ln = min(len(esc), 4095)
            _push(buf, ln, 2)
            for k in range(0, ln, 4):
                val = 0
                for c in range(4):
                    if k + c >= ln: break
                    val += _COMMENT.index(esc[k + c]) * 96 ** c
                _push(buf, val, 5)
        if flags["lock"]:
            if op: _fill(cur, op["piece"], op["x"], op["y"], op["r"])
            _clear(cur)
            if flags["rise"]:
                cur = ([cur[1][:]] + cur[0])[:TOP], [0] * W
            if flags["mirror"]:
                cur = [r[::-1] for r in cur[0]], cur[1]  # garbage row is not mirrored (matches tetris-fumen)
        prev = cur
    data = "".join(_TABLE[b] for b in buf)
    if len(data) >= 41:
        head, tail = data[:42], data[42:]
        data = "?".join([head] + [tail[k:k + 47] for k in range(0, len(tail), 47)])
    return "v115@" + data
