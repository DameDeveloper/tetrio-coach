// builds.json(builds/1) 로더와 표시 헬퍼. 거의 모든 필드가 null 일 수 있으므로 전부 null-안전하게 다룬다.
import { getJSON } from '../api.js';
import { h } from './dom.js';
import { t } from '../i18n.js';
import { isDiscId, nameDiscovered } from './discovered.js';
import { isShapeUnverified } from './complete.js';
export { isComplete, isShapeUnverified } from './complete.js';
export { isDiscId };

let cache = null;
export function loadBuilds() {
  if (!cache) cache = getJSON('/builds.json').then((d) => d.builds || []).catch((e) => { cache = null; throw e; });
  return cache;
}
// 발굴 빌드: 파일이 없으면 null (오류와 구분). 이름은 임시(실험 TSD-01 ...)
let discCache = null;
export function loadDiscovered() {
  if (!discCache) discCache = getJSON('/discovered_builds.json').then((d) => nameDiscovered(d.builds, t('lab.exp.name_prefix'))).catch(() => null);
  return discCache;
}
// 화면이 다루는 id 에 맞는 목록: disc-* 는 발굴 파일, 나머지는 builds.json (추천/일반 목록과 절대 섞지 않는다)
export const loadBuildsFor = async (id) => (isDiscId(id) ? (await loadDiscovered()) || [] : loadBuilds());
export const experimentalNotice = () => h('div', { class: 'banner warn', role: 'note', 'data-testid': 'exp-notice' }, t('lab.exp.notice'));
export const shapeWarning = (b) => (isShapeUnverified(b) ? h('div', { class: 'banner warn', role: 'note', 'data-testid': 'shape-unverified' }, '⚠ ' + t('lab.b.shape_unverified')) : null);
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
// requires.pieces_any: 대안 배열 [{pieces:[..], order:[[a,b]..]}] (문자열 배열인 옛 형식도 허용). 대안 사이 ' / ', order 는 J<S 형식(큐 등장 순서)
export function piecesText(alts) {
  if (!Array.isArray(alts) || !alts.length) return null;
  return alts.map((a) => {
    if (typeof a === 'string') return a;
    const ps = Array.isArray(a && a.pieces) ? a.pieces.join('') : '';
    const ord = Array.isArray(a && a.order) && a.order.length ? ' (' + a.order.map((o) => (Array.isArray(o) ? o.join('<') : String(o))).join(', ') + ')' : '';
    return ps + ord;
  }).filter(Boolean).join(' / ') || null;
}
export function pcChanceText(b) {
  const c = b.output && b.output.pc_chance;
  if (!c || c.value == null) return null;
  return `${(c.value <= 1 ? c.value * 100 : c.value).toFixed(2)}%${c.basis ? ' — ' + c.basis : ''}${c.verified ? '' : ' (' + t('lab.b.unverified') + ')'}`;
}
export function fumenNote(b) {
  const f = b.fumen || {};
  if (!fumenOf(b).length) return null;
  return [f.note, f.page_count ? t('lab.b.page_count', { n: f.page_count }) : null].filter(Boolean).join(' · ') || null;
}
export function executionText(b) {
  const e = b.execution; if (!e || (e.soft_drop == null && !e.note)) return null;
  return [e.soft_drop == null ? null : t(e.soft_drop ? 'lab.b.soft_drop_yes' : 'lab.b.soft_drop_no'), e.note].filter(Boolean).join(' · ');
}
export function audienceText(b) {
  const a = b.audience; if (!a || (a.level == null && !a.note)) return null;
  return [a.level ? tr('lab.b.level.', a.level) : null, a.note].filter(Boolean).join(' · ');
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
      row(t('lab.b.requires'), [piecesText(rq.pieces_any), rq.first_n ? t('lab.b.first_n', { n: rq.first_n }) : null, rq.hold_needed ? t('lab.b.hold_needed') : null,
        rq.mirror_ok ? t('lab.b.mirror_ok') : null, rq.note].filter(Boolean).join(' · ')),
      row(t('lab.b.pc_chance'), pcChanceText(b)),
      row(t('lab.b.fumen_note'), fumenNote(b)),
      row(t('lab.b.execution'), executionText(b)), row(t('lab.b.audience'), audienceText(b)),
      ...(b.conflicts || []).map((c) => h('div', { class: 'kv' }, h('dt', {}, t('lab.b.conflict', { field: c.field })),
        h('dd', {}, (c.claims || []).map((cl) => h('div', {}, String(cl.value) + (cl.basis ? ` [${cl.basis}]` : ''), cl.source && safeHref(cl.source) ? h('a', { href: safeHref(cl.source), target: '_blank', rel: 'noopener noreferrer' }, ' ↗') : null)),
          c.note ? h('div', { class: 'muted' }, c.note) : null))),
      row(t('lab.b.strengths'), tx.strengths_ko), row(t('lab.b.weaknesses'), tx.weaknesses_ko), row(t('lab.b.counters'), tx.counters_ko),
      (b.followups || []).length ? h('div', { class: 'kv' }, h('dt', {}, t('lab.b.followups')), h('dd', {}, join(links(b.followups)))) : null,
      (b.prereqs || []).length ? h('div', { class: 'kv' }, h('dt', {}, t('lab.b.prereqs')), h('dd', {}, join(links(b.prereqs)))) : null,
      (b.tags || []).length ? h('div', { class: 'kv' }, h('dt', {}, t('lab.b.tags')), h('dd', {}, b.tags.map((x) => h('span', { class: 'chip' }, x)))) : null),
    h('h3', {}, t('lab.b.sources')), srcs.length ? h('ul', { class: 'srcs' }, srcs) : h('p', { class: 'muted' }, t('lab.b.no_sources')));
}

// 빌드 경고(warnings[{code,text_ko,source}]): 초보 사용자 눈에 띄도록 배너로 표시. 출처는 http/https 링크만.
export function warningsBox(b) {
  const ws = Array.isArray(b.warnings) ? b.warnings.filter((w) => w && w.text_ko) : [];
  if (!ws.length) return null;
  return h('div', { class: 'banner warn', role: 'alert' }, ws.map((w) => h('div', {}, h('b', {}, '⚠ ' + t('lab.b.warning') + ' '), w.text_ko,
    w.source && safeHref(w.source) ? h('a', { href: safeHref(w.source), target: '_blank', rel: 'noopener noreferrer' }, ' ↗') : null)));
}
export const hasWarnings = (b) => Array.isArray(b.warnings) && b.warnings.some((w) => w && w.text_ko);
