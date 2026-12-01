// node:test 동작 확인용 최소 테스트(하네스 자체가 살아 있는지).
import test from 'node:test';
import assert from 'node:assert/strict';

test('node:test harness runs', () => {
  assert.equal(1 + 1, 2);
});
