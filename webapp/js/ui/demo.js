// 빌드 시연: fumen 페이지 단계 이동 / 자동 재생 / 미러 토글. fumen 은 engine fumen.decode (gamefacade 경유).
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { loadBuildsFor, isDiscId, experimentalNotice, shapeWarning, nameOf, fumenOf, infoPanel, statusBadge, warningsBox } from '../lib/builds.js';
import { practiceUnsupported } from '../lib/discovered.js';
import { decodeFumenList, pageView, hashGrid as hashOf } from '../lib/gamefacade.js';
import { BoardView } from '../render/board.js';
import { colors } from '../render/theme.js';

const PAGE_MS = 900;

export async function mount(root, ctx, params) {
  let all;
  try { all = await loadBuildsFor(params[0]); } catch (e) { setChildren(root, h('p', { class: 'error' }, t('lab.b.load_error', { error: e.message }))); return { unmount() {} }; }
  const byId = new Map(all.map((b) => [b.id, b]));
  const id = params[0];
  if (!id) { // 선택 화면
    setChildren(root, h('h2', {}, t('lab.nav.demo')), h('p', { class: 'muted' }, t('lab.demo.pick')),
      h('ul', { class: 'pick' }, all.map((b) => h('li', {}, fumenOf(b).length ? h('a', { href: '#/demo/' + encodeURIComponent(b.id) }, nameOf(b))
        : h('span', { class: 'muted' }, `${nameOf(b)} — ${t('lab.b.no_fumen_short')}`)))));
    ctx.hooks.view = { name: 'demo', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {}, api: {},
      getState: () => ({ buildId: null, empty: true, withFumen: all.filter((b) => fumenOf(b).length).length, total: all.length }) };
    return { unmount() { ctx.hooks.view = null; } };
  }
  const b = byId.get(id);
  if (!b) { setChildren(root, h('p', { class: 'error' }, t('lab.b.not_found', { id })), h('a', { href: '#/demo' }, t('lab.b.back'))); return { unmount() {} }; }
  const head = [h('p', {}, h('a', { href: '#/builds/' + encodeURIComponent(id) }, '← ' + t('lab.b.detail'))), h('h2', {}, nameOf(b), ' ', statusBadge(b)), isDiscId(id) ? experimentalNotice() : null, shapeWarning(b)];
  const strings = fumenOf(b);
  const stateOnly = (extra) => { ctx.hooks.view = { name: 'demo', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {}, api: {},
    getState: () => ({ buildId: id, page: 0, pages: 0, mirrored: false, playing: false, ...extra }) }; return { unmount() { ctx.hooks.view = null; } }; };
  if (!strings.length) { // 빈 상태: fumen 이 아직 수집되지 않은 빌드
    setChildren(root, ...head, h('div', { class: 'banner', role: 'note' }, t('lab.demo.empty')), infoPanel(b, byId));
    return stateOnly({ empty: true });
  }
  let pages;
  try { pages = decodeFumenList(strings); if (!pages.length) throw new Error('no pages'); } catch (e) {
    setChildren(root, ...head, h('p', { class: 'error' }, t('lab.demo.decode_error', { error: e.message })), infoPanel(b, byId));
    return stateOnly({ empty: false, error: String(e.message) });
  }
  const last = pages.length - 1, st = { page: 0, playing: false, speed: 1, mirror: false, acc: 0 };
  let raf = 0, lastTs = 0;
  const cv = h('canvas', { class: 'board demo-board', 'aria-label': nameOf(b) });
  const comment = h('p', { class: 'comment', role: 'status' }), label = h('span', { class: 'muted' });
  const btn = (txt, aria, fn, cls) => h('button', { type: 'button', title: aria, 'aria-label': aria, class: cls, onclick: fn }, txt);
  const bPlay = btn('▶', t('lab.cmp.play'), () => (st.playing ? pause() : play()), 'primary');
  const slider = h('input', { type: 'range', min: 0, max: last, value: 0, 'aria-label': t('lab.demo.page'), oninput: (e) => setPage(+e.target.value) });
  const speedSel = h('select', { 'aria-label': t('lab.cmp.speed'), onchange: (e) => { st.speed = +e.target.value; } },
    [0.5, 1, 2, 4].map((v) => h('option', { value: v, selected: v === 1 }, v + 'x')));
  const practiceLink = practiceUnsupported(b) ? null : h('a', { class: 'card practice-btn', style: 'padding:4px 12px;margin:4px 0', href: '#/practice/build/' + encodeURIComponent(id) }, t('lab.b.practice'));
  const mirrorChk = h('input', { type: 'checkbox', onchange: (e) => { st.mirror = e.target.checked; render(); } });
  setChildren(root, ...head, h('div', { class: 'demo' },
    h('div', { class: 'side' }, h('div', { class: 'board-wrap' }, cv), comment,
      h('div', { class: 'cmp-controls' }, btn('|<', t('lab.cmp.first'), () => setPage(0)), btn('<', t('lab.cmp.prev_piece'), () => setPage(st.page - 1)), bPlay,
        btn('>', t('lab.cmp.next_piece'), () => setPage(st.page + 1)), btn('>|', t('lab.cmp.last'), () => setPage(last)), slider, label, speedSel,
        h('label', { class: 'row', title: b.mirror === false ? t('lab.demo.no_mirror') : null }, mirrorChk, t('lab.demo.mirror')))),
    h('div', {}, warningsBox(b), h('p', { class: 'muted', role: 'note' }, t('lab.demo.overview_note')), practiceLink, infoPanel(b, byId))));
  const view = new BoardView(cv);
  const clamp = (p) => Math.max(0, Math.min(last, Math.round(p)));
  function setPage(p) { st.page = clamp(p); st.acc = 0; render(); }
  function advance(ms) {
    if (!st.playing) return;
    st.acc += ms * st.speed;
    while (st.playing && st.acc >= PAGE_MS) { st.acc -= PAGE_MS; if (st.page >= last) { pause(); break; } st.page++; }
    render();
  }
  function tick(now) { if (!st.playing) return; advance(Math.min(100, now - lastTs)); lastTs = now; if (st.playing) raf = requestAnimationFrame(tick); }
  function setPlayLabel(s) { bPlay.title = s; bPlay.setAttribute('aria-label', s); }
  function play() { if (st.page >= last) st.page = 0; st.playing = true; st.acc = 0; bPlay.textContent = '❚❚'; setPlayLabel(t('lab.cmp.pause'));
    if (!ctx.testmode) { lastTs = performance.now(); raf = requestAnimationFrame(tick); } render(); }
  function pause() { st.playing = false; cancelAnimationFrame(raf); bPlay.textContent = '▶'; setPlayLabel(t('lab.cmp.play')); render(); }
  let cur = null;
  function render() {
    cur = pageView(pages[st.page], st.mirror);
    view.setGrid(cur.grid);
    view.draw(cur.opCells ? [{ cells: cur.opCells, color: colors().accent, dash: false }] : []);
    if (practiceLink) { practiceLink.href = `#/practice/build/${encodeURIComponent(id)}/${st.page}`; practiceLink.textContent = pages.length > 1 ? t('lab.demo.practice_page', { n: st.page + 1 }) : t('lab.b.practice'); }
    comment.textContent = cur.comment; slider.value = st.page; label.textContent = t('lab.cmp.position_of', { pos: st.page + 1, max: pages.length });
  }
  const onKey = (e) => {
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && e.key !== ' ') return;
    const map = { ' ': () => (st.playing ? pause() : play()), ArrowLeft: () => setPage(st.page - 1), ArrowRight: () => setPage(st.page + 1),
      Home: () => setPage(0), End: () => setPage(last), m: () => { st.mirror = !st.mirror; mirrorChk.checked = st.mirror; render(); } };
    if (map[e.key] && !e.ctrlKey && !e.altKey && !e.metaKey) { e.preventDefault(); map[e.key](); }
  };
  document.addEventListener('keydown', onKey);
  window.addEventListener('lab:palette', render);
  const ro = new ResizeObserver(() => { view.resize(); render(); }); ro.observe(cv);
  render();
  ctx.hooks.view = { name: 'demo', setPos: setPage, play, pause, step: advance, setSpeed: (v) => { st.speed = v; },
    api: { setMirror: (v) => { st.mirror = !!v; mirrorChk.checked = st.mirror; render(); } },
    getState: () => ({ buildId: id, empty: false, page: st.page, pages: pages.length, mirrored: st.mirror, playing: st.playing, speed: st.speed,
      comment: cur.comment, opPiece: cur.opPiece, opCells: cur.opCells, gridHash: hashOf(cur.grid) }) };
  return { unmount() { pause(); ro.disconnect(); document.removeEventListener('keydown', onKey); window.removeEventListener('lab:palette', render); ctx.hooks.view = null; } };
}
