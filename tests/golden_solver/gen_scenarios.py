"""티어 측정용 합성 시나리오 생성(Python = tune.py와 같은 큐/가비지). 출력 JSON을 tests/js/solver_tier.mjs가 읽는다.
세트 A = tune.TRAIN_SEEDS + HOLDOUT_SEEDS (20개), 세트 B = 1000+37*i (i=0..19). 40피스, 7-bag, tune.garbage_schedule."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.queue import generate_queue  # noqa: E402
from solver import tune  # noqa: E402

PIECES = 40
sets = {"A": list(tune.TRAIN_SEEDS) + list(tune.HOLDOUT_SEEDS), "B": [1000 + 37 * i for i in range(20)]}
doc = {"pieces": PIECES, "sets": {k: [{"seed": s, "queue": generate_queue(s, PIECES + 20, "7-bag"),
                                        "garbage": tune.garbage_schedule(s, PIECES)} for s in v] for k, v in sets.items()}}
out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("tier_scenarios.json"))
out.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
print("wrote", out)
