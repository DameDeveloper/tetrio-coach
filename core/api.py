"""JSON-in/JSON-out entry point shared with the JS engine (`runOp` in webapp/js/engine/index.js). Used by parity fixtures."""
from __future__ import annotations

from . import fumen as _fumen
from .attack import evaluate_lock
from .movegen import reachable
from .queue import generate_queue
from .rules import Rules
from .spin import detect_spin, rotate
from .state import apply_lock_rows

OPS = ("queue", "kick", "spin", "place", "attack", "legal_moves", "fumen_decode", "fumen_encode")


def _n(v):
    """Numbers in JSON outputs: integral -> int, else rounded to 9 decimals (identical text in Python and JS)."""
    if isinstance(v, float):
        return int(v) if v == int(v) else round(v, 9)
    return v


def _pose(p):
    return (p["x"], p["y"], p["r"])


def _pd(p):
    return {"x": p[0], "y": p[1], "r": p[2]}


def _rows_of(colors):
    return [sum(1 << x for x, ch in enumerate(s) if ch != "_") for s in colors]


def run_op(op: str, inp: dict) -> dict:
    rules = Rules.from_dict(inp.get("rules"))
    if op == "queue":
        return {"queue": generate_queue(inp["seed"], inp["n"], inp.get("bagtype", "7-bag"))}
    if op == "kick":
        res = rotate(inp["rows"], inp["piece"], _pose(inp["pose"]), inp["dir"], rules)
        return {"pose": _pd(res[0]) if res else None, "kick_index": res[1] if res else -1}
    if op == "spin":
        return {"spin": detect_spin(inp["rows"], inp["piece"], _pose(inp["pose"]), inp["from_r"], inp["kick_index"], rules)}
    if op == "place":
        rows, garb, res = apply_lock_rows(inp["rows"], inp.get("garb"), inp["piece"], _pose(inp["pose"]), inp["spin"],
                                          inp["b2b"], inp["combo"], rules)
        return {"cells": sorted([list(c) for c in res.cells]), "lines": res.lines, "spin": res.spin, "attack": _n(res.attack),
                "attack_events": [_n(e) for e in res.attack_events], "surge": res.surge,
                "b2b": res.b2b, "combo": res.combo, "pc": res.pc, "garbage_cleared": res.garbage_cleared,
                "cleared_rows": res.cleared_rows, "rows": rows, "garb": garb}
    if op == "attack":
        ev = evaluate_lock(inp["lines"], inp["spin"], inp["piece"], inp["b2b"], inp["combo"], inp["pc"],
                           inp.get("garbage_cleared", 0), rules)
        return {"attack": _n(ev.attack), "events": [_n(e) for e in ev.events],
                "surge": ev.surge, "b2b": ev.b2b, "combo": ev.combo}
    if op == "legal_moves":
        mv = reachable(inp["rows"], inp["piece"], rules)
        return {"moves": [{"x": m.x, "y": m.y, "r": m.r, "spin": m.spin} for m in sorted(mv, key=lambda m: (m.x, m.y, m.r, m.spin))]}
    if op == "fumen_decode":
        pages = _fumen.decode(inp["fumen"])
        return {"pages": [dict(p, rows=_rows_of(p["colors"])) for p in pages]}
    if op == "fumen_encode":
        return {"fumen": _fumen.encode(inp["pages"])}
    raise ValueError("unsupported op: " + op)
