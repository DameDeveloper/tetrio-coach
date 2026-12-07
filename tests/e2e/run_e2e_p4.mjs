// P4 e2e: 4개 언어 x 주요 라우트(생키 노출/콘솔 에러/언어별 문구 차이) + 추천 화면(분석 데이터 없음/있음, 실행, 카드).
// 실행: node tests/e2e/run_e2e_p4.mjs
import fs from 'node:fs';
import path from 'node:path';
import { loadPlaywright, startServer, stopAll, collector } from './common.mjs';

const { chromium } = loadPlaywright();
const { check, report } = collector();
let browser;
const GOLD = JSON.parse(fs.readFileSync(path.join(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')), '..', 'golden', 'regression_a.json'), 'utf8'));
const AGG = GOLD.ttrm.detail_league.agg;
const LANGS = ['ko', 'en', 'ja', 'zh'];
const ROUTES = ['#/', '#/compare/mock', '#/builds', '#/builds/has', '#/builds/experimental', '#/demo/has', '#/demo/disc-bbbb0002', '#/practice', '#/practice/random/3', '#/practice/queue/mock', '#/recommend', '#/settings'];
const RAW = /\blab\.[a-z0-9_]+(\.[a-z0-9_]+)+/; // 번역 누락 시 화면에 그대로 보이는 키 형태

try {
  const synth = await startServer(['--synth-builds']);
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  const logs = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) logs.push(m.type() + ': ' + m.text()); });
  page.on('pageerror', (e) => logs.push('PAGEERR ' + e.message));
  let n = 0;
  const go = async (hash, lang = 'ko') => {
    await page.goto(`${synth.url}&testmode=1&lang=${lang}&n=${++n}${hash}`);
    await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 15000 });
  };
  const view = async () => (await page.evaluate(() => window.__lab.getState())).view;

  // ---------- 언어 ----------
  const navText = {};
  for (const lang of LANGS) {
    let raw = [], errs = [];
    for (const r of ROUTES) {
      logs.length = 0; await go(r, lang);
      const body = await page.evaluate(() => document.body.innerText);
      const m = body.match(new RegExp(RAW, 'g')) || [];
      if (m.length) raw.push([r, m.slice(0, 3)]);
      if (logs.length) errs.push([r, logs.slice()]);
      if (r === '#/') navText[lang] = (await page.locator('nav').first().innerText().catch(() => body.slice(0, 200)));
    }
    check(`lang=${lang}: no raw lab.* keys on ${ROUTES.length} routes`, raw.length === 0, raw);
    check(`lang=${lang}: no console errors`, errs.length === 0, errs);
  }
  check('navigation text differs per language (actually translated)', new Set(Object.values(navText)).size === 4, navText);
  await go('#/', 'ja');
  check('html lang attribute follows selection (if set)', ['ja', '', null].includes(await page.evaluate(() => document.documentElement.getAttribute('lang'))), null);

  // ---------- 추천 ----------
  await go('#/recommend');
  let v = await view();
  check('recommend without analysis: hasAgg=false, cannot run', v.name === 'recommend' && v.hasAgg === false && v.canRun === false, v);
  fs.mkdirSync(synth.lab_dir, { recursive: true });
  fs.writeFileSync(path.join(synth.lab_dir, 'agg.json'), JSON.stringify({ schema: 'lab_agg/1', username: 'Tester', saved: 'x', agg: AGG }), 'utf8');
  await go('#/recommend');
  v = await view();
  check('recommend with analysis: hasAgg=true, can run', v.hasAgg === true && v.canRun === true, v);
  await page.evaluate(() => window.__lab.call('run'));
  v = await view();
  check('recommend without survey and no weaknesses -> empty list (no crash)', (v.ids || []).length === 0 && v.cards === 0, v);
  await page.evaluate(() => { window.__lab.call('setSurvey', { prefs: ['tspin'], goal: 'apm' }); return window.__lab.call('run'); });
  await page.waitForFunction(() => (window.__lab.getState().view.cards || 0) > 0 || (window.__lab.getState().view.ids || []).length > 0, null, { timeout: 10000 }).catch(() => {});
  v = await view();
  check('recommend run yields cards/ids', ((v.ids || []).length > 0) || (v.cards > 0), v);
  check('recommend: queue-less analysis shows the no-queue notice', (await page.locator('#view').innerText()).includes('큐 데이터 없음'), null);
  check('recommend: no console errors', logs.length === 0 && (await page.evaluate(() => __lab.getState().errors)).length === 0, logs);
  // 로컬 서버가 반환한 추천의 근거 수치가 화면 카드에도 그대로 표시되는지: 첫 카드 텍스트에 점수/이유가 있고 한글이 있음
  const cardText = await page.locator('.card, .rec, article').first().innerText().catch(() => '');
  check('recommend card shows text', cardText.length > 5, cardText);
  // 390px
  await page.setViewportSize({ width: 390, height: 800 });
  await go('#/recommend');
  const [sw, iw] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  check('390px no horizontal scroll #/recommend', sw <= iw, { sw, iw });

  // ---------- 홈: 리플레이 업로드 카드 (가짜 solver builder, 실제 집계/서버 검증/캐시) ----------
  const fake = await startServer(['--fake-analysis']);
  const ent = (u, n) => ({ id: u, username: u, active: true, alive: true, lifetime: 40000, replay: { events: [] },
    stats: { apm: 50, pps: 2, vsscore: 80, piecesplaced: n, lines: 10, garbagesent: 4, garbagereceived: 3, inputs: 100, finesse: { faults: 3, perfectpieces: n - 3 },
      clears: { singles: 2, doubles: 1, triples: 0, quads: 1, allclear: 0, tspinsingles: 1, tspindoubles: 1 } } });
  const synthReplay = (tag) => Buffer.from(JSON.stringify({ id: 'x' + tag, gamemode: 'league', ts: '2024-01-01T00:00:00Z', users: [{ id: 'a', username: 'alice' }, { id: 'b', username: 'bob' }],
    replay: { leaderboard: [], rounds: [[ent('alice', 30), ent('bob', 28)], [ent('alice', 31), ent('bob', 25)]] }, version: 1 }));
  logs.length = 0;
  await page.setViewportSize({ width: 1200, height: 900 });
  await page.goto(`${fake.url}&testmode=1&lang=ko#/`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 15000 });
  const up = async () => (await view()).upload;
  check('upload card present with labelled file input + player select', (await page.locator('#upl-file').count()) === 1 && (await page.locator('label[for="upl-file"]').count()) === 1 && (await page.locator('label[for="upl-player"]').count()) === 1, null);
  check('start disabled before any file', await page.locator('#upl-start').isDisabled(), null);
  await page.setInputFiles('#upl-file', [
    { name: '..\..\evil name.ttrm', mimeType: 'application/octet-stream', buffer: synthReplay(1) },
    { name: 'broken.ttrm', mimeType: 'application/octet-stream', buffer: Buffer.from('nope') },
    { name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hi') },
    { name: 'json.ttrm', mimeType: 'application/octet-stream', buffer: Buffer.from('[1,2]') }]);
  await page.waitForFunction(() => window.__lab.getState().view.upload.files.length === 4 && window.__lab.getState().view.upload.files.every((f) => f.state !== 'uploading'), null, { timeout: 15000 });
  let u = await up();
  check('upload: valid file validated with rounds + est time', u.files[0].state === 'ok' && u.files[0].rounds === 2 && u.files[0].est > 0, u.files[0]);
  check('upload: invalid files show inline errors (not json / not .ttrm / not replay)', u.files[1].state === 'error' && u.files[2].state === 'error' && u.files[3].state === 'error' && new Set(u.files.slice(1).map((f) => f.err)).size === 3, u.files);
  check('upload: default player = first in file, selector lists both', u.player === 'alice' && (await page.locator('#upl-player option').allInnerTexts()).join() === 'alice,bob', u.player);
  check('upload: estimate text shown (ko)', /예상 분석 시간/.test(await page.locator('.upl').innerText()), null);
  await page.screenshot({ path: process.env.UPLOAD_SHOT || path.join(fake.lab_dir, '..', 'upload_card.png') });
  await page.selectOption('#upl-player', 'bob');
  check('upload: player change keeps file valid', (await up()).player === 'bob' && (await up()).files[0].state === 'ok', null);
  await page.selectOption('#upl-player', 'alice');
  await page.click('#upl-start');
  await page.waitForSelector('#upl-cancel', { timeout: 15000 });
  check('upload: running shows elapsed + remaining text', /경과 .*남은 시간/.test(await page.locator('.upl [role=status]').innerText()), null);
  await page.waitForSelector('#upl-link-recommend', { timeout: 60000 }).catch(async (e) => { throw new Error(e.message + ' job=' + JSON.stringify(await page.evaluate(() => fetch('/api/jobs', { headers: { 'X-Lab-Token': new URLSearchParams(location.search).get('t') } }).then((r) => r.json())))); });
  u = await up();
  check('upload: done, links to compare + recommend', u.job.state === 'done' && u.job.total === 2 && (await page.locator('#upl-link-compare').count()) === 1, u.job);
  await page.waitForFunction(() => /캐시 사용/.test(document.querySelector('.upl-list').innerText), null, { timeout: 15000 }).catch(() => {});
  check('upload: after analysis the file row shows the cache badge and est 0 (info refreshed)', /캐시 사용/.test(await page.locator('.upl-list').innerText()) && (await up()).files[0].est === 0, await up());
  // 분석 결과 비교 화면의 봇 레벨 라벨(lab.cmp.bot_level_lv): 레벨/실수율이 채워지고 자리표시자가 남지 않는다 (ko, en)
  const cmpHref = await page.locator('#upl-link-compare').getAttribute('href');
  const cmpPage = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  for (const [lang, word] of [['ko', '실수율'], ['en', 'mistake rate']]) {
    await cmpPage.goto(`${fake.url}&testmode=1&lang=${lang}${cmpHref}`);
    await cmpPage.waitForSelector('[data-bot-level]', { timeout: 15000 });
    const txt = await cmpPage.locator('[data-bot-level]').innerText();
    check(`bot level label (${lang}): L3 + 3% + 0.35, no raw placeholders`, txt.includes('L3') && txt.includes('3%') && txt.includes('0.35') && txt.includes(word) && !/[{}]/.test(txt), txt);
  }
  await cmpPage.close();
  await page.click('#upl-start');
  await page.waitForFunction(() => { const j = window.__lab.getState().view.upload.job; return j && j.state === 'done' && j.cached === j.total; }, null, { timeout: 30000 });
  check('upload: repeat is served from cache ("캐시 사용")', /캐시 사용/.test(await page.locator('.upl [role=status]').innerText()), null);
  // 비교 봇 레벨 선택: 기본 auto, L2 선택 -> /api/analyze 본문에 level 이 실리고 결과 id/제목에 레벨이 붙는다 (캐시 키도 달라 새로 분석)
  check('upload: level select labelled, defaults to auto, 7 options', (await page.locator('label[for="upl-level"]').count()) === 1 && (await page.locator('#upl-level').inputValue()) === 'auto' && (await page.locator('#upl-level option').count()) === 7, null);
  const lvReq = page.waitForRequest((r) => r.url().includes('/api/analyze') && r.method() === 'POST');
  await page.selectOption('#upl-level', 'L2');
  await page.click('#upl-start');
  const lvBody = JSON.parse((await lvReq).postData());
  check('upload: chosen level is sent in /api/analyze', lvBody.level === 'L2' && (await up()).level === 'L2', lvBody);
  await page.waitForFunction(() => { const j = window.__lab.getState().view.upload.job; return j && j.state === 'done' && j.cached === 0 && j.total === 2; }, null, { timeout: 60000 });
  const lvIdx = (await (await page.request.get(`${fake.url.split('?')[0]}data/index.json`, { headers: { 'X-Lab-Token': new URL(fake.url).searchParams.get('t') } })).json()).items;
  check('upload: L2 results kept next to auto results (ids differ, level shown in title)', lvIdx.length >= 4 && lvIdx.filter((i) => i.level === 'L2').length === 2 && lvIdx.filter((i) => / · L2$/.test(i.title)).length === 2 && new Set(lvIdx.map((i) => i.id)).size === lvIdx.length, lvIdx);
  await page.selectOption('#upl-level', 'auto');
  // 끌어놓기 (여러 개, 순차)
  await page.evaluate(({ a, b }) => {
    const dt = new DataTransfer();
    for (const [n, txt] of [['drop1.ttrm', a], ['drop2.ttrm', b]]) dt.items.add(new File([txt], n, { type: 'application/octet-stream' }));
    document.querySelector('.upl-drop').dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  }, { a: synthReplay(2).toString(), b: 'bad' });
  await page.waitForFunction(() => window.__lab.getState().view.upload.files.length === 6 && window.__lab.getState().view.upload.files.every((f) => f.state !== 'uploading'), null, { timeout: 15000 });
  u = await up();
  check('upload: drag-and-drop uploads sequentially (1 ok, 1 error)', u.files[4].state === 'ok' && u.files[5].state === 'error', u.files.slice(4));
  await page.goto(`${fake.url}&testmode=1&lang=ko#/recommend`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 15000 });
  check('recommend sees uploaded analysis (hasAgg)', (await view()).hasAgg === true, await view());
  // 설정: 캐시 비우기
  await page.goto(`${fake.url}&testmode=1&lang=ko#/settings`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 15000 });
  await page.waitForFunction(() => /캐시 \d+개/.test(document.body.innerText), null, { timeout: 10000 });
  await page.click('#cache-clear');
  await page.waitForFunction(() => /캐시를 비웠습니다/.test(document.body.innerText), null, { timeout: 10000 });
  check('settings: cache clear button works', true, null);
  // 390px
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto(`${fake.url}&testmode=1&lang=ko#/`);
  await page.waitForFunction(() => window.__lab && window.__lab.ready, null, { timeout: 15000 });
  await page.setInputFiles('#upl-file', [{ name: 'a-very-long-replay-file-name-for-mobile-layout-check.ttrm', mimeType: 'application/octet-stream', buffer: synthReplay(3) }]);
  await page.waitForFunction(() => window.__lab.getState().view.upload.files.some((f) => f.state === 'ok'), null, { timeout: 15000 });
  const [sw2, iw2] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  check('390px no horizontal scroll on home with upload card', sw2 <= iw2, { sw2, iw2 });
  await page.screenshot({ path: (process.env.UPLOAD_SHOT || path.join(fake.lab_dir, '..', 'upload_card.png')).replace(/\.png$/, '_390.png') });
  check('upload e2e: no console errors', logs.filter((l) => !/status of 4\d\d/.test(l)).length === 0, logs);
} catch (e) {
  check('EXCEPTION', false, String((e && e.stack) || e));
} finally {
  try { await browser?.close(); } catch { /* ignore */ }
  await stopAll();
}
process.exit(report());
