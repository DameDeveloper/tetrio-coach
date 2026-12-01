// Dev-only differential oracle generator. Spec reference: @haelp/teto 4.2.8 engine (MIT), tetris-fumen 1.1.3 (MIT).
// Uses only the offline engine; never touches any TETR.IO server APIs. Output: tests/fixtures/parity/*.json (committed).
import fs from 'node:fs';
import path from 'node:path';
import fumen from 'tetris-fumen';
import { Engine, Tetromino, tetrominoes, rngMap } from '@haelp/teto/engine';

const OUT = process.argv[2];
const NOTE = 'oracle @haelp/teto@4.2.8 engine';
let s = 20240607;
const rnd = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
const ri = (n) => Math.floor(rnd() * n);
const pick = (a) => a[ri(a.length)];
const P = 'IOTSZLJ';
const ROTN = ['spawn', 'right', 'reverse', 'left'];

// ---- geometry (derived independently from triangle box data + fumen positions)
const T = {};
for (const p of P) {
  const m = tetrominoes[p.toLowerCase()].matrix;
  T[p] = { h: m.h, w: m.w, t: [] };
  for (let r = 0; r < 4; r++) {
    const box = m.data[r].map(([bx, by]) => [bx, m.h - 1 - by]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const fum = new fumen.Mino(p, ROTN[r], 0, 0).positions().map((c) => [c.x, c.y]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    T[p].t.push([box[0][0] - fum[0][0], box[0][1] - fum[0][1]]);
  }
}
const cellsOf = (p, x, y, r) => new fumen.Mino(p, ROTN[r], x, y).positions().map((c) => [c.x, c.y]);
const toLoc = (p, [x, y, r]) => [x - T[p].t[r][0], y - T[p].t[r][1] + T[p].h - 1];
const fromLoc = (p, loc, r) => [loc[0] + T[p].t[r][0], Math.floor(loc[1]) - (T[p].h - 1) + T[p].t[r][1], r];

// ---- boards
const tile = (g) => ({ mino: g ? 'gb' : 'z', connections: 0 });
function randBoard(dens, withGarbage) {
  const h = 2 + ri(9);
  const st = Array.from({ length: 40 }, () => Array(10).fill(null));
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < 10; x++) if (rnd() < dens) st[y][x] = tile(withGarbage && rnd() < 0.4);
    if (st[y].every(Boolean)) st[y][ri(10)] = null;
  }
  return st;
}
const rowsOf = (st) => {
  const rows = st.map((r) => r.reduce((m, c, x) => (c ? m | (1 << x) : m), 0));
  const garb = st.map((r) => r.reduce((m, c, x) => (c && c.mino === 'gb' ? m | (1 << x) : m), 0));
  while (rows.length && rows[rows.length - 1] === 0) { rows.pop(); garb.pop(); }
  return [rows, garb];
};
const occ = (st, x, y) => x < 0 || x >= 10 || y < 0 || y >= 40 || !!st[y][x];
const fitsAt = (st, p, x, y, r) => cellsOf(p, x, y, r).every(([cx, cy]) => !occ(st, cx, cy));
function randPose(st, p) {
  for (let i = 0; i < 400; i++) {
    const pose = [ri(10), ri(14), ri(4)];
    if (fitsAt(st, p, ...pose)) return pose;
  }
  return null;
}
const pd = ([x, y, r]) => ({ x, y, r });
const mkTet = (p, pose) => {
  const t = new Tetromino({ symbol: p.toLowerCase(), initialRotation: pose[2], boardHeight: 20, boardWidth: 10 });
  const l = toLoc(p, pose); t.location = [l[0], l[1] + 0.04]; // fractional y like a live piece (see performKick)
  return t;
};

const mkEngine = (o = {}) => new Engine({
  queue: { seed: 1, type: '7-bag', minLength: 10 },
  board: { width: 10, height: 20, buffer: 20 },
  kickTable: o.kickTable || 'SRS+',
  options: { spinBonuses: 'T-spins', comboTable: 'multiplier', garbageTargetBonus: 'none', clutch: false, garbageBlocking: 'none', stock: 0, ...(o.options || {}) },
  gravity: { value: 0.02, increase: 0, marginTime: 0 },
  garbage: { cap: { value: 8, marginTime: 0, increase: 0, absolute: 0, max: 40 }, messiness: { change: 0, within: 0, nosame: false, timeout: 0, center: false }, garbage: { speed: 20, holeSize: 1 }, multiplier: { value: o.mult ?? 1, increase: 0, marginTime: 0 }, bombs: false, seed: 1, boardWidth: 10, rounding: 'down', openerPhase: 0, specialBonus: !!o.special },
  handling: { arr: 0, das: 5, dcd: 0, sdf: 41, safelock: false, cancel: false, may20g: true, irs: 'off', ihs: 'off' },
  pc: o.pc ?? { garbage: 10, b2b: 0 },
  b2b: { chaining: !!o.chaining, charging: o.charging ?? false },
  misc: { movement: { infinite: false, lockResets: 15, lockTime: 30, may20G: true }, allowed: { spin180: true, hardDrop: true, hold: true, undo: false, retry: false }, infiniteHold: false, stride: false },
});

const files = {};
const add = (suite, c) => (files[suite] ||= []).push({ src: 'oracle', note: NOTE, ...c });

// ---- queue
for (const seed of [0, 1, 2, 7, 123, 4242, 99999, 2147483646, 2147483647, 2147483648, 987654321, 3000000000]) {
  for (const bt of ['7-bag', '14-bag']) {
    const b = new rngMap[bt](seed); const q = [];
    while (q.length < 42) q.push(...b.next());
    add('queue', { id: `queue-${bt}-${seed}`, op: 'queue', in: { seed, n: 42, bagtype: bt }, out: { queue: q.slice(0, 42).map((x) => x.toUpperCase()) } });
  }
}

// ---- kick + spin
const SPIN_MODES = ['T-spins', 'T-spins+', 'all', 'all-mini', 'all+', 'all-mini+', 'mini-only', 'none'];
const spinCount = {};
let id = 0;
function genKickSpin(st, p, pose, dir, kickset, mode) {
  const [rows] = rowsOf(st);
  const tet = mkTet(p, pose);
  const res = tet.rotate(st, kickset, dir === -1 ? 3 : dir, true);
  const kicked = typeof res === 'object' ? res : null;
  const to = res ? fromLoc(p, tet.location, tet.rotation) : null;
  const k = res ? (kicked ? kicked.index + 1 : 0) : -1;
  add('kick', { id: `kick-${id++}`, op: 'kick', in: { rows, piece: p, pose: pd(pose), dir, rules: { kickset } }, out: { pose: to ? pd(to) : null, kick_index: k } });
  if (!res) return;
  const e = mkEngine({ kickTable: kickset, options: { spinBonuses: mode } });
  e.board.state = st;
  e.falling = mkTet(p, pose);
  e.lastSpin = null;
  const ok = dir === 1 ? e.rotateCW() : dir === -1 ? e.rotateCCW() : e.rotate180();
  if (!ok) return;
  const after = fromLoc(p, e.falling.location, e.falling.rotation);
  if (after.join() !== to.join()) throw new Error('engine/tetromino rotate mismatch');
  const spin = e.lastSpin === 'normal' ? 'full' : e.lastSpin === 'mini' ? 'mini' : 'none';
  const fin = kicked && p === 'T' && Math.abs(kicked.kick[0]) === 1 && kicked.kick[1] === -2;
  const key = spin + (fin ? '+fin' : '');
  spinCount[key] = (spinCount[key] || 0) + 1;
  add('spin', { id: `spin-${id++}`, op: 'spin', in: { rows, piece: p, pose: pd(after), from_r: pose[2], kick_index: k, rules: { spin_mode: mode, kickset } }, out: { spin } });
}
for (let n = 0; n < 9000 && files.kick?.length !== 1000; n++) {
  const st = randBoard(0.25 + rnd() * 0.5, false);
  const p = pick(P.split('').concat(['T', 'T', 'T']));
  const pose = randPose(st, p);
  if (!pose) continue;
  if (p === 'T' && rnd() < 0.85) { // bias toward T-spin-like situations: occupy corners around the pivot
    const cs = cellsOf(p, ...pose).map(String);
    for (const [dx, dy] of [[-1, 1], [1, 1], [-1, -1], [1, -1]]) {
      const cx = pose[0] + dx, cy = pose[1] + dy;
      if (rnd() < 0.7 && cx >= 0 && cx < 10 && cy >= 0 && !cs.includes(String([cx, cy]))) st[cy][cx] = tile(false);
    }
    // fill the rest of the rows below the pose so that the piece rests (immobile-ish)
    for (const [cx, cy] of [[pose[0], pose[1] - 1], [pose[0] - 1, pose[1]], [pose[0] + 1, pose[1]]]) if (rnd() < 0.5 && cx >= 0 && cx < 10 && cy >= 0 && !cs.includes(String([cx, cy]))) st[cy][cx] = tile(false);
  }
  genKickSpin(st, p, pose, pick([1, -1, 2]), pick(['SRS+', 'SRS']), pick(SPIN_MODES));
}
// fin/TST sweep: enumerate T poses/rotations on dense random boards and keep kicks with (+-1,-2) on 2/0 -> 3/1 transitions
for (let n = 0, got = 0; n < 6000 && got < 200; n++) {
  const st = randBoard(0.4 + rnd() * 0.45, false);
  for (let k = 0; k < 400; k++) {
    const pose = [ri(10), ri(10), ri(4)];
    if (!fitsAt(st, 'T', ...pose)) continue;
    const dir = pick([1, -1]);
    const to = (pose[2] + dir + 4) % 4;
    if (!([[2, 3], [0, 3], [2, 1], [0, 1]].some(([f, t]) => f === pose[2] && t === to))) continue;
    const t2 = mkTet('T', pose);
    const res = t2.rotate(st, 'SRS+', dir === -1 ? 3 : dir, true);
    if (typeof res !== 'object' || !(Math.abs(res.kick[0]) === 1 && res.kick[1] === -2)) continue;
    genKickSpin(st, 'T', pose, dir, 'SRS+', pick(['T-spins', 'T-spins', 'all', 'all-mini+']));
    got++;
  }
}

// ---- place + attack
const COMBO = ['multiplier', 'classic guideline', 'modern guideline', 'none'];
for (let n = 0; n < 6000 && (files.place?.length || 0) < 900; n++) {
  const st = randBoard(0.5 + rnd() * 0.45, true);
  const p = pick(P.split(''));
  let pose = randPose(st, p);
  if (!pose) continue;
  while (fitsAt(st, p, pose[0], pose[1] - 1, pose[2])) pose[1]--;
  const cells = cellsOf(p, ...pose);
  const [rows, garb] = rowsOf(st);
  // cleared rows computed independently
  const after = st.map((r) => r.slice());
  for (const [cx, cy] of cells) after[cy][cx] = tile(false);
  const clearedRows = after.map((r, y) => (r.every(Boolean) ? y : -1)).filter((y) => y >= 0);
  const spin = rnd() < 0.5 ? 'none' : pick(['mini', 'full']);
  const b2b = ri(8) - 1, combo = ri(9) - 1;
  const co = { options: { comboTable: pick(COMBO) }, chaining: rnd() < 0.3, special: rnd() < 0.4, mult: pick([1, 1, 1.5]) };
  co.charging = rnd() < 0.5 ? { at: pick([2, 4]), base: pick([0, 1, 4]) } : false;
  co.pc = rnd() < 0.15 ? false : { garbage: pick([5, 10]), b2b: pick([0, 0, 2]) };
  const e = mkEngine(co);
  e.board.state = st;
  e.falling = mkTet(p, pose);
  e.stats.b2b = b2b; e.stats.combo = combo;
  e.lastSpin = spin === 'full' ? 'normal' : spin === 'mini' ? 'mini' : null;
  const res = e.hardDrop();
  const [nrows, ngarb] = rowsOf(e.board.state);
  const events = res.rawGarbage;
  const rules = { combo_table: co.options.comboTable, b2b_chaining: co.chaining, b2b_charging: co.charging ? [co.charging.at, co.charging.base] : null, garbage_multiplier: co.mult, garbage_special_bonus: co.special, pc_garbage: co.pc ? co.pc.garbage : 0, pc_b2b: co.pc ? co.pc.b2b : 0 };
  const attack = events.reduce((a, b) => a + b, 0);
  const pc = res.lines > 0 && nrows.length === 0;
  const outSpin = res.spin === 'normal' ? 'full' : res.spin === 'mini' ? 'mini' : 'none';
  add('place', { id: `place-${id++}`, op: 'place', in: { rows, garb, piece: p, pose: pd(pose), spin, b2b, combo, rules }, out: { cells: cells.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]), lines: res.lines, spin: outSpin, attack, attack_events: events, surge: res.surge, b2b: res.stats.b2b, combo: res.stats.combo, pc, garbage_cleared: res.garbageCleared, cleared_rows: clearedRows, rows: nrows, garb: ngarb } });
  if (n % 3 === 0) add('attack', { id: `attack-${id++}`, op: 'attack', in: { lines: res.lines, spin: outSpin, piece: p, b2b, combo, pc, garbage_cleared: res.garbageCleared, rules }, out: { attack, events, surge: res.surge, b2b: res.stats.b2b, combo: res.stats.combo } });
}

fs.mkdirSync(OUT, { recursive: true });
for (const [suite, cases] of Object.entries(files)) {
  fs.writeFileSync(path.join(OUT, `${suite}.json`), JSON.stringify({ schema: 'parity_fixture/1', suite, cases }));
  console.log(suite, cases.length);
}
console.log('spin outcomes', spinCount);
