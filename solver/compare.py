"""build_replay_compare: ttrm 한 라운드 -> replay_compare/1 JSON (dict).

round_idx: extract_rounds(source, player)가 돌려주는 목록의 0-기반 인덱스(파일 안 라운드 순서). 기본 0.
progress_cb(fraction 0~1, stage 문자열), cancel_event(threading.Event 호환)는 수 사이마다 확인하며 취소 시 solver.beam.Cancelled.
"""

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


def _bot_level(weights):
    """weights.json bot_level.attack_per_piece(단일 출처)와 티어 벤치마크(APM/(PPS*60))에서 가장 가까운 티어를 계산."""
    bl = weights.get("bot_level")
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


def build_replay_compare(source, player="", round_idx=0, progress_cb=None, cancel_event=None, profile="fast",
                         top_n=None, synthetic_pieces=SYNTHETIC_PIECES, with_ghost=True):
    t0 = time.perf_counter()
    if profile not in beam.PROFILES:
        raise ValueError(f"unknown profile {profile!r}")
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
    final_mine = pls_mine[-1]["rows_after"] if pls_mine else []
    summary = {"mine": _summary([_strip(p) for p in pls_mine], mine_eval, final_mine)}
    sb = _summary(bot_pls, bot_eval, [])
    if bot_pls:
        sb["holes_final"] = bot_pls[-1]["holes"]
        sb["max_height"] = max(bot_pls[-1]["heights"])
    summary["bot"] = sb
    if progress_cb:
        progress_cb(1.0, "done")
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
                     "elapsed_ms": round((time.perf_counter() - t0) * 1000)},
        "eval": {"mine": mine_eval, "bot": bot_eval},
        "bot_level": _bot_level(w),
        "user_ahead": _user_ahead(mine_eval, bot_eval),
        "bot_hints": hint_pub,
        "divergence": div,
        "summary": summary,
        "warnings": warnings,
    }
    return out
