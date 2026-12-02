"""루트 공정 빔서치 (결정적: 노드 수 기반 제한 + 고정 tie-break, 시간 제한은 안전장치).

모델
- 상태 포인터 q: queue[q]가 현재 피스, hold는 홀드 피스(없으면 None).
  배치 = 현재 피스(q+1) | 홀드 교환(홀드 비었으면 queue[q+1]을 배치하고 q+2, 아니면 홀드 피스를 배치하고 q+1).
- 플래너가 아는 피스는 queue[root_q .. root_q+5] (현재 + 넥스트 5)뿐이다. 그 밖은 읽지 않는다(사용자와 같은 정보).
- 평가 = 누적 이동 보상 + 말단 상태가치. 각 루트(첫 수)별 최고 노드 가치 = 루트 값.
- 강제 루트(내 실제 수)는 항상 빔에 최소 1노드 유지해 value_mine이 가지치기로 과소평가되지 않게 한다.
- 근사: 탐색 중 가비지 줄 마스크는 추적하지 않는다(garbage_cleared=0). 실제 수 적용(bot.py)은 core.apply_lock_rows로 정확히 계산한다.
"""

import time
from dataclasses import dataclass, field

from core.attack import evaluate_lock
from core.pieces import cells as piece_cells
from core.rules import Rules

from . import bits, evaluate as ev, movegen

PROFILES = {
    # width: 층당 빔 폭, depth: 수 깊이, max_nodes: 탐색당 자식 노드 상한(결정적), tier2_depth: tier2 이동 생성을 쓰는 층 수
    "fast": {"width": 16, "depth": 6, "max_nodes": 4500, "tier2_depth": 1, "time_ms": 5000},
    # 옵트인: 같은 폭/노드에 margin 가지치기만 추가(CPU 약 30% 절감, 공격 약간 낮음 -- 합성 측정, UNVERIFIED). 기본값 아님
    "fast_prune": {"width": 16, "depth": 6, "max_nodes": 4500, "tier2_depth": 1, "time_ms": 5000, "margin": 30},
    "default": {"width": 60, "depth": 6, "max_nodes": 16000, "tier2_depth": 2, "time_ms": 15000},
    "deep": {"width": 200, "depth": 6, "max_nodes": 60000, "tier2_depth": 2, "time_ms": 60000},
}
# 선택 키(없으면 기존 동작): margin(빔 최고값 대비 이만큼 낮으면 폭이 남아도 제거), xdedupe(루트 간 같은 상태 병합),
# stage2={"width","root_margin","max_nodes"}(1단계 후 한참 낮은 루트를 버리고 더 넓게 재탐색, 미완료면 1단계 결과 유지)
VISIBLE = 6  # 현재 피스 + 넥스트 5
DEAD = -1e6
MAX_ROWS = 22  # 이보다 높게 쌓이는 배치는 락아웃으로 보고 버린다


class Cancelled(Exception):
    pass


@dataclass
class Context:
    rules: Rules
    weights: dict
    profile: dict
    cancel: object = None  # threading.Event 호환(.is_set())
    cache: dict = field(default_factory=dict)
    rcache: dict = field(default_factory=dict)
    ecache: dict = field(default_factory=dict)  # 보드 -> 보드 전용 평가항(결과에 영향 없음, 속도용)
    hits: int = 0
    misses: int = 0
    nodes: int = 0
    truncated: bool = False
    fast_eval: bool = field(init=False)

    def __post_init__(self):
        self.fast_eval = ev.fast_ok(self.weights)

    def moves(self, rows, piece, tier2):
        key = (rows, piece, tier2)
        v = self.cache.get(key)
        if v is not None:
            self.hits += 1
            return v
        self.misses += 1
        v = movegen.placements(rows, piece, self.rules, mode="auto" if tier2 else "fast")
        if len(rows) > movegen.SAFE_HEIGHT and not tier2:
            v = movegen.placements(rows, piece, self.rules, mode="auto")
        v = sorted(v, key=lambda m: (m[2], m[0], m[1], m[3]))
        if len(self.cache) > 150000:
            self.cache.clear()
        self.cache[key] = v
        return v


def _reward_entry(ctx, lines, spin, piece, b2b, combo, pc):
    """이동의 보상 관련 값(캐시): (보상, b2b', combo', min(b2b',2), min(combo',3), b2b 상태항, info)."""
    le = evaluate_lock(lines, spin, piece, b2b, combo, pc, 0, ctx.rules)
    rf = ev.reward_features(lines, spin, le.attack, b2b, le.b2b, pc)
    nb = le.b2b
    lvl = nb if 0 < nb < 3 else (3 if nb >= 3 else 0)
    e = ctx.rcache[(lines, spin, piece, b2b, combo, pc)] = (
        ev.reward(rf, ctx.weights), nb, le.combo, min(nb, 2), min(le.combo, 3), lvl * ctx.weights["state"]["b2b_level"],
        (lines, le.attack, pc, rf))
    return e


def _apply(ctx, rows, piece, m, b2b, combo):
    """배치 m=(x,y,r,spin,new_rows,lines,tier) -> (new_rows, reward, b2b', combo', info)."""
    nr, lines = m[4], m[5]
    pc = lines > 0 and not nr
    e = ctx.rcache.get((lines, m[3], piece, b2b, combo, pc)) or _reward_entry(ctx, lines, m[3], piece, b2b, combo, pc)
    return nr, e[0], e[1], e[2], e[6]


def _state_value(ctx, rows, hold, queue, q, limit, b2b):
    if ctx.fast_eval:
        return ev.cached_value(ctx.ecache, ctx.weights, rows, hold, hold == "T" or "T" in queue[q:min(q + 5, limit + 1)], b2b)
    f = ev.features(rows, hold, queue[q:limit + 1], b2b, True)
    return ev.value(f, ctx.weights)


def _options(queue, q, hold, limit, allow_same=False):
    """(piece, new_hold, new_q, hold_used) 후보. 모르는 피스가 필요하면 None 반환(= 확장 불가)."""
    if q > limit:
        return None
    opts = [(queue[q], hold, q + 1, False)]
    if hold is None:
        if q + 1 <= limit:
            opts.append((queue[q + 1], queue[q], q + 2, True))
    elif hold != queue[q] or allow_same:  # 같은 피스끼리 교환은 결과가 같아 생략(내 수가 그랬다면 허용)
        opts.append((hold, queue[q], q + 1, True))
    return opts


def root_move_dict(piece, m, hold_used, info, b2b_after, combo_after):
    x, y, r, spin = m[0], m[1], m[2], m[3]
    lines, attack, pc, _rf = info
    return {"piece": piece, "x": x, "y": y, "r": r, "cells": [list(c) for c in piece_cells(piece, x, y, r)],
            "hold": hold_used, "spin": spin, "lines": lines, "attack": attack, "b2b": b2b_after,
            "combo": combo_after, "pc": pc}


def search(ctx: Context, rows, hold, b2b, combo, queue, q, force=None):
    """한 상태에서 루트별 값을 구한다.

    force: 내 실제 수 {piece, cells, hold, spin, lines?} — 루트 후보에 반드시 포함하고 빔에서 보존한다.
    반환: {"roots": [dict(move, value, idx, forced, leaf)...] (값 내림차순), "nodes", "truncated"}
    """
    prof = ctx.profile
    width, depth = prof["width"], prof["depth"]
    root_keep = max(2 * width, 48)
    limit = min(q + VISIBLE - 1, len(queue) - 1)
    rows = tuple(rows)
    deadline = time.perf_counter() + prof["time_ms"] / 1000.0
    nodes0 = ctx.nodes
    fcells = frozenset(map(tuple, force["cells"])) if force else None

    # --- 루트 층 ---
    roots = []  # dict(move, forced)
    cands = {}
    opts = _options(queue, q, hold, limit, allow_same=bool(force and force.get("hold")))
    if opts is None:
        return {"roots": [], "nodes": 0, "truncated": False}
    found_forced = False
    for piece, nh, nq, hu in opts:
        for m in ctx.moves(rows, piece, True):
            nr, rew, nb, nc, info = _apply(ctx, rows, piece, m, b2b, combo)
            if len(nr) > MAX_ROWS:
                continue
            ctx.nodes += 1
            forced = False
            if force and hu == force["hold"] and piece == force["piece"] and frozenset(piece_cells(piece, m[0], m[1], m[2])) == fcells:
                forced = True
            ridx = len(roots)
            roots.append({"move": root_move_dict(piece, m, hu, info, nb, nc), "forced": forced, "m": m, "piece": piece, "rf": info[3]})
            found_forced = found_forced or forced
            val = rew + _state_value(ctx, nr, nh, queue, nq, limit, nb)
            cands[(nr, nh, min(nb, 2), min(nc, 3), ridx)] = (val, nr, nh, nq, nb, nc, ridx, rew)
    if force and not found_forced:
        # 이동 생성이 내 수를 만들지 못함(예: 다른 경로) -> core 락 결과로 합성
        piece = force["piece"]
        for p2, nh, nq, hu in opts:
            if hu == force["hold"] and p2 == piece:
                nr, lines = bits.lock_cells(rows, [tuple(c) for c in force["cells"]])
                m = (None, None, None, force.get("spin", "none"), nr, lines, 0)
                pcf = lines > 0 and not nr
                le = evaluate_lock(lines, m[3], piece, b2b, combo, pcf, 0, ctx.rules)
                rf = ev.reward_features(lines, m[3], le.attack, b2b, le.b2b, pcf)
                rew = ev.reward(rf, ctx.weights)
                ridx = len(roots)
                md = {"piece": piece, "x": force.get("x"), "y": force.get("y"), "r": force.get("r"),
                      "cells": [list(c) for c in force["cells"]], "hold": hu, "spin": m[3], "lines": lines,
                      "attack": le.attack, "b2b": le.b2b, "combo": le.combo, "pc": pcf}
                roots.append({"move": md, "forced": True, "m": m, "piece": piece, "rf": rf})
                val = rew + _state_value(ctx, nr, nh, queue, nq, limit, le.b2b)
                cands[(nr, nh, min(le.b2b, 2), min(le.combo, 3), ridx)] = (val, nr, nh, nq, le.b2b, le.combo, ridx, rew)
                break
    forced_idx = next((i for i, r in enumerate(roots) if r["forced"]), None)

    margin = prof.get("margin")  # 빔 최고값보다 이만큼 낮은 노드는 폭이 남아도 버린다(없으면 기존 동작)
    xdedupe = prof.get("xdedupe")  # 루트가 달라도 같은 (rows,hold,b2b) 상태는 최고값 하나만 유지(강제 루트 제외)

    def select(cd, keep):
        items = sorted(cd.values(), key=lambda t: (-t[0], t[6], t[2] or "", t[1]))
        if xdedupe:
            seen, uniq = set(), []
            for t in items:
                k = (t[1], t[2], min(t[4], 2))
                if k in seen and t[6] != forced_idx:
                    continue
                seen.add(k)
                uniq.append(t)
            items = uniq
        n = min(keep, len(items))
        if margin is not None and items:
            n = max(1, sum(1 for t in items[:n] if t[0] >= items[0][0] - margin))
        beam = items[:n]
        if forced_idx is not None and not any(t[6] == forced_idx for t in beam):
            for t in items[n:]:
                if t[6] == forced_idx:
                    beam.append(t)
                    break
        return beam

    fast = ctx.fast_eval
    weights, ecache, rget = ctx.weights, ctx.ecache, ctx.rcache.get
    eget = ecache.get
    st, tfac = weights["state"], weights["t_avail_factor"]
    tav_q = [("T" in queue[i:min(i + 5, limit + 1)]) for i in range(limit + 3)]

    def run(beam, width, node_limit):
        """beam을 depth까지 한 층씩 확장. (최종 빔, 끝까지 완료했는지). 미완료여도 마지막으로 완료한 층의 빔을 돌려준다."""
        final = beam
        for ply in range(1, depth):
            if ctx.cancel is not None and ctx.cancel.is_set():
                raise Cancelled()
            if ctx.nodes >= node_limit:
                return final, False
            if time.perf_counter() > deadline:
                ctx.truncated = True
                return final, False
            tier2 = ply < prof["tier2_depth"]
            cd = {}
            n_new = 0
            for val0, brows, bh, bq, bb, bc, ridx, cum in beam:
                o = _options(queue, bq, bh, limit)
                if o is None:  # 모르는 피스: 더 확장하지 못하므로 그대로 이월
                    k = (brows, bh, min(bb, 2), min(bc, 3), ridx)
                    if k not in cd or cd[k][0] < val0:
                        cd[k] = (val0, brows, bh, bq, bb, bc, ridx, cum)
                    continue
                for piece, nh, nq, hu in o:
                    if fast:  # 말단 가치의 보드 무관 항(홀드/T 보유)은 옵션당 한 번만 계산
                        fac = 1.0 if (nh == "T" or tav_q[nq]) else tfac
                        hT = (1 if nh == "T" else 0) * st["hold_t"]
                        hI = (1 if nh == "I" else 0) * st["hold_i"]
                    for m in ctx.moves(brows, piece, tier2):
                        nr = m[4]
                        if len(nr) > MAX_ROWS:
                            continue
                        lines = m[5]
                        e = rget((lines, m[3], piece, bb, bc, lines > 0 and not nr)) or _reward_entry(ctx, lines, m[3], piece, bb, bc, lines > 0 and not nr)
                        n_new += 1
                        cum2 = cum + e[0]
                        k = (nr, nh, e[3], e[4], ridx)
                        if fast:
                            p = eget(nr)
                            if p is None:
                                p = ev.row_terms(ecache, weights, nr)
                            sv = p[0]
                            sv += p[1] * fac
                            sv += p[2] * fac
                            sv += hT
                            sv += hI
                            sv += e[5]
                        else:
                            sv = _state_value(ctx, nr, nh, queue, nq, limit, e[1])
                        val = cum2 + sv
                        old = cd.get(k)
                        if old is None or old[0] < val:
                            cd[k] = (val, nr, nh, nq, e[1], e[2], ridx, cum2)
            ctx.nodes += n_new
            if not cd:
                return final, True
            beam = select(cd, width)
            final = beam
        return final, True

    beam = select(cands, root_keep)
    final, done1 = run(beam, width, nodes0 + prof["max_nodes"])
    # 반복 심화(폭): 1단계 결과로 한참 낮은 루트를 버리고 남은 루트만 더 넓게 재탐색. 2단계가 끝까지 못 가면 1단계 결과 유지.
    st2 = prof.get("stage2")
    if st2 and final and done1:
        v1 = {}
        for n in final:
            if n[6] not in v1 or v1[n[6]] < n[0]:
                v1[n[6]] = n[0]
        cut = max(v1.values()) - st2["root_margin"]
        alive = {r for r, v in v1.items() if v >= cut}
        if forced_idx is not None:
            alive.add(forced_idx)
        cd2 = {k: v for k, v in cands.items() if v[6] in alive}
        beam2 = select(cd2, st2.get("root_keep", root_keep))
        final2, ok2 = run(beam2, st2["width"], ctx.nodes + st2["max_nodes"])
        if ok2:
            final = final + final2  # 아래 루트별 최고값 병합이 둘 중 높은 값을 고른다(둘 다 실제 도달 가능한 값)

    best = {}
    for n in final:
        if n[6] not in best or best[n[6]][0] < n[0]:
            best[n[6]] = n
    out = []
    for ridx, n in best.items():
        r = roots[ridx]
        out.append({"idx": ridx, "move": r["move"], "value": n[0], "forced": r["forced"],
                    "leaf": {"rows": n[1], "hold": n[2], "q": n[3], "b2b": n[4], "combo": n[5]}, "m": r["m"], "rf": r["rf"]})
    out.sort(key=lambda d: (-d["value"], d["idx"]))
    if forced_idx is not None and forced_idx not in best:
        r = roots[forced_idx]
        out.append({"idx": forced_idx, "move": r["move"], "value": DEAD, "forced": True, "leaf": None, "m": r["m"], "rf": r["rf"]})
    return {"roots": out, "nodes": ctx.nodes - nodes0, "truncated": ctx.truncated}
