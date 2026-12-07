// Build Lab 헤드리스 브라우저 e2e (Playwright). 실행: node tests/e2e/run_e2e.mjs [--shots DIR]
// 서버(lab_server)를 임시 포트로 띄우고(테스트 종료 시 반드시 정리), webui testmode 계약(window.__lab)으로 검증한다.
// 독립 검증: 화면의 gridHash/rows 를 core/ 가 아닌 tests/e2e/ref_hash.py(셀 기반 독립 모델)와 대조한다.
// 환경변수: PYTHON(기본 python3/python), PW_NODE_PATH(playwright 가 있는 node_modules 의 상위, 기본 자동탐색)
import { createRequire } from 'node:module';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');
const shots = process.argv.includes('--shots') ? process.argv[process.argv.indexOf('--shots') + 1] : null;

function loadPlaywright() {
  const cands = [process.env.PW_NODE_PATH, HERE + path.sep, ROOT + path.sep, '/opt/node-tools/'].filter(Boolean);
  for (const c of cands) {
    try { return createRequire(c.endsWith(path.sep) || c.endsWith('/') ? c + 'x.js' : c + path.sep + 'x.js')('playwright'); } catch { /* next */ }
  }
  throw new Error('playwright 를 찾지 못함: (cd tests/e2e && npm install && npx playwright install chromium) 또는 PW_NODE_PATH');
}
const { chromium } = loadPlaywright();

const PY = process.env.PYTHON || (spawnSync('python3', ['-V']).status === 0 ? 'python3' : 'python');
const procs = [];
function startServer(args = []) {
  const p = spawn(PY, [path.join(HERE, 'server_stub.py'), ...args], { stdio: ['pipe', 'pipe', 'inherit'] });
  procs.push(p);
  return new Promise((resolve, reject) => {
    let buf = '';
    p.stdout.on('data', (d) => { buf += d; const i = buf.indexOf('\n'); if (i >= 0) resolve(JSON.parse(buf.slice(0, i)).url); });
    p.on('exit', (c) => reject(new Error('server exited ' + c)));
    setTimeout(() => reject(new Error('server start timeout')), 15000);
  });
}
function stopAll() { return Promise.all(procs.map((p) => new Promise((res) => { if (p.exitCode !== null) return res(); const k = setTimeout(() => p.kill(), 8000); p.once('exit', () => { clearTimeout(k); res(); }); try { p.stdin.end(); } catch { res(); } }))); } // stdin 을 닫고 서버가 임시 폴더를 지우고 끝날 때까지 기다린다(바로 process.exit 하면 정리가 잘린다)

const ok = [], bad = [];
const check = (name, cond, extra) => { (cond ? ok : bad).push(name + (cond ? '' : ' :: ' + JSON.stringify(extra))); };

let browser;
try {
  const url = await startServer();
  const synth = await startServer(['--synth-builds']);
  const refRun = spawnSync(PY, [path.join(HERE, 'ref_hash.py'), path.join(ROOT, 'webapp', 'mock', 'replay_compare.mock.json')], { encoding: 'utf8' });
  if (refRun.status !== 0) throw new Error('ref_hash.py 실패: ' + refRun.stderr);
  const ref = JSON.parse(refRun.stdout);

  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  const logs = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) logs.push(m.type() + ': ' + m.text()); });
  page.on('pageerror', (e) => logs.push('PAGEERR ' + e.message));
  const go = async (u, hash) => {
    await page.goto(u + '&testmode=1' + hash);
    await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 10000 });
  };
  const state = () => page.evaluate(() => window.__lab.getState());
  const shot = async (n) => { if (shots) await page.screenshot({ path: path.join(shots, n) }); };

  // 1) compare: 모든 위치에서 화면 보드 == 독립 계산
  await go(url, '#/compare/mock');
  let st = await state();
  check('compare route mounted', st.route.includes('compare') && st.view.name === 'compare', { route: st.route, view: st.view?.name });
  const max = st.view.max;
  check('compare max == placements', max === ref.mine.length - 1, { max, ref: ref.mine.length - 1 });
  let diffs = 0, rowDiffs = 0, n = 0;
  for (let p = 0; p <= max; p++) {
    await page.evaluate((q) => window.__lab.setPos(q), p);
    const v = (await state()).view;
    for (const side of ['mine', 'bot']) {
      n++;
      const e = ref[side][Math.min(p, ref[side].length - 1)];
      if (v[side].gridHash !== e.hash) diffs++;
      if (Array.isArray(v[side].rows) && JSON.stringify(v[side].rows.concat(Array(40).fill(0)).slice(0, 40)) !== JSON.stringify(e.rows)) rowDiffs++; // 화면 rows 는 상단 0행을 생략
    }
  }
  check(`compare gridHash == independent model (${n} boards)`, diffs === 0, { diffs });
  check('compare rows masks == independent model (if exposed)', rowDiffs === 0, { rowDiffs });
  st = await state();
  check('compare engine self-checks all zero', ['mine', 'bot'].every((s) => Object.values(st.view[s].checks ?? { x: 0 }).every((x) => x === 0)), st.view.mine.checks);
  check('compare mismatches 0', st.view.mine.mismatches === 0 && st.view.bot.mismatches === 0, [st.view.mine.mismatches, st.view.bot.mismatches]);
  check('bot level shown', /0\.35/.test(await page.locator('[data-bot-level]').innerText()), null);
  check('bot level in state', st.view.botLevel?.attack_per_piece === 0.35, st.view.botLevel);
  check('divergence indices within range', st.view.divergence.every((i) => Number.isInteger(i) && i >= 0 && i <= max), st.view.divergence);

  // 재생 결정론: play + step 으로만 진행, 같은 입력 -> 같은 위치
  const runPlay = async () => {
    await page.evaluate(() => { window.__lab.setPos(0); window.__lab.setSpeed(1); window.__lab.play(); window.__lab.step(1000); });
    return (await state()).view.pos;
  };
  const a = await runPlay(), b = await runPlay();
  check('play+step deterministic and advances', a === b && a > 0, { a, b });
  await page.evaluate(() => window.__lab.pause());
  check('pause stops', !(await state()).view.playing, null);
  await page.evaluate(() => window.__lab.setPos(5));
  await page.keyboard.press('ArrowRight'); const p1 = (await state()).view.pos;
  await page.keyboard.press('Home'); const p0 = (await state()).view.pos;
  await page.keyboard.press('End'); const pe = (await state()).view.pos;
  check('keyboard ArrowRight/Home/End', p1 === 6 && p0 === 0 && pe === max, { p1, p0, pe });
  await shot('compare.png');

  // 2) 라우트 순회: 콘솔/페이지 에러 0
  for (const r of ['#/', '#/settings', '#/builds', '#/builds/tki', '#/demo/tki']) {
    logs.length = 0; await go(url, r);
    const s2 = await state();
    check(`route ${r} no errors`, s2.errors.length === 0 && logs.length === 0, { errs: s2.errors, logs });
  }

  // 3) 390px 가로 스크롤 없음
  await page.setViewportSize({ width: 390, height: 800 });
  for (const r of ['#/', '#/compare/mock', '#/builds', '#/builds/tki', '#/settings']) {
    await go(url, r);
    const [sw, iw] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    check(`390px no horizontal scroll ${r}`, sw <= iw, { sw, iw });
  }
  await page.setViewportSize({ width: 1200, height: 900 });

  // 4) builds/demo (합성 builds.json)
  await go(synth, '#/builds'); st = await state();
  check('incomplete builds hidden by default (total 3, shown 1, hidden 2)', st.view.total === 3 && st.view.shown === 1 && st.view.hidden === 2 && st.view.ids[0] === 'has', st.view);
  const lbl = await page.locator('[data-testid=incomplete-label]').innerText();
  check('toggle label shows hidden count', /2/.test(lbl), lbl);
  await page.waitForFunction(() => document.querySelectorAll('.bcard canvas.bthumb[data-thumb]').length >= 1, null, { timeout: 5000 });
  check('visible card has decoded thumbnail canvas', (await page.locator('.bcard canvas.bthumb[data-thumb=ok]').count()) === 1, null);
  await shot('builds.png');
  await page.locator('[data-testid=show-incomplete]').check(); st = await state();
  check('toggle on -> all 3 shown', st.view.shown === 3, st.view);
  await page.waitForFunction(() => document.querySelectorAll('.bcard canvas.bthumb[data-thumb]').length === 3, null, { timeout: 5000 });
  check('broken fumen thumbnail is placeholder, no crash', (await page.locator('.bcard[data-id=broken] canvas[data-thumb=none]').count()) === 1, null);
  await page.locator('[data-testid=show-incomplete]').uncheck();
  await page.evaluate(() => window.__lab.call('setFilter', { incomplete: true, cat: 'pc' })); st = await state();
  check('filter cat=pc -> 1 (nofumen)', st.view.shown === 1 && st.view.ids.includes('nofumen'), st.view);
  await page.evaluate(() => window.__lab.call('setFilter', { incomplete: true, cat: '', fumen: true })); st = await state();
  check('filter only fumen -> has (+broken)', st.view.ids.includes('has') && !st.view.ids.includes('nofumen'), st.view.ids);
  await go(synth, '#/builds/has');
  const hrefs = await page.$$eval('.srcs a', (as) => as.map((a) => [a.getAttribute('href'), a.rel]));
  check('only https source links, rel noopener, no javascript:', hrefs.length === 1 && hrefs[0][0].startsWith('https://') && hrefs[0][1].includes('noopener'), hrefs);
  await go(synth, '#/demo/has'); st = await state();
  check('demo decodes 3 pages', st.view.pages === 3 && st.view.page === 0 && st.view.opPiece === 'L', st.view);
  check('demo: unverified fumen shows 모양 미확인 warning', (await page.locator('[data-testid=shape-unverified]').innerText()).includes('모양 미확인'), null);
  const cells0 = st.view.opCells;
  await page.evaluate(() => window.__lab.call('setMirror', true)); st = await state();
  const mir = JSON.stringify(st.view.opCells.map(([x, y]) => [9 - x, y]).sort());
  check('mirror: L->J and x->9-x', st.view.opPiece === 'J' && mir === JSON.stringify(cells0.slice().sort()), st.view);
  logs.length = 0; await go(synth, '#/practice/build/has');
  check('practice: unverified fumen shows 모양 미확인 warning', (await page.locator('[data-testid=shape-unverified]').count()) === 1 && logs.length === 0, logs);
  const vb = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'builds', 'builds.json'), 'utf8')).builds.find((x) => x.fumen && x.fumen.verified === true && (x.fumen.pages || []).length), vid = vb && vb.id;
  if (vid) { await go(url, '#/demo/' + vid); check('demo: verified fumen (' + vid + ') shows no shape warning', (await page.locator('[data-testid=shape-unverified]').count()) === 0, vid); }
  await go(synth, '#/demo/broken'); st = await state();
  check('broken fumen shows error, no crash', !!st.view.error && (await page.locator('.error').count()) === 1, st.view);
  await go(synth, '#/demo/zzz');
  check('unknown demo id shows message', (await page.locator('.error').count()) === 1, null);

  // 4b) 실험적 빌드 탭 (solver/discovered_builds.json) — 일반 목록과 분리
  await go(synth, '#/builds'); st = await state();
  check('exp: normal list does not contain disc-* ids', !st.view.ids.some((i) => i.startsWith('disc-')) && (await page.locator('[data-testid=tab-exp]').count()) === 1, st.view);
  await page.locator('[data-testid=tab-exp]').click();
  await page.waitForFunction(() => window.__lab.getState().view?.tab === 'experimental', null, { timeout: 5000 });
  st = await state();
  check('exp: tab shows 4 candidates sorted by coverage with temp names (family or derived from kind)',
    st.view.total === 4 && JSON.stringify(st.view.names) === JSON.stringify(['실험 TST-01', '실험 TSD-01', '실험 PC-01', '실험 TSD-02']), st.view);
  check('exp: unverified badge x4, notice, no raw ids as names', (await page.locator('.exp-badge').count()) === 4 && (await page.locator('[data-testid=exp-notice]').count()) === 1
    && !(await page.locator('.bcard b').allInnerTexts()).some((x) => x.startsWith('disc-')), null);
  await page.waitForFunction(() => document.querySelectorAll('.bcard canvas.bthumb[data-thumb=ok]').length === 4, null, { timeout: 5000 });
  check('exp: thumbnails drawn', true, null);
  await page.locator('.chipbtn[data-fam=tsd]').click(); st = await state();
  check('exp: family chip filters to TSD (2)', st.view.shown === 2 && st.view.family === 'tsd', st.view);
  await shot('experimental.png');
  await page.reload(); await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 10000 });
  check('exp: deep link #/builds/experimental survives reload', (await state()).view.tab === 'experimental', null);
  await go(synth, '#/demo/disc-bbbb0002'); st = await state();
  check('exp: demo resolves disc id with notice', st.view.buildId === 'disc-bbbb0002' && st.view.pages === 3 && (await page.locator('[data-testid=exp-notice]').count()) === 1 && (await page.locator('h2').first().innerText()).includes('실험 TST-01'), st.view);
  await page.reload(); await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 10000 });
  check('exp: demo deep link survives reload', (await state()).view.buildId === 'disc-bbbb0002', null);
  logs.length = 0; await go(synth, '#/practice/build/disc-bbbb0002');
  check('exp: practice resolves disc id with notice, no errors', (await page.locator('[data-testid=exp-notice]').count()) === 1 && (await page.locator('.error').count()) === 0 && logs.length === 0, logs);
  await go(synth, '#/builds/disc-bbbb0002');
  check('exp: detail resolves disc id with notice', (await page.locator('[data-testid=exp-notice]').count()) === 1 && (await page.locator('.error').count()) === 0, null);
  await go(url, '#/builds/experimental');
  check('exp: absent discovered file -> fallback message', (await page.locator('[data-testid=exp-empty]').innerText()).includes('python -m solver.discover'), null);
  await go(url, '#/demo/disc-zzz');
  check('exp: unknown disc id with absent file -> not found, no crash', (await page.locator('.error').count()) === 1, null);

  // 5) 서버 계약: 토큰 없이 데이터 접근 불가(브라우저 컨텍스트)
  const status = await page.evaluate(async () => (await fetch('/api/ping')).status);
  check('API without token rejected in page context', status === 401, status);
} catch (e) {
  bad.push('EXCEPTION :: ' + (e && e.stack || e));
} finally {
  try { await browser?.close(); } catch { /* ignore */ }
  await stopAll();
}
for (const o of ok) console.log('ok   ', o);
for (const b of bad) console.log('FAIL ', b);
console.log(`\n${ok.length} ok, ${bad.length} failed`);
process.exit(bad.length ? 1 : 0);
