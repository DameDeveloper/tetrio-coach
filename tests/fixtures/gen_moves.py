"""Generates tests/fixtures/parity/moves.json (op legal_moves) with the *Python* engine.
src is "hand" because no independent completeness oracle exists; soundness (each move+path replays to the same pose/spin in the
triangle Engine) is checked by tools/oracle/check_moves.mjs using the sidecar file written with --paths.
Run: python tests/fixtures/gen_moves.py [--paths /tmp/moves_paths.json]"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.movegen import reachable  # noqa: E402
from core.rules import Rules  # noqa: E402

rng = random.Random(20240607)
cases, sidecar = [], []
for i in range(80):
    h = rng.randint(2, 9)
    dens = rng.uniform(0.3, 0.8)
    rows = []
    for _ in range(h):
        m = sum(1 << x for x in range(10) if rng.random() < dens)
        rows.append(m if m != 1023 else m & ~(1 << rng.randrange(10)))
    piece = rng.choice("IOTSZLJ" + "TTT")
    mv = reachable(rows, piece, Rules(), paths=True)
    moves = sorted(mv, key=lambda m: (m.x, m.y, m.r, m.spin))
    cases.append({"id": f"moves-{i}", "op": "legal_moves", "in": {"rows": rows, "piece": piece},
                  "out": {"moves": [{"x": m.x, "y": m.y, "r": m.r, "spin": m.spin} for m in moves]},
                  "src": "hand", "note": "python-generated regression (Py/JS parity only; soundness via oracle check_moves.mjs)"})
    sidecar.append({"rows": rows, "piece": piece, "moves": [{"x": m.x, "y": m.y, "r": m.r, "spin": m.spin, "path": mv[m]} for m in moves]})
out = ROOT / "tests/fixtures/parity/moves.json"
out.write_text(json.dumps({"schema": "parity_fixture/1", "suite": "moves", "cases": cases}), encoding="utf-8")
if "--paths" in sys.argv:
    Path(sys.argv[sys.argv.index("--paths") + 1]).write_text(json.dumps(sidecar), encoding="utf-8")
print("moves cases", len(cases), "total moves", sum(len(c["out"]["moves"]) for c in cases))
