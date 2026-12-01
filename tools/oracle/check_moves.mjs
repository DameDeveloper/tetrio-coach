// Dev-only soundness check: replay each Python-generated move path in the triangle Engine and compare pose + spin.
import fs from 'node:fs';
import fumen from 'tetris-fumen';
import { Engine, Tetromino, tetrominoes } from '@haelp/teto/engine';
const data = JSON.parse(fs.readFileSync(process.argv[2]));
const P = 'IOTSZLJ', ROTN = ['spawn', 'right', 'reverse', 'left'];
const T = {};
for (const p of P) {
  const m = tetrominoes[p.toLowerCase()].matrix; T[p] = { h: m.h, t: [] };
  for (let r = 0; r < 4; r++) {
    const box = m.data[r].map(([bx, by]) => [bx, m.h - 1 - by]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const fum = new fumen.Mino(p, ROTN[r], 0, 0).positions().map((c) => [c.x, c.y]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    T[p].t.push([box[0][0] - fum[0][0], box[0][1] - fum[0][1]]);
  }
}
const fromLoc = (p, loc, r) => [loc[0] + T[p].t[r][0], Math.floor(loc[1]) - (T[p].h - 1) + T[p].t[r][1], r];
const mk = () => new Engine({
  queue: { seed: 1, type: '7-bag', minLength: 10 }, board: { width: 10, height: 20, buffer: 20 }, kickTable: 'SRS+',
  options: { spinBonuses: 'all-mini+', comboTable: 'multiplier', garbageTargetBonus: 'none', clutch: false, garbageBlocking: 'none', stock: 0 },
  gravity: { value: 0.02, increase: 0, marginTime: 0 },
  garbage: { cap: { value: 8, marginTime: 0, increase: 0, absolute: 0, max: 40 }, messiness: { change: 0, within: 0, nosame: false, timeout: 0, center: false }, garbage: { speed: 20, holeSize: 1 }, multiplier: { value: 1, increase: 0, marginTime: 0 }, bombs: false, seed: 1, boardWidth: 10, rounding: 'down', openerPhase: 0, specialBonus: false },
  handling: { arr: 0, das: 5, dcd: 0, sdf: 41, safelock: false, cancel: false, may20g: true, irs: 'off', ihs: 'off' },
  pc: { garbage: 10, b2b: 0 }, b2b: { chaining: false, charging: false },
  misc: { movement: { infinite: false, lockResets: 15, lockTime: 30, may20G: true }, allowed: { spin180: true, hardDrop: true, hold: true, undo: false, retry: false }, infiniteHold: false, stride: false },
});
let n = 0, bad = 0;
for (const c of data) {
  for (const mv of c.moves) {
    const e = mk();
    e.board.state = Array.from({ length: 40 }, (_, y) => Array.from({ length: 10 }, (_, x) => (c.rows[y] >> x) & 1 ? { mino: 'z', connections: 0 } : null));
    e.falling = new Tetromino({ symbol: c.piece.toLowerCase(), initialRotation: 0, boardHeight: 20, boardWidth: 10 });
    e.lastSpin = null;
    for (const a of mv.path) {
      if (a === 'L') e.moveLeft(); else if (a === 'R') e.moveRight();
      else if (a === 'CW') e.rotateCW(); else if (a === 'CCW') e.rotateCCW(); else if (a === 'R180') e.rotate180();
      else if (a === 'SD') e.softDrop();
    }
    const pose = fromLoc(c.piece, e.falling.location, e.falling.rotation);
    const spin = e.lastSpin === 'normal' ? 'full' : e.lastSpin === 'mini' ? 'mini' : 'none';
    n++;
    if (pose[0] !== mv.x || pose[1] !== mv.y || pose[2] !== mv.r || spin !== mv.spin) { bad++; if (bad < 5) console.log('MISMATCH', c.piece, mv, pose, spin); }
  }
}
console.log('moves replayed', n, 'mismatches', bad);
