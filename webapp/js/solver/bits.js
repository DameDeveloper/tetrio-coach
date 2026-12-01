// Twin of solver/bits.py (Python is the source of truth). Rows: rows[0] = bottom, bit x = column x.
import { PIECES, SHAPES, WIDTH } from '../engine/data.js';

export const FULL = (1 << WIDTH) - 1;

function build() {
  const pre = {};
  for (const p of PIECES) {
    const seen = new Set();
    const out = [];
    for (let r = 0; r < 4; r++) {
      const sh = SHAPES[p][r];
      const mx = Math.min(...sh.map((d) => d[0])), my = Math.min(...sh.map((d) => d[1]));
      const norm = sh.map(([dx, dy]) => [dx - mx, dy - my]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).join('|');
      if (seen.has(norm)) continue;
      seen.add(norm);
      const minx = mx, maxx = Math.max(...sh.map((d) => d[0])), miny = my, maxy = Math.max(...sh.map((d) => d[1]));
      const cols = [];
      for (let c = minx; c <= maxx; c++) cols.push(c);
      const bottom = cols.map((c) => Math.min(...sh.filter((d) => d[0] === c).map((d) => d[1])));
      const masks = Array(maxy - miny + 1).fill(0);
      for (const [dx, dy] of sh) masks[dy - miny] |= 1 << (dx - minx);
      for (let x = 0 - minx; x < WIDTH - maxx; x++) {
        out.push({ x, r, c0: x + minx, cols, bottom, masks: masks.map((m) => m << (x + minx)), miny });
      }
    }
    pre[p] = out;
  }
  return pre;
}
export const PRE = build();

export function heights(rows) {
  const h = new Array(WIDTH).fill(0);
  let seen = 0;
  for (let y = rows.length - 1; y >= 0; y--) {
    let nw = rows[y] & ~seen & FULL;
    while (nw) {
      const b = nw & -nw;
      h[31 - Math.clz32(b)] = y + 1;
      nw ^= b;
    }
    seen |= rows[y];
    if (seen === FULL) break;
  }
  return h;
}

// OR masks into rows from y0 up, drop full rows. -> [newRows, lines]
export function lock(rows, masks, y0) {
  const top = y0 + masks.length;
  const nr = rows.slice();
  while (nr.length < top) nr.push(0);
  for (let i = 0; i < masks.length; i++) nr[y0 + i] |= masks[i];
  let lines = 0;
  for (let i = 0; i < masks.length; i++) if (nr[y0 + i] === FULL) lines++;
  let res = nr;
  if (lines) res = nr.filter((r) => r !== FULL);
  while (res.length && res[res.length - 1] === 0) res.pop();
  return [res, lines];
}

// [[x, y, r, newRows, lines], ...] hard-drop placements in PRE order
export function dropPlacements(rows, piece) {
  const h = heights(rows);
  const out = [];
  for (const e of PRE[piece]) {
    let y = 0;
    for (let i = 0; i < e.cols.length; i++) {
      const v = h[e.c0 + i] - e.bottom[i];
      if (v > y) y = v;
    }
    const [nr, lines] = lock(rows, e.masks, y + e.miny);
    out.push([e.x, y, e.r, nr, lines]);
  }
  return out;
}

export function lockCells(rows, cells) {
  let top = 0;
  for (const c of cells) if (c[1] + 1 > top) top = c[1] + 1;
  const nr = rows.slice();
  while (nr.length < top) nr.push(0);
  const touched = new Set();
  for (const [x, y] of cells) { nr[y] |= 1 << x; touched.add(y); }
  let lines = 0;
  for (const y of touched) if (nr[y] === FULL) lines++;
  let res = nr;
  if (lines) res = nr.filter((r) => r !== FULL);
  while (res.length && res[res.length - 1] === 0) res.pop();
  return [res, lines];
}
