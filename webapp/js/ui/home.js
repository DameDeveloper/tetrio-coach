import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, postJSON, token } from '../api.js';
import { mountUpload } from './upload.js';

export async function mount(root, ctx) {
  const card = (href, key) => h('a', { class: 'card', href }, h('b', {}, t('lab.nav.' + key)), h('span', { class: 'muted' }, t('lab.home.desc.' + key)));
  const list = h('div'), jobBox = h('div', { role: 'status' });
  let items = [], timer = 0, stopped = false, lastState = '';

  async function loadItems() {
    if (!token) return;
    try { items = (await getJSON('/data/index.json')).items || []; } catch (_) { items = []; }
    list.replaceChildren(...[items.length ? h('ul', { class: 'analyses' }, items.map((it) => h('li', {}, h('a', { href: '#/compare/' + encodeURIComponent(it.id) }, it.title || it.id),
      it.created ? h('span', { class: 'muted' }, ' ' + it.created) : null)))
      : h('p', { class: 'muted' }, t('lab.home.no_analyses'))]);
  }
  // 앱이 시작한 비교 분석(daemon 스레드)의 진행률을 폴링한다. 작업이 없으면 404 -> 표시 없음.
  async function pollJob() {
    if (stopped || !token) return;
    let job = null;
    try { job = ((await getJSON('/api/jobs')).jobs || {}).analysis || null; } catch (_) { job = null; }
    if (job) {
      const running = job.state === 'running';
      jobBox.replaceChildren(...[h('div', { class: 'card' },
        h('b', {}, t('lab.home.job.' + job.state)), ' ', h('span', { class: 'muted' }, job.stage || ''),
        running ? h('div', {}, h('progress', { max: 1, value: job.progress || 0, 'aria-label': t('lab.home.job.progress') })) : null,
        running ? h('button', { type: 'button', onclick: () => postJSON('/api/jobs/analysis/cancel', {}).catch(() => {}) }, t('lab.home.job.cancel')) : null,
        (job.errors || []).length ? h('ul', { class: 'error' }, job.errors.map((e) => h('li', {}, e))) : null)].filter(Boolean));
      if (job.state !== lastState) { lastState = job.state; await loadItems(); }
      else if (running && job.done !== undefined) await loadItems();
    } else jobBox.replaceChildren();
    if (!stopped && (!job || job.state === 'running')) timer = setTimeout(pollJob, 1500);
  }

  const upload = mountUpload(() => loadItems());
  setChildren(root,
    h('h2', {}, t('lab.home.heading')),
    // 주 작업(업로드 -> 분석 결과)을 먼저, 기능 소개 카드는 그 아래에 둔다
    upload.el, jobBox, h('h3', {}, t('lab.home.analyses')), list,
    h('p', {}, h('a', { href: '#/compare/mock' }, t('lab.home.open_mock'))),
    h('h3', {}, t('lab.home.more')),
    h('div', { class: 'cards' }, card('#/compare', 'compare'), card('#/builds', 'builds'), card('#/recommend', 'recommend'), card('#/demo', 'demo'), card('#/practice', 'practice'), card('#/settings', 'settings')));
  await loadItems();
  await pollJob();
  ctx.hooks.view = { name: 'home', step() {}, setPos() {}, play() {}, pause() {}, setSpeed() {}, api: {},
    getState: () => ({ analyses: items.map((i) => i.id), job: lastState || null, upload: upload.state() }) };
  return { unmount() { stopped = true; clearTimeout(timer); upload.unmount(); ctx.hooks.view = null; } };
}
