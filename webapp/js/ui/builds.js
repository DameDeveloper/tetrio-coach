// 빌드 탐색: 필터/정렬/목록, #/builds/<id> 상세. "이 빌드 연습하기"는 P3 까지 비활성.
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { warningsBox, hasWarnings, loadBuilds, nameOf, fumenOf, statusBadge, coverageText, attackText, infoPanel, tr, DIFF_ORDER } from '../lib/builds.js';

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
  if (ok) return h('a', { class: 'card practice-btn', href: '#/practice/build/' + encodeURIComponent(b.id), style: 'padding:4px 12px' }, t('lab.b.practice'));
  return h('span', { class: 'practice-wrap', title: t('lab.b.practice_no_fumen') },
    h('button', { type: 'button', 'aria-disabled': 'true', class: 'is-disabled', onclick: (e) => e.preventDefault() }, t('lab.b.practice')),
    h('small', { class: 'muted' }, t('lab.b.practice_no_fumen')));
}

export async function mount(root, ctx, params) {
  let all;
  try { all = await loadBuilds(); } catch (e) { setChildren(root, h('p', { class: 'error' }, t('lab.b.load_error', { error: e.message }))); return { unmount() {} }; }
  const byId = new Map(all.map((b) => [b.id, b]));
  const id = params[0];
  if (id) return detail(root, ctx, byId.get(id), id, byId);

  const f = { q: '', cat: '', diff: '', status: '', fumen: false, sort: 'name' };
  const sel = (key, label, opts, prefix) => h('select', { 'aria-label': label, onchange: (e) => { f[key] = e.target.value; render(); } },
    h('option', { value: '' }, label), opts.map((v) => h('option', { value: v }, prefix ? tr(prefix, v) : v)));
  const q = h('input', { type: 'text', placeholder: t('lab.b.search'), 'aria-label': t('lab.b.search'), oninput: (e) => { f.q = e.target.value.trim().toLowerCase(); render(); } });
  const sortSel = h('select', { 'aria-label': t('lab.b.sort'), onchange: (e) => { f.sort = e.target.value; render(); } },
    Object.keys(SORTS).map((k) => h('option', { value: k }, t('lab.b.sort.' + k))));
  const fumenChk = h('input', { type: 'checkbox', onchange: (e) => { f.fumen = e.target.checked; render(); } });
  const count = h('span', { class: 'muted', role: 'status' }), list = h('div', { class: 'blist' });
  setChildren(root, h('h2', {}, t('lab.nav.builds')),
    h('div', { class: 'filters' }, q, sel('cat', t('lab.b.category'), uniq(all.map((b) => b.category)), 'lab.b.cat.'),
      sel('diff', t('lab.b.difficulty'), uniq(all.map((b) => b.difficulty)), 'lab.b.diff.'),
      sel('status', t('lab.b.status_label'), uniq(all.map((b) => b.status)), 'lab.b.status.'),
      h('label', { class: 'row' }, fumenChk, t('lab.b.only_fumen')), sortSel, count), list);

  let shown = [];
  function render() {
    shown = all.filter((b) => (!f.cat || b.category === f.cat) && (!f.diff || b.difficulty === f.diff) && (!f.status || b.status === f.status)
      && (!f.fumen || fumenOf(b).length) && (!f.q || [b.id, nameOf(b), ...(b.names || []), ...(b.tags || [])].join(' ').toLowerCase().includes(f.q)))
      .sort(SORTS[f.sort]);
    count.textContent = t('lab.b.count', { shown: shown.length, total: all.length });
    list.replaceChildren(...(shown.length ? shown.map((b) => h('a', { class: 'card bcard', href: '#/builds/' + encodeURIComponent(b.id), dataset: { id: b.id } },
      h('b', {}, nameOf(b)), h('div', { class: 'row' }, statusBadge(b), hasWarnings(b) ? h('span', { class: 'chip warnchip', title: t('lab.b.warning') }, '⚠') : null, h('span', { class: 'chip' }, tr('lab.b.cat.', b.category)), h('span', { class: 'chip' }, tr('lab.b.diff.', b.difficulty))),
      h('small', { class: 'muted' }, `${t('lab.b.output')}: ${attackText(b)} · ${t('lab.b.coverage')}: ${coverageText(b)}`),
      fumenOf(b).length ? null : h('small', { class: 'muted' }, t('lab.b.no_fumen_short')))) : [h('p', { class: 'muted' }, t('lab.b.none_match'))]));
  }
  render();
  ctx.hooks.view = { name: 'builds', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {},
    api: { setFilter: (o) => { Object.assign(f, o); render(); }, },
    getState: () => ({ total: all.length, shown: shown.length, ids: shown.map((b) => b.id), filters: { ...f }, detail: null }) };
  return { unmount() { ctx.hooks.view = null; } };
}

function detail(root, ctx, b, id, byId) {
  if (!b) { setChildren(root, h('p', { class: 'error' }, t('lab.b.not_found', { id })), h('a', { href: '#/builds' }, t('lab.b.back'))); return { unmount() {} }; }
  const hasFumen = fumenOf(b).length > 0;
  setChildren(root, h('p', {}, h('a', { href: '#/builds' }, '← ' + t('lab.b.back'))),
    h('h2', {}, nameOf(b), ' ', statusBadge(b)),
    warningsBox(b),
    h('div', { class: 'row actions' },
      hasFumen ? h('a', { class: 'card', href: '#/demo/' + encodeURIComponent(id), style: 'padding:4px 12px' }, t('lab.b.demo'))
        : h('span', { class: 'muted' }, t('lab.b.no_fumen')),
      practiceButton(b)),
    infoPanel(b, byId));
  ctx.hooks.view = { name: 'builds', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {}, api: {},
    getState: () => ({ detail: id, hasFumen, status: b.status || null }) };
  return { unmount() { ctx.hooks.view = null; } };
}
