"""개선 플레이 봇: (A) 고스트런(같은 큐, 가비지 piece_index 주입 근사), (B) 내 상태 기준 힌트.

가비지 근사: garbage_events.piece_index = k 는 k번째 피스 락 직후 올라온 가비지이므로, 봇에게는 (k+1)번째 피스 배치 전에
같은 줄 수·구멍 열로 주입한다. 상대 공격 타이밍·캔슬은 재현하지 않는다(bot_policy에 명시).
"""

from core.board import Board, add_garbage_rows
from core.pieces import cells as piece_cells
from core.state import apply_lock_rows

from . import beam, evaluate as ev

STAGE_BOT = "bot"
STAGE_HINT = "hints"


def _clean_features(f: dict) -> dict:
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in f.items() if not k.startswith("_") and v}


def eval_state(ctx, rows, hold, nxt, b2b):
    f = ev.features(rows, hold, nxt, b2b)
    return {"value": round(ev.value(f, ctx.weights), 3), "features": _clean_features(f)}


def placement_from_lock(piece, pose, hold_used, lr, rows_after, garbage_in=0):
    b = Board(rows_after)
    return {"piece": piece, "x": pose[0], "y": pose[1], "r": pose[2], "cells": [list(c) for c in lr.cells],
            "hold": hold_used, "spin": lr.spin, "lines": lr.lines, "attack": lr.attack, "sent": lr.attack,
            "b2b": lr.b2b, "combo": lr.combo, "pc": lr.pc, "heights": b.column_heights(), "holes": b.holes(),
            "garbage_in": garbage_in}


def ghost_run(ctx, queue, garbage_events, n_pieces, progress=None):
    """(A) 같은 큐를 빈 보드에서 봇이 플레이. -> (placements, evals, info)"""
    by_idx = {}
    for g in garbage_events or []:
        by_idx.setdefault(g["piece_index"], []).append(g)
    rows, garb, hold, b2b, combo, q = (), [], None, -1, -1, 0
    out, evals = [], []
    dead_at = None
    for i in range(n_pieces):
        if ctx.cancel is not None and ctx.cancel.is_set():
            raise beam.Cancelled()
        if progress:
            progress(i / max(n_pieces, 1), STAGE_BOT)
        res = beam.search(ctx, rows, hold, b2b, combo, queue, q)
        if not res["roots"]:
            dead_at = i
            break
        best = res["roots"][0]
        mv = best["move"]
        piece, pose, hu = mv["piece"], (mv["x"], mv["y"], mv["r"]), mv["hold"]
        rows2, garb2, lr = apply_lock_rows(rows, garb, piece, pose, mv["spin"], b2b, combo, ctx.rules)
        nh, nq = hold, q + 1
        if hu:
            if hold is None:
                nh, nq = queue[q], q + 2
            else:
                nh, nq = queue[q], q + 1
        rows, garb, hold, q, b2b, combo = tuple(rows2), garb2, nh, nq, lr.b2b, lr.combo
        gin = 0
        topped = False
        for g in by_idx.get(i, []):  # k번째 락 직후 도착한 가비지 -> k+1번째 배치 전 보드에 이미 반영
            rows, garb, top = add_garbage_rows(rows, garb, g["lines"], g["hole_x"])
            rows = tuple(rows)
            gin += g["lines"]
            topped = topped or top
        out.append(placement_from_lock(piece, pose, hu, lr, rows, gin))
        evals.append(eval_state(ctx, rows, hold, queue[q:q + 5], b2b))
        if topped:
            dead_at = i + 1
            break
    info = {"dead_at": dead_at, "pieces": len(out)}
    return out, evals, info


def hints(ctx, rec, progress=None):
    """(B) 내 상태 기준 힌트. -> (public list, internal list). 내 수를 항상 루트에 포함해 value_mine을 정확히 구한다."""
    pls = rec.placements
    queue = rec.queue
    pub, internal = [], []
    q = 0
    warnings = []
    for i, pl in enumerate(pls):
        if ctx.cancel is not None and ctx.cancel.is_set():
            raise beam.Cancelled()
        if progress:
            progress(i / max(len(pls), 1), STAGE_HINT)
        rows = tuple(pls[i - 1]["rows_after"]) if i > 0 else ()
        hold = pls[i - 1]["hold_piece"] if i > 0 else None
        hold = hold if hold else None
        b2b = pls[i - 1]["b2b"] if i > 0 else -1
        combo = pls[i - 1]["combo"] if i > 0 else -1
        # 내 수가 소비한 큐 위치 (홀드 플래그에서 재구성; hold_piece/next는 교차검증용)
        expect = pl["piece"]
        if pl["hold"]:
            placed = queue[q + 1] if hold is None else hold
        else:
            placed = queue[q]
        if placed != expect:
            warnings.append(f"index {i}: queue/hold reconstruction mismatch ({placed} != {expect}); hints stopped")
            break
        force = {"piece": expect, "cells": pl["cells"], "hold": bool(pl["hold"]), "spin": pl["spin"],
                 "x": pl["x"], "y": pl["y"], "r": pl["r"]}
        res = beam.search(ctx, rows, hold, b2b, combo, queue, q, force=force)
        nq = q + (2 if (pl["hold"] and hold is None) else 1)
        q = nq
        roots = res["roots"]
        if not roots:
            warnings.append(f"index {i}: no legal moves found")
            continue
        best = roots[0]
        mine = next((r for r in roots if r["forced"]), None)
        alts = [r for r in roots if not r["forced"]][:3]
        v_best = best["value"]
        v_mine = mine["value"] if mine else None
        pub.append({"index": i, "placement": best["move"], "value_best": round(v_best, 3),
                    "value_mine": round(v_mine, 3) if v_mine is not None else None,
                    "best_is_mine": bool(best["forced"]), "nodes": res["nodes"],
                    "alternatives": [{"placement": a["move"], "value": round(a["value"], 3)} for a in alts]})
        internal.append({"index": i, "best": best, "mine": mine, "alts": alts, "rows_before": rows,
                         "hold_before": hold, "q0": nq - (2 if (pl["hold"] and hold is None) else 1),
                         "b2b_before": b2b, "combo_before": combo})
    return pub, internal, warnings
