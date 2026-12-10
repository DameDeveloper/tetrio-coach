import { token, testmode, realtime, getJSON, getLocale } from './api.js';
import { loadStrings, t } from './i18n.js';
import { hooks, installHooks } from './testhooks.js';
import { applyPalette, invalidateColors } from './render/theme.js';
import { withDefaults } from './ui/settings.js';
import { h } from './lib/dom.js';

installHooks(testmode);

const VIEWS = {
  '': () => import('./ui/home.js'),
  compare: () => import('./ui/compare.js'),
  settings: () => import('./ui/settings.js'),
  demo: () => import('./ui/demo.js'),
  practice: () => import('./ui/practice.js'),
  builds: () => import('./ui/builds.js'),
  recommend: () => import('./ui/recommend.js'),
};
const ctx = { testmode, realtime, hooks, settings: withDefaults({}), lang: 'ko' };
let current = null, navSeq = 0;

async function route() {
  const seq = ++navSeq;
  hooks.ready = false;
  const [name = '', ...params] = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent);
  hooks.route = location.hash || '#/';
  if (current) { current.unmount(); current = null; }
  const root = document.getElementById('view');
  const loader = VIEWS[name] || VIEWS[''];
  try {
    const mod = await loader();
    const view = await mod.mount(root, ctx, params);
    if (seq !== navSeq) { view.unmount(); return; }
    current = view;
    window.scrollTo(0, 0); // 화면이 바뀌면 이전 화면의 스크롤 위치를 이어받지 않는다
  } catch (e) {
    console.error(e);
    root.replaceChildren(h('p', { class: 'error' }, String(e.message || e)));
  }
  renderNav(name);
  hooks.ready = true;
}

function renderNav(active) {
  const items = [['', 'home'], ['compare', 'compare'], ['demo', 'demo'], ['builds', 'builds'], ['recommend', 'recommend'], ['practice', 'practice'], ['settings', 'settings']];
  document.getElementById('nav').replaceChildren(...items.map(([n, k]) =>
    h('a', { href: '#/' + n, 'aria-current': n === active ? 'page' : null }, t('lab.nav.' + k))));
}

async function init() {
  let saved = {};
  if (token) { try { saved = await getJSON('/api/settings'); } catch (_) { saved = {}; } }
  ctx.settings = withDefaults(saved);
  ctx.lang = new URLSearchParams(location.search).get('lang') || ctx.settings.lang || 'ko';
  ctx.settings.lang = ctx.lang;
  await loadStrings(getLocale, ctx.lang);
  applyPalette(ctx.settings);
  document.title = t('lab.app_title');
  window.addEventListener('hashchange', route);
  // OS 테마가 바뀌면 캔버스 색 캐시를 비우고 화면에 다시 그리라고 알린다 (CSS 는 스스로 바뀐다)
  matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => { invalidateColors(); window.dispatchEvent(new Event('lab:palette')); });
  await route();
  if (!token) document.getElementById('view').prepend(h('p', { class: 'banner', role: 'alert' }, t('lab.err.no_token')));
}
init();
