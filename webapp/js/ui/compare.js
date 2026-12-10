// 비교 재생 뷰어: 좌 내 플레이 / 우 개선 플레이를 같은 배치 인덱스로 동기 재생.
// pos = "pos 개 배치된 상태" (= 다음에 둘 피스의 인덱스). 분기점 index i 는 pos=i 에서 보인다.
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, convertVideo } from '../api.js';
import { buildTimeline, hashGrid, hashRows } from '../lib/gamefacade.js';
import { BoardView } from '../render/board.js';
import { drawHold, drawNext, renderStats } from '../render/panels.js';
import { EvalChart } from '../render/chart.js';
import { colors } from '../render/theme.js';

const DEFAULT_INTERVAL = 500;

// 서버 경고는 영어 원문 문자열이다. 알려진 문구만 번역 키로 바꾸고 나머지는 원문 그대로 보인다.
// [정규식, 키, 캡처 -> 자리표시자]. 피스 위치는 서버가 0부터 센 인덱스라 +1 해서 보여준다.
const WARN_MAP = [
  [/^bot topped out at piece index (\d+)$/, 'lab.cmp.warn_bot_topout', (m) => ({ n: Number(m[1]) + 1 })],
  [/^index (\d+): queue\/hold reconstruction mismatch \((\w+) != (\w+)\); hints stopped$/, 'lab.cmp.warn_queue_hold', (m) => ({ n: Number(m[1]) + 1, placed: m[2], expect: m[3] })],
  [/^index (\d+): no legal moves found$/, 'lab.cmp.warn_no_moves', (m) => ({ n: Number(m[1]) + 1 })],
  [/^replay has no events: synthetic queue, 'mine' is empty$/, 'lab.cmp.warn_no_events', () => ({})],
  [/^queue_check=(\w+): queue reliability is low$/, 'lab.cmp.warn_queue_check', (m) => ({ check: m[1] })],
  [/^unsupported spin mode (.+); fell back to T-spins$/, 'lab.cmp.warn_spin_mode', (m) => ({ mode: m[1] })],
  [/^unsupported bagtype (.+); using 7-bag$/, 'lab.cmp.warn_bagtype', (m) => ({ bag: m[1] })],
  [/^seed queue matches the replay bag only at offset (\d+)$/, 'lab.cmp.warn_queue_offset', (m) => ({ off: m[1] })],
];
function warnText(w) {
  if (typeof w !== 'string') return JSON.stringify(w);
  for (const [re, key, args] of WARN_MAP) { const m = re.exec(w); if (m) return t(key, args(m)); }
  return w;
}

export async function loadDoc(id) {
  if (id === 'mock') return (await fetch('mock/replay_compare.mock.json')).json();
  return getJSON('/data/replay_compare_' + encodeURIComponent(id) + '.json');
}
const tagName = (tag) => { const s = t('lab.tag.' + tag); return s === 'lab.tag.' + tag ? tag : s; };

export async function mount(root, ctx, params) {
  const id = params[0] || 'mock';
  let doc;
  try {
    doc = await loadDoc(id);
    if (!doc || !String(doc.schema).startsWith('replay_compare/')) throw new Error('schema');
  } catch (e) {
    setChildren(root, h('p', { class: 'error' }, t('lab.cmp.load_error', { error: e.message })));
    return { unmount() {} };
  }
  const tl = { mine: buildTimeline(doc, 'mine'), bot: buildTimeline(doc, 'bot') };
  const max = Math.max(tl.mine.length, tl.bot.length);
  const divs = doc.divergence || [];
  const divIdx = divs.map((d) => d.index);
  const state = { pos: 0, playing: false, speed: 1, showBest: true, acc: 0 };
  let raf = 0, lastTs = 0;

  // --- DOM ---------------------------------------------------------------
  const sideEl = (key) => {
    const cv = h('canvas', { class: 'board', 'aria-label': t('lab.cmp.' + key) });
    const hold = h('canvas', { class: 'icon' }), next = h('canvas', { class: 'nextlist' });
    const stats = h('dl', { class: 'stats' }), badge = h('span', { class: 'muted' });
    const el = h('section', { class: 'side', dataset: { side: key } },
      h('h3', {}, h('b', {}, t('lab.cmp.' + key)), badge),
      h('div', { class: 'board-wrap' },
        h('div', { class: 'col' }, h('small', {}, t('lab.cmp.hold')), hold),
        cv,
        h('div', { class: 'col' }, h('small', {}, t('lab.cmp.next')), next)),
      stats);
    return { el, cv, hold, next, stats, badge, view: null };
  };
  const S = { mine: sideEl('mine'), bot: sideEl('bot') };
  const btn = (label, aria, fn, cls) => h('button', { type: 'button', 'aria-label': aria, title: aria, class: cls, onclick: fn }, label);
  const bPlay = btn('▶', t('lab.cmp.play'), () => (state.playing ? pause() : play()), 'primary');
  const slider = h('input', { type: 'range', min: 0, max, value: 0, 'aria-label': t('lab.cmp.position'),
    oninput: (e) => setPos(+e.target.value) });
  const posLabel = h('span', { class: 'muted' });
  const speedSel = h('select', { 'aria-label': t('lab.cmp.speed'), onchange: (e) => { state.speed = +e.target.value; } },
    [0.25, 0.5, 1, 2, 4].map((v) => h('option', { value: v, selected: v === 1 }, v + 'x')));
  const bestChk = h('input', { type: 'checkbox', checked: true, onchange: (e) => { state.showBest = e.target.checked; render(); } });
  let exp = null;
  const exportBtn = h('button', { type: 'button', disabled: typeof MediaRecorder === 'undefined', title: typeof MediaRecorder === 'undefined' ? t('lab.cmp.export_unsupported') : null, onclick: () => exportWebm() }, t('lab.cmp.export_webm'));
  // GIF/MP4 는 서버가 ffmpeg 를 찾았을 때만 노출 (WebM 경로는 그대로)
  const convBtns = ['gif', 'mp4'].map((f) => h('button', { type: 'button', hidden: true, dataset: { fmt: f }, disabled: typeof MediaRecorder === 'undefined', onclick: () => exportWebm(f) }, (f === 'gif' ? t('lab.cmp.export_gif') : t('lab.cmp.export_mp4'))));
  getJSON('/api/ping').then((p) => { if (p && p.ffmpeg) convBtns.forEach((b) => { b.hidden = false; }); }).catch(() => { /* ffmpeg 없음으로 간주 */ });
  const exportMsg = h('span', { class: 'muted', role: 'status' });
  const controls = h('div', { class: 'cmp-controls' },
    btn('⏮', t('lab.cmp.first'), () => setPos(0)), btn('◀ ' + t('lab.cmp.step_short'), t('lab.cmp.prev_piece'), () => setPos(state.pos - 1)), bPlay,
    btn(t('lab.cmp.step_short') + ' ▶', t('lab.cmp.next_piece'), () => setPos(state.pos + 1)), btn('⏭', t('lab.cmp.last'), () => setPos(max)),
    slider, posLabel, speedSel,
    btn('◀ ' + t('lab.cmp.div_short'), t('lab.cmp.prev_div'), () => jumpDiv(-1)), btn(t('lab.cmp.div_short') + ' ▶', t('lab.cmp.next_div'), () => jumpDiv(1)),
    h('a', { class: 'card', style: 'padding:4px 10px', href: '#', onclick: (e) => { e.preventDefault(); location.hash = `#/practice/queue/${encodeURIComponent(id)}/${state.pos}`; } }, t('lab.cmp.practice_from')),
    h('label', { class: 'row' }, bestChk, t('lab.cmp.show_best')), exportBtn, ...convBtns, exportMsg);
  const chartCv = h('canvas', { class: 'eval', 'aria-label': t('lab.cmp.eval_title') });
  const legend = h('div', { class: 'legend' }, h('span', {}, h('i', { style: 'background:var(--mine)' }), t('lab.cmp.mine')),
    h('span', {}, h('i', { style: 'background:var(--bot)' }), t('lab.cmp.bot')),
    h('span', {}, h('i', { style: 'background:var(--danger)' }), t('lab.cmp.div_title')));
  const divList = h('ul', { class: 'div-list' }, divs.length ? divs.map((d, i) => h('li', {},
    h('button', { type: 'button', dataset: { div: i }, onclick: () => setPos(d.index) },
      h('b', {}, '#' + (d.index + 1)), h('span', { class: 'sev ' + (d.severity || 'low') }, t('lab.sev.' + (d.severity || 'low'))),
      h('span', {}, (d.tags || []).map(tagName).join(', ')), h('span', { class: 'muted', title: t('lab.cmp.gain_help') }, t('lab.cmp.gain', { gain: d.gain }))))
  ) : [h('li', { class: 'muted' }, t('lab.cmp.div_none'))]);
  const bl = doc.bot_level;
  const botLevelEl = bl ? h('p', { class: 'muted', role: 'note', dataset: { botLevel: '' } },
    t(bl.level && bl.tier ? 'lab.cmp.bot_level_lv' : bl.tier ? 'lab.cmp.bot_level' : 'lab.cmp.bot_level_notier',
      { app: Number(bl.attack_per_piece).toFixed(2), tier: bl.tier, level: bl.level, p: Math.round(Number(bl.mistake_rate || 0) * 100) })) : null;
  // 같은 인덱스에서 내 상태 평가 >= 봇: 개선 제안 대상이 아님 (solver 필드, 없으면 eval 로 계산)
  const evM = doc.eval?.mine || [], evB = doc.eval?.bot || [];
  const ahead = new Set(doc.user_ahead || evM.map((e, i) => (evB[i] && e.value >= evB[i].value ? i : -1)).filter((i) => i >= 0));
  const aheadEl = h('p', { class: 'muted', role: 'status', dataset: { userAhead: '' } });
  const src = doc.source || {};
  const bad = ['mine', 'bot'].map((k) => [k, Object.entries(tl[k].checks).filter(([, v]) => v > 0)]).filter(([, e]) => e.length);
  const warn = !doc.mock && bad.length ? h('div', { class: 'banner', role: 'alert' },
    t('lab.cmp.check_warn', { detail: bad.map(([k, e]) => k + ': ' + e.map(([n, v]) => n + '=' + v).join(' ')).join(' / ') })) : null;
  // 안내성 문구(목업·기본 규칙·서버 경고)는 접힌 한 줄로 모은다. 요약에 건수를 보여 숨겨진 것이 있음을 알린다
  const notes = [doc.mock ? t('lab.cmp.mock_banner') : null,
    (doc.rules_source === 'default_fallback' || (!doc.rules && !doc.rules_source)) ? t('lab.cmp.default_rules') : null,
    ...(doc.warnings || []).map(warnText)].filter(Boolean);
  const notesEl = notes.length ? h('details', { class: 'banner notes', role: 'note' },
    h('summary', {}, t('lab.cmp.notes_summary', { n: notes.length })), h('ul', {}, notes.map((s) => h('li', {}, s)))) : null;
  setChildren(root, ...[
    h('h2', {}, t('lab.nav.compare')),
    h('p', { class: 'muted' }, `${src.file || ''} · R${src.round ?? '?'} · ${src.player || ''}`),
    warn,
    (doc.source && doc.source.queue_trust === 'low') ? h('div', { class: 'banner', role: 'alert' }, t('lab.cmp.queue_low', { check: doc.source.queue_check || '?' })) : null,
    notesEl, botLevelEl,
    controls,
    h('div', { class: 'cmp-boards' }, S.mine.el, S.bot.el),
    aheadEl,
    h('h3', {}, t('lab.cmp.eval_title')), chartCv, legend,
    h('h3', {}, t('lab.cmp.div_title')), divList].filter(Boolean)); // null 은 "null" 텍스트로 찍히므로 걸러낸다

  for (const k of ['mine', 'bot']) S[k].view = new BoardView(S[k].cv);
  const chart = new EvalChart(chartCv, (p) => setPos(p));
  chart.setData({ mine: (doc.eval?.mine || []).map((e) => e.value), bot: (doc.eval?.bot || []).map((e) => e.value) }, divIdx);

  // --- 동작 --------------------------------------------------------------
  const clamp = (p) => Math.max(0, Math.min(max, p));
  function setPos(p) { state.pos = clamp(Math.round(p)); state.acc = 0; render(); }
  function jumpDiv(dir) {
    const c = dir > 0 ? divIdx.filter((i) => i > state.pos).sort((a, b) => a - b)[0]
      : divIdx.filter((i) => i < state.pos).sort((a, b) => b - a)[0];
    if (c !== undefined) setPos(c);
  }
  function interval() { // 내 플레이에 t(ms)가 있으면 실제 간격, 없으면 고정 간격
    const m = doc.mine || [], a = m[state.pos], b = m[state.pos + 1];
    if (a && b && a.t !== undefined && b.t !== undefined) return Math.max(120, Math.min(1500, b.t - a.t));
    return DEFAULT_INTERVAL;
  }
  function advance(ms) { // 테스트 모드의 step(ms)도 같은 경로
    if (!state.playing) return;
    state.acc += ms * state.speed;
    let guard = 0;
    while (state.playing && state.acc >= interval() && guard++ < 1000) {
      state.acc -= interval(); state.pos++;
      if (state.pos >= max) { state.pos = max; pause(); break; }
    }
    render();
  }
  function tick(now) {
    if (!state.playing) return;
    advance(Math.min(100, now - lastTs)); lastTs = now;
    if (state.playing) raf = requestAnimationFrame(tick);
  }
  function setPlayLabel(s) { bPlay.title = s; bPlay.setAttribute('aria-label', s); }
  function play() {
    if (state.pos >= max) state.pos = 0;
    state.playing = true; state.acc = 0; bPlay.textContent = '❚❚'; setPlayLabel(t('lab.cmp.pause'));
    if (!ctx.testmode || ctx.realtime) { lastTs = performance.now(); raf = requestAnimationFrame(tick); }
    render();
  }
  function pause() {
    state.playing = false; cancelAnimationFrame(raf); bPlay.textContent = '▶'; setPlayLabel(t('lab.cmp.play'));
    render();
    if (exp && state.pos >= max) setTimeout(() => { if (exp && exp.rec.state === 'recording') exp.rec.stop(); }, 400); // 끝 화면을 잠깐 더 담고 종료
  }

  // --- 영상 내보내기 (선택 기능): 두 보드를 한 캔버스에 합성해 MediaRecorder 로 WebM 저장. 외부 의존성 없음 ---
  function exportWebm(fmt) {
    if (exp || typeof MediaRecorder === 'undefined') return;
    const bw = S.mine.cv.width, bh = S.mine.cv.height, pad = 16, head = 28;
    const cv = document.createElement('canvas'); cv.width = bw * 2 + pad * 3; cv.height = bh + head + pad * 2;
    const c2 = cv.getContext('2d');
    const mime = ['video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm'].find((m) => MediaRecorder.isTypeSupported(m));
    const rec = new MediaRecorder(cv.captureStream(30), { mimeType: mime, videoBitsPerSecond: 2500000 }), chunks = [];
    let drawRaf = 0;
    const col = colors();
    const draw = () => {
      c2.fillStyle = col.panel; c2.fillRect(0, 0, cv.width, cv.height);
      c2.font = '16px sans-serif'; c2.textBaseline = 'middle';
      for (const [i, k] of ['mine', 'bot'].entries()) {
        const x = pad + i * (bw + pad);
        c2.fillStyle = k === 'mine' ? col.mine : col.bot; c2.fillText(t('lab.cmp.' + k), x, pad + head / 2);
        c2.drawImage(S[k].cv, x, pad + head, bw, bh);
      }
      drawRaf = requestAnimationFrame(draw);
    };
    rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    const setBusy = (b) => { exportBtn.disabled = b; convBtns.forEach((x) => { x.disabled = b; }); };
    const save = (blob, ext) => {
      const url = URL.createObjectURL(blob);
      const a = h('a', { href: url, download: `replay_compare_${String(id).replace(/[^A-Za-z0-9_.-]+/g, '_')}.${ext}` });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 10000);
    };
    rec.onstop = async () => {
      cancelAnimationFrame(drawRaf);
      exp = null;
      const webm = new Blob(chunks, { type: 'video/webm' });
      if (!fmt) { save(webm, 'webm'); setBusy(false); exportMsg.textContent = t('lab.cmp.export_done'); return; }
      exportMsg.textContent = t('lab.cmp.converting');
      try { save(await convertVideo(webm, fmt), fmt); exportMsg.textContent = t('lab.cmp.export_done'); }
      catch (e) { exportMsg.textContent = t('lab.cmp.convert_failed', { error: e.message }); }
      setBusy(false);
    };
    exp = { rec }; setBusy(true); exportMsg.textContent = t('lab.cmp.exporting');
    setPos(0); rec.start(); draw(); play();
  }
  function overlays(key) {
    const col = colors(), list = [], nxt = (doc[key] || [])[state.pos], d = divs.find((x) => x.index === state.pos);
    if (nxt) list.push({ cells: nxt.cells, color: key === 'mine' ? col.mine : col.bot, dash: true });
    if (key === 'mine' && d && state.showBest && d.best) list.push({ cells: d.best.cells, color: col.bot, fill: true });
    if (key === 'mine' && d && nxt) list[0].color = col.danger;
    return list;
  }
  function render() {
    for (const k of ['mine', 'bot']) {
      const snap = tl[k].snaps[Math.min(state.pos, tl[k].length)], s = snap.stats, o = S[k];
      o.view.setGrid(snap.grid); o.view.draw(overlays(k));
      drawHold(o.hold, snap.hold); drawNext(o.next, snap.next);
      // b2b/combo: -1 = 없음 (docs/SCHEMA.md)
      const rows = [[t('lab.stat.pieces'), s.pieces], [t('lab.stat.attack'), s.attack], [t('lab.stat.lines'), s.lines],
        [t('lab.stat.b2b'), s.b2b < 0 ? '—' : s.b2b], [t('lab.stat.combo'), s.combo < 0 ? '—' : s.combo],
        [t('lab.stat.holes'), s.holes]];
      if (s.tMs !== null) rows.push([t('lab.stat.time'), (s.tMs / 1000).toFixed(1) + 's']);
      renderStats(o.stats, rows);
      o.badge.textContent = state.pos >= tl[k].length ? t('lab.cmp.finished') : '';
    }
    // 같은 값(예: 시작 직후 빈 보드)은 '앞섬'이 아니다. eval 이 없으면 서버의 user_ahead 를 그대로 쓴다
    const strictlyAhead = evM[state.pos] && evB[state.pos] ? evM[state.pos].value > evB[state.pos].value : ahead.has(state.pos);
    aheadEl.textContent = strictlyAhead && !divIdx.includes(state.pos) ? t('lab.cmp.user_ahead') : '';
    slider.value = state.pos; posLabel.textContent = t('lab.cmp.position_of', { pos: state.pos, max });
    chart.setPos(state.pos);
    divList.querySelectorAll('button').forEach((b) => b.setAttribute('aria-current', String(divs[+b.dataset.div].index === state.pos)));
  }
  const onKey = (e) => {
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && e.key !== ' ') return;
    const map = { ' ': () => (state.playing ? pause() : play()), ArrowLeft: () => setPos(state.pos - 1),
      ArrowRight: () => setPos(state.pos + 1), Home: () => setPos(0), End: () => setPos(max),
      '[': () => jumpDiv(-1), ']': () => jumpDiv(1) };
    if (map[e.key] && !e.ctrlKey && !e.altKey && !e.metaKey) { e.preventDefault(); map[e.key](); }
  };
  document.addEventListener('keydown', onKey);
  window.addEventListener('lab:palette', render);
  const ro = new ResizeObserver(() => { for (const k of ['mine', 'bot']) S[k].view.resize(); render(); });
  ro.observe(S.mine.cv); ro.observe(S.bot.cv);
  render();

  ctx.hooks.view = { name: 'compare', setPos, play, pause, step: advance, setSpeed: (v) => { state.speed = v; },
    getState() {
      const side = (k) => { const sn = tl[k].snaps[Math.min(state.pos, tl[k].length)];
        return { gridHash: hashRows(sn.rows), colorHash: hashGrid(sn.grid), rows: sn.rows, hold: sn.hold, next: sn.next, stats: sn.stats,
          length: tl[k].length, checks: tl[k].checks, mismatches: tl[k].checks.queue }; };
      return { pos: state.pos, max, playing: state.playing, speed: state.speed, showBest: state.showBest,
        divergence: divIdx, userAhead: [...ahead], botLevel: bl || null, mock: !!doc.mock, queueTrust: (doc.source && doc.source.queue_trust) || null, rulesSource: doc.rules_source || null, warnings: (doc.warnings || []).length, mine: side('mine'), bot: side('bot') };
    } };
  return { unmount() { if (exp) { try { exp.rec.stop(); } catch (_) { /* ignore */ } } pause(); ro.disconnect(); document.removeEventListener('keydown', onKey); window.removeEventListener('lab:palette', render); ctx.hooks.view = null; } };
}
