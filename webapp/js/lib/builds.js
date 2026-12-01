// builds.json(builds/1) 로더와 표시 헬퍼. 거의 모든 필드가 null 일 수 있으므로 전부 null-안전하게 다룬다.
import { getJSON } from '../api.js';
import { h } from './dom.js';
import { t } from '../i18n.js';

let cache = null;
export function loadBuilds() {
  if (!cache) cache = getJSON('/builds.json').then((d) => d.builds || []).catch((e) => { cache = null; throw e; });
  return cache;
}
export const nameOf = (b) => b.name_ko || (b.names && b.names[0]) || b.id;
// fumen.pages: fumen 문자열 배열 (각각 독립 fumen 으로 디코드되어 이어 붙는다)
export const fumenOf = (b) => ((b.fumen && Array.isArray(b.fumen.pages)) ? b.fumen.pages.filter((s) => typeof s === 'string' && s) : []);
// 출처 URL 은 신뢰할 수 없는 데이터: http/https 만 링크로 만든다
export function safeHref(u) {
  try { const x = new URL(u); return x.protocol === 'http:' || x.protocol === 'https:' ? x.href : null; } catch (_) { return null; }
}
export const DIFF_ORDER = { easy: 0, medium: 1, hard: 2, expert: 3 };
export const tr = (prefix, v) => { if (v == null) return '—'; const s = t(prefix + v); return s === prefix + v ? String(v) : s; };

export function statusBadge(b) {
  const st = b.status || 'unverified';
  return h('span', { class: 'badge ' + st, title: t('lab.b.status_hint.' + st) }, tr('lab.b.status.', st));
}
export function coverageText(b) {
  const c = b.coverage || {};
  if (c.value == null) return t('lab.b.coverage_none');
  const pct = (c.value <= 1 ? c.value * 100 : c.value).toFixed(0) + '%';
  return `${pct} (${tr('lab.b.cov_kind.', c.kind)}${c.verified ? '' : ', ' + t('lab.b.unverified')})`;
}
export const attackText = (b) => { const o = b.output || {}; return o.attack_lines == null ? '—' : String(o.attack_lines) + (o.kind ? ` (${o.kind})` : ''); };

// 상세 패널 (builds 화면과 demo 화면이 공유)
export function infoPanel(b, byId) {
  const tx = b.text || {}, rq = b.requires || {};
  const row = (k, v) => (v == null || v === '' ? null : h('div', { class: 'kv' }, h('dt', {}, k), h('dd', {}, v)));
  const links = (ids) => (ids || []).map((id) => (byId && byId.get(id) ? h('a', { href: '#/builds/' + encodeURIComponent(id) }, nameOf(byId.get(id))) : String(id)));
  const join = (arr) => arr.flatMap((x, i) => (i ? [', ', x] : [x]));
  const srcs = (b.sources || []).map((s) => {
    const href = safeHref(s.url);
    return h('li', {}, href ? h('a', { href, target: '_blank', rel: 'noopener noreferrer' }, s.title || href) : (s.title || t('lab.b.no_link')),
      s.kind ? h('span', { class: 'muted' }, ` [${s.kind}]`) : null, s.accessed ? h('span', { class: 'muted' }, ` ${s.accessed}`) : null,
      s.note ? h('div', { class: 'muted' }, s.note) : null);
  });
  return h('div', { class: 'info' },
    h('p', {}, tx.summary_ko || t('lab.b.no_summary')),
    h('dl', { class: 'kvs' },
      row(t('lab.b.category'), tr('lab.b.cat.', b.category)), row(t('lab.b.difficulty'), tr('lab.b.diff.', b.difficulty)),
      row(t('lab.b.memorization'), b.memorization == null ? null : `${b.memorization}/5`),
      row(t('lab.b.coverage'), coverageText(b)), row(t('lab.b.output'), attackText(b)),
      row(t('lab.b.requires'), [rq.note, rq.pieces_any && rq.pieces_any.join(' / '), rq.hold_needed ? t('lab.b.hold_needed') : null].filter(Boolean).join(' · ')),
      row(t('lab.b.strengths'), tx.strengths_ko), row(t('lab.b.weaknesses'), tx.weaknesses_ko), row(t('lab.b.counters'), tx.counters_ko),
      (b.followups || []).length ? h('div', { class: 'kv' }, h('dt', {}, t('lab.b.followups')), h('dd', {}, join(links(b.followups)))) : null,
      (b.prereqs || []).length ? h('div', { class: 'kv' }, h('dt', {}, t('lab.b.prereqs')), h('dd', {}, join(links(b.prereqs)))) : null,
      (b.tags || []).length ? h('div', { class: 'kv' }, h('dt', {}, t('lab.b.tags')), h('dd', {}, b.tags.map((x) => h('span', { class: 'chip' }, x)))) : null),
    h('h3', {}, t('lab.b.sources')), srcs.length ? h('ul', { class: 'srcs' }, srcs) : h('p', { class: 'muted' }, t('lab.b.no_sources')));
}
