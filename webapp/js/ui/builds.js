// 빌드 탐색: 필터/정렬/목록, #/builds/<id> 상세. "이 빌드 연습하기"는 P3 까지 비활성.
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { drawThumb } from '../render/thumb.js';
import { practiceUnsupported } from '../lib/discovered.js';
import { loadBuildsFor, loadDiscovered, isDiscId, experimentalNotice, warningsBox, isComplete, hasWarnings, loadBuilds, nameOf, fumenOf, statusBadge, coverageText, attackText, infoPanel, tr, DIFF_ORDER } from '../lib/builds.js';

const SORTS = {
  name: (a, b) => nameOf(a).localeCompare(nameOf(b)),
  difficulty: (a, b) => (DIFF_ORDER[a.difficulty] ?? 9) - (DIFF_ORDER[b.difficulty] ?? 9) || nameOf(a).localeCompare(nameOf(b)),
  coverage: (a, b) => (b.coverage?.value ?? -1) - (a.coverage?.value ?? -1),
  attack: (a, b) => (b.output?.attack_lines ?? -1) - (a.output?.attack_lines ?? -1),
  memorization: (a, b) => (a.memorization ?? 9) - (b.memorization ?? 9),
};
const uniq = (arr) => [...new Set(arr.filter((x) => x != null))].sort();

// 연습 버튼: fumen 이 있는 빌드만 활성. 비활성은 disabled 대신 aria-disabled + 보이는 이유 문구 (disabled 는 title 툴팁이 안 뜬다)
export function practiceButton(b) {
  const ok = fumenOf(b).length > 0;
  if (ok && practiceUnsupported(b)) return h('span', { class: 'practice-wrap', title: t('lab.b.practice_unsupported') },
    h('button', { type: 'button', 'aria-disabled': 'true', class: 'is-disabled', onclick: (e) => e.preventDefault() }, t('lab.b.practice')),
    h('small', { class: 'muted' }, t('lab.b.practice_unsupported')));
  if (ok) return h('a', { class: 'card practice-btn', href: '#/practice/build/' + encodeURIComponent(b.id), style: 'padding:4px 12px' }, t('lab.b.practice'));
  return h('span', { class: 'practice-wrap', title: t('lab.b.practice_no_fumen') },
    h('button', { type: 'button', 'aria-disabled': 'true', class: 'is-disabled', onclick: (e) => e.preventDefault() }, t('lab.b.practice')),
    h('small', { class: 'muted' }, t('lab.b.practice_no_fumen')));
}

const tabs = (exp) => h('nav', { class: 'tabs', 'aria-label': t('lab.nav.builds') },
  h('a', { href: '#/builds', 'aria-current': exp ? null : 'page', 'data-testid': 'tab-normal' }, t('lab.exp.tab_normal')),
  h('a', { href: '#/builds/experimental', 'aria-current': exp ? 'page' : null, 'data-testid': 'tab-exp' }, t('lab.exp.tab')));

// "실험적 빌드" 탭: solver.discover 후보. 일반 목록/추천과 분리, 임시 이름 + 미검증 배지, 가족(TSD/TST/..) 칩 필터
async function experimental(root, ctx) {
  const all = await loadDiscovered();
  const head = [h('h2', {}, t('lab.nav.builds')), tabs(true)];
  const hooks = (extra) => { ctx.hooks.view = { name: 'builds', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {}, api: {},
    getState: () => ({ tab: 'experimental', ...extra() }) }; };
  if (!all || !all.length) {
    setChildren(root, ...head, h('p', { class: 'muted', 'data-testid': 'exp-empty' }, t('lab.exp.empty')));
    hooks(() => ({ total: 0, shown: 0, ids: [], names: [], family: '' }));
    return { unmount() { ctx.hooks.view = null; } };
  }
  const fams = uniq(all.map((b) => b.family));
  let fam = '';
  const famLabel = (f) => (f === 'other' ? t('lab.exp.fam_other') : f.toUpperCase());
  const chips = h('div', { class: 'row chips', role: 'group', 'aria-label': t('lab.exp.family') });
  const count = h('span', { class: 'muted', role: 'status' }), list = h('div', { class: 'blist' });
  let shown = [];
  const chip = (f, label) => h('button', { type: 'button', class: 'chipbtn', 'aria-pressed': String(fam === f), dataset: { fam: f }, onclick: () => { fam = f; render(); } }, label);
  const paint = (c) => { try { drawThumb(c, all.find((b) => b.id === c.parentElement.dataset.id)); } catch (_) { c.dataset.thumb = 'none'; } };
  function render() {
    shown = all.filter((b) => !fam || b.family === fam);
    chips.replaceChildren(chip('', t('lab.exp.fam_all')), ...fams.map((f) => chip(f, `${famLabel(f)} (${all.filter((b) => b.family === f).length})`)));
    count.textContent = t('lab.exp.count', { shown: shown.length, total: all.length });
    list.replaceChildren(...shown.map((b) => h('div', { class: 'card bcard', dataset: { id: b.id } },
      h('canvas', { class: 'bthumb', width: 60, height: 120, 'aria-hidden': 'true' }),
      h('b', {}, nameOf(b)),
      h('div', { class: 'row' }, h('span', { class: 'badge unverified exp-badge', title: t('lab.exp.notice') }, t('lab.exp.badge')), h('span', { class: 'chip' }, famLabel(b.family))),
      h('small', { class: 'muted' }, `${t('lab.b.coverage')}: ${coverageText(b)}`),
      h('small', { class: 'muted' }, t('lab.exp.cov_meaning')),
      h('div', { class: 'row actions' }, h('a', { href: '#/builds/' + encodeURIComponent(b.id) }, t('lab.exp.detail')),
        fumenOf(b).length ? h('a', { class: 'card', href: '#/demo/' + encodeURIComponent(b.id), style: 'padding:4px 12px' }, t('lab.b.demo')) : null, practiceButton(b)))));
    list.querySelectorAll('canvas.bthumb').forEach(paint); // 후보는 수십 개 수준이라 지연 렌더 없이 바로 그린다
  }
  setChildren(root, ...head, experimentalNotice(), chips, count, list);
  render();
  hooks(() => ({ total: all.length, shown: shown.length, ids: shown.map((b) => b.id), names: shown.map(nameOf), family: fam }));
  return { unmount() { ctx.hooks.view = null; } };
}

export async function mount(root, ctx, params) {
  if (params[0] === 'experimental') return experimental(root, ctx);
  let all;
  try { all = await loadBuildsFor(params[0]); } catch (e) { setChildren(root, h('p', { class: 'error' }, t('lab.b.load_error', { error: e.message }))); return { unmount() {} }; }
  const byId = new Map(all.map((b) => [b.id, b]));
  const id = params[0];
  if (id) return detail(root, ctx, byId.get(id), id, byId);

  const f = { incomplete: false, q: '', cat: '', diff: '', status: '', fumen: false, sort: 'name' };
  const sel = (key, label, opts, prefix) => h('select', { 'aria-label': label, onchange: (e) => { f[key] = e.target.value; render(); } },
    h('option', { value: '' }, label), opts.map((v) => h('option', { value: v }, prefix ? tr(prefix, v) : v)));
  const q = h('input', { type: 'text', placeholder: t('lab.b.search'), 'aria-label': t('lab.b.search'), oninput: (e) => { f.q = e.target.value.trim().toLowerCase(); render(); } });
  const sortSel = h('select', { 'aria-label': t('lab.b.sort'), onchange: (e) => { f.sort = e.target.value; render(); } },
    Object.keys(SORTS).map((k) => h('option', { value: k }, t('lab.b.sort.' + k))));
  const fumenChk = h('input', { type: 'checkbox', onchange: (e) => { f.fumen = e.target.checked; render(); } });
  const hiddenN = all.filter((b) => !isComplete(b)).length;
  const incChk = h('input', { type: 'checkbox', 'data-testid': 'show-incomplete', onchange: (e) => { f.incomplete = e.target.checked; render(); } });
  const incLabel = h('label', { class: 'row', 'data-testid': 'incomplete-label' }, incChk, t('lab.b.show_incomplete', { n: hiddenN }));
  const count = h('span', { class: 'muted', role: 'status' }), list = h('div', { class: 'blist' });
  setChildren(root, h('h2', {}, t('lab.nav.builds')), tabs(false),
    h('div', { class: 'filters' }, q, sel('cat', t('lab.b.category'), uniq(all.map((b) => b.category)), 'lab.b.cat.'),
      sel('diff', t('lab.b.difficulty'), uniq(all.map((b) => b.difficulty)), 'lab.b.diff.'),
      sel('status', t('lab.b.status_label'), uniq(all.map((b) => b.status)), 'lab.b.status.'),
      h('label', { class: 'row' }, fumenChk, t('lab.b.only_fumen')), incLabel, sortSel, count), list);

  const byIdAll = byId;
  let shown = [];
  function render() {
    shown = all.filter((b) => (f.incomplete || isComplete(b)) && (!f.cat || b.category === f.cat) && (!f.diff || b.difficulty === f.diff) && (!f.status || b.status === f.status)
      && (!f.fumen || fumenOf(b).length) && (!f.q || [b.id, nameOf(b), ...(b.names || []), ...(b.tags || [])].join(' ').toLowerCase().includes(f.q)))
      .sort(SORTS[f.sort]);
    count.textContent = t('lab.b.count', { shown: shown.length, total: all.length });
    list.replaceChildren(...(shown.length ? shown.map((b) => h('a', { class: 'card bcard', href: '#/builds/' + encodeURIComponent(b.id), dataset: { id: b.id } },
      h('canvas', { class: 'bthumb', width: 60, height: 120, 'aria-hidden': 'true' }),
      h('b', {}, nameOf(b)), h('div', { class: 'row' }, statusBadge(b), hasWarnings(b) ? h('span', { class: 'chip warnchip', title: t('lab.b.warning') }, '⚠') : null, h('span', { class: 'chip' }, tr('lab.b.cat.', b.category)), h('span', { class: 'chip' }, tr('lab.b.diff.', b.difficulty))),
      h('small', { class: 'muted' }, `${t('lab.b.output')}: ${attackText(b)} · ${t('lab.b.coverage')}: ${coverageText(b)}`),
      fumenOf(b).length ? null : h('small', { class: 'muted' }, t('lab.b.no_fumen_short')))) : [h('p', { class: 'muted' }, t('lab.b.none_match'))]));
    observeThumbs();
  }
  // 화면에 들어온 카드만 그린다(캐시는 drawThumb 안). IntersectionObserver 가 없으면 rAF 로 나눠 그린다.
  let io = null;
  function observeThumbs() {
    if (io) io.disconnect();
    const cvs = [...list.querySelectorAll('canvas.bthumb')], byId = (c) => byIdAll.get(c.parentElement.dataset.id);
    const paint = (c) => { if (!c.dataset.thumb) { try { drawThumb(c, byId(c)); } catch (_) { c.dataset.thumb = 'none'; } } };
    if (typeof IntersectionObserver === 'function') {
      io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { paint(e.target); io.unobserve(e.target); } }), { rootMargin: '200px' });
      cvs.forEach((c) => io.observe(c));
    } else { let i = 0; const step = () => { cvs.slice(i, i += 8).forEach(paint); if (i < cvs.length) requestAnimationFrame(step); }; requestAnimationFrame(step); }
  }
  render();
  ctx.hooks.view = { name: 'builds', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {},
    api: { setFilter: (o) => { Object.assign(f, o); render(); }, },
    getState: () => ({ total: all.length, hidden: hiddenN, shown: shown.length, ids: shown.map((b) => b.id), filters: { ...f }, detail: null }) };
  return { unmount() { if (io) io.disconnect(); ctx.hooks.view = null; } };
}

function detail(root, ctx, b, id, byId) {
  if (!b) { setChildren(root, h('p', { class: 'error' }, t('lab.b.not_found', { id })), h('a', { href: '#/builds' }, t('lab.b.back'))); return { unmount() {} }; }
  const hasFumen = fumenOf(b).length > 0;
  setChildren(root, h('p', {}, h('a', { href: isDiscId(id) ? '#/builds/experimental' : '#/builds' }, '← ' + t('lab.b.back'))),
    h('h2', {}, nameOf(b), ' ', statusBadge(b)),
    isDiscId(id) ? experimentalNotice() : null, warningsBox(b),
    h('div', { class: 'row actions' },
      hasFumen ? h('a', { class: 'card', href: '#/demo/' + encodeURIComponent(id), style: 'padding:4px 12px' }, t('lab.b.demo'))
        : h('span', { class: 'muted' }, t('lab.b.no_fumen')),
      practiceButton(b)),
    infoPanel(b, byId));
  ctx.hooks.view = { name: 'builds', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {}, api: {},
    getState: () => ({ detail: id, hasFumen, status: b.status || null }) };
  return { unmount() { ctx.hooks.view = null; } };
}
