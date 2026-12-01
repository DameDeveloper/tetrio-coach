// 수동 측정: node tests/js/solver_tier.mjs <profileSpec>[,<profileSpec>...]  (시나리오: tests/golden_solver/tier_scenarios.json)
// profileSpec = 이름(fast|fast_prune|default|deep) 또는 w<폭>n<노드>[t<tier2_depth>][m<margin>]  예: w32n9500, w100n30000t2
// 출력: 세트(A,B)별 공격/피스(총공격/총피스), 사망 수, 평균 구멍, 시드 표준편차, 초. 합성 데이터 기준.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { makeRules } from '../../webapp/js/engine/rules.js';
import { Context, PROFILES } from '../../webapp/js/solver/beam.js';
import { ghostRun } from '../../webapp/js/solver/ghost.js';
import { parseWeights } from '../../webapp/js/solver/weights.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const W = parseWeights(fs.readFileSync(path.join(ROOT, 'solver', 'weights.json'), 'utf8'));
const SC = JSON.parse(fs.readFileSync(path.join(ROOT, 'tests', 'golden_solver', 'tier_scenarios.json'), 'utf8'));
const BENCH = JSON.parse(fs.readFileSync(path.join(ROOT, 'training', 'models', 'tier_benchmarks_all.json'), 'utf8'));
const tiers = Object.fromEntries(Object.entries(BENCH).filter(([, v]) => v.pps?.mean).map(([k, v]) => [k, v.apm.mean / (v.pps.mean * 60)]));
const nearest = (x) => Object.entries(tiers).sort((a, b) => Math.abs(a[1] - x) - Math.abs(b[1] - x))[0];

function spec(s) {
  if (PROFILES[s]) return { ...PROFILES[s], time_ms: 1e9 };
  const m = /^w(\d+)n(\d+)(?:t(\d+))?(?:m(\d+))?$/.exec(s);
  if (!m) throw new Error('bad profile ' + s);
  const p = { width: +m[1], depth: 6, max_nodes: +m[2], tier2_depth: m[3] ? +m[3] : 1, time_ms: 1e9 };
  if (m[4]) p.margin = +m[4];
  return p;
}

for (const s of process.argv[2].split(',')) {
  const prof = spec(s);
  const row = { profile: s };
  for (const [name, set] of Object.entries(SC.sets)) {
    const t = performance.now();
    let atk = 0, n = 0, dead = 0, holes = 0;
    const per = [];
    for (const sc of set) {
      const ctx = new Context(makeRules(), W, prof);
      const { placements, info } = ghostRun(ctx, sc.queue, sc.garbage, SC.pieces);
      const a = placements.reduce((x, p) => x + p.attack, 0);
      atk += a; n += placements.length; dead += info.dead_at !== null ? 1 : 0;
      holes += placements.length ? placements[placements.length - 1].holes : 0;
      per.push(placements.length ? a / placements.length : 0);
    }
    const mean = per.reduce((x, y) => x + y, 0) / per.length;
    const sd = Math.sqrt(per.reduce((x, y) => x + (y - mean) ** 2, 0) / (per.length - 1));
    const app = atk / Math.max(n, 1);
    const [tier, tv] = nearest(app);
    row[name] = { app: +app.toFixed(4), seed_sd: +sd.toFixed(3), dead, avg_holes: +(holes / set.length).toFixed(2), tier, tier_app: +tv.toFixed(3), sec: +((performance.now() - t) / 1000).toFixed(1) };
  }
  console.log(JSON.stringify(row));
}
console.log('tiers', JSON.stringify(Object.fromEntries(Object.entries(tiers).map(([k, v]) => [k, +v.toFixed(3)]))));
