// e2e(실제 리플레이): samples/my_replays/*.ttrm 한 개(REAL_TTRM 또는 첫 파일)로 브라우저 봇 경로를 끝까지 검증한다.
// 파일/닉네임은 저장소에 두지 않는다(samples/ 는 gitignore). 없으면 skip(종료코드 0).  실행: node tests/e2e/run_e2e_botjs_real.mjs
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, loadPlaywright, startServer, stopAll, collector } from './common.mjs';

const dir = path.join(ROOT, 'samples', 'my_replays');
const file = process.env.REAL_TTRM || (fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => f.endsWith('.ttrm')).sort().map((f) => path.join(dir, f))[0] : null);
if (!file || !fs.existsSync(file)) { console.log('skip: samples/my_replays 에 .ttrm 없음'); process.exit(0); }
const { check, report } = collector();
const { chromium } = loadPlaywright();
const browser = await chromium.launch();
const errs = [];
try {
  const srv = await startServer([]);
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
  await page.goto(`${srv.url}&testmode=1&lang=ko#/`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 20000 });
  await page.evaluate(() => fetch('/api/settings', { method: 'POST', headers: { 'X-Lab-Token': new URLSearchParams(location.search).get('t'), 'Content-Type': 'application/json' }, body: JSON.stringify({ bot_engine: 'js' }) }));
  await page.setInputFiles('#upl-file', file);
  await page.waitForFunction(() => { const u = window.__lab.getState().view.upload; return u.files.length === 1 && u.files[0].state === 'ok'; }, null, { timeout: 30000 });
  const t0 = Date.now();
  await page.click('#upl-start');
  await page.waitForFunction(() => { const j = window.__lab.getState().view.upload.job; return j && (j.state === 'done' || j.state === 'error'); }, null, { timeout: 900000 });
  const secs = (Date.now() - t0) / 1000;
  const u = await page.evaluate(() => window.__lab.getState().view.upload);
  const job = await page.evaluate(() => fetch('/api/jobs', { headers: { 'X-Lab-Token': new URLSearchParams(location.search).get('t') } }).then((r) => r.json()).then((j) => j.jobs.upload));
  check('real replay: browser-bot analysis done (no fallback)', u.job.state === 'done' && u.engine === 'js' && !u.fallback, { u, errors: job.errors });
  let docs = [];
  for (const rid of job.result_ids) docs.push(await page.evaluate((id) => fetch('/data/replay_compare_' + encodeURIComponent(id) + '.json', { headers: { 'X-Lab-Token': new URLSearchParams(location.search).get('t') } }).then((r) => r.json()), rid));
  check('real replay: every round doc is runtime js, verified, lengths consistent', docs.length > 0 && docs.every((d) => d.bot_info.runtime === 'js' && d.bot_info.verified_steps >= 1 && d.bot.length > 0 && d.bot_hints.length <= d.mine.length), docs.map((d) => [d.bot_info.runtime, d.mine.length, d.bot.length, d.bot_hints.length]));
  check('real replay: bot level updated (0.4775 / S / unverified)', docs.every((d) => d.bot_level && d.bot_level.attack_per_piece === 0.4775 && d.bot_level.tier === 'S' && d.bot_level.verified === false), docs[0] && docs[0].bot_level);
  console.log('INFO rounds', docs.length, 'pieces mine', docs.map((d) => d.mine.length).join(','), 'bot attack/piece', docs.map((d) => d.summary.bot.attack_per_piece).join(','), 'mine', docs.map((d) => d.summary.mine.attack_per_piece).join(','), 'divergences', docs.map((d) => d.divergence.length).join(','), 'worker_ms', docs.map((d) => d.bot_info.worker_ms).join(','), 'total_s', secs.toFixed(1), 'warnings', docs.map((d) => d.warnings.length).join(','));
  await page.goto(`${srv.url}&testmode=1&lang=ko#/compare/${encodeURIComponent(job.result_ids[0])}`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready && window.__lab.getState().view && window.__lab.getState().view.botLevel, null, { timeout: 30000 });
  const v = await page.evaluate(() => window.__lab.getState().view);
  check('real replay: compare screen renders to the end', v.botLevel && v.botLevel.tier === 'S' && /UNVERIFIED/.test(await page.locator('[data-bot-level]').innerText()), v.botLevel);
  check('no page/console errors', errs.length === 0, errs.slice(0, 5));
} catch (e) { check('e2e script ran to completion', false, String(e && e.stack || e)); }
finally { await browser.close(); stopAll(); }
process.exit(report());
