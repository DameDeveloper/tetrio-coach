"""ttrm replay -> (seed, piece queue, placements). Python only. G2 (20 real league files, 302 rounds): 302/302 rounds reproduce every endcontext
stat and the final board/hold/next exactly (see docs/RULES.md).

extract_rounds(path_or_dict, username="") -> list[RoundRecord]
Event format: confirmed on real league files (see docs/RULES.md).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ._replay_frame import FrameSim, GarbageOpts, Handling, SimConfig
from .board import Board
from .queue import generate_queue
from .rules import Rules

_TSPIN_KEYS = ("tspinsingles", "tspindoubles", "tspintriples", "tspinquads", "tspinpentas")
_MINI_KEYS = ("minitspinsingles", "minitspindoubles", "minitspintriples", "minitspinquads", "minitspinpentas")


@dataclass
class RoundRecord:
    source: dict
    options: dict
    rules: Rules
    queue: list
    queue_check: str  # "match" | "offset" | "mismatch" | "no_events" | "unverified"
    placements: list = field(default_factory=list)
    garbage_events: list = field(default_factory=list)
    stats_check: dict = field(default_factory=dict)
    drift: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["rules"] = dict(self.rules.__dict__)
        return d


def _i(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _find_stats(entry: dict) -> dict:
    rp = entry.get("replay") if isinstance(entry.get("replay"), dict) else {}
    res = rp.get("results") if isinstance(rp.get("results"), dict) else {}
    st = res.get("stats") if isinstance(res.get("stats"), dict) else None
    if st is None and isinstance(entry.get("stats"), dict):
        st = entry["stats"]
    return st or {}


def _mine_counts(pls: list) -> dict:
    return {
        "piecesplaced": len(pls),
        "lines": sum(p["lines"] for p in pls),
        # all-mini+ etc.: spins of any piece land in the tspin*/minitspin* counters (G2: S-mini counted in minitspinsingles)
        "tspins_full": sum(1 for p in pls if p["spin"] == "full" and p["lines"] > 0),
        "tspins_mini": sum(1 for p in pls if p["spin"] == "mini" and p["lines"] > 0),
        "allclear": sum(1 for p in pls if p["pc"]),
        # file counters are 1-based vs ours (-1 = none): G2 showed ttrm topcombo/topbtb == our max + 1
        "topcombo": max((p["combo"] for p in pls), default=-1) + 1,
        "topbtb": max((p["b2b"] for p in pls), default=-1) + 1,
        "garbage_sent": sum(p.get("sent", 0) for p in pls),
        "garbage_attack": sum(p.get("attack", 0) for p in pls),
    }


def _stats_check(pls: list, st: dict) -> dict:
    if not st:
        return {}
    mine = _mine_counts(pls)
    cl = st.get("clears") if isinstance(st.get("clears"), dict) else {}
    out = {}

    def cmp(name, m, t):
        if t is not None:
            out[name] = {"mine": m, "ttrm": t, "ok": m == t}

    cmp("piecesplaced", mine["piecesplaced"], st.get("piecesplaced"))
    cmp("lines", mine["lines"], st.get("lines"))
    if any(k in cl for k in _TSPIN_KEYS):  # real files: realtspins/minitspins are always 0, per-size counters carry the data
        cmp("tspins_full", mine["tspins_full"], sum(_i(cl.get(k)) for k in _TSPIN_KEYS))
        cmp("tspins_mini", mine["tspins_mini"], sum(_i(cl.get(k)) for k in _MINI_KEYS))
    elif "realtspins" in cl:
        cmp("tspins_full", mine["tspins_full"], cl.get("realtspins"))
        cmp("tspins_mini", mine["tspins_mini"], cl.get("minitspins"))
    cmp("allclear", mine["allclear"], cl.get("allclear"))
    cmp("topcombo", mine["topcombo"], st.get("topcombo"))
    cmp("topbtb", mine["topbtb"], st.get("topbtb"))
    g = st.get("garbage") if isinstance(st.get("garbage"), dict) else {}
    cmp("garbage_sent", mine["garbage_sent"], g.get("sent"))
    cmp("garbage_attack", mine["garbage_attack"], g.get("attack"))
    return out


def _board_rows_from_full(board) -> list | None:
    """full.game.board = list of rows of null|piece, top row first (confirmed G2 on the end event's board). Returns bottom-first masks for the orientation
    candidates: (top_first, bottom_first)."""
    if not isinstance(board, list) or not board or not isinstance(board[0], list):
        return None
    masks = [sum(1 << x for x, c in enumerate(row[:10]) if c) for row in board]
    return masks


def _extract_round(entry: dict, rd_idx: int, file_label: str) -> RoundRecord | None:
    rp = entry.get("replay") if isinstance(entry.get("replay"), dict) else {}
    events = rp.get("events") if isinstance(rp.get("events"), list) else []
    opts = dict(rp.get("options") or {})
    # real files: replay.options is a partial list; the final `end` event carries the complete game config (G2)
    end_ev = next((e for e in reversed(events) if e.get("type") == "end"), None)
    end_opts = ((end_ev or {}).get("data") or {}).get("options")
    if isinstance(end_opts, dict):
        end_opts = dict(end_opts)
        # the end snapshot holds garbagemultiplier *after* growth (1 + inc/60 per frame past the margin); recover the start value
        if "garbagemultiplier" not in opts and end_ev is not None:
            end_opts["garbagemultiplier"] = round(float(end_opts.get("garbagemultiplier") or 1) - float(end_opts.get("garbageincrease") or 0) / 60
                                                  * max(0, _i(end_ev.get("frame")) - float(end_opts.get("garbagemargin") or 0)), 9)
        opts = {**end_opts, **opts}
    source = {"file": file_label, "round": rd_idx + 1, "player": entry.get("username", ""), "seed": None}
    if not events:
        return RoundRecord(source, opts, Rules(), [], "no_events", warnings=["replay has no events"])
    warnings: list = []
    first_full = next((e for e in events if e.get("type") == "full"), None)
    game = {}
    if first_full:
        d = first_full.get("data") or {}
        game = d.get("game") or {}
        opts = {**opts, **(d.get("options") or {})}
    seed = opts.get("seed")
    source["seed"] = seed
    try:
        rules = Rules.from_replay_options(opts)
        Rules().with_(spin_mode=rules.spin_mode)
        from .spin import detect_spin  # noqa: F401  (validate spin_mode early)
        if rules.spin_mode not in ("none", "T-spins", "T-spins+", "all", "all-mini", "all+", "all-mini+", "mini-only"):
            raise ValueError(rules.spin_mode)
    except ValueError:
        warnings.append(f"unsupported spin mode {opts.get('spinbonuses')!r}; fell back to T-spins")
        rules = Rules.from_replay_options({k: v for k, v in opts.items() if k != "spinbonuses"})

    bagtype = rules.bagtype if rules.bagtype in ("7-bag", "14-bag") else "7-bag"
    if rules.bagtype != bagtype:
        warnings.append(f"unsupported bagtype {rules.bagtype!r}; using 7-bag")
    gen = generate_queue(_i(seed), 4000, bagtype) if seed is not None else []
    init = []
    fall = game.get("falling") or {}
    ftype = fall.get("type")
    # Real league replays (G2): the frame-0 full event's `falling` is an unspawned placeholder (x=y=hy=0, random type);
    # `bag` alone equals the first 7 generated pieces. A spawned falling piece (synthetic/other sources) is queue[0].
    placeholder = all(_i(fall.get(k)) == 0 for k in ("x", "y", "hy")) and bool(game.get("bag"))
    if ftype and not placeholder:
        init = [str(ftype).upper()] + [str(b).upper() for b in (game.get("bag") or [])]
    elif game.get("bag"):
        init = [str(b).upper() for b in game["bag"]]
    queue, qcheck = gen, "unverified"
    if init:
        off = next((k for k in range(0, 120) if gen[k:k + len(init)] == init), None) if gen else None
        if off == 0:
            qcheck = "match"
        elif off is not None:
            qcheck, queue = "offset", gen[off:]
            warnings.append(f"seed queue matches the replay bag only at offset {off}")
        else:
            qcheck, queue = "mismatch", init + gen[len(init):]
            warnings.append("seed-generated queue does not match full.bag; using bag then seed continuation (UNRELIABLE)")
    elif not gen:
        return RoundRecord(source, opts, rules, [], "unverified", warnings=warnings + ["no seed and no full event"])

    h = Handling.from_dict(game.get("handling") or opts.get("handling"))
    cfg = SimConfig(rules=rules, handling=h, gravity=float(opts.get("g", game.get("g", 0.02)) or 0.02),
                    gravity_increase=float(opts.get("gincrease", 0) or 0), gravity_margin=float(opts.get("gmargin", 0) or 0),
                    lock_time=float(opts.get("locktime", 30)), lock_resets=_i(opts.get("lockresets"), 15),
                    garbage_speed=float(opts.get("garbagespeed", 20)), may20g=bool(opts.get("gravitymay20g")))
    gopts = GarbageOpts.from_options(opts)
    gopts.seed = _i(seed)
    sim = FrameSim(cfg, queue, garbage=gopts)
    sim.ige_network = opts.get("passthrough") in ("consistent", "zero")
    if (h.irs == "tap" or h.ihs == "tap") and _i(opts.get("are")) > 0:  # league: are == 0, tap == off (G2)
        warnings.append('irs/ihs "tap" only matters with spawn delay (ARE), which is not simulated (UNVERIFIED)')
    start_board = _board_rows_from_full(game.get("board"))
    if start_board and any(start_board):
        warnings.append("non-empty starting board in full event is ignored")

    by_frame: dict[int, list] = {}
    last = 0
    for ev in events:
        f = _i(ev.get("frame"))
        by_frame.setdefault(max(f, 0), []).append(ev)
        last = max(last, f)
    drift: list = []
    seen_full = 0
    ended = False
    for f in range(0, last + 2):
        for ev in by_frame.get(f, []):
            t = ev.get("type")
            d = ev.get("data") or {}
            if t == "keydown":
                sim.keydown(d.get("key", ""), float(d.get("subframe", 0) or 0), bool(d.get("hoisted")))
            elif t == "keyup":
                sim.keyup(d.get("key", ""), float(d.get("subframe", 0) or 0))
            elif t == "ige":
                inter = d.get("data") if isinstance(d.get("data"), dict) else {}
                if d.get("type") == "interaction" and inter.get("type") == "garbage":
                    sim.receive_garbage(_i(inter.get("amt")), _i(inter.get("size"), 1), inter.get("iid"), inter.get("gameid"),
                                        inter.get("ackiid"))
                elif d.get("type") == "interaction_confirm" and inter.get("type") == "garbage":
                    sim.confirm_garbage(inter.get("iid"), inter.get("gameid"), _i(ev.get("frame")))
                elif d.get("type") == "target" and isinstance(inter.get("targets"), list):
                    sim.targets = list(inter["targets"])
            elif t == "full":
                seen_full += 1
                if seen_full > 1:  # checkpoint: compare the board (orientation unknown: accept either)
                    m = _board_rows_from_full((d.get("game") or {}).get("board"))
                    if m is not None:
                        mine = list(sim.rows)
                        a = [x for x in m]
                        while a and a[-1] == 0: a.pop()
                        b = [x for x in reversed(m)]
                        while b and b[-1] == 0: b.pop()
                        if mine != a and mine != b:
                            drift.append({"kind": "board_checkpoint", "frame": f, "piece_index": sim.pieces})
            elif t == "end":
                ended = True
        if sim.topout and f > last:
            break
        sim.end_frame()  # the end event's own frame is still ticked (G2: the loser's final lock/garbage lands there)
        if ended or sim.piece is None:
            break

    ge: dict = {}
    for g in sim.garbage_events:
        k = (g["piece_index"], g["hole_x"])
        ge[k] = ge.get(k, 0) + g["lines"]
    garbage_events = [{"piece_index": k[0], "lines": v, "hole_x": k[1]} for k, v in sorted(ge.items(), key=lambda kv: kv[0][0])]
    per_piece_garb: dict = {}
    for g in sim.garbage_events:
        per_piece_garb[g["piece_index"]] = per_piece_garb.get(g["piece_index"], 0) + g["lines"]
    pls = []
    for i, lk in enumerate(sim.locks):
        b = Board(lk["rows_after"], lk["garb_after"])
        pls.append({"piece": lk["piece"], "x": lk["x"], "y": lk["y"], "r": lk["r"], "cells": lk["cells"], "hold": bool(lk["hold_used"]),
                    "spin": lk["spin"], "lines": lk["lines"], "attack": lk["attack"], "sent": lk["sent"], "b2b": lk["b2b"],
                    "combo": lk["combo"], "pc": lk["pc"], "t": lk["t"], "frame": lk["frame"], "heights": b.column_heights(),
                    "holes": b.holes(), "garbage_in": per_piece_garb.get(i, 0), "rows_after": lk["rows_after"],
                    "hold_piece": lk["hold_piece"], "next": lk["next"]})
    stats_check = _stats_check(pls, _find_stats(entry))
    for k, v in stats_check.items():
        if not v["ok"]:
            drift.append({"kind": "stat_mismatch", "stat": k, "mine": v["mine"], "ttrm": v["ttrm"]})
    return RoundRecord(source, opts, rules, queue[:max(len(pls) + 10, 14)], qcheck, pls, garbage_events, stats_check, drift, warnings)


def extract_rounds(src, username: str = "") -> list[RoundRecord]:
    """src: path to a .ttrm file or an already-parsed dict. username filters entries (case-insensitive) when given."""
    if isinstance(src, (str, Path)):
        raw = json.loads(Path(src).read_text(encoding="utf-8"))
        label = Path(src).name
    else:
        raw, label = src, ""
    rounds = (raw.get("replay") or {}).get("rounds") or []
    out = []
    for ri, sb in enumerate(rounds):
        entries = sb if isinstance(sb, list) else [sb]
        for e in entries:
            if not isinstance(e, dict):
                continue
            if username and str(e.get("username", "")).lower() != username.lower():
                continue
            rec = _extract_round(e, ri, label)
            if rec:
                out.append(rec)
    return out
