"""분기점 분석: gain(최선 - 내 수) 상위 N개, 원인 태그, 대안 3개, 심각도.

태그 근거 (문서화):
- 상태 항목: 각 루트의 '최선 말단 상태'(탐색 깊이 끝) 특징 기여도 + 첫 수의 보상 항목을 합쳐 최선-내 수 차이를 만든다.
  차이 중 양수 합계의 min_share(기본 20%) 이상인 항목이 weights.json tags.map으로 태그가 된다.
- 락 결과 파생 태그: 최선 첫 수가 풀 스핀 2줄/3줄인데 내 수는 아니면 missed_tsd / missed_tst.
- 내 수 이후 탐색 범위에서 사망하면 topout. 둘 다 없으면 other. T-슬롯 상태 항목(tsd_ready/tst_ready)의 차이는 '슬롯을 잃음'이므로 cover_slot으로 매핑한다.
"""

from core.board import Board

from . import evaluate as ev

LABELS = {
    "holes": "구멍", "hole_cover": "구멍 덮개", "overhang": "오버행", "height_excess": "높이", "jeopardy": "위험 높이",
    "bumpiness": "울퉁불퉁함", "bumpiness_sq": "울퉁불퉁함", "row_transitions": "행 전이", "edge_well": "가장자리 우물",
    "mid_well": "중앙 우물", "tsd_ready": "TSD 슬롯", "tst_ready": "TST 슬롯", "hold_t": "T 홀드", "hold_i": "I 홀드",
    "b2b_level": "B2B", "attack": "공격", "b2b_keep": "B2B 유지", "b2b_break": "B2B 끊김", "plain_single": "일반 1줄",
    "plain_double": "일반 2줄", "pc": "퍼펙트 클리어",
}


def _contrib(ctx, queue, node, visible_end):
    """한 루트의 기여도: 말단 상태 항목 + 첫 수 보상 항목."""
    w = ctx.weights
    out = {}
    leaf = node["leaf"]
    if leaf:
        f = ev.features(leaf["rows"], leaf["hold"], queue[leaf["q"]:visible_end + 1], leaf["b2b"])
        out.update(ev.contributions(f, w))
    for k, wk in w["reward"].items():
        out[k] = node["rf"].get(k, 0) * wk
    return out


def _placement_public(node, rows_after_move):
    d = dict(node["move"])
    b = Board(rows_after_move)
    d["heights"], d["holes"] = b.column_heights(), b.holes()
    return d


def analyze(ctx, rec, internal, top_n=None):
    cfg = ctx.weights.get("divergence", {})
    top_n = top_n or cfg.get("top_n", 10)
    min_gain = cfg.get("min_gain", 3.0)
    sev = cfg.get("severity", {"mid": 8.0, "high": 20.0})
    cap = cfg.get("dead_gain_cap", 200.0)
    pls = rec.placements
    entries = []
    for it in internal:
        best, mine = it["best"], it["mine"]
        if mine is None or best["forced"]:
            continue
        vm = mine["value"]
        gain = best["value"] - vm
        if vm <= -1e5:
            gain = cap
        gain = min(gain, cap)
        if gain < min_gain:
            continue
        q0 = it["q0"]
        vend = min(q0 + 5, len(rec.queue) - 1)
        cb = _contrib(ctx, rec.queue, best, vend)
        cm = _contrib(ctx, rec.queue, mine, vend)
        tags = []
        bm, mm = best["move"], mine["move"]
        if vm <= -1e5:  # 내 수 이후 탐색 범위 안에서 사망
            entries.append({
                "index": it["index"], "gain": round(gain, 2), "tags": ["topout"], "contrib": {},
                "mine": {k: v for k, v in pls[it["index"]].items() if k not in ("rows_after", "next", "hold_piece")},
                "best": _placement_public(best, best["m"][4]),
                "alternatives": [{"placement": _placement_public(a, a["m"][4]), "value": round(a["value"], 3)} for a in it["alts"]],
                "board_before": list(it["rows_before"]), "severity": "high", "note": "내 수 이후 탐색 범위에서 사망"})
            continue
        if bm["spin"] == "full" and bm["lines"] == 2 and not (mm["spin"] == "full" and mm["lines"] == 2):
            tags.append("missed_tsd")
        if bm["spin"] == "full" and bm["lines"] == 3 and not (mm["spin"] == "full" and mm["lines"] == 3):
            tags.append("missed_tst")
        for t in ev.explain_gap(cb, cm, ctx.weights):
            if t not in tags:
                tags.append(t)
        if not tags:
            tags = ["other"]
        diff = {k: round(cb.get(k, 0) - cm.get(k, 0), 2) for k in set(cb) | set(cm)}
        diff = {k: v for k, v in sorted(diff.items(), key=lambda kv: (-abs(kv[1]), kv[0])) if abs(v) >= 0.5}
        top = [f"{LABELS.get(k, k)} {v:+.1f}" for k, v in list(diff.items())[:2]]
        mine_pub = {k: v for k, v in pls[it["index"]].items() if k not in ("rows_after", "next", "hold_piece")}
        entries.append({
            "index": it["index"], "gain": round(gain, 2), "tags": tags, "contrib": diff,
            "mine": mine_pub, "best": _placement_public(best, best["m"][4]),
            "alternatives": [{"placement": _placement_public(a, a["m"][4]), "value": round(a["value"], 3)} for a in it["alts"]],
            "board_before": list(it["rows_before"]),
            "severity": "high" if gain >= sev["high"] else ("mid" if gain >= sev["mid"] else "low"),
            "note": ", ".join(top) if top else "",
        })
    entries.sort(key=lambda e: (-e["gain"], e["index"]))
    return entries[:top_n]
