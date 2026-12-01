// 아직 구현되지 않은 화면 자리표시자 (demo/practice/builds)
import { h } from '../lib/dom.js';
import { t } from '../i18n.js';
const PHASE = { demo: 'P2', practice: 'P3', builds: 'P3' };
export function make(name) {
  return { async mount(root) {
    root.replaceChildren(h('h2', {}, t('lab.nav.' + name)), h('p', { class: 'muted' }, t('lab.soon', { phase: PHASE[name] })));
    return { unmount() {} };
  } };
}
