// 빌드 추천: 설문 -> POST /api/recommend (recommender.recommend). 분석 결과(agg.json)가 없으면 추천은 비활성.
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, postJSON } from '../api.js';
import { loadBuilds, nameOf, statusBadge, warningsBox } from '../lib/builds.js';
import { practiceButton } from './builds.js';

const ATTRS = ['tspin', 'tsd', 'tst', 'pc', 'quad', 'combo', 'defense', 'stacking', 'hold_needed'];
const GOALS = ['apm', 'vs', 'pc', 'consistency', 'fun'];

export async function mount(root, ctx) {
  let status = { has_agg: false }, byId = new Map();
  try { status = await getJSON('/api/recommend/status'); } catch (_) { /* 토큰 없음 등 */ }
  try { byId = new Map((await loadBuilds()).map((b) => [b.id, b])); } catch (_) { /* 이름 표시만 id 로 대체 */ }
  const form = { prefs: new Set(), avoid: new Set(), goal: '', mem: '', hold: '' };
  const out = h('div', { role: 'region', 'aria-live': 'polite' }), msg = h('p', { class: 'muted', role: 'status' });
  const checks = (set, name) => h('div', { class: 'row' }, ATTRS.map((a) => h('label', { class: 'row' },
    h('input', { type: 'checkbox', dataset: { attr: a, group: name }, onchange: (e) => { if (e.target.checked) set.add(a); else set.delete(a); } }), t('lab.rec.attr.' + a))));
  const sel = (key, opts, label) => h('select', { 'aria-label': label, onchange: (e) => { form[key] = e.target.value; } }, opts.map(([v, txt]) => h('option', { value: v }, txt)));
  const goalSel = sel('goal', [['', t('lab.rec.any')], ...GOALS.map((g) => [g, t('lab.rec.goal.' + g)])], t('lab.rec.goal'));
  const memSel = sel('mem', [['', t('lab.rec.any')], ...[1, 2, 3, 4, 5].map((n) => [String(n), t('lab.rec.mem_n', { n })])], t('lab.rec.mem'));
  const holdSel = sel('hold', [['', t('lab.rec.any')], ['yes', t('lab.rec.hold_yes')], ['no', t('lab.rec.hold_no')]], t('lab.rec.hold'));
  const submit = h('button', { type: 'button', class: 'primary', disabled: !status.has_agg, onclick: run }, t('lab.rec.run'));

  async function run() {
    msg.textContent = t('lab.rec.loading'); out.replaceChildren();
    const body = { prefs: [...form.prefs], avoid: [...form.avoid].filter((a) => !form.prefs.has(a)), goal: form.goal || null,
      memorization_max: form.mem ? Number(form.mem) : null, hold_ok: form.hold === '' ? null : form.hold === 'yes' };
    try { render(await postJSON('/api/recommend', body)); msg.textContent = ''; } catch (e) { msg.textContent = t('lab.rec.error', { error: e.message }); }
  }
  function render(res) {
    const nm = (id) => (byId.get(id) ? nameOf(byId.get(id)) : id);
    const ctxInfo = res.context || {};
    setChildren(out,
      h('p', { class: 'muted' }, t('lab.rec.context', { tier: ctxInfo.est_tier ?? '?', weak: (ctxInfo.weakness_categories || []).join(', ') || '—' })),
      res.queue_info && res.queue_info.active ? null : h('p', { class: 'muted' }, t('lab.rec.queue_none')),
      (res.inputs_missing || []).length ? h('p', { class: 'muted' }, t('lab.rec.missing', { list: res.inputs_missing.join(', ') })) : null,
      (res.items || []).length ? h('div', { class: 'recs' }, res.items.map((it) => {
        const b = byId.get(it.build_id);
        return h('section', { class: 'card rec', dataset: { build: it.build_id } },
          h('h3', {}, `#${it.rank} `, h('a', { href: '#/builds/' + encodeURIComponent(it.build_id) }, nm(it.build_id)), ' ', b ? statusBadge(b) : null),
          h('p', { class: 'muted' }, t('lab.rec.score', { score: it.score, cov: Math.round((it.data_coverage ?? 0) * 100) })),
          b ? warningsBox(b) : null,
          h('h4', {}, t('lab.rec.reasons')), h('ul', {}, it.reasons.map((r) => h('li', {}, r.text))),
          (it.caveats || []).length ? h('details', {}, h('summary', {}, t('lab.rec.caveats', { n: it.caveats.length })), h('ul', {}, it.caveats.map((c) => h('li', { class: 'muted' }, c)))) : null,
          h('div', { class: 'row actions' }, h('a', { class: 'card', style: 'padding:4px 12px', href: '#/builds/' + encodeURIComponent(it.build_id) }, t('lab.rec.detail')), b ? practiceButton(b) : null));
      })) : h('p', { class: 'muted' }, t('lab.rec.none')),
      (res.learning_order || []).length ? h('div', {}, h('h3', {}, t('lab.rec.order')), h('ol', {}, res.learning_order.map((id) => h('li', {}, h('a', { href: '#/builds/' + encodeURIComponent(id) }, nm(id)))))) : null);
    ctx.hooks.last = { ids: (res.items || []).map((i) => i.build_id) };
  }

  setChildren(root, h('h2', {}, t('lab.nav.recommend')),
    status.has_agg ? h('p', { class: 'muted' }, t('lab.rec.using', { user: status.username || '?' })) : h('div', { class: 'banner', role: 'alert' }, t('lab.rec.no_agg')),
    h('div', { class: 'settings-grid' },
      h('label', {}, t('lab.rec.prefs')), checks(form.prefs, 'prefs'), h('label', {}, t('lab.rec.avoid')), checks(form.avoid, 'avoid'),
      h('label', {}, t('lab.rec.goal')), goalSel, h('label', {}, t('lab.rec.mem')), memSel, h('label', {}, t('lab.rec.hold')), holdSel),
    h('p', { class: 'row' }, submit, msg), out);
  ctx.hooks.view = { name: 'recommend', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {},
    api: { setSurvey: (o) => { Object.assign(form, o, { prefs: new Set(o.prefs || form.prefs), avoid: new Set(o.avoid || form.avoid) }); }, run },
    getState: () => ({ hasAgg: !!status.has_agg, ids: ctx.hooks.last ? ctx.hooks.last.ids : [], cards: out.querySelectorAll('.rec').length, canRun: !submit.disabled }) };
  return { unmount() { ctx.hooks.view = null; } };
}
