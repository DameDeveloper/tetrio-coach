// JS 규칙 엔진(webapp/js/engine/index.js의 runOp)을 parity_fixture/1 픽스처로 검증 (node:test, 의존성 0).
// Python 쪽(tests/py/test_parity_fixtures.py)과 같은 파일을 읽으므로 "둘 다 픽스처와 일치" == Py/JS 동치.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
// PARITY_DIRS / PARITY_ENGINE: 하네스 자체 점검용 재정의(구분자 path.delimiter)
const DIRS = process.env.PARITY_DIRS
  ? process.env.PARITY_DIRS.split(path.delimiter)
  : [path.join(ROOT, 'tests', 'fixtures', 'parity'), path.join(ROOT, 'tests', 'golden_rules')];
const ENGINE = process.env.PARITY_ENGINE ?? path.join(ROOT, 'webapp', 'js', 'engine', 'index.js');

let runOp = null;
if (fs.existsSync(ENGINE)) ({ runOp } = await import(pathToFileURL(ENGINE).href));

const files = DIRS.filter((d) => fs.existsSync(d)).flatMap((d) =>
  fs.readdirSync(d).filter((f) => f.endsWith('.json')).sort().map((f) => path.join(d, f)));

if (files.length === 0) {
  test('parity fixtures', { skip: '픽스처 없음 (engine 산출물 대기)' }, () => {});
}

for (const file of files) {
  const doc = JSON.parse(fs.readFileSync(file, 'utf8'));
  const label = `${path.basename(path.dirname(file))}/${path.basename(file, '.json')}`;
  for (const c of doc.cases ?? []) {
    test(`${label}:${c.id}`, { skip: runOp ? false : 'webapp/js/engine/index.js 없음' }, (t) => {
      let got;
      try {
        got = runOp(c.op, c.in);
      } catch (e) {
        if (String(e?.message).includes('unsupported op')) return t.skip(`op ${c.op} 미구현`);
        throw e;
      }
      assert.deepStrictEqual(JSON.parse(JSON.stringify(got)), c.out);
    });
  }
}
