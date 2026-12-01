// Twin of solver/beam.py (root-fair beam search). Python is the source of truth: any divergence is a JS bug.
// Determinism: node-count limits + fixed tie-breaks; time_ms is a safety valve only (non-deterministic when hit).
import { SHAPES } from '../engine/data.js';
import { evaluateLock } from '../engine/attack.js';
import { makeRules } from '../engine/rules.js';
import * as bits from './bits.js';
import * as ev from './evaluate.js';
import * as movegen from './movegen.js';

export const PROFILES = {
  fast: { width: 16, depth: 6, max_nodes: 4500, tier2_depth: 1, time_ms: 5000 },
  fast_prune: { width: 16, depth: 6, max_nodes: 4500, tier2_depth: 1, time_ms: 5000, margin: 30 },
  default: { width: 60, depth: 6, max_nodes: 16000, tier2_depth: 2, time_ms: 15000 },
  deep: { width: 200, depth: 6, max_nodes: 60000, tier2_depth: 2, time_ms: 60000 },
};
const VISIBLE = 6;
export const DEAD = -1e6;
const MAX_ROWS = 22;
const MOVES_CACHE_MAX = 150000;

export class Cancelled extends Error {}

export const rkey = (rows) => String.fromCharCode.apply(null, rows);

const cmpRows = (a, b) => {
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i++) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  return a.length - b.length;
};

export class Context {
  // cancel: {isSet(): bool} or {cancelled: bool} or function
  constructor(rules, weights, profile, cancel = null) {
    this.rules = rules || makeRules();
    this.weights = weights;
    this.profile = profile;
    this.cancel = cancel;
    this.cache = new Map();
    this.rcache = new Map();
    this.ecache = new Map();
    this.nodes = 0;
    this.truncated = false;
    this.fastEval = ev.fastOk(weights);
  }

  isCancelled() {
    const c = this.cancel;
    if (!c) return false;
    if (typeof c === 'function') return !!c();
    if (typeof c.isSet === 'function') return !!c.isSet();
    return !!c.cancelled;
  }

  moves(rows, rk, piece, tier2) {
    const key = (tier2 ? '2' : '1') + piece + rk;
    let v = this.cache.get(key);
    if (v !== undefined) return v;
    v = movegen.placements(rows, piece, this.rules, tier2 ? 'auto' : 'fast');
    if (rows.length > movegen.SAFE_HEIGHT && !tier2) v = movegen.placements(rows, piece, this.rules, 'auto');
    // sort key (r, x, y, spin); stable
    v.sort((a, b) => a[2] - b[2] || a[0] - b[0] || a[1] - b[1] || (a[3] < b[3] ? -1 : a[3] > b[3] ? 1 : 0));
    for (const m of v) m[7] = rkey(m[4]);
    if (this.cache.size > MOVES_CACHE_MAX) this.cache.clear();
    this.cache.set(key, v);
    return v;
  }
}

function apply(ctx, piece, m, b2b, combo) {
  const lines = m[5], spin = m[3], nr = m[4];
  const pc = lines > 0 && nr.length === 0;
  const le = evaluateLock(lines, spin, piece, b2b, combo, pc, 0, ctx.rules);
  const k = `${lines},${spin},${le.attack},${b2b},${le.b2b},${pc}`;
  let rr = ctx.rcache.get(k);
  if (rr === undefined) {
    const rf = ev.rewardFeatures(lines, spin, le.attack, b2b, le.b2b, pc);
    rr = [rf, ev.reward(rf, ctx.weights)];
    ctx.rcache.set(k, rr);
  }
  return { nr, rew: rr[1], nb: le.b2b, nc: le.combo, info: [lines, le.attack, pc, rr[0]] };
}

function stateValue(ctx, rows, rk, hold, queue, q, limit, b2b) {
  if (ctx.fastEval) {
    let t = hold === 'T';
    if (!t) { const e = Math.min(q + 4, limit); for (let i = q; i <= e; i++) if (queue[i] === 'T') { t = true; break; } }
    return ev.cachedValue(ctx.ecache, ctx.weights, rows, rk, hold, t, b2b);
  }
  const f = ev.features(rows, hold, queue.slice(q, limit + 1), b2b);
  return ev.value(f, ctx.weights);
}

function options(queue, q, hold, limit, allowSame = false) {
  if (q > limit) return null;
  const opts = [[queue[q], hold, q + 1, false]];
  if (hold === null) {
    if (q + 1 <= limit) opts.push([queue[q + 1], queue[q], q + 2, true]);
  } else if (hold !== queue[q] || allowSame) {
    opts.push([hold, queue[q], q + 1, true]);
  }
  return opts;
}

const pieceCells = (piece, x, y, r) => SHAPES[piece][r].map(([dx, dy]) => [x + dx, y + dy]);

function rootMoveDict(piece, m, hold, info, b2bAfter, comboAfter) {
  const [lines, attack, pc] = info;
  return { piece, x: m[0], y: m[1], r: m[2], cells: pieceCells(piece, m[0], m[1], m[2]), hold, spin: m[3], lines,
    attack, b2b: b2bAfter, combo: comboAfter, pc };
}

// node = [val, rows, hold, q, b2b, combo, ridx, cum, rk]
const ckey = (rk, hold, b2b, combo, ridx) => `${hold === null ? '-' : hold}${Math.min(b2b, 2)},${Math.min(combo, 3)},${ridx},${rk}`;

export function search(ctx, rows, hold, b2b, combo, queue, q, force = null) {
  const prof = ctx.profile;
  const width = prof.width, depth = prof.depth;
  const rootKeep = Math.max(2 * width, 48);
  const limit = Math.min(q + VISIBLE - 1, queue.length - 1);
  rows = rows.slice();
  const t0 = performance.now();
  const deadline = t0 + prof.time_ms;
  const nodes0 = ctx.nodes;
  const fcells = force ? new Set(force.cells.map((c) => c[0] + ',' + c[1])) : null;
  const rk0 = rkey(rows);

  // --- root layer ---
  const roots = [];
  const cands = new Map();
  const opts = options(queue, q, hold, limit, !!(force && force.hold));
  if (opts === null) return { roots: [], nodes: 0, truncated: false };
  let foundForced = false;
  for (const [piece, nh, nq, hu] of opts) {
    for (const m of ctx.moves(rows, rk0, piece, true)) {
      const a = apply(ctx, piece, m, b2b, combo);
      if (a.nr.length > MAX_ROWS) continue;
      ctx.nodes++;
      let forced = false;
      if (force && hu === !!force.hold && piece === force.piece) {
        const cs = pieceCells(piece, m[0], m[1], m[2]);
        forced = cs.length === fcells.size && cs.every((c) => fcells.has(c[0] + ',' + c[1]));
      }
      const ridx = roots.length;
      roots.push({ move: rootMoveDict(piece, m, hu, a.info, a.nb, a.nc), forced, m, piece, rf: a.info[3] });
      foundForced = foundForced || forced;
      const rk = m[7];
      const val = a.rew + stateValue(ctx, a.nr, rk, nh, queue, nq, limit, a.nb);
      cands.set(ckey(rk, nh, a.nb, a.nc, ridx), [val, a.nr, nh, nq, a.nb, a.nc, ridx, a.rew, rk]);
    }
  }
  if (force && !foundForced) {
    const piece = force.piece;
    for (const [p2, nh, nq, hu] of opts) {
      if (hu === !!force.hold && p2 === piece) {
        const [nr, lines] = bits.lockCells(rows, force.cells);
        const spin = force.spin === undefined || force.spin === null ? 'none' : force.spin;
        const m = [null, null, null, spin, nr, lines, 0];
        const pcf = lines > 0 && nr.length === 0;
        const le = evaluateLock(lines, spin, piece, b2b, combo, pcf, 0, ctx.rules);
        const rf = ev.rewardFeatures(lines, spin, le.attack, b2b, le.b2b, pcf);
        const rew = ev.reward(rf, ctx.weights);
        const ridx = roots.length;
        const md = { piece, x: force.x ?? null, y: force.y ?? null, r: force.r ?? null,
          cells: force.cells.map((c) => [c[0], c[1]]), hold: hu, spin, lines, attack: le.attack, b2b: le.b2b,
          combo: le.combo, pc: pcf };
        roots.push({ move: md, forced: true, m, piece, rf });
        const rk = rkey(nr);
        const val = rew + stateValue(ctx, nr, rk, nh, queue, nq, limit, le.b2b);
        cands.set(ckey(rk, nh, le.b2b, le.combo, ridx), [val, nr, nh, nq, le.b2b, le.combo, ridx, rew, rk]);
        break;
      }
    }
  }
  let forcedIdx = null;
  for (let i = 0; i < roots.length; i++) if (roots[i].forced) { forcedIdx = i; break; }

  const margin = prof.margin === undefined ? null : prof.margin;
  const xdedupe = !!prof.xdedupe;

  const cmp = (a, b) => {
    if (a[0] !== b[0]) return a[0] > b[0] ? -1 : 1;
    if (a[6] !== b[6]) return a[6] - b[6];
    const ha = a[2] || '', hb = b[2] || '';
    if (ha !== hb) return ha < hb ? -1 : 1;
    return cmpRows(a[1], b[1]);
  };

  function select(cd, keep) {
    let items = Array.from(cd.values()).sort(cmp);
    if (xdedupe) {
      const seen = new Set();
      const uniq = [];
      for (const t of items) {
        const k = `${t[2] === null ? '-' : t[2]}${Math.min(t[4], 2)},${t[8]}`;
        if (seen.has(k) && t[6] !== forcedIdx) continue;
        seen.add(k);
        uniq.push(t);
      }
      items = uniq;
    }
    let n = Math.min(keep, items.length);
    if (margin !== null && items.length) {
      let c = 0;
      for (let i = 0; i < n; i++) if (items[i][0] >= items[0][0] - margin) c++;
      n = Math.max(1, c);
    }
    const beam = items.slice(0, n);
    if (forcedIdx !== null && !beam.some((t) => t[6] === forcedIdx)) {
      for (let i = n; i < items.length; i++) if (items[i][6] === forcedIdx) { beam.push(items[i]); break; }
    }
    return beam;
  }

  function run(beam, w, nodeLimit) {
    let final = beam;
    for (let ply = 1; ply < depth; ply++) {
      if (ctx.isCancelled()) throw new Cancelled();
      if (ctx.nodes >= nodeLimit) return [final, false];
      if (performance.now() > deadline) { ctx.truncated = true; return [final, false]; }
      const tier2 = ply < prof.tier2_depth;
      const cd = new Map();
      for (const [val0, brows, bh, bq, bb, bc, ridx, cum, brk] of beam) {
        const o = options(queue, bq, bh, limit);
        if (o === null) {
          const k = ckey(brk, bh, bb, bc, ridx);
          const old = cd.get(k);
          if (old === undefined || old[0] < val0) cd.set(k, [val0, brows, bh, bq, bb, bc, ridx, cum, brk]);
          continue;
        }
        for (const [piece, nh, nq] of o) {
          for (const m of ctx.moves(brows, brk, piece, tier2)) {
            const a = apply(ctx, piece, m, bb, bc);
            if (a.nr.length > MAX_ROWS) continue;
            ctx.nodes++;
            const cum2 = cum + a.rew;
            const rk = m[7];
            const k = ckey(rk, nh, a.nb, a.nc, ridx);
            const val = cum2 + stateValue(ctx, a.nr, rk, nh, queue, nq, limit, a.nb);
            const old = cd.get(k);
            if (old === undefined || old[0] < val) cd.set(k, [val, a.nr, nh, nq, a.nb, a.nc, ridx, cum2, rk]);
          }
        }
      }
      if (cd.size === 0) return [final, true];
      beam = select(cd, w);
      final = beam;
    }
    return [final, true];
  }

  let beam = select(cands, rootKeep);
  let [final, done1] = run(beam, width, nodes0 + prof.max_nodes);
  const st2 = prof.stage2;
  if (st2 && final.length && done1) {
    const v1 = new Map();
    for (const n of final) if (!v1.has(n[6]) || v1.get(n[6]) < n[0]) v1.set(n[6], n[0]);
    const cut = Math.max(...v1.values()) - st2.root_margin;
    const alive = new Set();
    for (const [r, v] of v1) if (v >= cut) alive.add(r);
    if (forcedIdx !== null) alive.add(forcedIdx);
    const cd2 = new Map();
    for (const [k, v] of cands) if (alive.has(v[6])) cd2.set(k, v);
    const beam2 = select(cd2, st2.root_keep === undefined ? rootKeep : st2.root_keep);
    const [final2, ok2] = run(beam2, st2.width, ctx.nodes + st2.max_nodes);
    if (ok2) final = final.concat(final2);
  }

  const best = new Map();
  for (const n of final) if (!best.has(n[6]) || best.get(n[6])[0] < n[0]) best.set(n[6], n);
  const out = [];
  for (const [ridx, n] of best) {
    const r = roots[ridx];
    out.push({ idx: ridx, move: r.move, value: n[0], forced: r.forced,
      leaf: { rows: n[1], hold: n[2], q: n[3], b2b: n[4], combo: n[5] }, m: r.m, rf: r.rf });
  }
  out.sort((a, b) => (a.value !== b.value ? (a.value > b.value ? -1 : 1) : a.idx - b.idx));
  if (forcedIdx !== null && !best.has(forcedIdx)) {
    const r = roots[forcedIdx];
    out.push({ idx: forcedIdx, move: r.move, value: DEAD, forced: true, leaf: null, m: r.m, rf: r.rf });
  }
  return { roots: out, nodes: ctx.nodes - nodes0, truncated: ctx.truncated };
}
