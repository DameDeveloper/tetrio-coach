import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, token } from '../api.js';

export async function mount(root, ctx) {
  const card = (href, key) => h('a', { class: 'card', href }, h('b', {}, t('lab.nav.' + key)), h('span', { class: 'muted' }, t('lab.home.desc.' + key)));
  let items = [];
  if (token) { try { items = (await getJSON('/data/index.json')).items || []; } catch (_) { items = []; } }
  setChildren(root, 
    h('h2', {}, t('lab.home.heading')),
    h('div', { class: 'cards' }, card('#/compare', 'compare'), card('#/builds', 'builds'), card('#/demo', 'demo'), card('#/practice', 'practice'), card('#/settings', 'settings')),
    h('h3', {}, t('lab.home.analyses')),
    items.length ? h('ul', {}, items.map((it) => h('li', {}, h('a', { href: '#/compare/' + encodeURIComponent(it.id) }, it.title || it.id))))
      : h('p', { class: 'muted' }, t('lab.home.no_analyses')),
    h('p', {}, h('a', { href: '#/compare/mock' }, t('lab.home.open_mock'))));
  return { unmount() {} };
}
