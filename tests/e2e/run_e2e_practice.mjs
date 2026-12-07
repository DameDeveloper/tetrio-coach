// 연습 화면(P3) e2e. 실행: node tests/e2e/run_e2e_practice.mjs
// (a) 같은 시드·키 입력의 보드가 core 와 무관한 독립 모델(ref_model.py)과 일치 (b) 힌트를 따르면 완주 + 결과 POST 저장
// (c) 이탈 경고 -> 되돌리기 (d) 설정 핸들링 반영 (e) 콘솔 에러 0, 390px 가로 스크롤 없음
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { loadPlaywright, startServer, stopAll, collector, PY, HERE } from './common.mjs';

const { chromium } = loadPlaywright();
const { check, report } = collector();
let browser;
const TOK = { L: 'left', R: 'right', CW: 'cw', CCW: 'ccw', R180: 'r180', SD: 'softDrop', HD: 'hardDrop' };

try {
  const real = await startServer();
  const synth = await startServer(['--synth-builds']);
  const set = await startServer(); // 설정 변경용 별도 서버(다른 시험에 영향 없게)
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  const logs = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) logs.push(m.type() + ': ' + m.text()); });
  page.on('pageerror', (e) => logs.push('PAGEERR ' + e.message));
  let navN = 0;
  const go = async (srv, hash) => { // 같은 URL 재방문이 리로드되지 않도록 매번 다른 쿼리를 붙인다
    for (let attempt = 0; ; attempt++) {
      const nLogs = logs.length;
      await page.goto(srv.url + '&testmode=1&n=' + (++navN) + hash);
      await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 15000 });
      // Windows 로컬에서 화면 모듈의 동적 import 가 간헐적으로 실패한다(서버 측 예외 없음) -> 그 경우만 한 번 다시 연다
      const importFailed = (await page.evaluate(() => window.__lab.errors)).some((m) => m.includes('dynamically imported module'));
      if (!importFailed || attempt >= 1) return;
      logs.length = nLogs; // 실패한 시도의 콘솔 로그는 다음 시도의 결과가 아니다
    }
  };
  const view = async () => (await page.evaluate(() => window.__lab.getState())).view;
  const call = (name, ...a) => page.evaluate(([n, args]) => window.__lab.call(n, ...args), [name, a]);
  const tap = (a) => page.evaluate((x) => { __lab.call('press', x); __lab.call('frames', 1); __lab.call('release', x); __lab.call('frames', 1); }, a);
  const frames = (n) => call('frames', n);

  // ---------- (a) 독립 모델 대조 ----------
  await go(real, '#/practice/random/5');
  let v = await view();
  check('practice random mounted', v.name === 'practice' && v.mode === 'random' && v.state === 'playing', v);
  const cmds = [], seen = [], pageBoards = [];
  for (let i = 0; i < 40; i++) {
    v = await view();
    if (v.state !== 'playing') break;
    const t = v.piece.t;
    seen.push(t);
    const pr = spawnSync(PY, [path.join(HERE, 'ref_model.py')], { input: JSON.stringify({ history: cmds, piece: t }), encoding: 'utf8' });
    if (pr.status !== 0) { check('ref_model plan', false, pr.stderr); break; }
    const { rot, dx } = JSON.parse(pr.stdout);
    for (let k = 0; k < rot; k++) await tap('cw');
    for (let k = 0; k < Math.abs(dx); k++) await tap(dx > 0 ? 'right' : 'left');
    const before = v.pieces;
    await tap('hardDrop');
    v = await view();
    if (v.pieces !== before + 1) { check('hardDrop locked a piece', false, { i, before, after: v.pieces, state: v.state }); break; }
    cmds.push({ piece: t, rot, dx });
    pageBoards.push({ rows: v.rows.concat(Array(40).fill(0)).slice(0, 40), hash: v.gridHash });
  }
  const mr = spawnSync(PY, [path.join(HERE, 'ref_model.py')], { input: JSON.stringify(cmds), encoding: 'utf8' });
  check('ref_model ran', mr.status === 0, mr.stderr);
  if (mr.status === 0) {
    const model = JSON.parse(mr.stdout);
    let bad = 0, firstBad = -1;
    model.forEach((m, i) => { if (m.hash !== pageBoards[i].hash || JSON.stringify(m.rows) !== JSON.stringify(pageBoards[i].rows)) { bad++; if (firstBad < 0) firstBad = i; } });
    const pop = (rows) => rows.reduce((n, m) => { let c = 0; for (let x = m; x; x &= x - 1) c++; return n + c; }, 0);
    const clears = model.filter((m, i) => pop(m.rows) < (i ? pop(model[i - 1].rows) : 0) + 4).length; // 칸 수가 +4 보다 적으면 줄이 지워진 것
    check(`scenario exercised line clears (${clears} locks cleared lines)`, clears >= 2, clears);
    check(`practice boards == independent model (${model.length} locks)`, bad === 0 && model.length === cmds.length && cmds.length >= 30, { bad, firstBad, cmds: cmds.slice(0, firstBad + 1) });
  }
  const isBag = (a) => new Set(a).size === 7;
  check('observed piece sequence is 7-bag (first 21)', [0, 7, 14].every((s) => seen.length >= s + 7 && isBag(seen.slice(s, s + 7))), seen);
  // 같은 시드 재시작 -> 같은 큐
  await call('restart'); v = await view();
  check('restart resets pieces and keeps the same first piece', v.pieces === 0 && v.piece.t === seen[0], { t: v.piece?.t, seen0: seen[0] });

  // 실제 키보드 경로 (설정 키 바인딩): ArrowLeft 로 한 칸, Space 하드드롭
  await go(real, '#/practice/random/5');
  v = await view(); const x0 = v.piece.x;
  await page.keyboard.press('ArrowLeft'); await frames(2);
  v = await view(); check('real keyboard ArrowLeft moves piece 1 column', v.piece.x === x0 - 1, { x0, x: v.piece.x });
  const n0 = v.pieces;
  await page.keyboard.press('Space'); await frames(2);
  v = await view(); check('real keyboard Space hard-drops', v.pieces === n0 + 1, v.pieces);

  // ---------- (b) 힌트 따라 완주 ----------
  async function followHints(srv, hash, maxPieces = 60) {
    await go(srv, hash);
    for (let it = 0; it < maxPieces * 3; it++) {
      let s = await view();
      if (s.state !== 'playing') return s;
      await call('hint'); s = await view();
      if (!s.hint || s.hint.none) return { ...s, stuck: 'no-hint' };
      if (s.hint.needsHold) { await tap('hold'); await call('hint'); s = await view(); if (!s.hint || s.hint.none) return { ...s, stuck: 'no-hint-after-hold' }; }
      if (!s.hint.path) return { ...s, stuck: 'no-path' };
      for (const tk of s.hint.path) { if (tk === 'SD') { await call('press', 'softDrop'); await frames(2); await call('release', 'softDrop'); } else await tap(TOK[tk]); }
      await frames(2);
    }
    return { ...(await view()), stuck: 'iteration-limit' };
  }
  let r = await followHints(synth, '#/practice/build/has');
  check('synthetic build: following hints completes', r.state === 'success' && r.reason === 'complete' && r.pieces === 2, { state: r.state, reason: r.reason, pieces: r.pieces, stuck: r.stuck });
  await page.waitForFunction(() => { const s = __lab.getState().view.saved; return s && s !== 'pending'; }, null, { timeout: 8000 }).catch(() => {});
  v = await view();
  check('result saved by server (saved is a file name)', typeof v.saved === 'string' && v.saved.endsWith('.json'), v.saved);
  const dir = path.join(synth.lab_dir, 'practice_results');
  const files = fs.existsSync(dir) ? fs.readdirSync(dir) : [];
  check('practice_results file exists', files.length === 1, files);
  if (files.length) {
    const j = JSON.parse(fs.readFileSync(path.join(dir, files[0]), 'utf8'));
    check('saved json: schema practice_session/1, success, build mode', j.schema === 'practice_session/1' && j.result.success === true && j.mode === 'build' && j.target.build_id === 'has', { schema: j.schema, res: j.result, mode: j.mode });
    // 독립 기대값: fumen 정의로 계산한 L(1,0,r0), T(5,0,r0) 셀
    const want = [[[0, 0], [1, 0], [2, 0], [2, 1]], [[4, 0], [5, 0], [6, 0], [5, 1]]].map((c) => JSON.stringify(c.slice().sort()));
    const got = j.placements.map((p) => JSON.stringify(p.cells.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1])));
    check('saved placements cells == fumen ops (independent)', JSON.stringify(got.slice().sort()) === JSON.stringify(want.slice().sort()), { got, want });
  }

  // 실제 builds.json 의 연습 가능한 빌드들을 힌트만으로 완주 (힌트의 SD 토큰은 '바닥까지 소프트드롭'이므로 SDF 41=즉시 낙하 설정으로 따른다)
  const postTo = async (srv, body) => (await fetch(srv.base + '/api/settings', { method: 'POST', headers: { 'X-Lab-Token': srv.token, 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).status;
  await postTo(real, { handling: { das: 10, arr: 0, sdf: 41, lockDelay: 500 } });
  await go(real, '#/builds'); const list = (await view());
  const ids = await page.evaluate(async () => { const r = await fetch('/builds.json', { headers: { 'X-Lab-Token': new URLSearchParams(location.search).get('t') } }); const d = await r.json(); return d.builds.filter((b) => b.fumen && (b.fumen.pages || []).length).map((b) => b.id); });
  let done = 0, tried = 0; const fails = [];
  for (const id of ids) {
    await go(real, '#/practice/build/' + id);
    if ((await page.locator('.error').count()) > 0) continue; // 도해 없음/분해 불가 등: 연습 불가로 표시된 빌드
    tried++;
    const res = await followHints(real, '#/practice/build/' + id);
    if (res.state === 'success') done++; else fails.push(id + ':' + (res.stuck || res.reason));
  }
  console.log(`info: real builds with fumen=${ids.length}, practicable=${tried}, completed by hints=${done}, not completed=${JSON.stringify(fails)}`);
  check('real builds: most practicable builds complete by following hints', tried >= 10 && done >= Math.floor(tried * 0.8), { tried, done, fails });

  // ---------- (c) 이탈 경고 -> 되돌리기 ----------
  await go(synth, '#/practice/build/has');
  v = await view();
  check('build mode on track at start', v.onTrack === true && v.deviating === false, { onTrack: v.onTrack, dev: v.deviating });
  await tap('hardDrop'); // 첫 피스(L)를 스폰 열에 떨어뜨림 = 가이드(L at x=1) 이탈
  v = await view();
  check('deviation detected after wrong placement', v.deviating === true && v.onTrack === false && v.mistakes === 1, { dev: v.deviating, mistakes: v.mistakes });
  check('deviation banner visible', (await page.locator('.banner[role=alert]:not([hidden])').count()) === 1, null);
  await tap('undo'); v = await view();
  check('undo restores: not deviating, 0 pieces, undoCount 1', v.deviating === false && v.pieces === 0 && v.undoCount === 1 && v.mistakes === 0, { dev: v.deviating, p: v.pieces, u: v.undoCount, m: v.mistakes });
  check('banner hidden after undo', (await page.locator('.banner[role=alert]:not([hidden])').count()) === 0, null);

  // ---------- (d) 설정(handling) 반영 ----------
  const post = postTo;
  async function holdLeft(frameCount) {
    await go(set, '#/practice/random/5');
    const x0 = (await view()).piece.x;
    await call('press', 'left'); await frames(frameCount);
    const x1 = (await view()).piece.x;
    await call('release', 'left');
    return [x0, x1];
  }
  check('settings POST ok', (await post(set, { handling: { das: 3, arr: 0, sdf: 6, lockDelay: 500 } })) === 200, null);
  const fast = await holdLeft(10);
  check('das=3 arr=0: holding left for 10 frames reaches the wall', fast[1] <= 1, fast);
  await post(set, { handling: { das: 30, arr: 2, sdf: 6, lockDelay: 500 } });
  const slow = await holdLeft(10);
  check('das=30: holding left for 10 frames moves only one column', slow[0] - slow[1] === 1, slow);
  await post(set, { handling: { das: 10, arr: 2, sdf: 6, lockDelay: 500 } });

  // ---------- (e) 콘솔 에러 0 + 390px ----------
  for (const [srv, h] of [[real, '#/practice'], [real, '#/practice/random/3'], [real, '#/practice/queue/mock'], [synth, '#/practice/build/has']]) {
    logs.length = 0; await go(srv, h); await frames(3);
    check(`route ${h} no errors`, (await page.evaluate(() => __lab.getState().errors)).length === 0 && logs.length === 0, { logs });
  }
  await page.setViewportSize({ width: 390, height: 800 });
  for (const [srv, h] of [[real, '#/practice'], [real, '#/practice/random/3'], [real, '#/practice/queue/mock'], [synth, '#/practice/build/has']]) {
    await go(srv, h);
    const [sw, iw] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    check(`390px no horizontal scroll ${h}`, sw <= iw, { sw, iw });
  }
} catch (e) {
  check('EXCEPTION', false, String((e && e.stack) || e));
} finally {
  try { await browser?.close(); } catch { /* ignore */ }
  await stopAll();
}
process.exit(report());
