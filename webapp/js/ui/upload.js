// 홈 화면의 리플레이 업로드 카드: 파일 선택/끌어놓기(여러 개, 순차 업로드) -> 검증/예상 시간 -> 플레이어 선택 -> 분석 시작/진행/취소.
import { h, setChildren } from '../lib/dom.js';
import { t } from '../i18n.js';
import { getJSON, postJSON, uploadReplay, token } from '../api.js';
import { runBotRounds, workerSupported } from './botclient.js';
import { DEFAULT_BOT_ENGINE } from './settings.js';
import { MAX_UPLOAD_MB, fmtDuration, remainingSeconds, precheck, errCode } from '../lib/uploadtime.js';

export function mountUpload(onDone) {
  const files = []; // {key, name, state: 'uploading'|'ok'|'error', info?, err?}
  let lastReq = null, clientRunning = false, cancelFlag = false, localProg = 0, fallbackNote = '', engineUsed = '';
  let player = '', job = null, t0 = 0, timer = 0, stopped = false, nkey = 0, busy = false, lastState = '';
  const list = h('ul', { class: 'upl-list', 'aria-live': 'polite' }), jobBox = h('div', { role: 'status', 'aria-live': 'polite' });
  const sel = h('select', { id: 'upl-player', onchange: (e) => { player = e.target.value; render(); } });
  const input = h('input', { type: 'file', id: 'upl-file', multiple: true, accept: '.ttrm,application/json', onchange: (e) => { addFiles(e.target.files); e.target.value = ''; } });
  const estEl = h('p', { class: 'muted' });
  const start = h('button', { type: 'button', class: 'primary', id: 'upl-start', onclick: () => startJob() }, t('lab.upload.start'));
  const drop = h('div', { class: 'upl-drop', 'data-testid': 'upl-drop' },
    h('p', {}, t('lab.upload.drop')), h('label', { for: 'upl-file' }, t('lab.upload.pick') + ' '), input);
  ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', (e) => addFiles(e.dataTransfer && e.dataTransfer.files));
  const running = () => job && (job.state === 'running' || job.state === 'awaiting_client');
  const okFiles = () => files.filter((f) => f.state === 'ok');
  const per = (f) => f.info.per_player[player];

  async function addFiles(fl) {
    for (const file of Array.from(fl || [])) {
      const f = { key: ++nkey, name: file.name, state: 'uploading' };
      files.push(f); render();
      const pre = precheck(file);
      if (pre) { f.state = 'error'; f.err = t('lab.upload.err.' + pre, { max: MAX_UPLOAD_MB }); render(); continue; }
      try { f.info = await uploadReplay(file); f.state = 'ok'; if (!player) player = f.info.default_player; }
      catch (e) { f.state = 'error'; const c = errCode(e.message); f.err = c === 'generic' ? t('lab.upload.err.generic', { error: e.message }) : t('lab.upload.err.' + c, { max: MAX_UPLOAD_MB }); }
      render();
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
        ? t('lab.upload.status.ok', { rounds: per(f).rounds, est: fmtDuration(per(f).est_seconds) }) + (per(f).cached ? ' · ' + t('lab.upload.cached_badge') : '')
        : t('lab.upload.status.no_player')) : null)));
    const used = ok.filter(per);
    const est = used.reduce((a, f) => a + per(f).est_seconds, 0);
    estEl.textContent = used.length ? t('lab.upload.est_total', { est: fmtDuration(est) }) + ' — ' + t('lab.upload.est_note', { max: used[0].info.max_rounds }) : '';
    start.disabled = !used.length || !!running() || busy || files.some((f) => f.state === 'uploading');
    sel.disabled = !!running();
    renderJob();
  }

  function renderJob() {
    if (!job) { jobBox.replaceChildren(); return; }
    const el = job.started ? Date.now() / 1000 - job.started : (Date.now() - t0) / 1000, run = running();
    const prog = Math.max(job.progress || 0, run ? localProg : 0);
    const rem = remainingSeconds(el, prog, job.est_seconds || 0);
    const cachedAll = job.total > 0 && job.cached === job.total;
    const title = run ? t(job.state === 'awaiting_client' ? 'lab.upload.running_browser' : 'lab.upload.running')
      : job.state === 'done' ? t(cachedAll ? 'lab.upload.done_cached' : 'lab.upload.done', { n: job.cached || 0, total: job.total || 0 })
        : t(job.state === 'cancelled' ? 'lab.upload.cancelled' : 'lab.upload.error');
    setChildren(jobBox, h('div', { class: 'card' },
      h('b', {}, title),
      job.cached && !cachedAll ? h('span', { class: 'muted' }, ' · ' + t('lab.upload.cached_badge') + ` ${job.cached}/${job.total}`) : null,
      run ? h('div', {}, h('progress', { max: 1, value: prog, 'aria-label': t('lab.upload.progress') })) : null,
      run ? h('p', { class: 'muted' }, t('lab.upload.elapsed', { elapsed: fmtDuration(el), remaining: rem === null ? '?' : fmtDuration(rem) })) : null,
      fallbackNote ? h('p', { class: 'muted', id: 'upl-fallback', role: 'note' }, fallbackNote) : null,
      run ? h('button', { type: 'button', id: 'upl-cancel', onclick: () => { cancelFlag = true; postJSON('/api/jobs/upload/cancel', {}).catch(() => {}); } }, t('lab.upload.cancel')) : null,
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
    if (job && job.state === 'awaiting_client' && !clientRunning && !cancelFlag && (job.pending || []).length) runClient(job.pending);
    if (job && !running() && (was === 'running' || was === 'awaiting_client')) onDone();
    timer = setTimeout(poll, running() ? 700 : 3000);
  }

  async function botEngineSetting() {
    try { return (await getJSON('/api/settings')).bot_engine || DEFAULT_BOT_ENGINE; } catch (_) { return DEFAULT_BOT_ENGINE; }
  }

  // 브라우저 봇: 대기 라운드를 워커로 처리해 서버에 올린다. 실패하면 auto 모드는 서버 Python 분석으로 폴백(js 모드는 오류 표시).
  async function runClient(pending) {
    clientRunning = true;
    try {
      await runBotRounds(pending, { onProgress: (f) => { localProg = f; renderJob(); }, isCancelled: () => cancelFlag });
    } catch (e) {
      if (!cancelFlag && e.code !== 'cancelled') {
        if (lastReq && lastReq.mode !== 'js') {
          fallbackNote = t('lab.upload.fallback', { reason: e.code || e.message });
          engineUsed = 'python-fallback'; localProg = 0;
          try { await postJSON('/api/analyze', { ids: lastReq.ids, player: lastReq.player, engine: 'python' }); }
          catch (e2) { job = { state: 'error', errors: [t('lab.upload.start_failed', { error: e2.message })] }; }
        } else job = { state: 'error', errors: [t('lab.upload.start_failed', { error: e.message })] };
      }
    } finally { clientRunning = false; render(); }
  }

  async function startJob() {
    busy = true; render();
    const ids = okFiles().filter(per).map((f) => f.info.id);
    try {
      const mode = await botEngineSetting();
      const engine = mode === 'python' || !workerSupported() ? 'python' : 'js';
      if (mode === 'js' && engine === 'python') throw new Error(t('lab.upload.no_worker'));
      cancelFlag = false; localProg = 0; fallbackNote = ''; lastReq = { ids, player, mode }; engineUsed = engine;
      await postJSON('/api/analyze', { ids, player, engine });
      t0 = Date.now(); lastState = 'running';
      job = { state: 'running', progress: 0, est_seconds: okFiles().filter(per).reduce((a, f) => a + per(f).est_seconds, 0) };
    } catch (e) { job = { state: 'error', errors: [t('lab.upload.start_failed', { error: e.message })] }; }
    busy = false; clearTimeout(timer); render(); timer = setTimeout(poll, 400);
  }

  const el = h('section', { class: 'card upl', 'aria-labelledby': 'upl-h' },
    h('h3', { id: 'upl-h' }, t('lab.upload.title')), h('p', { class: 'muted' }, t('lab.upload.desc')),
    drop, list,
    h('div', { class: 'row' }, h('label', { for: 'upl-player' }, t('lab.upload.player')), sel, start), estEl, jobBox);
  render();
  if (token) poll(); // 서버에 이미 도는 업로드 분석이 있으면(새로고침) 이어서 보여준다
  return { el, unmount() { stopped = true; clearTimeout(timer); },
    state: () => ({ files: files.map((f) => ({ name: f.name, state: f.state, err: f.err || null, rounds: f.info && per(f) ? per(f).rounds : null, est: f.info && per(f) ? per(f).est_seconds : null })),
      player, engine: engineUsed, fallback: fallbackNote || null, job: job ? { state: job.state, cached: job.cached || 0, total: job.total || 0 } : null }) };
}
