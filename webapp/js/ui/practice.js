// 연습 화면: #/practice (메뉴), #/practice/random[/seed], #/practice/queue/<analysisId>[/<pos>], #/practice/build/<buildId>
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, postJSON, token } from '../api.js';
import * as G from '../lib/gamefacade.js';
import { loadBuildsFor, isDiscId, experimentalNotice, shapeWarning, nameOf, fumenOf, warningsBox } from '../lib/builds.js';
import { practiceUnsupported } from '../lib/discovered.js';
import { loadDoc } from './compare.js';
import { BoardView } from '../render/board.js';
import { drawHold, drawNext, renderStats } from '../render/panels.js';
import { CODE, colors } from '../render/theme.js';
import { createLoop, STEP_MS } from '../play/loop.js';
import { createInput } from '../play/input.js';
import { createSession } from '../play/session.js';

const ARROW = { L: '←', R: '→', CW: '↻', CCW: '↺', R180: '180°', SD: '↓', HD: '⤓' };
const KEY_ACTIONS = ['left', 'right', 'softDrop', 'hardDrop', 'cw', 'ccw', 'r180', 'hold', 'undo', 'restart', 'hint'];

async function prepare(kind, a, b, ctx) {
  if (kind === 'random') {
    const seed = Number(a) || (ctx.testmode ? 1 : Date.now() % 1000000);
    return { mode: 'random', title: t('lab.pr.mode.random'), queue: G.generateQueue(seed, 1400), seed, rows: [], garb: [], grid: null, hold: null, target: null, rules: null };
  }
  if (kind === 'queue') {
    const doc = await loadDoc(a), pos = Math.max(0, Number(b) || 0);
    const tl = G.buildTimeline(doc, 'mine'), snap = tl.snaps[Math.min(pos, tl.length)];
    const d = (doc.divergence || []).find((x) => x.index === pos);
    return { mode: 'replay_queue', title: t('lab.pr.mode.replay_queue', { pos }), queue: doc.queue, seed: (doc.source && doc.source.seed) || 0, qi: snap.qi,
      rows: snap.rows, garb: snap.garb, grid: snap.grid, hold: snap.hold, rules: doc.rules ? G.makeRules(doc.rules) : null,
      target: d && d.best ? { build_id: null, fumen: null, guide_pieces: [d.best], alternatives: (d.alternatives || []).map((x) => (x && x.placement) || x).filter((x) => x && x.piece).map((x) => [x]) } : null }; // 솔버 alternatives 는 {placement, value}
  }
  if (kind === 'build') {
    const all = await loadBuildsFor(a), bd = all.find((x) => x.id === a);
    if (!bd) throw new Error(t('lab.b.not_found', { id: a }));
    if (practiceUnsupported(bd)) throw new Error(t('lab.b.practice_unsupported'));
    const strings = fumenOf(bd);
    if (!strings.length) throw new Error(t('lab.b.practice_no_fumen'));
    const pages = G.decodeFumenList(strings);
    let guide = G.guideFromPages(pages), start, queue, unordered = false, pageInfo = null;
    if (guide.length) { // 피스 순서가 있는 fumen (op 가 있음)
      start = G.fumenStart(pages[0]); queue = guide.map((g) => g.piece);
    } else { // 도해형 fumen: 목표 모양만 있음 -> 색별 타일 분해, 놓는 순서는 자유. 목표 페이지는 URL 로 고르고 기본은 처음으로 분해 가능한 페이지
      const results = pages.map((pg) => G.diagramFromPage(pg));
      const idx = b !== undefined && b !== '' ? Number(b) : results.findIndex((r) => r.ok);
      const dg = results[idx];
      if (!dg) throw new Error(t('lab.pr.no_guide_gray'));
      if (!dg.ok) throw new Error(dg.reason === 'empty' ? t('lab.pr.no_guide_gray') : t('lab.pr.no_guide') + ` (${dg.reason})`);
      guide = dg.guide; start = dg.start; unordered = true;
      pageInfo = { page: idx, count: pages.length, ok: results.map((r) => r.ok) };
      // 큐는 '놓을 수 있는 순서'(받침이 먼저 오는 순서)로 준다. 무작위 순서는 받침이 어긋나 완성이 불가능해질 수 있다. 순서를 못 찾으면 아래쪽 가이드부터.
      const ord = G.solveOrder(start.rows, guide, G.makeRules());
      queue = (ord || guide).map((g) => g.piece);
    }
    return { mode: 'build', title: t('lab.pr.mode.build', { name: nameOf(bd) }), queue: queue.concat(G.generateQueue(7, 7)), seed: 7, unordered, pageInfo, buildId: bd.id, shapeBox: shapeWarning(bd), warnBox: isDiscId(bd.id) ? experimentalNotice() : warningsBox(bd),
      rows: start.rows, garb: start.garb, grid: start.grid, hold: null, rules: null,
      target: { build_id: bd.id, fumen: strings[0], guide_pieces: guide, alternatives: [] } };
  }
  throw new Error('unknown practice mode: ' + kind);
}

async function menu(root, ctx) {
  let items = [];
  if (token) { try { items = (await getJSON('/data/index.json')).items || []; } catch (_) { items = []; } }
  setChildren(root, h('h2', {}, t('lab.nav.practice')),
    h('div', { class: 'cards' },
      h('a', { class: 'card', href: '#/practice/random' }, h('b', {}, t('lab.pr.mode.random')), h('span', { class: 'muted' }, t('lab.pr.desc.random'))),
      h('a', { class: 'card', href: '#/builds' }, h('b', {}, t('lab.pr.mode.build_pick')), h('span', { class: 'muted' }, t('lab.pr.desc.build'))),
      h('a', { class: 'card', href: '#/practice/queue/mock' }, h('b', {}, t('lab.pr.mode.queue_mock')), h('span', { class: 'muted' }, t('lab.pr.desc.queue')))),
    items.length ? h('ul', {}, items.map((it) => h('li', {}, h('a', { href: '#/practice/queue/' + encodeURIComponent(it.id) }, it.title || it.id)))) : null);
  ctx.hooks.view = { name: 'practice', menu: true, step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {}, api: {}, getState: () => ({ menu: true }) };
  return { unmount() { ctx.hooks.view = null; } };
}

export async function mount(root, ctx, params) {
  const [kind, a, b] = params;
  if (!kind) return menu(root, ctx);
  let cfg;
  try { cfg = await prepare(kind, a, b, ctx); } catch (e) {
    setChildren(root, h('p', { class: 'error' }, t('lab.pr.load_error', { error: e.message })), h('a', { href: '#/practice' }, t('lab.pr.back')));
    return { unmount() {} };
  }
  const st = ctx.settings, hs = st.handling;
  let saved = '';
  const session = createSession({ ...cfg, handling: { das: hs.das, arr: hs.arr, sdf: hs.sdf }, lockTime: (hs.lockDelay / 1000) * 60, gravity: hs.gravity,
    onFinish: (json) => { saved = token ? 'pending' : 'no-token'; if (token) postJSON('/api/practice_result', json).then((r) => { saved = r.name || 'ok'; }).catch(() => { saved = 'error'; }); } });
  const S = session.S;

  // --- DOM ---
  const cv = h('canvas', { class: 'board prac-board', 'aria-label': t('lab.pr.board') });
  const holdCv = h('canvas', { class: 'icon' }), nextCv = h('canvas', { class: 'nextlist' });
  const stats = h('dl', { class: 'stats' }), banner = h('div', { class: 'banner', role: 'alert', hidden: true }), hintBox = h('p', { class: 'hint', role: 'status' });
  const resultBox = h('div', { class: 'card result', role: 'dialog', 'aria-label': t('lab.pr.result'), hidden: true });
  const ghostChk = h('input', { type: 'checkbox', checked: st.showGhost, onchange: (e) => { st.showGhost = e.target.checked; } });
  const btn = (txt, fn) => h('button', { type: 'button', onclick: fn }, txt);
  const keyList = KEY_ACTIONS.map((k) => `${t('lab.key.' + k)}: ${st.keys[k] || '—'}`).join(' · ');
  setChildren(root, h('p', {}, h('a', { href: '#/practice' }, '← ' + t('lab.pr.back'))), h('h2', {}, cfg.title), cfg.shapeBox, cfg.warnBox, banner,
    h('div', { class: 'practice' },
      h('div', { class: 'playfield' },
        h('div', { class: 'pf-side' }, h('div', { class: 'pf-box' }, h('small', {}, t('lab.cmp.hold')), holdCv), stats),
        h('div', { class: 'pf-board' }, cv),
        h('div', { class: 'pf-side' }, h('div', { class: 'pf-box' }, h('small', {}, t('lab.cmp.next')), nextCv))),
      h('div', { class: 'pf-controls' }, h('div', { class: 'row actions' }, btn(t('lab.pr.restart'), () => session.restart()), btn(t('lab.pr.undo'), () => session.undo()), btn(t('lab.pr.hint'), () => session.hint()),
        h('label', { class: 'row' }, ghostChk, t('lab.set.show_ghost'))), hintBox, resultBox, h('p', { class: 'muted keys' }, keyList),
        cfg.target && session.guideCount ? h('p', { class: 'muted' }, t('lab.pr.guide_count', { n: session.guideCount })) : null,
        cfg.unordered ? h('p', { class: 'muted', role: 'note' }, t('lab.pr.unordered_note')) : null,
        cfg.pageInfo && cfg.pageInfo.count > 1 ? h('label', { class: 'row' }, t('lab.pr.page'),
          h('select', { 'aria-label': t('lab.pr.page'), onchange: (e) => { location.hash = `#/practice/build/${encodeURIComponent(cfg.buildId)}/${e.target.value}`; } },
            cfg.pageInfo.ok.map((ok, i) => h('option', { value: i, selected: i === cfg.pageInfo.page, disabled: !ok }, t('lab.pr.page_item', { n: i + 1 }) + (ok ? '' : ' ' + t('lab.pr.page_bad'))))),
          ) : null)));
  const view = new BoardView(cv, { buffer: 3 }); // 스폰 행(21~23)을 매트릭스 위에 보여준다 (y=21 스폰 피스가 바로 보이게)
  const det = ctx.testmode && !ctx.realtime; // 결정론 모드: rAF 없음 + 이벤트 시각 미사용
  const input = createInput(() => st.keys, { stamp: !det });
  const pathText = (p) => p.map((x) => ARROW[x] || x).join(' ');

  function overlays() {
    const g = S.game, list = [], col = colors();
    if (S.hint && S.hint.placement && Math.floor(S.frames / 20) % 2 === 0) list.push({ cells: S.hint.placement.cells, color: col.accent, dash: true, fill: true });
    if (st.showGhost && session.guideCount && S.state === 'playing') {
      const gc = session.ghostCells();
      for (const c of gc.rest) list.push({ cells: c, color: col.bot, dash: true });
      if (gc.next) list.push({ cells: gc.next, color: col.bot, dash: false, fill: true });
    }
    if (g.piece && S.state === 'playing') {
      let gy = g.y(); while (G.fits(g.rows, g.piece.t, g.piece.x, gy - 1, g.piece.r)) gy--;
      list.push({ cells: G.cellsOf(g.piece.t, g.piece.x, gy, g.piece.r), color: col.muted, fill: true }); // 착지 고스트: 회색 반투명
      list.push({ cells: G.cellsOf(g.piece.t, g.piece.x, g.y(), g.piece.r), solid: CODE[g.piece.t] });
    }
    return list;
  }
  let lastStats = '';
  function render() {
    const g = S.game;
    view.dirty = true; view.setGrid(S.grid); view.draw(overlays());
    drawHold(holdCv, g.hold); drawNext(nextCv, cfg.queue.slice(g.qi, g.qi + 5));
    const sec = S.frames / 60, rows = [[t('lab.stat.pieces'), g.pieces], ['PPS', sec > 0 ? (g.pieces / sec).toFixed(2) : '0.00'], [t('lab.stat.attack'), Math.round(S.attack * 100) / 100],
      [t('lab.stat.time'), sec.toFixed(1) + 's'], [t('lab.stat.b2b'), g.b2b < 0 ? '—' : g.b2b], [t('lab.stat.combo'), g.combo < 0 ? '—' : g.combo]];
    const key = JSON.stringify(rows);
    if (key !== lastStats) { lastStats = key; renderStats(stats, rows); }
    banner.hidden = !S.deviating; banner.textContent = S.deviating ? t('lab.pr.deviated', { key: st.keys.undo }) : '';
    if (S.hint) hintBox.textContent = S.hint.none ? t('lab.pr.hint_none') : `${t('lab.pr.hint_prefix')} ${S.hint.placement.piece}${S.hint.needsHold ? ' (' + t('lab.pr.hint_hold') + ')' : ''}: ${S.hint.path ? pathText(S.hint.path) : t('lab.pr.hint_nopath')}`;
    else hintBox.textContent = '';
    if (S.state !== 'playing') {
      const r = S.result;
      resultBox.hidden = false;
      resultBox.replaceChildren(...[h('h3', {}, r.success ? t('lab.pr.success') : t('lab.pr.fail')), h('p', { class: 'muted' }, t('lab.pr.reason.' + r.reason)),
        h('dl', { class: 'stats' }, [[t('lab.stat.time'), (r.time_ms / 1000).toFixed(1) + 's'], [t('lab.stat.pieces'), r.pieces], ['PPS', r.pps], [t('lab.stat.attack'), r.attack],
          [t('lab.pr.undo_count'), r.undo_count], [t('lab.pr.mistakes'), r.mistakes.length]].map(([k, v]) => h('div', {}, h('dt', {}, k), h('dd', {}, v)))),
        r.mistakes.length ? h('ul', {}, r.mistakes.map((m) => h('li', {}, t('lab.pr.mistake_item', { n: m.index + 1, actual: `${m.actual.piece}(${m.actual.x},${m.actual.y},r${m.actual.r})`, expected: m.expected ? `${m.expected.piece}(${m.expected.x},${m.expected.y},r${m.expected.r})` : '—' })))) : null,
        h('p', { class: 'muted' }, saved === 'error' ? t('lab.pr.save_failed') : saved && saved !== 'no-token' ? t('lab.pr.saved') : '')].filter(Boolean));
    } else resultBox.hidden = true;
  }
  const loop = createLoop({ step: (winStart) => session.tick(input.drain(winStart, STEP_MS)), render, testmode: det });
  const ro = new ResizeObserver(() => { view.resize(); loop.draw(); }); ro.observe(cv);
  input.attach(); loop.start(); loop.draw();

  const cellsHash = () => G.hashRows(S.game.rows);
  ctx.hooks.view = {
    name: 'practice', step: (ms) => loop.advance(ms), setPos() {}, play() {}, pause() {}, setSpeed() {},
    api: {
      press: (a) => input.inject(a, true), release: (a) => input.inject(a, false),
      frames: (n) => loop.stepN(n), undo: () => { const r = session.undo(); loop.draw(); return r; }, restart: () => { session.restart(); loop.draw(); }, hint: () => { session.hint(); loop.draw(); },
      setGhost: (v) => { st.showGhost = !!v; ghostChk.checked = !!v; },
    },
    getState: () => { const g = S.game, p = g.piece; return {
      mode: cfg.mode, pageInfo: cfg.pageInfo || null, state: S.state, reason: S.reason, frames: S.frames, pieces: g.pieces, topout: g.topout, piece: p ? { t: p.t, x: p.x, y: g.y(), r: p.r, spin: p.spin } : null,
      hold: g.hold, next: cfg.queue.slice(g.qi, g.qi + 5), qi: g.qi, rows: g.rows.slice(0, 40), gridHash: cellsHash(), colorHash: G.hashGrid(S.grid),
      b2b: g.b2b, combo: g.combo, attack: Math.round(S.attack * 100) / 100, onTrack: session.onTrack(), deviating: S.deviating, mistakes: S.mistakes.length, undoCount: S.undoCount,
      hint: S.hint ? (S.hint.none ? { none: true } : { piece: S.hint.placement.piece, cells: S.hint.placement.cells, needsHold: S.hint.needsHold, path: S.hint.path }) : null,
      result: S.result, saved, lastLock: g.locks.length ? { ...g.locks[g.locks.length - 1], preRows: undefined } : null,
      perf: { stepMsAvg: loop.perf.stepMsAvg, stepMsMax: loop.perf.stepMsMax, renderMsAvg: loop.perf.renderMsAvg, steps: loop.perf.steps, dropped: loop.perf.dropped } }; },
  };
  return { unmount() { loop.stop(); input.detach(); ro.disconnect(); ctx.hooks.view = null; } };
}
