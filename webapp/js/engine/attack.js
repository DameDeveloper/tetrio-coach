// Attack calculation (twin of core/attack.py; derived from triangle.js, MIT (c) 2025 halp). b2b/combo passed in are values *before* the lock (-1 = none).
import { COMBO_TABLES } from './rules.js';

const BASE = [0, 0, 1, 2, 4, 5];
const SPIN_BASE = [[0, 0], [0, 2], [1, 4], [2, 6], [10, 10], [12, 12]]; // lines -> [mini, full]

export function baseAttack(lines, spin) {
  if (spin === 'none') return lines <= 5 ? BASE[lines] : 5 + (lines - 5);
  const [mini, full] = lines <= 5 ? SPIN_BASE[lines] : [12 + 2 * (lines - 5), 12 + 2 * (lines - 5)];
  return spin === 'mini' ? mini : full;
}
const rnd = (v, rules) => (rules.rounding === 'down' ? Math.floor(v) : v);

export function evaluateLock(lines, spin, piece, b2b, combo, pc, garbageCleared, rules) {
  let broke = false;
  if (lines > 0) {
    combo += 1;
    const qualifies = spin !== 'none' || lines >= 4;
    if (pc && rules.pc_garbage && rules.pc_b2b) b2b += rules.pc_b2b;
    else if (qualifies) b2b += 1;
    else { broke = b2b; b2b = -1; }
  } else combo = -1;

  let g = baseAttack(lines, spin);
  const cb = Math.max(combo, 0), bb = Math.max(b2b, 0);
  if (lines > 0 && bb > 0) {
    if (rules.b2b_chaining) {
      const lg = Math.log1p(bb * 0.8);
      g += Math.floor(1 + lg) + (bb === 1 ? 0 : (1 + (lg % 1)) / 3);
    } else g += 1;
  }
  if (cb > 0) {
    if (rules.combo_table === 'multiplier') {
      g *= 1 + 0.25 * cb;
      if (cb > 1) g = Math.max(Math.log1p(cb * 1.25), g);
    } else {
      const t = COMBO_TABLES[rules.combo_table] || [0];
      g += t[Math.max(0, Math.min(cb - 1, t.length - 1))];
    }
  }
  const special = rules.garbage_special_bonus && garbageCleared > 0 && (spin !== 'none' || lines >= 4) ? 1 : 0;
  let events = [], raw = 0, surge = 0;
  if (g > 0 || special > 0) { const v = g * rules.garbage_multiplier + special; raw += v; events.push(rnd(v, rules)); }
  if (broke !== false && rules.b2b_charging && broke + 1 > rules.b2b_charging[0]) {
    const [at, base] = rules.b2b_charging;
    surge = Math.floor((broke - at + base + 1) * rules.garbage_multiplier);
    const third = Math.round(surge / 3);
    events = [third, third, surge - 2 * third].concat(events);
    raw += surge;
  }
  if (pc && rules.pc_garbage) { const v = rules.pc_garbage * rules.garbage_multiplier; raw += v; events.push(rnd(v, rules)); }
  events = events.filter((e) => e > 0);
  return { attack: events.reduce((a, b) => a + b, 0), attack_raw: raw, events, surge, b2b, combo };
}
