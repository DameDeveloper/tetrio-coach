// Python(solver/) <-> JS(webapp/js/solver/) 동일성 테스트. 골든: tests/golden_solver/solver_golden.json (gen_solver_golden.py).
// Python이 정답이다: 불일치는 JS 버그. SOLVER_GOLDEN=경로 로 다른 골든(예: --quick 산출물)을 쓸 수 있다.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import crypto from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { makeRules } from '../../webapp/js/engine/rules.js';
import { SHAPES } from '../../webapp/js/engine/data.js';
import * as bits from '../../webapp/js/solver/bits.js';
import * as ev from '../../webapp/js/solver/evaluate.js';
import * as mg from '../../webapp/js/solver/movegen.js';
import { Context, PROFILES, search } from '../../webapp/js/solver/beam.js';
import { ghostRun } from '../../webapp/js/solver/ghost.js';
import { parseWeights } from '../../webapp/js/solver/weights.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const GOLDEN = process.env.SOLVER_GOLDEN ?? path.join(ROOT, 'tests', 'golden_solver', 'solver_golden.json');
const G = JSON.parse(fs.readFileSync(GOLDEN, 'utf8'));
const W = parseWeights(fs.readFileSync(path.join(ROOT, 'solver', 'weights.json'), 'utf8'));

const sha = (f) => crypto.createHash('sha256').update(fs.readFileSync(path.join(ROOT, f))).digest('hex');
const dv = new DataView(new ArrayBuffer(8));
const hx = (v) => { dv.setFloat64(0, Number(v)); return dv.getBigUint64(0).toString(16).padStart(16, '0'); };
const rulesOf = (d) => makeRules(d);

test('golden is fresh (weights.json / solver sources unchanged since generation)', () => {
  for (const [f, h] of Object.entries(G.hashes)) {
    assert.equal(sha(f), h, `${f} changed after the golden was generated: run python tests/golden_solver/gen_solver_golden.py and re-verify JS`);
  }
});

test('PROFILES match Python', () => assert.deepEqual(PROFILES, G.profiles));

function rootLine(r) {
  const m = r.move;
  const n_ = (v) => (v === null || v === undefined ? 'n' : String(v));
  const lf = r.leaf === null ? 'none' : `${r.leaf.rows.join(',')}/${r.leaf.hold || '-'}/${r.leaf.q}/${r.leaf.b2b}/${r.leaf.combo}`;
  const cells = m.cells.map((c) => `${c[0]},${c[1]}`).join(';');
  return [r.idx, m.piece, n_(m.x), n_(m.y), n_(m.r), cells, m.hold ? 1 : 0, m.spin, m.lines, hx(m.attack), m.b2b, m.combo,
    m.pc ? 1 : 0, hx(r.value), r.forced ? 1 : 0, lf].join('|');
}
function summarize(res) {
  const lines = res.roots.map(rootLine);
  return { n_roots: lines.length, nodes: res.nodes, truncated: res.truncated,
    hash: crypto.createHash('sha256').update(lines.join('\n')).digest('hex'), top: lines.slice(0, 5) };
}
function checkStep(c, i, got, st) {
  assert.deepEqual({ n: got.nodes, nr: got.n_roots, top: got.top }, { n: st.nodes, nr: st.n_roots, top: st.top }, `${c.id} step ${i}`);
  assert.equal(got.hash, st.hash, `${c.id} step ${i}: full root list differs`);
}

for (const c of G.ghosts) {
  test(`ghost ${c.id}: per-step search identical (inputs from Python)`, () => {
    const ctx = new Context(rulesOf(c.rules), W, c.profile);
    c.steps.forEach((st, i) => {
      const res = search(ctx, st.rows, st.hold, st.b2b, st.combo, c.queue, st.q);
      checkStep(c, i, summarize(res), st);
    });
  });
  test(`ghost ${c.id}: whole ghost run identical`, () => {
    const ctx = new Context(rulesOf(c.rules), W, c.profile);
    const { placements, info } = ghostRun(ctx, c.queue, c.garbage, c.pieces);
    assert.deepEqual(info, c.info);
    assert.equal(placements.length, c.placements.length);
    placements.forEach((p, i) => {
      const e = c.placements[i];
      const got = { ...p, attack: hx(p.attack), cells: undefined };
      const want = { ...e, cells: undefined };
      delete got.cells; delete want.cells;
      assert.deepEqual(got, want, `${c.id} placement ${i}`);
      assert.deepEqual(p.cells, e.cells, `${c.id} placement ${i} cells`);
    });
  });
}

for (const c of G.forces) {
  test(`force ${c.id}: hints path identical`, () => {
    const ctx = new Context(rulesOf(c.rules), W, c.profile);
    c.steps.forEach((st, i) => {
      const res = search(ctx, st.rows, st.hold, st.b2b, st.combo, c.queue, st.q, st.force);
      checkStep(c, i, summarize(res), st);
    });
  });
}

test('unit: features / cached value / value / tier1 moves / tier2 placements', () => {
  for (const b of G.units.boards) {
    const f = ev.features(b.rows, null, [], 0);
    assert.deepEqual(f, b.features, `features rows=${b.rows}`);
    const cv = b.cv;
    assert.equal(hx(ev.cachedValue(new Map(), W, b.rows, String.fromCharCode(...b.rows), cv.hold, cv.tav, cv.b2b)), cv.v, `cachedValue rows=${b.rows}`);
    const fv = ev.features(b.rows, b.val.hold, b.val.queue, b.val.b2b);
    assert.equal(fv._t_avail, b.val.tav);
    assert.equal(hx(ev.value(fv, W)), b.val.v, `value rows=${b.rows}`);
    for (const [k, want] of Object.entries(b.moves)) {
      const p = k[0];
      if (k[1] === '1') {
        const got = bits.dropPlacements(b.rows, p).map(([x, y, r, nr, li]) => [x, y, r, nr, li]).sort(cmpArr);
        same(got, want, `tier1 ${p} rows=${b.rows}`);
      } else {
        const got = mg.placements(b.rows, p, rulesOf(G.ghosts[0].rules), 'auto').sort(cmpArr);
        same(got, want, `placements ${p} rows=${b.rows}`);
      }
    }
  }
});

function same(got, want, msg) {
  if (typeof want === 'string') assert.equal(crypto.createHash('sha256').update(JSON.stringify(got)).digest('hex'), want, msg);
  else assert.deepEqual(got, want, msg);
}

function cmpArr(a, b) {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const x = a[i], y = b[i];
    if (Array.isArray(x)) { const c = cmpArr(x, y); if (c) return c; continue; }
    if (x !== y) return x < y ? -1 : 1;
  }
  return a.length - b.length;
}

test('unit: reward features and reward (compensated sum like CPython 3.12)', () => {
  for (const c of G.units.reward) {
    const rf = ev.rewardFeatures(...c.in);
    assert.deepEqual(rf, c.rf);
    assert.equal(hx(ev.reward(rf, W)), c.reward, JSON.stringify(c.in));
  }
});

test('unit: lockCells', () => {
  for (const c of G.units.lock_cells) assert.deepEqual(bits.lockCells(c.rows, c.cells), c.out);
});

test('SHAPES sanity', () => assert.ok(SHAPES.T));
