// 홈 화면의 리플레이 업로드 카드: 파일 선택/끌어놓기(여러 개, 순차 업로드) -> 검증/예상 시간 -> 플레이어 선택 -> 분석 시작/진행/취소.
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, postJSON, uploadReplay, token } from '../api.js';
import { MAX_UPLOAD_MB, fmtDuration, remainingSeconds, precheck, errCode } from '../lib/uploadtime.js';

export function mountUpload(onDone) {
  const files = []; // {key, name, state: 'uploading'|'ok'|'error', info?, err?}
  let player = '', job = null, t0 = 0, timer = 0, stopped = false, nkey = 0, busy = false, lastState = '';
  const list = h('ul', { class: 'upl-list', 'aria-live': 'polite' }), jobBox = h('div', { role: 'status', 'aria-live': 'polite' });
  const sel = h('select', { id: 'upl-player', onchange: (e) => { player = e.target.value; render(); } });
  const input = h('input', { type: 'file', id: 'upl-file', multiple: true, accept: '.ttrm,application/json', onchange: (e) => { addFiles(e.target.files); e.target.value = ''; } });
  // 비교 봇 레벨 목록: 서버가 레벨 메타를 내려주지 않아 정적으로 둔다. APP 값은 solver/levels.py 의 MEASURED(합성 시뮬레이션, UNVERIFIED)와 같아야 한다.
  const LEVEL_APP = { L1: 0.24, L2: 0.33, L3: 0.41, L4: 0.45, L5: 0.54, L6: 0.59 };
  let level = 'auto';
  try { const v = localStorage.getItem('lab.botLevel'); if (v === 'auto' || LEVEL_APP[v]) level = v; } catch (_) { /* 저장소 불가면 기본값 */ }
  const levelSel = h('select', { id: 'upl-level', 'aria-describedby': 'upl-level-hint', onchange: (e) => { level = e.target.value; try { localStorage.setItem('lab.botLevel', level); } catch (_) { /* 저장 실패는 무시 */ } render(); } },
    h('option', { value: 'auto', selected: level === 'auto' }, t('lab.upload.level_auto')),
    ...Object.keys(LEVEL_APP).map((l) => h('option', { value: l, selected: l === level }, t('lab.upload.level_opt', { level: l, app: LEVEL_APP[l].toFixed(2) }))));
  const levelHint = h('span', { class: 'muted', id: 'upl-level-hint' });
  const estEl = h('p', { class: 'muted' });
  const start = h('button', { type: 'button', class: 'primary', id: 'upl-start', onclick: () => startJob() }, t('lab.upload.start'));
  const drop = h('div', { class: 'upl-drop', 'data-testid': 'upl-drop' },
    h('p', {}, t('lab.upload.drop')), h('label', { for: 'upl-file' }, t('lab.upload.pick') + ' '), input);
  ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', (e) => addFiles(e.dataTransfer && e.dataTransfer.files));
  const running = () => job && job.state === 'running';
  const okFiles = () => files.filter((f) => f.state === 'ok');
  const per = (f) => f.info.per_player[player];
  const cur = (f) => (per(f).by_level && per(f).by_level[level]) || per(f); // 선택한 레벨의 추정/캐시(서버가 계산)

  async function addFiles(fl) {
    for (const file of Array.from(fl || [])) {
      const f = { key: ++nkey, name: file.name, state: 'uploading', file };
      files.push(f); render();
      const pre = precheck(file);
      if (pre) { f.state = 'error'; f.err = t('lab.upload.err.' + pre, { max: MAX_UPLOAD_MB }); render(); continue; }
      try { f.info = await uploadReplay(file); f.state = 'ok'; if (!player) player = f.info.default_player; }
      catch (e) { f.state = 'error'; const c = errCode(e.message); f.err = c === 'generic' ? t('lab.upload.err.generic', { error: e.message }) : t('lab.upload.err.' + c, { max: MAX_UPLOAD_MB }); }
      render();
    }
  }

  // 분석이 끝나면 캐시/예상 시간이 바뀐다. 같은 파일 재업로드는 멱등(sha 기준)이라 서버가 새로 계산한 info 를 받는다.
  async function refreshInfo() {
    for (const f of okFiles()) {
      try { f.info = await uploadReplay(f.file); } catch (_) { /* 갱신 실패면 이전 추정 유지 */ }
    }
  }

  function render() {
    const ok = okFiles(), players = [...new Set(ok.flatMap((f) => f.info.players))];
    if (players.length && !players.includes(player)) player = players[0];
    sel.replaceChildren(...players.map((p) => h('option', { value: p, selected: p === player }, p)));
    list.replaceChildren(...files.map((f) => h('li', { 'data-state': f.state },
      h('b', {}, f.name), ' ',
      f.state === 'uploading' ? h('span', { class: 'muted' }, t('lab.upload.status.uploading')) : null,
      f.state === 'error' ? h('span', { class: 'error' }, f.err) : null,
      f.state === 'ok' ? h('span', {}, per(f)
        ? t('lab.upload.status.ok', { rounds: per(f).rounds, est: fmtDuration(cur(f).est_seconds) }) + (cur(f).cached ? ' · ' + t('lab.upload.cached_badge') : '')
        : t('lab.upload.status.no_player')) : null)));
    const used = ok.filter(per);
    const est = used.reduce((a, f) => a + cur(f).est_seconds, 0);
    estEl.textContent = used.length ? t('lab.upload.est_total', { est: fmtDuration(est) }) + ' — ' + t('lab.upload.est_note', { max: used[0].info.max_rounds }) : '';
    start.disabled = !used.length || !!running() || busy || files.some((f) => f.state === 'uploading');
    sel.disabled = !!running();
    levelSel.disabled = !!running();
    levelHint.textContent = t(level === 'auto' ? 'lab.upload.level_hint_auto' : 'lab.upload.level_hint_fixed');
    renderJob();
  }

  function renderJob() {
    if (!job) { jobBox.replaceChildren(); return; }
    const el = job.started ? Date.now() / 1000 - job.started : (Date.now() - t0) / 1000, run = job.state === 'running';
    const rem = remainingSeconds(el, job.progress || 0, job.est_seconds || 0);
    const cachedAll = job.total > 0 && job.cached === job.total;
    const title = run ? t('lab.upload.running')
      : job.state === 'done' ? t(cachedAll ? 'lab.upload.done_cached' : 'lab.upload.done', { n: job.cached || 0, total: job.total || 0 })
        : t(job.state === 'cancelled' ? 'lab.upload.cancelled' : 'lab.upload.error');
    setChildren(jobBox, h('div', { class: 'card' },
      h('b', {}, title),
      job.cached && !cachedAll ? h('span', { class: 'muted' }, ' · ' + t('lab.upload.cached_badge') + ` ${job.cached}/${job.total}`) : null,
      run ? h('div', {}, h('progress', { max: 1, value: job.progress || 0, 'aria-label': t('lab.upload.progress') })) : null,
      run ? h('p', { class: 'muted' }, t('lab.upload.elapsed', { elapsed: fmtDuration(el), remaining: rem === null ? '?' : fmtDuration(rem) })) : null,
      run ? h('button', { type: 'button', id: 'upl-cancel', onclick: () => postJSON('/api/jobs/upload/cancel', {}).catch(() => {}) }, t('lab.upload.cancel')) : null,
      (job.errors || []).length ? h('ul', { class: 'error' }, job.errors.map((e) => h('li', {}, e))) : null,
      !run && job.state === 'done' ? h('p', { class: 'row' },
        (job.result_ids || []).length ? h('a', { href: '#/compare/' + encodeURIComponent(job.result_ids[0]), id: 'upl-link-compare' }, t('lab.upload.links.compare')) : null,
        h('a', { href: '#/recommend', id: 'upl-link-recommend' }, t('lab.upload.links.recommend'))) : null));
  }

  async function poll() {
    if (stopped) return;
    try { job = ((await getJSON('/api/jobs')).jobs || {}).upload || job; } catch (_) { /* 일시 오류면 이전 상태 유지 */ } // 목록 API 는 작업이 없어도 200 (콘솔에 404 가 안 찍힘)
    const was = lastState; lastState = job ? job.state : '';
    render();
    if (job && job.state !== 'running' && was === 'running') { onDone(); await refreshInfo(); if (!stopped) render(); }
    timer = setTimeout(poll, running() ? 700 : 3000);
  }

  async function startJob() {
    busy = true; render();
    const ids = okFiles().filter(per).map((f) => f.info.id);
    try {
      await postJSON('/api/analyze', { ids, player, level });
      t0 = Date.now(); lastState = 'running';
      job = { state: 'running', progress: 0, est_seconds: okFiles().filter(per).reduce((a, f) => a + cur(f).est_seconds, 0) };
    } catch (e) { job = { state: 'error', errors: [t('lab.upload.start_failed', { error: e.message })] }; }
    busy = false; clearTimeout(timer); render(); timer = setTimeout(poll, 400);
  }

  const el = h('section', { class: 'card upl', 'aria-labelledby': 'upl-h' },
    h('h3', { id: 'upl-h' }, t('lab.upload.title')), h('p', { class: 'muted' }, t('lab.upload.desc')),
    drop, list,
    h('div', { class: 'row' }, h('label', { for: 'upl-player' }, t('lab.upload.player')), sel, start),
    h('div', { class: 'row' }, h('label', { for: 'upl-level' }, t('lab.upload.level')), levelSel, levelHint), estEl, jobBox);
  render();
  if (token) poll(); // 서버에 이미 도는 업로드 분석이 있으면(새로고침) 이어서 보여준다
  return { el, unmount() { stopped = true; clearTimeout(timer); },
    state: () => ({ files: files.map((f) => ({ name: f.name, state: f.state, err: f.err || null, rounds: f.info && per(f) ? per(f).rounds : null, est: f.info && per(f) ? cur(f).est_seconds : null })),
      player, level, job: job ? { state: job.state, cached: job.cached || 0, total: job.total || 0 } : null }) };
}
