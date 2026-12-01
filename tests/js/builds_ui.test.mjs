// DOM 없이: 빌드 정보 충족 판정 + 썸네일 셀 추출.
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import fs from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const imp = (p) => import(pathToFileURL(path.join(ROOT, 'webapp', 'js', p)).href);
const { isComplete, isShapeUnverified } = await imp('lib/complete.js');
const { thumbGrid } = await imp('render/thumb.js');
const { encodeFumen } = await imp('lib/gamefacade.js');

test('isComplete: needs fumen + difficulty + output', () => {
  const ok = { fumen: { pages: ['x'] }, difficulty: 'easy', output: { attack_lines: 4 } };
  assert.equal(isComplete(ok), true);
  assert.equal(isComplete({ ...ok, output: { kind: 'TSD', sequence: [] } }), true);
  assert.equal(isComplete({ ...ok, fumen: { pages: [] } }), false);
  assert.equal(isComplete({ ...ok, fumen: null }), false);
  assert.equal(isComplete({ ...ok, difficulty: null }), false);
  for (const o of [null, undefined, {}, { attack_lines: null, sequence: [], pc: false, pc_chance: { value: null } }]) assert.equal(isComplete({ ...ok, output: o }), false, JSON.stringify(o));
});

test('isShapeUnverified: only fumen.verified === false (read at runtime)', () => {
  assert.equal(isShapeUnverified({ fumen: { pages: ['x'], verified: false } }), true);
  for (const b of [{ fumen: { pages: ['x'], verified: true } }, { fumen: { pages: ['x'] } }, { fumen: null }, {}, null, undefined]) assert.equal(isShapeUnverified(b), false, JSON.stringify(b));
  const d = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'builds', 'builds.json'), 'utf8'));
  for (const b of d.builds) assert.equal(isShapeUnverified(b), !!b.fumen && b.fumen.verified === false, b.id);
});

test('thumbGrid: picks the fullest page; bad fumen -> null', () => {
  const fum = encodeFumen([{ op: { piece: 'O', x: 1, y: 0, r: 0 } }, { op: { piece: 'O', x: 5, y: 0, r: 0 } }, { op: null }]);
  const g = thumbGrid({ fumen: { pages: [fum] } });
  assert.ok(g && g.length === 200);
  assert.equal(g.reduce((n, v) => n + (v ? 1 : 0), 0), 8);
  assert.equal(thumbGrid({ fumen: { pages: ['v110@abc'] } }), null);
  assert.equal(thumbGrid({}), null);
});

test('real builds.json: complete builds yield thumbnails', () => {
  const d = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'builds', 'builds.json'), 'utf8'));
  const cs = d.builds.filter(isComplete);
  assert.ok(cs.length > 0 && cs.length <= d.builds.length);
  for (const b of cs) assert.ok(thumbGrid(b), b.id);
});
