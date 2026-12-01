// 설정 화면 껍데기: 핸들링/키 바인딩/언어/색약 팔레트. 저장은 서버 settings.json (토큰 필요).
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, postJSON, token } from '../api.js';
import { applyPalette } from '../render/theme.js';

// 비교 봇 실행 위치: auto(브라우저 웹워커, 실패 시 서버 Python으로 폴백) | js(브라우저만) | python(서버만)
export const DEFAULT_BOT_ENGINE = 'auto';
export const DEFAULTS = {
  lang: '', bot_engine: DEFAULT_BOT_ENGINE, colorblind: false, showGhost: true,
  handling: { das: 10, arr: 2, sdf: 6, lockDelay: 500 },
  keys: { left: 'ArrowLeft', right: 'ArrowRight', softDrop: 'ArrowDown', hardDrop: 'Space', cw: 'ArrowUp', ccw: 'KeyZ',
    r180: 'KeyA', hold: 'KeyC', undo: 'Backspace', restart: 'KeyR', hint: 'KeyH' },
};
export const withDefaults = (s) => ({ ...DEFAULTS, ...s, handling: { ...DEFAULTS.handling, ...(s || {}).handling },
  keys: { ...DEFAULTS.keys, ...(s || {}).keys } });

export async function mount(root, ctx) {
  const st = ctx.settings;
  const status = h('span', { class: 'muted', role: 'status' });
  const num = (grp, key, min, max, step) => h('input', { type: 'number', min, max, step, value: st.handling[key], 'aria-label': t('lab.set.' + key),
    onchange: (e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) st.handling[key] = Math.max(min, Math.min(max, v)); } });
  const keyBtn = (action) => {
    const b = h('button', { type: 'button' }, st.keys[action]);
    b.addEventListener('click', () => {
      b.textContent = t('lab.set.press_key'); b.focus();
      const on = (e) => { e.preventDefault(); e.stopPropagation(); if (e.code !== 'Escape') st.keys[action] = e.code; b.textContent = st.keys[action]; b.removeEventListener('keydown', on); };
      b.addEventListener('keydown', on);
    });
    return b;
  };
  const langSel = h('select', { 'aria-label': t('lab.set.language'), onchange: (e) => { st.lang = e.target.value; } },
    [['ko', '한국어'], ['en', 'English'], ['zh', '中文'], ['ja', '日本語']].map(([v, n]) => h('option', { value: v, selected: v === ctx.lang }, n)));
  const save = async () => {
    status.textContent = '';
    try {
      await postJSON('/api/settings', st); applyPalette(st); status.textContent = t('lab.set.saved');
      if (st.lang && st.lang !== ctx.lang) { // 언어가 바뀌면 새 언어로 문자열을 다시 불러온다 (URL 의 lang 이 우선하므로 갱신)
        const u = new URL(location.href); u.searchParams.set('lang', st.lang); location.replace(u.toString());
      }
    }
    catch (e) { status.textContent = t('lab.set.save_failed', { error: e.message }); }
  };
  const cacheInfo = h('span', { class: 'muted', role: 'status' });
  const fmtSize = (b) => (b >= 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB');
  const showCache = (c) => { cacheInfo.textContent = t('lab.set.cache_info', { entries: c.entries, size: fmtSize(c.bytes) }); };
  const loadCache = async () => { try { showCache(await getJSON('/api/cache')); } catch (_) { cacheInfo.textContent = ''; } };
  const clearCache = async () => {
    try { const r = await postJSON('/api/cache/clear', {}); cacheInfo.textContent = t('lab.set.cache_cleared', { entries: r.cleared.entries }); }
    catch (e) { cacheInfo.textContent = t('lab.set.cache_failed', { error: e.message }); }
  };
  if (token) loadCache();
  setChildren(root, 
    h('h2', {}, t('lab.nav.settings')),
    h('div', { class: 'settings-grid' },
      h('label', {}, t('lab.set.language')), langSel,
      h('label', {}, t('lab.set.das')), num('handling', 'das', 0, 30, 0.5),
      h('label', {}, t('lab.set.arr')), num('handling', 'arr', 0, 10, 0.5),
      h('label', {}, t('lab.set.sdf')), num('handling', 'sdf', 1, 100, 1),
      h('label', {}, t('lab.set.lockDelay')), num('handling', 'lockDelay', 100, 2000, 50),
      h('label', {}, t('lab.set.bot_engine')), h('select', { 'aria-label': t('lab.set.bot_engine'), id: 'set-bot-engine', style: 'max-width:100%;min-width:0', onchange: (e) => { st.bot_engine = e.target.value; } },
        ['auto', 'js', 'python'].map((v) => h('option', { value: v, selected: v === st.bot_engine }, t('lab.set.bot_engine.' + v)))),
      h('label', {}, t('lab.set.colorblind')), h('input', { type: 'checkbox', checked: st.colorblind, onchange: (e) => { st.colorblind = e.target.checked; applyPalette(st); } }),
      h('label', {}, t('lab.set.show_ghost')), h('input', { type: 'checkbox', checked: st.showGhost, onchange: (e) => { st.showGhost = e.target.checked; } })),
    h('h3', { style: 'margin-top:16px' }, t('lab.set.keys')),
    h('div', { class: 'settings-grid' }, Object.keys(st.keys).flatMap((a) => [h('label', {}, t('lab.key.' + a)), keyBtn(a)])),
    h('p', { class: 'row' }, h('button', { type: 'button', class: 'primary', disabled: !token, onclick: save }, t('lab.set.save')),
      h('button', { type: 'button', onclick: () => { Object.assign(st, structuredClone(DEFAULTS), { lang: st.lang }); mount(root, ctx); } }, t('lab.set.reset')), status),
    h('h3', { style: 'margin-top:16px' }, t('lab.set.cache')),
    h('p', { class: 'row' }, h('button', { type: 'button', id: 'cache-clear', disabled: !token, onclick: clearCache }, t('lab.set.cache_clear')), cacheInfo),
    h('p', { class: 'muted' }, t('lab.set.note')));
  return { unmount() {} };
}
