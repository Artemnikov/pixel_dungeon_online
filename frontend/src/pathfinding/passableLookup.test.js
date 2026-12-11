import test from 'node:test';
import assert from 'node:assert/strict';
import { isLevitating } from './passableLookup';

test('isLevitating reads the levitation buff', () => {
  assert.equal(isLevitating({ buffs: [{ type: 'levitation' }] }), true);
  assert.equal(isLevitating({ buffs: [{ type: 'haste' }] }), false);
  assert.equal(isLevitating(undefined), false);
});
