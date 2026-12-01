// Build Lab rules engine (JS twin of core/). ES module, DOM-free: works in Node and browsers.
// Coordinates: y=0 is the bottom, r=0..3, pose = fumen pivot (docs/SCHEMA.md). Rows: bit x = column x, rows[0] = bottom.
import { SHAPES, SPAWN, PIECES, WIDTH, HEIGHT } from './data.js';
import { cellsOf, fits, dropY, occupied, addGarbageRows, columnHeights, holes } from './board.js';
import { makeRules, rulesFromReplayOptions } from './rules.js';
import { rotate, detectSpin, kickTests } from './spin.js';
import { evaluateLock } from './attack.js';
import { applyLockRows } from './state.js';
import { reachable, findPath } from './movegen.js';
import { generateQueue, ParkMillerRNG } from './queue.js';
import * as fumen from './fumen.js';

export { SHAPES, SPAWN, PIECES, WIDTH, HEIGHT, cellsOf, fits, dropY, occupied, addGarbageRows, columnHeights, holes,
  makeRules, rulesFromReplayOptions, rotate, detectSpin, kickTests, evaluateLock, applyLockRows, reachable, findPath,
  generateQueue, ParkMillerRNG, fumen };

const num = (v) => (Number.isInteger(v) ? v : Math.round(v * 1e9) / 1e9);
const pose = (p) => [p.x, p.y, p.r];
const pd = (p) => ({ x: p[0], y: p[1], r: p[2] });
const rowsOf = (colors) => colors.map((s) => [...s].reduce((m, ch, x) => (ch !== '_' ? m | (1 << x) : m), 0));

// JSON in / JSON out entry point shared with core/api.py (parity fixtures).
export function runOp(op, inp) {
  const rules = makeRules(inp.rules ? { ...inp.rules, b2b_charging: inp.rules.b2b_charging ?? null } : undefined);
  switch (op) {
    case 'queue': return { queue: generateQueue(inp.seed, inp.n, inp.bagtype || '7-bag') };
    case 'kick': {
      const res = rotate(inp.rows, inp.piece, pose(inp.pose), inp.dir, rules);
      return { pose: res ? pd(res[0]) : null, kick_index: res ? res[1] : -1 };
    }
    case 'spin': return { spin: detectSpin(inp.rows, inp.piece, pose(inp.pose), inp.from_r, inp.kick_index, rules) };
    case 'place': {
      const [rows, garb, r] = applyLockRows(inp.rows, inp.garb || null, inp.piece, pose(inp.pose), inp.spin, inp.b2b, inp.combo, rules);
      return { cells: r.cells.map((c) => [c[0], c[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]), lines: r.lines, spin: r.spin, attack: num(r.attack),
        attack_events: r.attack_events.map(num), surge: r.surge, b2b: r.b2b, combo: r.combo, pc: r.pc,
        garbage_cleared: r.garbage_cleared, cleared_rows: r.cleared_rows, rows, garb };
    }
    case 'attack': {
      const ev = evaluateLock(inp.lines, inp.spin, inp.piece, inp.b2b, inp.combo, inp.pc, inp.garbage_cleared || 0, rules);
      return { attack: num(ev.attack), events: ev.events.map(num), surge: ev.surge, b2b: ev.b2b, combo: ev.combo };
    }
    case 'legal_moves': {
      const mv = reachable(inp.rows, inp.piece, rules).map(({ x, y, r, spin }) => ({ x, y, r, spin }));
      mv.sort((a, b) => a.x - b.x || a.y - b.y || a.r - b.r || (a.spin < b.spin ? -1 : a.spin > b.spin ? 1 : 0));
      return { moves: mv };
    }
    case 'fumen_decode': return { pages: fumen.decode(inp.fumen).map((p) => ({ ...p, rows: rowsOf(p.colors) })) };
    case 'fumen_encode': return { fumen: fumen.encode(inp.pages) };
    default: throw new Error('unsupported op: ' + op);
  }
}
