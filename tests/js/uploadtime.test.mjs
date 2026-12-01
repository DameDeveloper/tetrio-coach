import test from 'node:test';
import assert from 'node:assert/strict';
import { fmtDuration, remainingSeconds, precheck, errCode } from '../../webapp/js/lib/uploadtime.js';

test('fmtDuration', () => {
  assert.equal(fmtDuration(0), '0:00');
  assert.equal(fmtDuration(65.4), '1:05');
  assert.equal(fmtDuration(3725), '1:02:05');
  assert.equal(fmtDuration(-3), '0:00');
  assert.equal(fmtDuration(NaN), '0:00');
});

test('remainingSeconds: estimate first, extrapolate later', () => {
  assert.equal(remainingSeconds(10, 0.01, 100), 90);
  assert.equal(remainingSeconds(500, 0.01, 100), 0);
  assert.equal(remainingSeconds(30, 0.5, 100), 30);
  assert.equal(remainingSeconds(30, 1, 100), 0);
  assert.equal(remainingSeconds(5, 0, 0), null);
});

test('precheck', () => {
  assert.equal(precheck({ name: 'a.TTRM', size: 10 }), null);
  assert.equal(precheck({ name: 'a.json', size: 10 }), 'not_ext');
  assert.equal(precheck({ name: 'a.ttrm', size: 0 }), 'empty');
  assert.equal(precheck({ name: 'a.ttrm', size: 17 * 1024 * 1024 }), 'too_large');
});

test('errCode maps server messages', () => {
  assert.equal(errCode('too large'), 'too_large');
  assert.equal(errCode('not_json'), 'not_json');
  assert.equal(errCode('not_replay'), 'not_replay');
  assert.equal(errCode('boom'), 'generic');
});
