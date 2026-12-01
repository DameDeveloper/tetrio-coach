// Lock + line clear + counters/attack (twin of core/state.py). rows/garb are not modified.
import { FULL, cellsOf } from './board.js';
import { evaluateLock } from './attack.js';
import { makeRules } from './rules.js';

export function applyLockRows(rows, garb, piece, pose, spin, b2b, combo, rules) {
  rules = rules || makeRules();
  const [x, y, r] = pose;
  const cs = cellsOf(piece, x, y, r);
  rows = rows.slice();
  garb = garb ? garb.slice() : rows.map(() => 0);
  while (garb.length < rows.length) garb.push(0);
  const top = Math.max(...cs.map((c) => c[1]));
  while (rows.length <= top) { rows.push(0); garb.push(0); }
  for (const [cx, cy] of cs) rows[cy] |= 1 << cx;
  const cleared = [];
  rows.forEach((m, i) => { if (m === FULL) cleared.push(i); });
  const gcl = cleared.filter((i) => garb[i]).length;
  if (cleared.length) {
    const keep = rows.map((_, i) => i).filter((i) => rows[i] !== FULL);
    rows = keep.map((i) => rows[i]);
    garb = keep.map((i) => garb[i]);
  }
  while (rows.length && rows[rows.length - 1] === 0) { rows.pop(); garb.pop(); }
  const pc = rows.length === 0 && cleared.length > 0;
  const ev = evaluateLock(cleared.length, spin, piece, b2b, combo, pc, gcl, rules);
  return [rows, garb, {
    cells: cs, lines: cleared.length, spin, attack: ev.attack, attack_raw: ev.attack_raw, surge: ev.surge,
    b2b: ev.b2b, combo: ev.combo, pc, garbage_cleared: gcl, cleared_rows: cleared, attack_events: ev.events,
  }];
}
