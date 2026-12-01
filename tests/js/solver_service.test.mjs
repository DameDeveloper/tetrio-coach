// 워커 프로토콜(service.js) 테스트: Node에서 post 콜백으로 구동. ghost 결과는 직접 호출과 같아야 하고, cancel이 먹어야 한다.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { generateQueue } from '../../webapp/js/engine/queue.js';
import { makeRules } from '../../webapp/js/engine/rules.js';
import { Context, PROFILES } from '../../webapp/js/solver/beam.js';
import { ghostRun } from '../../webapp/js/solver/ghost.js';
import { createService } from '../../webapp/js/solver/service.js';
import { parseWeights } from '../../webapp/js/solver/weights.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const W = parseWeights(fs.readFileSync(path.join(ROOT, 'solver', 'weights.json'), 'utf8'));
const prof = { ...PROFILES.fast, time_ms: 1e9 };
const queue = generateQueue(5, 40, '7-bag');

test('service: ghost result equals direct ghostRun, progress reported', async () => {
  const out = [];
  const svc = createService((m) => out.push(m));
  await svc({ type: 'init', weights: W, profile: prof });
  await svc({ type: 'ghost', id: 1, queue, garbage: [], pieces: 8 });
  const res = out.find((m) => m.type === 'result');
  const direct = ghostRun(new Context(makeRules(), W, prof), queue, [], 8);
  assert.deepEqual({ placements: res.result.placements, info: res.result.info }, direct);
  assert.ok(res.result.nodes > 0);
  assert.equal(out.filter((m) => m.type === 'progress').length, 8);
});

test('service: cancel during ghost run', async () => {
  const out = [];
  const svc = createService((m) => out.push(m));
  await svc({ type: 'init', weights: W, profile: prof });
  const run = svc({ type: 'ghost', id: 2, queue, garbage: [], pieces: 30 });
  setTimeout(() => svc({ type: 'cancel', id: 2 }), 0);
  await run;
  assert.ok(out.some((m) => m.type === 'cancelled' && m.id === 2), JSON.stringify(out.map((m) => m.type)));
  assert.ok(!out.some((m) => m.type === 'result'));
});

test('service: unknown profile -> error message', async () => {
  const out = [];
  const svc = createService((m) => out.push(m));
  await svc({ type: 'init', weights: W, profile: 'nope' });
  assert.equal(out[0].type, 'error');
});
