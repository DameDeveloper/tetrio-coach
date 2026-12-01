// Dev-only: synthetic key streams run through triangle's offline Engine.tick (no network) -> tests/fixtures/frames/frames.json
// The Python frame simulator (core/_replay_frame.py) must reproduce each lock (board after, lines, spin). Garbage excluded.
import fs from 'node:fs';
import { Engine } from '@haelp/teto/engine';

let s = 777;
const rnd = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
const ri = (n) => Math.floor(rnd() * n);
const pick = (a) => a[ri(a.length)];

function mk(h, gravity, seed, g = {}) {
  const may20 = !!h.may20gMode;
  return new Engine({
    queue: { seed, type: '7-bag', minLength: 14 }, board: { width: 10, height: 20, buffer: 20 }, kickTable: 'SRS+',
    options: { spinBonuses: 'T-spins', comboTable: 'multiplier', garbageTargetBonus: 'none', clutch: false, garbageBlocking: 'none', stock: 0 },
    gravity: { value: gravity, increase: 0, marginTime: 0 },
    garbage: { cap: { value: g.capValue ?? 8, marginTime: 0, increase: 0, absolute: 0, max: 40 }, messiness: { change: g.change ?? 0, within: g.within ?? 0, nosame: !!g.nosame, timeout: 0, center: false }, garbage: { speed: 20, holeSize: 1 }, multiplier: { value: 1, increase: 0, marginTime: 0 }, bombs: false, seed: g.seed ?? 1, boardWidth: 10, rounding: 'down', openerPhase: g.opener ?? 0, specialBonus: false },
    handling: { arr: h.arr, das: h.das, dcd: h.dcd, sdf: h.sdf, safelock: h.safelock, cancel: h.cancel, may20g: h.may20g, irs: h.irs, ihs: h.ihs },
    pc: { garbage: 10, b2b: 0 }, b2b: { chaining: false, charging: false },
    misc: { movement: { infinite: false, lockResets: 15, lockTime: 30, may20G: may20 }, allowed: { spin180: true, hardDrop: true, hold: true, undo: false, retry: false }, infiniteHold: false, stride: false },
  });
}
const rowsOf = (st) => {
  const rows = st.map((r) => r.reduce((m, c, x) => (c ? m | (1 << x) : m), 0));
  while (rows.length && rows[rows.length - 1] === 0) rows.pop();
  return rows;
};

const cases = [];
for (let c = 0; c < 140; c++) {
  const withGarbage = c >= 80;
  const gopt = withGarbage ? { change: pick([0, 0.5, 1]), within: pick([0, 0.3]), nosame: rnd() < 0.5, seed: 1 + ri(1000), capValue: pick([4, 8]), opener: pick([0, 0, 7]) } : {};
  const h = { arr: pick([0, 0, 1, 2]), das: pick([6, 8, 10]), dcd: pick([0, 0, 3]), sdf: pick([6, 12, 41]), cancel: rnd() < 0.3, safelock: rnd() < 0.3, may20g: rnd() < 0.3, may20gMode: rnd() < 0.3, hoist: rnd() < 0.3, irs: pick(['off', 'hold', 'hold']), ihs: pick(['off', 'hold', 'hold']) };
  const gravity = pick([0.02, 0.02, 0.1, 0.5, 25]);
  const seed = 1 + ri(100000);
  if (withGarbage) gopt.seed = seed; // real engine seeds the garbage queue with the game seed
  const e = mk(h, gravity, seed, gopt);
  const first = e.falling.symbol.toUpperCase();
  const q0 = e.queue.raw().map((x) => x.toUpperCase());
  const frames = []; // [{frame, type, key, subframe}]
  const locks = [];
  e.events.on('falling.lock', (res) => locks.push({ frame: e.frame, lines: res.lines, spin: res.spin === 'normal' ? 'full' : res.spin, rows: rowsOf(e.board.state), b2b: res.stats?.b2b, combo: res.stats?.combo }));
  let frame = 0, iid = 0;
  const pending = [];
  const target = 25;
  const keys = ['moveLeft', 'moveRight', 'rotateCW', 'rotateCCW', 'rotate180', 'softDrop', 'hold'];
  const held = new Set();
  while (locks.length < target && frame < 6000) {
    const evs = [];
    if (rnd() < 0.35) {
      const k = pick(keys);
      const sf = Math.round(rnd() * 90) / 100;
      if (['moveLeft', 'moveRight', 'softDrop'].includes(k) || (rnd() < 0.5 && k !== 'hardDrop')) {
        if (held.has(k)) { evs.push({ type: 'keyup', key: k, subframe: sf }); held.delete(k); } else { evs.push({ type: 'keydown', key: k, subframe: sf, hoisted: h.hoist && (k === 'moveLeft' || k === 'moveRight') && rnd() < 0.5 }); held.add(k); }
      } else evs.push({ type: 'keydown', key: k, subframe: sf }, { type: 'keyup', key: k, subframe: Math.min(0.99, sf + 0.01) });
    }
    if (rnd() < (h.safelock ? 0.25 : 0.06)) evs.push({ type: 'keydown', key: 'hardDrop', subframe: 0.99 }, { type: 'keyup', key: 'hardDrop', subframe: 0.99 });
    evs.sort((a, b) => a.subframe - b.subframe);
    const fr = evs.map((ev) => ({ frame, type: ev.type, data: { key: ev.key, subframe: ev.subframe, ...(ev.hoisted ? { hoisted: true } : {}) } }));
    for (const f of fr) frames.push({ frame, type: f.type, key: f.data.key, subframe: f.data.subframe, ...(f.data.hoisted ? { hoisted: true } : {}) });
    if (withGarbage) {
      if (rnd() < 0.04) { const ige = { kind: 'interaction', amt: 1 + ri(4), iid: ++iid, gameid: 2, size: 1 }; pending.push({ at: frame + 4 + ri(8), iid: ige.iid }); const o = { frame, type: 'ige', data: { type: 'interaction', data: { type: 'garbage', frame, gameid: 2, iid: ige.iid, cid: ige.iid, ackiid: 0, amt: ige.amt, x: 0, y: 0, size: 1 } } }; fr.unshift(o); frames.push({ frame, type: 'ige', ige }); }
      for (const p of pending.filter((p) => p.at === frame)) { const o = { frame, type: 'ige', data: { type: 'interaction_confirm', data: { type: 'garbage', frame, gameid: 2, iid: p.iid } } }; fr.unshift(o); frames.push({ frame, type: 'ige', ige: { kind: 'confirm', iid: p.iid, gameid: 2 } }); }
    }
    e.tick(fr);
    frame++;
    if (e.toppedOut) break;
  }
  cases.push({ id: `frames-${c}`, seed, handling: h, gravity, garbage: withGarbage ? gopt : null, first, queue_head: q0, frames, locks });
}
fs.mkdirSync(process.argv[2], { recursive: true });
fs.writeFileSync(`${process.argv[2]}/frames.json`, JSON.stringify({ lib: '@haelp/teto@4.2.8 Engine.tick', cases }));
console.log('cases', cases.length, 'locks', cases.reduce((a, c) => a + c.locks.length, 0));
