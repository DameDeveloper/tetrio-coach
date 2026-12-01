"""replay_compare/1 독립 합법성 검증기. core(기준 구현)만 사용하며 solver.bits/movegen/beam은 import하지 않는다.

사용: python -m solver.verify_compare file.json [--strict-mine]
검사 (mine, bot 각각; bot은 모두 오류 취급, mine의 도달성/스핀은 경고 취급 - 프레임 층이 순간 이동 모델과 다를 수 있음):
  1. cells == core.pieces.cells(piece,x,y,r)  2. 보드 범위/충돌 없음  3. 안착(아래로 못 내려감)
  4. (cells, spin) in core.movegen.reachable  5. 큐 소비 순서와 홀드 규칙(피스당 1회, 빈 홀드 교환은 다음 피스)
  6. lines/attack/b2b/combo/pc == core.state.apply_lock_rows  7. 가비지 주입(garbage_events)과 garbage_in/heights/holes
  8. divergence.board_before == 같은 연쇄로 만든 보드, divergence.best / bot_hints.placement 합법성
"""
import json
import sys

from core.board import Board, add_garbage_rows, fits, occupied
from core.movegen import reachable
from core.pieces import cells as piece_cells
from core.rules import Rules
from core.state import apply_lock_rows


def _check_chain(name, pls, queue, rules, gev, inject, errors, warnings, boards_before, hold_before, q_before, strict_reach):
    by_idx = {}
    for g in gev:
        by_idx.setdefault(g["piece_index"], []).append(g)
    rows, garb, hold, b2b, combo, q = [], [], None, -1, -1, 0
    n_unreach = 0
    for i, p in enumerate(pls):
        boards_before[i] = list(rows)
        hold_before[i] = hold
        q_before[i] = q
        pc_ = p["piece"]
        cells = [tuple(c) for c in p["cells"]]
        if sorted(cells) != sorted(piece_cells(pc_, p["x"], p["y"], p["r"])):
            errors.append(f"{name}[{i}]: cells != core.pieces.cells for ({p['x']},{p['y']},{p['r']})")
            break
        if any(not (0 <= x < 10 and 0 <= y < 40) for x, y in cells):
            errors.append(f"{name}[{i}]: cell out of bounds")
            break
        if any(occupied(rows, x, y) for x, y in cells):
            errors.append(f"{name}[{i}]: collides with board")
            break
        if fits(rows, pc_, p["x"], p["y"] - 1, p["r"]):
            errors.append(f"{name}[{i}]: piece is not resting (can move down)")
        # 큐/홀드
        if q >= len(queue) or (q + 1 >= len(queue)):
            warnings.append(f"{name}[{i}]: queue too short to verify consumption")
            break
        cur = queue[q]
        if p["hold"]:
            if hold is None:
                exp, nh, nq = queue[q + 1], cur, q + 2
            else:
                exp, nh, nq = hold, cur, q + 1
        else:
            exp, nh, nq = cur, hold, q + 1
        if exp != pc_:
            errors.append(f"{name}[{i}]: piece {pc_} != expected {exp} from queue/hold (q={q}, hold={hold}, hold_flag={p['hold']})")
            break
        # 도달성
        reach = reachable(rows, pc_, rules)
        keyset = {(frozenset(piece_cells(pc_, m.x, m.y, m.r)), m.spin) for m in reach}
        cellset = {k[0] for k in keyset}
        if (frozenset(cells), p["spin"]) not in keyset:
            n_unreach += 1
            msg = f"{name}[{i}]: ({pc_} spin={p['spin']}) not in core.reachable" + ("" if frozenset(cells) in cellset else " (cells unreachable)")
            (errors if (name == "bot" or strict_reach) else warnings).append(msg)
        rows2, garb2, lr = apply_lock_rows(rows, garb, pc_, (p["x"], p["y"], p["r"]), p["spin"], b2b, combo, rules)
        for k, a, b in (("lines", p["lines"], lr.lines), ("attack", p["attack"], lr.attack), ("b2b", p["b2b"], lr.b2b),
                        ("combo", p["combo"], lr.combo), ("pc", p["pc"], lr.pc)):
            if a != b:
                errors.append(f"{name}[{i}]: {k} {a} != core {b}")
        rows, garb, b2b, combo, hold, q = rows2, garb2, lr.b2b, lr.combo, nh, nq
        gin = 0
        if inject:
            for g in by_idx.get(i, []):
                rows, garb, top = add_garbage_rows(rows, garb, g["lines"], g["hole_x"])
                gin += g["lines"]
                if top:
                    warnings.append(f"{name}[{i}]: garbage overflow (top-out)")
        if "garbage_in" in p and p["garbage_in"] != gin:
            errors.append(f"{name}[{i}]: garbage_in {p['garbage_in']} != {gin}")
        b = Board(rows)
        if "holes" in p and p["holes"] != b.holes():
            errors.append(f"{name}[{i}]: holes {p['holes']} != core {b.holes()}")
        if "heights" in p and list(p["heights"]) != b.column_heights():
            errors.append(f"{name}[{i}]: heights mismatch")
    return n_unreach


def _check_move(label, mv, rows, hold, q, queue, rules, errors, warnings):
    pc_ = mv["piece"]
    cells = [tuple(c) for c in mv["cells"]]
    if mv.get("x") is not None and sorted(cells) != sorted(piece_cells(pc_, mv["x"], mv["y"], mv["r"])):
        errors.append(f"{label}: cells != core cells")
        return
    if any(not (0 <= x < 10 and 0 <= y < 40) or occupied(rows, x, y) for x, y in cells):
        errors.append(f"{label}: collides/out of bounds")
        return
    if mv.get("x") is not None and fits(rows, pc_, mv["x"], mv["y"] - 1, mv["r"]):
        errors.append(f"{label}: not resting")
    if mv["hold"]:
        exp = queue[q + 1] if hold is None else hold
    else:
        exp = queue[q]
    if exp != pc_:
        errors.append(f"{label}: piece {pc_} != expected {exp}")
    keyset = {(frozenset(piece_cells(pc_, m.x, m.y, m.r)), m.spin) for m in reachable(rows, pc_, rules)}
    if (frozenset(cells), mv["spin"]) not in keyset:
        errors.append(f"{label}: ({pc_} spin={mv['spin']}) not in core.reachable")


def verify(res: dict, strict_mine: bool = False) -> dict:
    errors, warnings = [], []
    if res.get("schema") != "replay_compare/1":
        errors.append("schema != replay_compare/1")
    rules = Rules.from_dict(res.get("rules"))
    queue = res["queue"]
    gev = res.get("garbage_events", [])
    mine, bot = res.get("mine", []), res.get("bot", [])
    bb_m, hb_m, qb_m = {}, {}, {}
    nu_m = _check_chain("mine", mine, queue, rules, gev, True, errors, warnings, bb_m, hb_m, qb_m, strict_mine)
    bb_b, hb_b, qb_b = {}, {}, {}
    inject = res.get("bot_policy", {}).get("garbage") == "inject_by_piece_index"
    nu_b = _check_chain("bot", bot, queue, rules, gev, inject, errors, warnings, bb_b, hb_b, qb_b, True)
    for d in res.get("divergence", []):
        i = d["index"]
        if i not in bb_m:
            warnings.append(f"divergence[{i}]: no mine chain state to compare")
            continue
        if list(d["board_before"]) != list(bb_m[i]):
            errors.append(f"divergence[{i}]: board_before != chained board")
        _check_move(f"divergence[{i}].best", d["best"], bb_m[i], hb_m[i], qb_m[i], queue, rules, errors, warnings)
        for k, a in enumerate(d.get("alternatives", [])):
            _check_move(f"divergence[{i}].alt{k}", a["placement"], bb_m[i], hb_m[i], qb_m[i], queue, rules, errors, warnings)
    for h in res.get("bot_hints", []):
        i = h["index"]
        if i in bb_m:
            _check_move(f"bot_hints[{i}]", h["placement"], bb_m[i], hb_m[i], qb_m[i], queue, rules, errors, warnings)
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "counts": {"mine": len(mine), "bot": len(bot), "divergence": len(res.get("divergence", [])),
                       "bot_hints": len(res.get("bot_hints", [])), "mine_unreachable": nu_m, "bot_unreachable": nu_b}}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    rep = verify(json.load(open(args[0], encoding="utf-8")), "--strict-mine" in sys.argv)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    sys.exit(0 if rep["ok"] else 1)
