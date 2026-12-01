"""Differential check: core._replay_frame.FrameSim vs triangle Engine.tick on synthetic key streams (garbage excluded).
Run: python tests/fixtures/check_frames.py   (exit code 1 on mismatch; use --verbose for details)"""
import json
import sys
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core._replay_frame import FrameSim, GarbageOpts, Handling, SimConfig  # noqa: E402
from core.queue import generate_queue  # noqa: E402
from core.rules import Rules  # noqa: E402


def run_case(c):
    q = generate_queue(c["seed"], 600)
    assert q[:1 + len(c["queue_head"])] == [c["first"]] + c["queue_head"], "queue head mismatch"
    cfg = SimConfig(rules=Rules(), handling=Handling.from_dict(c["handling"]), gravity=c["gravity"], may20g=bool(c["handling"].get("may20gMode")))
    g = c.get("garbage")
    gopts = GarbageOpts(messiness_change=g["change"], messiness_inner=g["within"], messiness_nosame=g["nosame"], seed=g["seed"],
                        cap_value=g["capValue"], opener_phase=g["opener"]) if g else None
    sim = FrameSim(cfg, q, garbage=gopts)
    frames = c["frames"]
    last = frames[-1]["frame"] if frames else 0
    byf = {k: list(g) for k, g in groupby(frames, key=lambda f: f["frame"])}
    f = 0
    while len(sim.locks) < len(c["locks"]) and f <= max(last, c["locks"][-1]["frame"] if c["locks"] else 0) + 1:
        for ev in byf.get(f, []):
            if ev["type"] == "ige":
                ig = ev["ige"]
                if ig["kind"] == "interaction":
                    sim.receive_garbage(ig["amt"], ig["size"], ig["iid"], ig["gameid"])
                else:
                    sim.confirm_garbage(ig["iid"], ig["gameid"], f)
                continue
            (sim.keydown(ev["key"], ev["subframe"], ev.get("hoisted", False)) if ev["type"] == "keydown" else sim.keyup(ev["key"], ev["subframe"]))
        sim.end_frame()
        f += 1
    bad = []
    for i, exp in enumerate(c["locks"]):
        if i >= len(sim.locks):
            bad.append((i, "missing lock")); break
        got = sim.locks[i]
        if got["rows_after"] != exp["rows"] or got["lines"] != exp["lines"] or got["spin"] != exp["spin"]:
            bad.append((i, {"exp": exp, "got": {k: got[k] for k in ("lines", "spin", "frame", "rows_after")}})); break
    return bad


if __name__ == "__main__":
    d = json.loads((ROOT / "tests/fixtures/frames/frames.json").read_text(encoding="utf-8"))
    nbad = 0
    for c in d["cases"]:
        bad = run_case(c)
        if bad:
            nbad += 1
            if "--verbose" in sys.argv or nbad <= 3:
                print(c["id"], c["handling"], c["gravity"], str(bad)[:400])
    print(f"frame cases {len(d['cases'])}, mismatching {nbad}")
    sys.exit(1 if nbad else 0)
