// fumen v115 codec (twin of core/fumen.py; derived from the fumen v115 format as implemented in tetris-fumen (MIT, (c) 2019 knewjade); also used as differential oracle).
// Page: {colors:[10-char rows bottom-first]|null, under, op:{piece,x,y,r}|null, comment, flags:{lock,mirror,colorize,rise}}
import { cellsOf } from './board.js';

const TABLE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
const COMMENT = ' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~';
const NUM = { _: 0, I: 1, L: 2, O: 3, Z: 4, T: 5, J: 6, S: 7, X: 8 };
const CHR = Object.fromEntries(Object.entries(NUM).map(([k, v]) => [v, k]));
const ROT_ENC = [2, 1, 0, 3];
const ROT_DEC = [2, 1, 0, 3].reduce((a, v, i) => { a[v] = i; return a; }, []);
const W = 10, TOP = 23, NB = (TOP + 1) * W;
const POS_ADJ = { O3: [-1, 1], O2: [-1, 0], O0: [0, 1], I2: [-1, 0], I3: [0, 1], S0: [0, 1], S1: [1, 0], Z0: [0, 1], Z3: [-1, 0] };

const emptyField = () => [Array.from({ length: TOP }, () => Array(W).fill(0)), Array(W).fill(0)];
const copyField = (f) => [f[0].map((r) => r.slice()), f[1].slice()];
function fill(field, piece, x, y, r) {
  for (const [cx, cy] of cellsOf(piece, x, y, r)) if (cx >= 0 && cx < W && cy >= 0 && cy < TOP) field[0][cy][cx] = NUM[piece];
}
function clear(field) {
  const rows = field[0].filter((r) => !r.every((v) => v));
  while (rows.length < TOP) rows.push(Array(W).fill(0));
  field[0] = rows;
}
function toColors(field) {
  const rows = field[0].map((r) => r.map((v) => CHR[v]).join(''));
  while (rows.length && rows[rows.length - 1] === '_'.repeat(W)) rows.pop();
  return [rows, field[1].map((v) => CHR[v]).join('')];
}
function fromColors(colors, under) {
  const rows = colors.map((s) => [...s.padEnd(W, '_').slice(0, W)].map((c) => NUM[c]));
  while (rows.length < TOP) rows.push(Array(W).fill(0));
  return [rows.slice(0, TOP), [...(under || '_'.repeat(W)).padEnd(W, '_').slice(0, W)].map((c) => NUM[c])];
}
const applyEnd = (cur, op, lock, rise, mirror) => {
  if (!lock) return cur;
  if (op) fill(cur, op.piece, op.x, op.y, op.r);
  clear(cur);
  if (rise) cur = [[cur[1].slice()].concat(cur[0]).slice(0, TOP), Array(W).fill(0)];
  if (mirror) cur = [cur[0].map((r) => r.slice().reverse()), cur[1]]; // garbage row is not mirrored (matches tetris-fumen)
  return cur;
};

export function decode(fumen) {
  const s = fumen.split('&')[0];
  const m = /[vmd]115@/.exec(s);
  if (!m) throw new Error(/[vmd]110@/.test(s) ? 'v110 fumen is not supported' : 'Unsupported fumen version');
  const vals = [...s.slice(m.index + m[0].length)].filter((c) => !'? \t\r\n'.includes(c)).map((c) => TABLE.indexOf(c));
  let pos = 0;
  const poll = (n) => {
    let v = 0;
    for (let k = 0; k < n; k++) {
      if (pos >= vals.length) throw new Error('Unexpected fumen');
      v += vals[pos++] * 64 ** k;
    }
    return v;
  };
  const pages = [];
  let field = emptyField(), repeat = -1, lastComment = '';
  while (pos < vals.length) {
    let cur = copyField(field);
    if (repeat > 0) repeat--;
    else {
      let n = 0, changed = true;
      while (n < NB) {
        const d = poll(2), diff = Math.floor(d / NB), cnt = d % NB;
        if (diff === 8 && cnt === NB - 1) changed = false;
        for (let k = 0; k <= cnt; k++, n++) {
          const y = TOP - Math.floor(n / W) - 1, x = n % W;
          if (y >= 0) cur[0][y][x] += diff - 8; else cur[1][x] += diff - 8;
        }
      }
      if (!changed) repeat = poll(1);
    }
    let a = poll(3);
    const ptype = a % 8; a = Math.floor(a / 8);
    const rot = ROT_DEC[a % 4]; a = Math.floor(a / 4);
    const coord = a % NB; a = Math.floor(a / NB);
    const rise = a % 2, mirror = Math.floor(a / 2) % 2, color = Math.floor(a / 4) % 2, hasComment = Math.floor(a / 8) % 2, lock = 1 - (Math.floor(a / 16) % 2);
    const piece = CHR[ptype];
    let op = null;
    if (ptype !== 0 && ptype !== 8) {
      const [ax, ay] = POS_ADJ[piece + rot] || [0, 0];
      op = { piece, x: (coord % W) - ax, y: TOP - Math.floor(coord / W) - 1 - ay, r: rot };
    }
    if (hasComment) {
      const ln = poll(2);
      let txt = '';
      for (let g = 0; g < Math.floor((ln + 3) / 4); g++) {
        let v = poll(5);
        for (let k = 0; k < 4; k++) { const c = v % 96; txt += c < COMMENT.length ? COMMENT[c] : '?'; v = Math.floor(v / 96); }
      }
      lastComment = unescape(txt.slice(0, ln));
    }
    const [colors, under] = toColors(cur);
    pages.push({ colors, under, op, comment: lastComment, flags: { lock: !!lock, mirror: !!mirror, colorize: !!color, rise: !!rise } });
    field = applyEnd(cur, op, lock, rise, mirror);
  }
  return pages;
}

function encodeField(prev, cur) {
  const diff = (i) => {
    const y = TOP - Math.floor(i / W) - 1, x = i % W;
    return (y >= 0 ? cur[0][y][x] - prev[0][y][x] : cur[1][x] - prev[1][x]) + 8;
  };
  const out = [];
  const push2 = (v) => { out.push(v % 64, Math.floor(v / 64)); };
  let pd = diff(0), cnt = -1;
  for (let i = 0; i < NB; i++) {
    const d = diff(i);
    if (d !== pd) { push2(pd * NB + cnt); cnt = 0; pd = d; } else cnt++;
  }
  push2(pd * NB + cnt);
  return [!(pd === 8 && cnt === NB - 1), out];
}

export function encode(pages) {
  const buf = [];
  const push = (v, n) => { for (let k = 0; k < n; k++) { buf.push(v % 64); v = Math.floor(v / 64); } };
  let lastRep = -1, prev = emptyField(), prevComment = '';
  pages.forEach((pg, i) => {
    const flags = { lock: true, colorize: i === 0, mirror: false, rise: false, ...(pg.flags || {}) };
    let cur = pg.colors != null ? fromColors(pg.colors, pg.under) : copyField(prev);
    const [changed, vals] = encodeField(prev, cur);
    if (changed) { buf.push(...vals); lastRep = -1; }
    else if (lastRep < 0 || buf[lastRep] === 63) { buf.push(...vals, 0); lastRep = buf.length - 1; }
    else buf[lastRep]++;
    const op = pg.op || null;
    const cm = pg.comment ?? null;
    const cc = cm !== null && (i !== 0 || cm !== '') ? cm : null;
    let nxt = null;
    if (cc !== null && prevComment !== cc) { nxt = cc; prevComment = cc; } else if (cm === null) prevComment = null;
    let x = 0, y = 22, rot = 0, ptype = 0;
    if (op) {
      const [ax, ay] = POS_ADJ[op.piece + op.r] || [0, 0];
      x = op.x + ax; y = op.y + ay; rot = ROT_ENC[op.r]; ptype = NUM[op.piece];
    }
    let v = flags.lock ? 0 : 1;
    for (const b of [nxt !== null, flags.colorize, flags.mirror, flags.rise]) v = v * 2 + (b ? 1 : 0);
    v = ((v * NB + (TOP - y - 1) * W + x) * 4 + rot) * 8 + ptype;
    push(v, 3);
    if (nxt !== null) {
      const esc = escape(nxt);
      const ln = Math.min(esc.length, 4095);
      push(ln, 2);
      for (let k = 0; k < ln; k += 4) {
        let val = 0;
        for (let c = 0; c < 4 && k + c < ln; c++) val += COMMENT.indexOf(esc[k + c]) * 96 ** c;
        push(val, 5);
      }
    }
    prev = applyEnd(cur, op, flags.lock, flags.rise, flags.mirror);
  });
  let data = buf.map((b) => TABLE[b]).join('');
  if (data.length >= 41) {
    const parts = [data.slice(0, 42)];
    for (let k = 42; k < data.length; k += 47) parts.push(data.slice(k, k + 47));
    data = parts.join('?');
  }
  return 'v115@' + data;
}
