"""Python 쪽 속도 측정 짝: python tests/golden_solver/bench_py.py [profile=fast] [pieces=100] [seeds=1,2,3] [reps=2]
tests/js/solver_speed.mjs와 같은 입력(가비지 없음, 빈 보드 ghost run, time_ms 무제한). CPU 시간(process_time)도 함께 출력."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.queue import generate_queue  # noqa: E402
from core.rules import Rules  # noqa: E402
from solver import beam, bot, evaluate as ev  # noqa: E402

profile, pieces, seeds, reps, mode = (sys.argv[1:] + ["fast", "100", "1,2,3", "2", "none"][len(sys.argv) - 1:])[:5]
w = ev.load_weights()


def sched(seed):  # tests/js/solver_speed.mjs와 동일 규칙
    if mode == "none":
        return []
    step, start = (3, 2) if mode == "heavy" else (7, 6)
    base, mod = (2, 2) if mode == "heavy" else (1, 3)
    return [{"piece_index": i, "lines": base + (i + seed) % mod, "hole_x": (k * 5 + seed * 3) % 10}
            for k, i in enumerate(range(start, int(pieces) - 1, step))]


prof = {**beam.PROFILES[profile], "time_ms": 10 ** 9}
for rep in range(int(reps)):
    for s in map(int, seeds.split(",")):
        ctx = beam.Context(Rules(), w, prof)
        q = generate_queue(s, int(pieces) + 20, "7-bag")
        t, c = time.perf_counter(), time.process_time()
        pls, _, info = bot.ghost_run(ctx, q, sched(s), int(pieces))
        sec, cpu = time.perf_counter() - t, time.process_time() - c
        print(json.dumps({"lang": "py", "profile": profile, "mode": mode, "dead_at": info["dead_at"], "seed": s, "rep": rep, "pieces": len(pls), "sec": round(sec, 3), "cpu": round(cpu, 3),
                          "nodes": ctx.nodes, "nodes_per_s": round(ctx.nodes / sec), "attack": sum(p["attack"] for p in pls)}))
