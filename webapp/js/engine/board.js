// Bit-mask rows: rows[0] = bottom, bit x = column x (twin of core/board.py). Pure functions on plain arrays.
import { HEIGHT, SHAPES, WIDTH } from './data.js';

export const FULL = (1 << WIDTH) - 1;

export function cellsOf(piece, x, y, r) {
  return SHAPES[piece][r].map(([dx, dy]) => [x + dx, y + dy]);
}

export function fits(rows, piece, x, y, r) {
  const n = rows.length;
  for (const [dx, dy] of SHAPES[piece][r]) {
    const cx = x + dx, cy = y + dy;
    if (cx < 0 || cx >= WIDTH || cy < 0 || cy >= HEIGHT) return false;
    if (cy < n && (rows[cy] >> cx) & 1) return false;
  }
  return true;
}

export function dropY(rows, piece, x, y, r) {
  while (fits(rows, piece, x, y - 1, r)) y--;
  return y;
}

// out of bounds counts as occupied (walls/floor); above the stack is empty
export function occupied(rows, x, y) {
  if (x < 0 || x >= WIDTH || y < 0 || y >= HEIGHT) return true;
  return y < rows.length && ((rows[y] >> x) & 1) === 1;
}

export function addGarbageRows(rows, garb, lines, holeX) {
  const row = FULL & ~(1 << holeX);
  const nr = Array(lines).fill(row).concat(rows);
  const ng = Array(lines).fill(row).concat(garb);
  while (ng.length < nr.length) ng.push(0);
  return [nr.slice(0, HEIGHT), ng.slice(0, HEIGHT), nr.slice(HEIGHT).some((m) => m !== 0)];
}

export function trimRows(rows) {
  const r = rows.slice();
  while (r.length && r[r.length - 1] === 0) r.pop();
  return r;
}

export function columnHeights(rows) {
  const hs = Array(WIDTH).fill(0);
  for (let y = rows.length - 1; y >= 0; y--) for (let x = 0; x < WIDTH; x++) if (!hs[x] && (rows[y] >> x) & 1) hs[x] = y + 1;
  return hs;
}

const pop = (v) => { let c = 0; while (v) { v &= v - 1; c++; } return c; };
export function holes(rows) {
  let seen = 0, h = 0;
  for (let y = rows.length - 1; y >= 0; y--) { h += pop(~rows[y] & seen & FULL); seen |= rows[y]; }
  return h;
}
