// 수동 속도 측정 (테스트 아님): node tests/js/solver_speed.mjs [profile=fast] [pieces=100] [seeds=1,2,3] [reps=2]
// 가비지 없이 빈 보드에서 ghost run (JS 쪽). Python 쪽 짝: python tests/golden_solver/bench_py.py <같은 인자>
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { generateQueue } from '../../webapp/js/engine/queue.js';
import { makeRules } from '../../webapp/js/engine/rules.js';
import { Context, PROFILES } from '../../webapp/js/solver/beam.js';
import { ghostRun } from '../../webapp/js/solver/ghost.js';
import { parseWeights } from '../../webapp/js/solver/weights.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const [profile = 'fast', pieces = '100', seeds = '1,2,3', reps = '2', mode = 'none'] = process.argv.slice(2);
const W = parseWeights(fs.readFileSync(path.join(ROOT, 'solver', 'weights.json'), 'utf8'));
const prof = { ...PROFILES[profile], time_ms: 1e9 };
// 가비지 모드(양쪽 스크립트 동일 규칙): none | garbage(7피스마다 1~3줄) | heavy(3피스마다 2~3줄, 높은 스택/tier2 비중 큼)
const sched = (seed) => {
  const out = [];
  if (mode === 'none') return out;
  const [step, start] = mode === 'heavy' ? [3, 2] : [7, 6];
  for (let i = start, k = 0; i < +pieces - 1; i += step, k++) {
    out.push({ piece_index: i, lines: (mode === 'heavy' ? 2 : 1) + ((i + seed) % (mode === 'heavy' ? 2 : 3)), hole_x: (k * 5 + seed * 3) % 10 });
  }
  return out;
};
for (let rep = 0; rep < +reps; rep++) {
  for (const s of seeds.split(',').map(Number)) {
    const ctx = new Context(makeRules(), W, prof);
    const q = generateQueue(s, +pieces + 20, '7-bag');
    const t = performance.now();
    const { placements, info } = ghostRun(ctx, q, sched(s), +pieces);
    const sec = (performance.now() - t) / 1000;
    const atk = placements.reduce((a, p) => a + p.attack, 0);
    console.log(JSON.stringify({ lang: 'js', profile, mode, dead_at: info.dead_at, seed: s, rep, pieces: placements.length, sec: +sec.toFixed(3), nodes: ctx.nodes, nodes_per_s: Math.round(ctx.nodes / sec), attack: atk }));
  }
}
