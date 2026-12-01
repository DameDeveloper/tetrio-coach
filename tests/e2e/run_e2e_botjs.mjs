// e2e: 브라우저 웹워커 봇 경로. 실제 서버(느린 솔버 대체 없음) + 이벤트가 있는 합성 .ttrm.
//  1) bot_engine=js: 업로드 -> 워커 힌트+고스트 -> 서버 재검증/조립 -> 비교 화면까지, 봇 수준 표시(S)
//  2) 반복 분석은 roundjs 캐시, 3) 변조된 결과 거부(422), 4) auto 모드에서 워커 로드 실패 -> 서버 Python 폴백
// 실행: node tests/e2e/run_e2e_botjs.mjs   (playwright: tests/e2e 에 npm install + npx playwright install chromium)
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { HERE, PY, loadPlaywright, startServer, stopAll, collector } from './common.mjs';

const { check, report } = collector();
const { chromium } = loadPlaywright();
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'botjs_'));
const ttrm = path.join(tmp, 'oracle_round.ttrm');
const g = spawnSync(PY, [path.join(HERE, 'gen_botjs_ttrm.py'), ttrm], { encoding: 'utf8' });
if (g.status !== 0) { console.error(g.stderr); process.exit(2); }

const browser = await chromium.launch();
const errs = [];
async function open(srv, lang = 'ko') {
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/botworker|Failed to load resource/.test(m.text())) errs.push(m.text()); });
  await page.goto(`${srv.url}&testmode=1&lang=${lang}#/`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 20000 });
  return page;
}
const api = (page, p, opts = {}) => page.evaluate(async ([p, opts]) => {
  const t = new URLSearchParams(location.search).get('t');
  const r = await fetch(p, { ...opts, headers: { 'X-Lab-Token': t, 'Content-Type': 'application/json' } });
  let b = null; try { b = await r.json(); } catch (_) { /* */ }
  return { status: r.status, body: b };
}, [p, opts]);
const upState = (page) => page.evaluate(() => window.__lab.getState().view.upload);

async function runUpload(page) {
  await page.setInputFiles('#upl-file', ttrm);
  await page.waitForFunction(() => { const u = window.__lab.getState().view.upload; return u.files.length === 1 && u.files[0].state === 'ok'; }, null, { timeout: 20000 });
  await page.click('#upl-start');
}
const waitDone = (page, ms = 180000) => page.waitForFunction(() => { const j = window.__lab.getState().view.upload.job; return j && (j.state === 'done' || j.state === 'error'); }, null, { timeout: ms });

try {
  // ---- 1) 브라우저 봇 ----
  const s1 = await startServer([]);
  let page = await open(s1);
  await api(page, '/api/settings', { method: 'POST', body: JSON.stringify({ bot_engine: 'js' }) });
  await page.reload(); await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 20000 });
  await runUpload(page);
  await waitDone(page);
  let u = await upState(page);
  check('js: analysis done via browser worker (engine js, no fallback)', u.job.state === 'done' && u.engine === 'js' && !u.fallback, u);
  const jobs = (await api(page, '/api/jobs')).body.jobs.upload;
  const rid = jobs.result_ids[0];
  const doc = (await api(page, `/data/replay_compare_${encodeURIComponent(rid)}.json`)).body;
  check('js: doc is replay_compare/1 produced by runtime js with verification', doc.schema === 'replay_compare/1' && doc.bot_info.runtime === 'js' && doc.bot_info.verified_steps >= 1 && doc.generator.params.profile === 'default', doc.bot_info);
  check('js: mine/bot/hints lengths consistent', doc.mine.length > 0 && doc.bot.length === doc.mine.length && doc.bot_hints.length === doc.mine.length, [doc.mine.length, doc.bot.length, doc.bot_hints.length]);
  check('js: bot_level shows new measured value (0.4775, tier S, unverified)', doc.bot_level && doc.bot_level.attack_per_piece === 0.4775 && doc.bot_level.tier === 'S' && doc.bot_level.verified === false, doc.bot_level);
  await page.goto(`${s1.url}&testmode=1&lang=ko#/compare/${encodeURIComponent(rid)}`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready && window.__lab.getState().view && window.__lab.getState().view.botLevel, null, { timeout: 20000 });
  const v = await page.evaluate(() => window.__lab.getState().view);
  check('compare screen renders js-bot doc (bot level S, no schema error)', v.botLevel && v.botLevel.tier === 'S' && /UNVERIFIED/.test(await page.locator('[data-bot-level]').innerText()), v.botLevel);
  // 반복: roundjs 캐시
  await page.goto(`${s1.url}&testmode=1&lang=ko#/`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 20000 });
  await runUpload(page);
  await page.waitForFunction(() => { const j = window.__lab.getState().view.upload.job; return j && j.state === 'done' && j.cached === j.total && j.total > 0; }, null, { timeout: 60000 });
  check('js: repeat analysis served from cache', true, null);
  // 3) 변조 거부: 새 서버에서 bot_input 후 weights 해시 변조
  const s2 = await startServer([]);
  const p2 = await open(s2);
  await api(p2, '/api/settings', { method: 'POST', body: JSON.stringify({ bot_engine: 'js' }) });
  await p2.setInputFiles('#upl-file', ttrm);
  await p2.waitForFunction(() => { const u = window.__lab.getState().view.upload; return u.files.length === 1 && u.files[0].state === 'ok'; }, null, { timeout: 20000 });
  // 클라이언트 루프가 먼저 끝내지 않도록 워커 로드를 막은 상태로 시작(auto 가 아니라 js 모드: 폴백 없이 오류) -> 대기 라운드가 남는다
  await p2.route('**/js/workers/botworker.js', (r) => r.abort());
  await p2.click('#upl-start');
  await p2.waitForFunction(() => { const j = window.__lab.getState().view.upload.job; return j && j.state === 'error'; }, null, { timeout: 60000 });
  const pend = (await api(p2, '/api/jobs')).body.jobs.upload.pending;
  check('js mode: worker failure shows error (no silent fallback)', (await upState(p2)).job.state === 'error' && pend.length === 1, pend);
  const bad = await api(p2, '/api/bot_commit/' + encodeURIComponent(pend[0]), { method: 'POST', body: JSON.stringify({ weights_sha256: 'x'.repeat(64), hints: [], ghost: { moves: [], dead_at: 0 } }) });
  check('tampered/foreign result rejected with 422 (job stays pending)', bad.status === 422, bad);

  // ---- 4) auto: 워커 로드 실패 -> 서버 Python 폴백 ----
  const s3 = await startServer([]);
  const p3 = await open(s3);
  await api(p3, '/api/settings', { method: 'POST', body: JSON.stringify({ bot_engine: 'auto' }) });
  await p3.route('**/js/workers/botworker.js', (r) => r.abort());
  await runUpload(p3);
  await waitDone(p3, 240000);
  u = await upState(p3);
  const rid3 = (await api(p3, '/api/jobs')).body.jobs.upload.result_ids[0];
  const doc3 = (await api(p3, `/data/replay_compare_${encodeURIComponent(rid3)}.json`)).body;
  check('auto: worker blocked -> fallback to server Python analysis completes', u.job.state === 'done' && u.engine === 'python-fallback' && !!u.fallback && doc3.bot_info.runtime === 'python' && doc3.bot_info.profile === 'fast', { u, rt: doc3.bot_info });
  check('fallback: bot level keeps the previous fast-profile value', doc3.bot_level && doc3.bot_level.attack_per_piece === 0.35, doc3.bot_level);
  check('no unexpected page/console errors', errs.length === 0, errs.slice(0, 5));
} catch (e) {
  check('e2e script ran to completion', false, String(e && e.stack || e));
} finally {
  await browser.close();
  stopAll();
  fs.rmSync(tmp, { recursive: true, force: true });
}
process.exit(report());
