// Twin of solver/movegen.py: tier1 (hard drop, bit ops) + tier2 (engine reachable: tucks, spins, soft drop).
import { SHAPES } from '../engine/data.js';
import { reachable } from '../engine/movegen.js';
import { FULL, dropPlacements, lockCells } from './bits.js';

export const SAFE_HEIGHT = 17;

export function needsTier2(rows) {
  if (rows.length > SAFE_HEIGHT) return true;
  let covered = 0;
  for (let y = rows.length - 1; y >= 0; y--) {
    const r = rows[y];
    const ec = ~r & covered & FULL;
    if (ec) {
      const left = ((r << 1) | 1) & FULL;
      const right = (r >> 1) | (1 << 9);
      if (ec & ~(left & right)) return true;
    }
    covered |= r;
  }
  return false;
}

// -> [[x, y, r, spin, newRows, lines, tier], ...]. mode: 'auto' | 'fast' (tier1 only) | 'full' (always tier2)
export function placements(rows, piece, rules, mode = 'auto') {
  if (mode === 'fast' || (mode === 'auto' && !needsTier2(rows))) {
    return dropPlacements(rows, piece).map(([x, y, r, nr, lines]) => [x, y, r, 'none', nr, lines, 1]);
  }
  const out = [];
  for (const mv of reachable(rows, piece, rules, { dedupeCells: true })) {
    const cells = SHAPES[piece][mv.r].map(([dx, dy]) => [mv.x + dx, mv.y + dy]);
    const [nr, lines] = lockCells(rows, cells);
    out.push([mv.x, mv.y, mv.r, mv.spin, nr, lines, 2]);
  }
  return out;
}
