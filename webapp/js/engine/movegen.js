// Reachable final placements (twin of core/movegen.py). Keys: Move {x,y,r,spin}; paths optional.
import { SPAWN } from './data.js';
import { cellsOf, fits } from './board.js';
import { detectSpin, rotate } from './spin.js';
import { makeRules } from './rules.js';

const ACTIONS = [['L', 0], ['R', 0], ['CW', 1], ['CCW', -1], ['R180', 2]];
const key = (x, y, r, sp) => `${x},${y},${r},${sp}`;

function search(rows, piece, rules, spawn) {
  const [sx, sy, sr] = spawn || SPAWN[piece];
  const parent = new Map();
  if (!fits(rows, piece, sx, sy, sr)) return parent;
  const start = [sx, sy, sr, 'none'];
  parent.set(key(...start), { s: start, from: null, act: null });
  const q = [start];
  for (let qi = 0; qi < q.length; qi++) {
    const s = q[qi];
    const [x, y, r] = s;
    const nxt = [];
    for (const [name, d] of ACTIONS) {
      if (name === 'L') { if (fits(rows, piece, x - 1, y, r)) nxt.push([name, [x - 1, y, r, 'none']]); }
      else if (name === 'R') { if (fits(rows, piece, x + 1, y, r)) nxt.push([name, [x + 1, y, r, 'none']]); }
      else {
        const res = rotate(rows, piece, [x, y, r], d, rules);
        if (res) { const [[nx, ny, nr], k] = res; nxt.push([name, [nx, ny, nr, detectSpin(rows, piece, [nx, ny, nr], r, k, rules)]]); }
      }
    }
    if (fits(rows, piece, x, y - 1, r)) {
      let ny = y - 1;
      while (fits(rows, piece, x, ny - 1, r)) ny--;
      nxt.push(['SD', [x, ny, r, 'none']]);
    }
    for (const [name, n] of nxt) {
      const k = key(...n);
      if (!parent.has(k)) { parent.set(k, { s: n, from: key(...s), act: name }); q.push(n); }
    }
  }
  return parent;
}

function pathOf(parent, k) {
  const out = [];
  for (let e = parent.get(k); e.from !== null; e = parent.get(e.from)) out.push(e.act);
  return out.reverse();
}

export function reachable(rows, piece, rules, { spawn = null, paths = false, dedupeCells = false } = {}) {
  rules = rules || makeRules();
  const parent = search(rows, piece, rules, spawn);
  const out = [];
  const seen = new Set();
  let states = [...parent.values()].map((e) => e.s);
  if (dedupeCells) states = states.slice().sort((a, b) => a[2] - b[2]);
  for (const s of states) {
    const [x, y, r, sp] = s;
    if (fits(rows, piece, x, y - 1, r)) continue;
    if (dedupeCells) {
      const ck = cellsOf(piece, x, y, r).map(String).sort().join('|') + sp;
      if (seen.has(ck)) continue;
      seen.add(ck);
    }
    out.push({ x, y, r, spin: sp, path: paths ? pathOf(parent, key(...s)).concat(['HD']) : null });
  }
  return out;
}

export function findPath(rows, piece, move, rules, spawn = null) {
  const parent = search(rows, piece, rules || makeRules(), spawn);
  const k = key(move.x, move.y, move.r, move.spin);
  return parent.has(k) ? pathOf(parent, k).concat(['HD']) : null;
}
