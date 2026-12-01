"""End-to-end check of core.replay.extract_rounds on synthetic .ttrm dicts built from the triangle-Engine oracle streams
(tests/fixtures/frames/frames.json). Validates parsing + queue match + per-lock boards; NOT a substitute for real replays (G2)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.replay import extract_rounds  # noqa: E402


def to_ttrm(c):
    ev = [{"frame": 0, "type": "start", "data": {}},
          {"frame": 0, "type": "full", "data": {"options": {"seed": c["seed"], "bagtype": "7-bag", "kickset": "SRS+", "spinbonuses": "T-spins",
                                                              "g": c["gravity"], "locktime": 30, "lockresets": 15, "allow180": True, "gravitymay20g": bool(c["handling"].get("may20gMode"))},
                                                 "game": {"falling": {"type": c["first"].lower()}, "bag": [x.lower() for x in c["queue_head"]],
                                                          "handling": dict(c["handling"]), "board": []}}}]
    g = c.get("garbage")
    for f in c["frames"]:
        if f["type"] == "ige":
            ig = f["ige"]
            if ig["kind"] == "interaction":
                ev.append({"frame": f["frame"], "type": "ige", "data": {"type": "interaction", "data": {"type": "garbage", "amt": ig["amt"], "iid": ig["iid"], "gameid": ig["gameid"], "size": ig["size"]}}})
            else:
                ev.append({"frame": f["frame"], "type": "ige", "data": {"type": "interaction_confirm", "data": {"type": "garbage", "iid": ig["iid"], "gameid": ig["gameid"]}}})
        else:
            ev.append({"frame": f["frame"], "type": f["type"], "data": dict({"key": f["key"], "subframe": f["subframe"]}, **({"hoisted": True} if f.get("hoisted") else {}))})
    opts = {}
    if g:
        opts = {"messiness_change": g["change"], "messiness_inner": g["within"], "messiness_nosame": g["nosame"], "garbagecap": g["capValue"], "openerphase": g["opener"]}
    ev[1]["data"]["options"].update(opts)
    lines = sum(l["lines"] for l in c["locks"])
    ev.append({"frame": c["locks"][-1]["frame"] + 1, "type": "end", "data": {}})
    return {"replay": {"rounds": [[{"username": "oracle", "replay": {"events": ev, "results": {"stats": {"piecesplaced": len(c["locks"]), "lines": lines}}}}]]}}


if __name__ == "__main__":
    d = json.loads((ROOT / "tests/fixtures/frames/frames.json").read_text(encoding="utf-8"))
    bad = 0
    for c in d["cases"]:
        rec = extract_rounds(to_ttrm(c))[0]
        pls = rec.placements
        ok = rec.queue_check == "match" and len(pls) >= len(c["locks"]) - 0
        ok = ok and all(p["rows_after"] == l["rows"] and p["lines"] == l["lines"] and p["spin"] == l["spin"] for p, l in zip(pls, c["locks"]))
        ok = ok and not [x for x in rec.drift if x["kind"] == "stat_mismatch" and x["stat"] in ("piecesplaced", "lines")] or False
        if not ok:
            bad += 1
            if bad <= 3:
                print(c["id"], rec.queue_check, len(pls), len(c["locks"]), rec.drift[:3], rec.warnings[:3])
    print(f"replay cases {len(d['cases'])}, failing {bad}")
    sys.exit(1 if bad else 0)
