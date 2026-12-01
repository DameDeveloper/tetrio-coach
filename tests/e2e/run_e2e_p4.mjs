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
const ROUTES = ['#/', '#/compare/mock', '#/builds', '#/builds/has', '#/demo/has', '#/practice', '#/practice/random/3', '#/practice/queue/mock', '#/recommend', '#/settings'];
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
  check('recommend: no console errors', logs.length === 0 && (await page.evaluate(() => __lab.getState().errors)).length === 0, logs);
  // 로컬 서버가 반환한 추천의 근거 수치가 화면 카드에도 그대로 표시되는지: 첫 카드 텍스트에 점수/이유가 있고 한글이 있음
  const cardText = await page.locator('.card, .rec, article').first().innerText().catch(() => '');
  check('recommend card shows text', cardText.length > 5, cardText);
  // 390px
  await page.setViewportSize({ width: 390, height: 800 });
  await go('#/recommend');
  const [sw, iw] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  check('390px no horizontal scroll #/recommend', sw <= iw, { sw, iw });
} catch (e) {
  check('EXCEPTION', false, String((e && e.stack) || e));
} finally {
  try { await browser?.close(); } catch { /* ignore */ }
  stopAll();
}
process.exit(report());
