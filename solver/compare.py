"""build_replay_compare: ttrm 한 라운드 -> replay_compare/1 JSON (dict).

round_idx: extract_rounds(source, player)가 돌려주는 목록의 0-기반 인덱스(파일 안 라운드 순서). 기본 0.
progress_cb(fraction 0~1, stage 문자열), cancel_event(threading.Event 호환)는 수 사이마다 확인하며 취소 시 solver.beam.Cancelled.
"""

import hashlib
import json
import time
from pathlib import Path

from core.board import Board
from core.queue import generate_queue
from core.replay import extract_rounds

from . import beam, bot, divergence, evaluate as ev
from .beam import Cancelled  # noqa: F401  (호출자가 import해서 잡을 수 있게)

VERSION = "p2-0"
SYNTHETIC_PIECES = 40
_RULE_KEYS = ("kickset", "spinbonuses", "allow180", "combotable", "b2bchaining", "b2bcharging", "garbagemultiplier",
              "garbagespecialbonus", "allclears", "allclear_garbage", "allclear_b2b", "bagtype")


_BENCH = Path(__file__).resolve().parents[1] / "training" / "models" / "tier_benchmarks_all.json"
_LEVELS = Path(__file__).with_name("bot_levels.json")  # 프로파일별 표시용 봇 수준(weights.json 밖: 골든 해시를 깨지 않는다)
_WEIGHTS = Path(__file__).with_name("weights.json")
JS_PROFILE = "default"  # 브라우저(웹워커) 봇 프로파일. 서버 Python 폴백은 기존 'fast' 유지(Python default는 100수 약 93초)
JS_TIME_MS = 60000      # 워커 탐색의 안전장치(결정성은 노드 상한이 보장)
VERIFY_STEPS = 2        # 워커 결과를 Python으로 다시 확인하는 앞쪽 수 (고스트/힌트 각각)


def _bot_level(weights, profile=None):
    """프로파일별 표시 수준(bot_levels.json, 있으면)이나 weights.json bot_level.attack_per_piece와 티어 벤치마크(APM/(PPS*60))에서 가장 가까운 티어를 계산."""
    bl = weights.get("bot_level")
    try:
        bl = json.loads(_LEVELS.read_text(encoding="utf-8")).get(profile) or bl if profile else bl
    except (OSError, ValueError):
        pass
    if not bl:
        return None
    app = float(bl["attack_per_piece"])
    out = {"attack_per_piece": app, "tier": None, "tier_attack_per_piece": None, "basis": bl.get("basis", ""), "verified": False}
    try:
        bench = json.loads(_BENCH.read_text(encoding="utf-8"))
        tiers = {k: v["apm"]["mean"] / (v["pps"]["mean"] * 60) for k, v in bench.items() if v.get("pps", {}).get("mean")}
        tier = min(tiers, key=lambda k: abs(tiers[k] - app))
        out.update(tier=tier, tier_attack_per_piece=round(tiers[tier], 3))
    except (OSError, ValueError, KeyError):
        pass  # 벤치마크 없으면 수치만 표시
    return out


def _user_ahead(mine_eval, bot_eval):
    """같은 피스 인덱스에서 내 상태 평가가 봇 이상인 구간(개선 제안 없음)."""
    return [i for i, (m, b) in enumerate(zip(mine_eval, bot_eval)) if m["value"] >= b["value"]]


def _rules_dict(rules):
    d = dict(rules.__dict__)
    if d.get("b2b_charging") is not None:
        d["b2b_charging"] = list(d["b2b_charging"])
    return d


def _strip(pl):
    return {k: v for k, v in pl.items() if k not in ("rows_after", "next", "hold_piece")}


def _summary(pls, evals, final_rows):
    n = len(pls)
    b = Board(final_rows)
    atk = sum(p.get("attack", 0) for p in pls)
    return {"pieces": n, "attack": atk, "attack_per_piece": round(atk / n, 3) if n else 0,
            "lines": sum(p.get("lines", 0) for p in pls),
            "tsd": sum(1 for p in pls if p.get("spin") == "full" and p.get("lines") == 2),
            "tst": sum(1 for p in pls if p.get("spin") == "full" and p.get("lines") == 3),
            "max_b2b": max((p.get("b2b", -1) for p in pls), default=-1),
            "holes_final": b.holes(), "max_height": max(b.column_heights()) if final_rows else 0,
            "eval_avg": round(sum(e["value"] for e in evals) / len(evals), 3) if evals else None}


def _prelude(source, player, round_idx, synthetic_pieces):
    recs = extract_rounds(source, player or "")
    if not recs:
        raise ValueError("no rounds found for the given player")
    if not 0 <= round_idx < len(recs):
        raise ValueError(f"round_idx {round_idx} out of range (0..{len(recs) - 1})")
    rec = recs[round_idx]
    warnings = list(rec.warnings)
    queue = list(rec.queue)
    qcheck = rec.queue_check
    n = len(rec.placements)
    pls_mine = rec.placements
    if qcheck == "no_events" or n == 0:
        seed = rec.source.get("seed")
        queue = generate_queue(int(seed) if seed is not None else 0, synthetic_pieces + 20, "7-bag")
        n_bot = synthetic_pieces
        warnings.append("replay has no events: synthetic queue, 'mine' is empty")
        trust = "low"
        qsource = "seed"
    else:
        n_bot = n
        trust = "high" if qcheck in ("match", "offset") else "low"
        qsource = "bag" if qcheck == "mismatch" else "seed"
        if trust == "low":
            warnings.append(f"queue_check={qcheck}: queue reliability is low")
    return rec, warnings, queue, qcheck, n_bot, qsource, trust, pls_mine


def build_replay_compare(source, player="", round_idx=0, progress_cb=None, cancel_event=None, profile="fast",
                         top_n=None, synthetic_pieces=SYNTHETIC_PIECES, with_ghost=True):
    t0 = time.perf_counter()
    if profile not in beam.PROFILES:
        raise ValueError(f"unknown profile {profile!r}")
    rec, warnings, queue, qcheck, n_bot, qsource, trust, pls_mine = _prelude(source, player, round_idx, synthetic_pieces)
    ctx = beam.Context(rec.rules, ev.load_weights(), beam.PROFILES[profile], cancel=cancel_event)
    w = ctx.weights

    def prog(lo, hi):
        def f(frac, stage):
            if progress_cb:
                progress_cb(lo + (hi - lo) * frac, stage)
        return f

    if progress_cb:
        progress_cb(0.0, "start")
    # 내 플레이 평가 (정적)
    mine_eval = [bot.eval_state(ctx, p["rows_after"], p["hold_piece"] or None, p["next"], p["b2b"]) for p in pls_mine]
    # (B) 힌트
    hint_pub, internal, hwarn = ([], [], []) if not pls_mine else bot.hints(ctx, rec, prog(0.0, 0.55))
    warnings += hwarn
    div = divergence.analyze(ctx, rec, internal, top_n) if pls_mine else []
    # (A) 고스트런
    bot_pls, bot_eval, ginfo = ([], [], {"dead_at": None, "pieces": 0})
    if with_ghost:
        bot_pls, bot_eval, ginfo = bot.ghost_run(ctx, queue, rec.garbage_events, n_bot, prog(0.55, 0.98))
    if ginfo.get("dead_at") is not None:
        warnings.append(f"bot topped out at piece index {ginfo['dead_at']}")
    if progress_cb:
        progress_cb(1.0, "done")
    return _assemble(rec, ctx, profile, queue, n_bot, qsource, qcheck, trust, warnings, pls_mine, mine_eval, hint_pub, div,
                     bot_pls, bot_eval, with_ghost, t0, {})


def _assemble(rec, ctx, profile, queue, n_bot, qsource, qcheck, trust, warnings, pls_mine, mine_eval, hint_pub, div,
              bot_pls, bot_eval, with_ghost, t0, extra_info):
    """replay_compare/1 문서 조립 (서버 Python 경로와 브라우저 봇 결과 반영 경로가 공유)."""
    w = ctx.weights
    final_mine = pls_mine[-1]["rows_after"] if pls_mine else []
    summary = {"mine": _summary([_strip(p) for p in pls_mine], mine_eval, final_mine)}
    sb = _summary(bot_pls, bot_eval, [])
    if bot_pls:
        sb["holes_final"] = bot_pls[-1]["holes"]
        sb["max_height"] = max(bot_pls[-1]["heights"])
    summary["bot"] = sb
    prof = ctx.profile
    out = {
        "schema": "replay_compare/1",
        "source": {**rec.source, "queue_source": qsource, "queue_check": qcheck, "queue_trust": trust},
        "generator": {"tool": "solver", "version": VERSION, "weights_version": w["version"],
                      "params": {"profile": profile, "width": prof["width"], "depth": prof["depth"],
                                 "max_nodes": prof["max_nodes"], "tier2_depth": prof["tier2_depth"]}, "seed": 0},
        "queue": queue[:max(n_bot + 8, 14)],
        "garbage_events": rec.garbage_events,
        "rules": _rules_dict(rec.rules),
        "rules_source": "replay_options" if any(k in rec.options for k in _RULE_KEYS) else "default_fallback",
        "mine": [_strip(p) for p in pls_mine],
        "bot": bot_pls,
        "bot_policy": {"garbage": "inject_by_piece_index" if with_ghost else "none",
                       "note": "garbage_events.piece_index=k는 k번째 락 직후 도착; 봇에는 k+1번째 배치 전 같은 줄 수/구멍 열로 주입(근사, 캔슬 미재현)"},
        "bot_info": {"engine": "beam", "width": prof["width"], "lookahead": beam.VISIBLE - 1, "depth": prof["depth"],
                     "time_budget_ms": prof["time_ms"], "weights_version": w["version"], "profile": profile,
                     "nodes": ctx.nodes, "cache_hits": ctx.hits, "cache_misses": ctx.misses, "truncated": ctx.truncated,
                     "elapsed_ms": round((time.perf_counter() - t0) * 1000), "runtime": "python", "solver_version": solver_version(),
                     **extra_info},
        "eval": {"mine": mine_eval, "bot": bot_eval},
        "bot_level": _bot_level(w, profile),
        "user_ahead": _user_ahead(mine_eval, bot_eval),
        "bot_hints": hint_pub,
        "divergence": div,
        "summary": summary,
        "warnings": warnings,
    }
    return out


# --- 브라우저(웹워커) 봇 결과 반영 경로 ------------------------------------------------------------------
# 흐름: bot_input()이 워커 입력(JSON)을 만들고, 워커가 고스트런+힌트를 돌려 결과를 올리면 finish_compare()가
# (1) 입력을 검증하고 (2) 앞쪽 VERIFY_STEPS 수를 Python 빔서치로 다시 확인하고 (3) 고스트 수열을 core로 재생해
# 배치/평가를 Python이 직접 만들고 (4) divergence와 문서 조립은 기존 Python 코드로 한다. 워커 값은 '수'와 힌트 노드 값만 쓴다.
class BotMismatch(ValueError):
    """워커 결과가 형식/합법성/Python 재검증과 맞지 않음 -> 호출 측은 서버 Python 경로로 폴백한다."""


def solver_version():
    """weights.json + beam/evaluate/bits/movegen 소스 해시(앞 12자리). 결과가 어떤 솔버 코드로 만들어졌는지 기록용."""
    h = hashlib.sha256()
    for n in ("weights.json", "beam.py", "evaluate.py", "bits.py", "movegen.py"):
        h.update((Path(__file__).with_name(n)).read_bytes())
    return h.hexdigest()[:12]


def weights_sha256():
    return hashlib.sha256(_WEIGHTS.read_bytes()).hexdigest()


def js_profile(profile=None):
    return {**beam.PROFILES[profile or JS_PROFILE], "time_ms": JS_TIME_MS}


def _hint_steps(rec):
    """bot.hints 앞부분과 같은 상태 재구성: 수마다 (검색 전 보드/홀드/b2b/combo/큐 위치, 강제 수)."""
    pls, queue, steps, warnings, q = rec.placements, rec.queue, [], [], 0
    for i, pl in enumerate(pls):
        rows = list(pls[i - 1]["rows_after"]) if i > 0 else []
        hold = (pls[i - 1]["hold_piece"] or None) if i > 0 else None
        b2b = pls[i - 1]["b2b"] if i > 0 else -1
        combo = pls[i - 1]["combo"] if i > 0 else -1
        placed = (queue[q + 1] if hold is None else hold) if pl["hold"] else queue[q]
        if placed != pl["piece"]:
            warnings.append(f"index {i}: queue/hold reconstruction mismatch ({placed} != {pl['piece']}); hints stopped")
            break
        force = {"piece": pl["piece"], "cells": [list(c) for c in pl["cells"]], "hold": bool(pl["hold"]), "spin": pl["spin"],
                 "x": pl["x"], "y": pl["y"], "r": pl["r"]}
        steps.append({"index": i, "rows": rows, "hold": hold, "b2b": b2b, "combo": combo, "q": q, "force": force})
        q += 2 if (pl["hold"] and hold is None) else 1
    return steps, warnings


def bot_input(source, player="", round_idx=0, profile=None, synthetic_pieces=SYNTHETIC_PIECES):
    """워커 입력(JSON 직렬화 가능). 서버가 /api/bot_input 으로 내려준다."""
    rec, _w, queue, _qc, n_bot, _qs, _tr, pls = _prelude(source, player, round_idx, synthetic_pieces)
    steps, _hw = _hint_steps(rec) if pls else ([], [])
    return {"profile": js_profile(profile), "profile_name": profile or JS_PROFILE, "rules": _rules_dict(rec.rules), "queue": queue,
            "n_bot": n_bot, "garbage_events": rec.garbage_events, "hint_steps": steps,
            "weights": ev.load_weights(), "weights_sha256": weights_sha256()}


def _check_move(mv):
    try:
        ok = (isinstance(mv["piece"], str) and len(mv["piece"]) == 1 and mv["piece"] in "IOTSZLJ" and isinstance(mv["hold"], bool)
              and mv["spin"] in ("none", "mini", "full") and all(isinstance(mv[k], int) for k in ("x", "y", "r")) and 0 <= mv["r"] < 4)
    except (KeyError, TypeError):
        ok = False
    if not ok:
        raise BotMismatch(f"bad move {mv!r}")


def _node(d):
    try:
        mv = d["move"]
        if not isinstance(mv.get("cells"), list):
            raise KeyError("cells")
        return {"idx": int(d["idx"]), "move": mv, "value": float(d["value"]), "forced": bool(d["forced"]), "leaf": d.get("leaf"),
                "m": (0, 0, 0, "none", [int(r) for r in d["nrows"]], 0, 0), "rf": dict(d["rf"])}
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise BotMismatch(f"bad hint node: {e}") from None


def _same_move(a, b):
    return (a["piece"] == b["piece"] and bool(a["hold"]) == bool(b["hold"]) and a["spin"] == b["spin"]
            and sorted(map(tuple, a["cells"])) == sorted(map(tuple, b["cells"])))


def _replay_ghost(ctx, queue, garbage_events, moves, n_bot, claimed_dead, verify):
    """bot.ghost_run과 같은 상태 전이를, 검색 대신 워커의 수열로 수행한다. 앞쪽 verify 수는 Python 빔서치와 대조."""
    from core.board import add_garbage_rows, fits
    from core.state import apply_lock_rows
    by_idx = {}
    for g in garbage_events or []:
        by_idx.setdefault(g["piece_index"], []).append(g)
    rows, garb, hold, b2b, combo, q = (), [], None, -1, -1, 0
    out, evals, dead_at = [], [], None
    for i in range(n_bot):
        if i >= len(moves):
            dead_at = i
            break
        mv = moves[i]
        _check_move(mv)
        piece, hu = mv["piece"], mv["hold"]
        expect = (queue[q + 1] if hold is None else hold) if hu else queue[q]
        if piece != expect:
            raise BotMismatch(f"ghost step {i}: piece {piece} != expected {expect}")
        if not fits(rows, piece, mv["x"], mv["y"], mv["r"]) or fits(rows, piece, mv["x"], mv["y"] - 1, mv["r"]):
            raise BotMismatch(f"ghost step {i}: illegal placement")
        if i < verify:
            res = beam.search(ctx, rows, hold, b2b, combo, queue, q)
            cells = [list(c) for c in beam.piece_cells(piece, mv["x"], mv["y"], mv["r"])]
            if not res["roots"] or not _same_move(res["roots"][0]["move"], {**mv, "cells": cells}):
                raise BotMismatch(f"ghost step {i}: differs from Python search")
        rows2, garb2, lr = apply_lock_rows(rows, garb, piece, (mv["x"], mv["y"], mv["r"]), mv["spin"], b2b, combo, ctx.rules)
        nh, nq = hold, q + 1
        if hu:
            nh, nq = (queue[q], q + 2) if hold is None else (queue[q], q + 1)
        rows, garb, hold, q, b2b, combo = tuple(rows2), garb2, nh, nq, lr.b2b, lr.combo
        gin, topped = 0, False
        for g in by_idx.get(i, []):
            rows, garb, top = add_garbage_rows(rows, garb, g["lines"], g["hole_x"])
            rows = tuple(rows)
            gin += g["lines"]
            topped = topped or top
        out.append(bot.placement_from_lock(piece, (mv["x"], mv["y"], mv["r"]), hu, lr, rows, gin))
        evals.append(bot.eval_state(ctx, rows, hold, queue[q:q + 5], b2b))
        if topped:
            dead_at = i + 1
            break
    if (claimed_dead is None) != (dead_at is None) or (dead_at is not None and claimed_dead != dead_at):
        raise BotMismatch(f"ghost end differs: dead_at {claimed_dead} vs replay {dead_at}")
    return out, evals, {"dead_at": dead_at, "pieces": len(out)}


def finish_compare(source, player, round_idx, result, profile=None, top_n=None, synthetic_pieces=SYNTHETIC_PIECES,
                   verify=VERIFY_STEPS, progress_cb=None):
    """워커 결과(result)를 검증/재생해 replay_compare/1 문서를 만든다. 실패하면 BotMismatch(폴백 신호)."""
    t0 = time.perf_counter()
    profile = profile or JS_PROFILE
    if profile not in beam.PROFILES:
        raise ValueError(f"unknown profile {profile!r}")
    if not isinstance(result, dict) or result.get("weights_sha256") != weights_sha256():
        raise BotMismatch("weights hash mismatch")
    rec, warnings, queue, qcheck, n_bot, qsource, trust, pls_mine = _prelude(source, player, round_idx, synthetic_pieces)
    w = ev.load_weights()
    ctx = beam.Context(rec.rules, w, js_profile(profile))
    vctx = beam.Context(rec.rules, w, {**beam.PROFILES[profile], "time_ms": 10 ** 9})  # 검증은 시간 안전장치 없이(결정적)
    mine_eval = [bot.eval_state(ctx, p["rows_after"], p["hold_piece"] or None, p["next"], p["b2b"]) for p in pls_mine]
    steps, hwarn = _hint_steps(rec) if pls_mine else ([], [])
    warnings += hwarn
    got = {h.get("index"): h for h in (result.get("hints") or []) if isinstance(h, dict)}
    hint_pub, internal, checked = [], [], 0
    for st in steps:
        h = got.get(st["index"])
        if h is None:
            raise BotMismatch(f"missing hint {st['index']}")
        if h.get("empty"):
            warnings.append(f"index {st['index']}: no legal moves found")
            continue
        best, mine = _node(h["best"]), (_node(h["mine"]) if h.get("mine") else None)
        alts = [_node(a) for a in (h.get("alts") or [])][:3]
        if checked < verify:
            res = beam.search(vctx, st["rows"], st["hold"], st["b2b"], st["combo"], rec.queue, st["q"], force=st["force"])
            rb = res["roots"][0] if res["roots"] else None
            rm = next((r for r in res["roots"] if r["forced"]), None)
            if (rb is None or rb["value"] != best["value"] or not _same_move(rb["move"], best["move"])
                    or (rm is not None) != (mine is not None) or (rm is not None and rm["value"] != mine["value"])):
                raise BotMismatch(f"hint {st['index']}: differs from Python search")
            checked += 1
        hint_pub.append({"index": st["index"], "placement": best["move"], "value_best": round(best["value"], 3),
                         "value_mine": round(mine["value"], 3) if mine is not None else None, "best_is_mine": bool(best["forced"]),
                         "nodes": int(h.get("nodes", 0)),
                         "alternatives": [{"placement": a["move"], "value": round(a["value"], 3)} for a in alts]})
        internal.append({"index": st["index"], "best": best, "mine": mine, "alts": alts, "rows_before": tuple(st["rows"]),
                         "hold_before": st["hold"], "q0": st["q"], "b2b_before": st["b2b"], "combo_before": st["combo"]})
    div = divergence.analyze(ctx, rec, internal, top_n) if pls_mine else []
    g = result.get("ghost") or {}
    moves = g.get("moves")
    if not isinstance(moves, list):
        raise BotMismatch("missing ghost moves")
    bot_pls, bot_eval, ginfo = _replay_ghost(vctx, queue, rec.garbage_events, moves, n_bot, g.get("dead_at"), verify)
    ctx.nodes = int(result.get("nodes", 0))
    ctx.truncated = bool(result.get("truncated", False))
    if ginfo.get("dead_at") is not None:
        warnings.append(f"bot topped out at piece index {ginfo['dead_at']}")
    if progress_cb:
        progress_cb(1.0, "done")
    return _assemble(rec, ctx, profile, queue, n_bot, qsource, qcheck, trust, warnings, pls_mine, mine_eval, hint_pub, div,
                     bot_pls, bot_eval, True, t0, {"runtime": "js", "worker_ms": int(result.get("elapsed_ms", 0)),
                                                   "verified_steps": min(verify, n_bot)})
