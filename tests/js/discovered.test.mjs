import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { familyOf, nameDiscovered, isDiscId } from '../../webapp/js/lib/discovered.js';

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
