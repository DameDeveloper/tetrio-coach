"""빌드 경로 탐색: fumen(색별 도해) 목표 -> 피스 배치 분해 -> 배치 순서 DAG -> 큐+홀드에서의 구체 경로.

가정(한계)
- 목표는 fumen 한 페이지의 색칠 필드(`colorize`)다. 색 I/L/O/Z/T/J/S가 그 피스의 칸이고 X는 이미 있는 칸(가비지/기존 스택)이다.
  같은 색 칸을 그 피스 모양으로 정확 피복(exact cover)한다. 분해가 여러 개면 모두 변형(variant)으로 취급하고, 너무 많으면 unsupported.
- 목표 안의 줄은 도중에 지워지지 않는다고 본다(중간 라인 클리어로 지형이 바뀌는 빌드는 caveat `full_rows`로 표시).
- 배치는 core.movegen.reachable(순간 이동/소프트드롭 모델)로 도달 가능해야 한다. needs: "drop"(하드드롭), "adv"(터크/스핀/소프트드롭 필요).
"""

from core import fumen as _fumen
from core.movegen import find_path, reachable
from core.pieces import PIECES, SHAPES, cells as piece_cells
from core.rules import Rules

from . import bits, movegen

MAX_PIECES = 10
MAX_VARIANTS = 64
MIRROR_PIECE = {"S": "Z", "Z": "S", "L": "J", "J": "L", "I": "I", "O": "O", "T": "T"}


class Unsupported(Exception):
    pass


def load_page(fumen_str: str, page: int = 0):
    """-> (gray_rows: list[int], colored: {piece: set((x,y))}, info)"""
    try:
        pages = _fumen.decode(fumen_str)
    except Exception as e:  # 잘린/깨진 fumen
        raise Unsupported(f"fumen decode failed: {type(e).__name__}: {e}")
    if not 0 <= page < len(pages):
        raise Unsupported(f"page {page} out of range (0..{len(pages) - 1})")
    pg = pages[page]
    colors = pg["colors"]
    if colors is None:
        raise Unsupported("page has no field (continues previous)")
    colored: dict = {}
    gray = []
    for y, row in enumerate(colors):
        m = 0
        for x, ch in enumerate(row):
            if ch == "X":
                m |= 1 << x
            elif ch in PIECES:
                colored.setdefault(ch, set()).add((x, y))
        gray.append(m)
    while gray and gray[-1] == 0:
        gray.pop()
    if not colored:
        raise Unsupported("no piece-colored cells (not a colorized diagram)")
    return gray, colored, {"op": pg["op"], "comment": pg["comment"], "pages": len(pages)}


def _candidates(piece, cellset):
    seen, out = set(), []
    for r in range(4):
        for (cx, cy) in sorted(cellset):
            for dx, dy in SHAPES[piece][r]:
                x, y = cx - dx, cy - dy
                cs = frozenset(piece_cells(piece, x, y, r))
                if cs <= cellset and cs not in seen:
                    seen.add(cs)
                    out.append((x, y, r, cs))
    return out


def decompose_color(piece, cellset):
    """한 색의 칸 집합을 piece 모양들로 정확 피복하는 모든 방법. -> list[list[(x,y,r,cells)]]"""
    if len(cellset) % 4:
        raise Unsupported(f"color {piece}: {len(cellset)} cells is not a multiple of 4")
    cands = _candidates(piece, set(cellset))
    res = []

    def rec(unc, chosen):
        if len(res) > MAX_VARIANTS:
            return
        if not unc:
            res.append(list(chosen))
            return
        c0 = min(unc, key=lambda c: (c[1], c[0]))
        for x, y, r, cs in cands:
            if c0 in cs and cs <= unc:
                chosen.append((x, y, r, cs))
                rec(unc - cs, chosen)
                chosen.pop()

    rec(frozenset(cellset), [])
    if len(res) > MAX_VARIANTS:  # rec가 중단된 상태 = 변형이 잘렸으므로 일부만 쓰지 않고 지원 불가 처리
        raise Unsupported(f"color {piece}: more than {MAX_VARIANTS} decompositions (ambiguous diagram)")
    if not res:
        raise Unsupported(f"color {piece}: no exact cover by {piece} pieces")
    # 같은 배치 집합(순서만 다른) 중복 제거
    uniq = {frozenset(c[3] for c in sol): sol for sol in res}
    return list(uniq.values())


def variants(colored):
    """모든 색 분해의 곱 -> list[list[placement dict]]"""
    per = []
    k = 0
    for piece in sorted(colored):
        d = decompose_color(piece, colored[piece])
        per.append((piece, d))
        k += len(colored[piece]) // 4
    if k > MAX_PIECES:
        raise Unsupported(f"{k} pieces > {MAX_PIECES}")
    out = [[]]
    for piece, d in per:
        nxt = []
        for base in out:
            for sol in d:
                nxt.append(base + [{"piece": piece, "x": x, "y": y, "r": r, "cells": cs} for x, y, r, cs in sol])
                if len(nxt) > MAX_VARIANTS:
                    raise Unsupported("too many decompositions (ambiguous diagram)")
        out = nxt
    return out


def mirror_page(gray, colored):
    g = []
    for m in gray:
        n = 0
        for x in range(10):
            if (m >> x) & 1:
                n |= 1 << (9 - x)
        g.append(n)
    c = {MIRROR_PIECE[p]: {(9 - x, y) for x, y in cs} for p, cs in colored.items()}
    return g, c


class Target:
    """한 분해(variant)의 배치 순서 DAG. edges[S] = [(j, needs)], S는 배치된 집합 비트마스크."""

    def __init__(self, gray, placements, rules=None, name=""):
        self.name = name
        self.gray = list(gray)
        self.pl = placements
        self.k = len(placements)
        self.rules = rules or Rules()
        self.full = (1 << self.k) - 1
        self._reach_cache = {}
        self.edges = {}
        self.full_rows = 0
        self._build()

    def _rows(self, S):
        n = max([len(self.gray)] + [max(y for _, y in p["cells"]) + 1 for p in self.pl])
        rows = list(self.gray) + [0] * (n - len(self.gray))
        for j, p in enumerate(self.pl):
            if (S >> j) & 1:
                for x, y in p["cells"]:
                    rows[y] |= 1 << x
        while rows and rows[-1] == 0:
            rows.pop()
        return tuple(rows)

    def _reach(self, rows, piece):
        """-> (drop_cellsets, all_cellsets) 도달 가능한 최종 칸 집합"""
        key = (rows, piece)
        v = self._reach_cache.get(key)
        if v is None:
            drop = {frozenset(piece_cells(piece, x, y, r)) for x, y, r, _, _ in bits.drop_placements(rows, piece)}
            if movegen.needs_tier2(rows):
                allc = {frozenset(piece_cells(piece, m.x, m.y, m.r)) for m in reachable(rows, piece, self.rules, dedupe_cells=True)}
                allc |= drop
            else:
                allc = drop
            v = (drop, allc)
            self._reach_cache[key] = v
        return v

    def _build(self):
        todo, seen = [0], {0}
        while todo:
            S = todo.pop()
            rows = self._rows(S)
            es = []
            for j, p in enumerate(self.pl):
                if (S >> j) & 1:
                    continue
                cs = frozenset(p["cells"])
                if any(c[1] < len(rows) and (rows[c[1]] >> c[0]) & 1 for c in cs):
                    continue
                drop, allc = self._reach(rows, p["piece"])
                if cs in drop:
                    es.append((j, "drop"))
                elif cs in allc:
                    es.append((j, "adv"))
                else:
                    continue
                T = S | (1 << j)
                if T not in seen:
                    seen.add(T)
                    todo.append(T)
            self.edges[S] = es
        rows = self._rows(self.full)
        self.full_rows = sum(1 for r in rows if r == bits.FULL)

    def reachable_full(self):
        return self.full in self.edges or self.k == 0 or any(self.full in (S | (1 << j) for j, _ in es) for S, es in self.edges.items())


def build_targets(fumen_str, page=0, rules=None, mirror=True):
    """-> dict(standard=[Target...], mirror=[Target...], info) ; 지원 불가면 Unsupported."""
    gray, colored, info = load_page(fumen_str, page)
    out = {"standard": [], "mirror": [], "info": info}
    for tag, (g, c) in (("standard", (gray, colored)), ("mirror", mirror_page(gray, colored) if mirror else None)):
        if c is None:
            continue
        for vi, pls in enumerate(variants(c)):
            out[tag].append(Target(g, pls, rules, f"{tag}{vi}"))
    k = {t.k for t in out["standard"] + out["mirror"]}
    out["k"] = k.pop() if len(k) == 1 else None
    out["pieces"] = {p: len(cs) // 4 for p, cs in colored.items()}
    out["full_rows"] = max((t.full_rows for t in out["standard"]), default=0)
    return out


# ---- 큐 + 홀드에서 구체 경로 ----

def find_build_path(targets, queue, rules=None, hold=True, mode="reach", max_queue=None):
    """targets: Target 목록(표준+거울 합집합). queue 앞에서부터 홀드 1개로 완성하는 경로를 찾는다.

    -> None 또는 {"variant": name, "steps": [{action: place|hold, piece, hold(bool), cells, x,y,r, needs, inputs?}]}
    """
    rules = rules or Rules()
    k = targets[0].k
    n = min(len(queue), max_queue or (k + 1))
    start = {(vi, 0, ""): None for vi in range(len(targets))}
    layers = [start]
    for qi in range(n):
        p = queue[qi]
        nxt = {}
        for (vi, S, h) in layers[-1]:
            t = targets[vi]
            es = [(j, nd) for j, nd in t.edges.get(S, []) if mode == "reach" or nd == "drop"]
            for j, nd in es:
                if t.pl[j]["piece"] == p:
                    nxt.setdefault((vi, S | (1 << j), h), ((vi, S, h), ("place", j, nd, False)))
            if hold:
                if h == "":
                    nxt.setdefault((vi, S, p), ((vi, S, h), ("hold", None, None, False)))
                elif h != p:
                    for j, nd in es:
                        if t.pl[j]["piece"] == h:
                            nxt.setdefault((vi, S | (1 << j), p), ((vi, S, h), ("place", j, nd, True)))
        layers.append(nxt)
        done = next((s for s in sorted(nxt) if s[1] == targets[s[0]].full), None)
        if done:
            steps = []
            s = done
            for li in range(len(layers) - 1, 0, -1):
                prev, act = layers[li][s]
                steps.append((li - 1, prev, act))
                s = prev
            steps.reverse()
            out, held = [], ""
            t = targets[done[0]]
            S = 0
            for qi2, prev, (kind, j, nd, hflag) in steps:
                piece = queue[qi2]
                if kind == "hold":
                    out.append({"action": "hold", "piece": piece, "queue_index": qi2})
                    continue
                pl = t.pl[j]
                rows = t._rows(S)
                d = {"action": "place", "piece": pl["piece"], "hold": hflag, "queue_index": qi2, "x": pl["x"], "y": pl["y"], "r": pl["r"],
                     "cells": [list(c) for c in sorted(pl["cells"])], "needs": nd}
                mv = [m for m in reachable(rows, pl["piece"], rules, dedupe_cells=True) if frozenset(piece_cells(pl["piece"], m.x, m.y, m.r)) == pl["cells"]]
                if mv:
                    mv.sort(key=lambda m: (m.spin != "none", m.r))
                    d["spin"] = mv[0].spin
                    d["inputs"] = find_path(rows, pl["piece"], mv[0], rules)
                    d["needs"] = nd if mv[0].spin == "none" else "spin"
                out.append(d)
                S |= 1 << j
            return {"variant": t.name, "steps": out}
    return None
