import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { familyOf, nameDiscovered, isDiscId, practiceUnsupported } from '../../webapp/js/lib/discovered.js';

const b = (id, cov, o = {}) => ({ id, coverage: { computed: cov }, output: { kind: 'TSD' }, ...o });

test('familyOf: explicit family wins, else derived from output.kind, else other', () => {
  assert.equal(familyOf(b('x', 1, { family: 'TST' })), 'tst');
  assert.equal(familyOf(b('x', 1)), 'tsd');
  assert.equal(familyOf(b('x', 1, { output: { kind: 'PC' } })), 'pc');
  assert.equal(familyOf({ id: 'x' }), 'other');
});

test('nameDiscovered: coverage desc, per-family numbering, stable, no mutation, unverified', () => {
  const src = [b('disc-b', 0.5), b('disc-a', 0.5), b('disc-c', 0.9, { family: 'tst' }), b('disc-d', 0.7)];
  const out = nameDiscovered(src, '실험');
  assert.deepEqual(out.map((x) => x.name_ko), ['실험 TST-01', '실험 TSD-01', '실험 TSD-02', '실험 TSD-03']);
  assert.deepEqual(out.map((x) => x.id), ['disc-c', 'disc-d', 'disc-a', 'disc-b']);
  assert.deepEqual(nameDiscovered(src.slice().reverse(), '실험').map((x) => x.name_ko), out.map((x) => x.name_ko));
  assert.ok(out.every((x) => x.status === 'unverified' && x.experimental) && src[0].name_ko === undefined);
  assert.deepEqual(nameDiscovered(undefined), []);
});

test('isDiscId + real discovered_builds.json gets unique temp names', () => {
  assert.ok(isDiscId('disc-1') && !isDiscId('tki') && !isDiscId(null));
  const d = JSON.parse(fs.readFileSync(new URL('../../solver/discovered_builds.json', import.meta.url), 'utf8'));
  const out = nameDiscovered(d.builds);
  assert.equal(new Set(out.map((x) => x.name_ko)).size, d.builds.length);
  assert.ok(out.every((x) => isDiscId(x.id)));
});

test('real discovered file: pc/dt families named, dt (coverage null) sorts after computed ones and is never shown as 0', () => {
  const d = JSON.parse(fs.readFileSync(new URL('../../solver/discovered_builds.json', import.meta.url), 'utf8'));
  const out = nameDiscovered(d.builds);
  const fams = new Set(out.map((x) => x.family));
  assert.ok(['tsd', 'tst', 'pc', 'dt'].every((f) => fams.has(f)));
  assert.ok(out.some((x) => x.name_ko === '실험 PC-01') && out.some((x) => x.name_ko === '실험 DT-01'));
  const dts = out.filter((x) => x.family === 'dt');
  assert.ok(dts.every((x) => x.coverage.value === null && x.coverage.computed === null));
  assert.ok(out.slice(-dts.length).every((x) => x.family === 'dt'));
  assert.ok(out.filter((x) => x.family === 'pc').every((x) => x.coverage.computed > 0 && x.output.pc === true));
});

test('practiceUnsupported: only discovered pc/dt builds', () => {
  assert.equal(practiceUnsupported({ id: 'disc-pc-1', family: 'pc' }), true);
  assert.equal(practiceUnsupported({ id: 'disc-dt-1', output: { kind: 'DT' } }), true);
  assert.equal(practiceUnsupported({ id: 'disc-tsd-1', family: 'tsd' }), false);
  assert.equal(practiceUnsupported({ id: 'pco', family: 'pc' }), false);
  assert.equal(practiceUnsupported(null), false);
});
