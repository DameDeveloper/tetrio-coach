// 아직 구현되지 않은 화면 자리표시자 (demo/practice/builds)
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
const PHASE = { practice: 'P3' };
export function make(name) {
  return { async mount(root) {
    setChildren(root, h('h2', {}, t('lab.nav.' + name)), h('p', { class: 'muted' }, t('lab.soon', { phase: PHASE[name] })));
    return { unmount() {} };
  } };
}
