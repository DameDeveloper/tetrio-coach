// Twin of solver/evaluate.py (feature extraction, weighted value, reward). Python is the source of truth.
import { FULL } from './bits.js';

const W = 10;
export const ROW_KEYS = ['holes', 'hole_cover', 'overhang', 'height_excess', 'jeopardy', 'bumpiness', 'bumpiness_sq',
  'row_transitions', 'edge_well', 'mid_well'];
export const STATE_ORDER = [...ROW_KEYS, 'tsd_ready', 'tst_ready', 'hold_t', 'hold_i', 'b2b_level'];
const T_TERMS = new Set(['tsd_ready', 'tst_ready']);
const ROW_CACHE_MAX = 200000;

const pop = (v) => { let c = 0; while (v) { v &= v - 1; c++; } return c; };
const lowbit = (b) => 31 - Math.clz32(b);

function cell(rows, x, y) { return x >= 0 && x < W && y >= 0 && y < rows.length && ((rows[y] >> x) & 1) === 1; }
function colAbove(rows, c, from, n) {
  for (let yy = from; yy < n; yy++) if (cell(rows, c, yy)) return true;
  return false;
}

export function tslots(rows) {
  const n = rows.length;
  let tsd = 0, tst = 0;
  const exempt = new Set();
  for (let y = 0; y < n; y++) {
    const miss = FULL & ~rows[y];
    if (!miss || (miss & (miss - 1))) continue;
    const c = lowbit(miss);
    if (y + 1 < n && c >= 1 && c <= W - 2) {
      const x = c - 1;
      if ((FULL & ~rows[y + 1]) === (7 << x)) {
        const L = cell(rows, x, y + 2), R = cell(rows, x + 2, y + 2);
        if (L !== R && !cell(rows, c, y + 2) && !colAbove(rows, c, y + 3, n)) {
          tsd++;
          exempt.add(((L ? x : x + 2) << 8) | (y + 1));
        }
      }
    }
    if (y + 2 < n && (FULL & ~rows[y + 2]) === miss && !colAbove(rows, c, y + 3, n)) {
      const mid = FULL & ~rows[y + 1];
      for (const d of [-1, 1]) {
        if (c + d >= 0 && c + d < W && mid === (miss | (1 << (c + d)))) {
          tst++;
          exempt.add(((c + d) << 8) | (y + 1));
        }
      }
    }
  }
  return { tsd, tst, exempt };
}

// rows must be clean (10-bit masks, no trailing empty rows). Same fields as features(..., clean=True).
export function features(rows, hold = null, queue = [], b2b = 0) {
  const n = rows.length;
  const h = new Array(W).fill(0);
  let covered = 0, sealedN = 0, overN = 0, rt = 0;
  const overCells = [];
  const sealedTop = new Array(W).fill(-1);
  for (let y = n - 1; y >= 0; y--) {
    const r = rows[y];
    if (r !== FULL) {
      const w = 1 | (r << 1) | (1 << (W + 1));
      rt += pop((w ^ (w >> 1)) & ((1 << (W + 1)) - 1));
    }
    let nw = r & ~covered;
    while (nw) { const b = nw & -nw; h[lowbit(b)] = y + 1; nw ^= b; }
    const ec = ~r & covered & FULL;
    if (ec) {
      const left = ((r << 1) | 1) & FULL;
      const right = (r >> 1) | (1 << (W - 1));
      const sealed = ec & left & right;
      const over = ec & ~sealed;
      if (sealed) {
        sealedN += pop(sealed);
        let m = sealed;
        while (m) { const b = m & -m; const c = lowbit(b); if (sealedTop[c] < 0) sealedTop[c] = y; m ^= b; }
      }
      if (over) {
        overN += pop(over);
        let m = over;
        while (m) { const b = m & -m; overCells.push((lowbit(b) << 8) | y); m ^= b; }
      }
    }
    covered |= r;
  }
  let maxh = 0;
  if (n) for (let i = 0; i < W; i++) if (h[i] > maxh) maxh = h[i];
  let coverN = 0;
  for (let c = 0; c < W; c++) {
    const yh = sealedTop[c];
    if (yh < 0) continue;
    let s = 0;
    for (let yy = yh + 1; yy < n; yy++) s += (rows[yy] >> c) & 1;
    coverN += s < 6 ? s : 6;
  }
  let tsd = 0, tst = 0;
  if (n >= 2) {
    const slots = tslots(rows);
    if (overCells.length && slots.exempt.size) {
      for (const c of overCells) if (slots.exempt.has(c)) overN--;
    }
    tsd = slots.tsd; tst = slots.tst;
  }
  let wellCol = -1, wellDepth = 0;
  for (let c = 0; c < W; c++) {
    let dd;
    if (c === 0) dd = h[1] - h[0];
    else if (c === W - 1) dd = h[W - 2] - h[W - 1];
    else { dd = h[c - 1]; if (h[c + 1] < dd) dd = h[c + 1]; dd -= h[c]; }
    if (dd > wellDepth) { wellCol = c; wellDepth = dd; }
  }
  let hh = h;
  if (wellCol >= 0 && wellDepth >= 2) hh = h.slice(0, wellCol).concat(h.slice(wellCol + 1));
  else { wellCol = -1; wellDepth = 0; }
  let bump = 0, bumpSq = 0;
  for (let i = 0; i < hh.length - 1; i++) {
    const d = hh[i + 1] - hh[i];
    bump += d >= 0 ? d : -d;
    bumpSq += d * d;
  }
  let tAv = hold === 'T';
  if (!tAv) for (let i = 0; i < 5 && i < queue.length; i++) if (queue[i] === 'T') { tAv = true; break; }
  const wd4 = wellDepth < 4 ? wellDepth : 4;
  return {
    holes: sealedN, hole_cover: coverN, overhang: overN > 0 ? overN : 0,
    height_excess: maxh > 6 ? maxh - 6 : 0, jeopardy: maxh > 14 ? maxh - 14 : 0,
    bumpiness: bump, bumpiness_sq: bumpSq, row_transitions: rt,
    edge_well: wellCol === 0 || wellCol === W - 1 ? wd4 : 0,
    mid_well: wellCol !== -1 && wellCol !== 0 && wellCol !== W - 1 ? wd4 : 0,
    tsd_ready: tsd < 2 ? tsd : 2, tst_ready: tst < 1 ? tst : 1,
    hold_t: hold === 'T' ? 1 : 0, hold_i: hold === 'I' ? 1 : 0,
    b2b_level: Math.min(Math.max(b2b, 0), 3),
    _t_avail: tAv ? 1 : 0, _max_height: maxh,
  };
}

// value() twin: plain left-to-right accumulation in weights key order (f*wk*fac).
export function value(f, w) {
  const fac = f._t_avail === undefined || f._t_avail ? 1.0 : w.t_avail_factor;
  let total = 0.0;
  for (const k of Object.keys(w.state)) total += (f[k] || 0) * w.state[k] * (T_TERMS.has(k) ? fac : 1.0);
  return total;
}

export function fastOk(w) {
  const k = Object.keys(w.state);
  return k.length === STATE_ORDER.length && k.every((s, i) => s === STATE_ORDER[i]);
}

// cached_value twin. cache: Map rowsKey -> [base, tsd, tst]
export function cachedValue(cache, w, rows, rk, hold, tAv, b2b) {
  let p = cache.get(rk);
  if (p === undefined) {
    const f = features(rows, null, [], 0);
    const st = w.state;
    let base = 0.0;
    for (const k of ROW_KEYS) base += f[k] * st[k];
    p = [base, f.tsd_ready, f.tst_ready];
    if (cache.size > ROW_CACHE_MAX) cache.clear();
    cache.set(rk, p);
  }
  const st = w.state;
  const fac = tAv ? 1.0 : w.t_avail_factor;
  let total = p[0];
  total += p[1] * st.tsd_ready * fac;
  total += p[2] * st.tst_ready * fac;
  total += (hold === 'T' ? 1 : 0) * st.hold_t;
  total += (hold === 'I' ? 1 : 0) * st.hold_i;
  total += (b2b > 0 && b2b < 3 ? b2b : b2b >= 3 ? 3 : 0) * st.b2b_level;
  return total;
}

export function rewardFeatures(lines, spin, attack, b2bBefore, b2bAfter, pc) {
  const clear = lines > 0;
  const special = spin === 'mini' || spin === 'full' || lines >= 4;
  return {
    attack,
    b2b_keep: clear && special && b2bAfter >= 1 ? 1 : 0,
    b2b_break: clear && !special && b2bBefore >= 1 ? Math.min(Math.max(b2bBefore, 0), 4) : 0,
    plain_single: lines === 1 && spin === 'none' ? 1 : 0,
    plain_double: lines === 2 && spin === 'none' ? 1 : 0,
    pc: pc ? 1 : 0,
  };
}

// CPython 3.12 sum() of floats uses Neumaier compensated summation; reproduce it (start value int 0).
export function pySum(xs) {
  let f = 0.0, c = 0.0;
  for (const x of xs) {
    const t = f + x;
    if (Math.abs(f) >= Math.abs(x)) c += (f - t) + x; else c += (x - t) + f;
    f = t;
  }
  if (c !== 0 && Number.isFinite(c)) f += c;
  return f;
}

export function reward(rf, w) {
  return pySum(Object.keys(w.reward).map((k) => (rf[k] || 0) * w.reward[k]));
}
