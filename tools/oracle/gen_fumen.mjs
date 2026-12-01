// Dev-only: differential fumen cases from tetris-fumen 1.1.3 (MIT, spec reference). Output is committed JSON.
import fs from 'node:fs';
import fumen from 'tetris-fumen';
const { Field, Mino, decoder, encoder } = fumen;

let s = 12345;
const rnd = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
const ri = (n) => Math.floor(rnd() * n);
const P = 'IOTSZLJ';
const ROT = ['spawn', 'right', 'reverse', 'left'];

function randField() {
  const h = ri(10);
  const lines = [];
  for (let y = 0; y < h; y++) {
    let l = '';
    for (let x = 0; x < 10; x++) l += rnd() < 0.7 ? (rnd() < 0.15 ? 'X' : P[ri(7)]) : '_';
    if (!l.includes('_')) l = l.slice(0, 9) + '_';
    lines.push(l);
  }
  return lines.join('');
}
const grayRow = () => (rnd() < 0.3 ? Array.from({ length: 10 }, () => (rnd() < 0.8 ? 'X' : '_')).join('') : '__________');

function toPage(p) {
  const f = p.field.str({ reduced: false, separator: '\n', garbage: true }).split('\n');
  // str() lists rows top-first; last row is the garbage row
  const under = f.pop();
  while (f.length && /^_+$/.test(f[0])) f.shift();
  const op = p.operation ? { piece: p.operation.type, x: p.operation.x, y: p.operation.y, r: ROT.indexOf(p.operation.rotation) } : null;
  return { colors: f.reverse(), under, op, comment: p.comment ?? '', flags: { lock: p.flags.lock, mirror: p.flags.mirror, colorize: p.flags.colorize, rise: p.flags.rise } };
}

const encodeDecoded = (dec) => encoder.encode(dec.map((p) => ({ field: p.field, operation: p.operation, comment: p.comment, flags: p.flags })));
const cases = [];
for (let c = 0; c < 60; c++) {
  const n = 1 + ri(6);
  const pages = [];
  for (let i = 0; i < n; i++) {
    const pg = {};
    if (i === 0 || rnd() < 0.3) pg.field = Field.create(randField(), grayRow());
    if (rnd() < 0.85) {
      const t = P[ri(7)];
      pg.operation = { type: t, rotation: ROT[ri(4)], x: ri(10), y: ri(22) };
      const m = Mino.from(pg.operation);
      if (!m.isValid()) delete pg.operation;
    }
    if (rnd() < 0.3) pg.comment = ['hello', 'T-spin 설정', 'a%b c', 'line1'][ri(4)];
    pg.flags = { lock: rnd() < 0.9, rise: rnd() < 0.1, mirror: rnd() < 0.1 };
    pages.push(pg);
  }
  let str;
  try { str = encoder.encode(pages); } catch (e) { console.error(String(e).slice(0,80)); continue; }
  const dec = decoder.decode(str);
  cases.push({ id: `fumen-rand-${c}`, fumen: str, canonical: encodeDecoded(dec), pages: dec.map(toPage) });
}
// repeat pages (same field over many pages)
{
  const base = Field.create('XXXX______XXXXXX____');
  const pages = [{ field: base, operation: { type: 'T', rotation: 'spawn', x: 5, y: 1 } }];
  for (let i = 0; i < 70; i++) pages.push({ flags: { lock: false } });
  const str = encoder.encode(pages);
  { const dec = decoder.decode(str); cases.push({ id: 'fumen-repeat-70', fumen: str, canonical: encodeDecoded(dec), pages: dec.map(toPage) }); }
}
const rowsOf = (colors) => colors.map((s) => [...s].reduce((m, ch, x) => (ch !== '_' ? m | (1 << x) : m), 0));
const NOTE = 'oracle tetris-fumen@1.1.3';
const out = [];
for (const c of cases) {
  out.push({ id: `${c.id}-decode`, op: 'fumen_decode', in: { fumen: c.fumen }, out: { pages: c.pages.map((p) => ({ ...p, rows: rowsOf(p.colors) })) }, src: 'oracle', note: NOTE });
  out.push({ id: `${c.id}-encode`, op: 'fumen_encode', in: { pages: c.pages }, out: { fumen: c.canonical }, src: 'oracle', note: NOTE + ' (canonical re-encode)' });
}
fs.mkdirSync(process.argv[2], { recursive: true });
fs.writeFileSync(`${process.argv[2]}/fumen.json`, JSON.stringify({ schema: 'parity_fixture/1', suite: 'fumen', cases: out }));
console.log('cases', cases.length);
