import test from 'node:test';
import assert from 'node:assert/strict';
import { getClassItemCoords, getClassArmorCoords, MASTERY_COORDS } from './classItems.js';

test('classItems: class emblem sprites match Icons.get(HeroClass)', () => {
  assert.deepEqual(getClassItemCoords('warrior'), [2, 3]);
  assert.deepEqual(getClassItemCoords('Mage'), [5, 6]);
  assert.deepEqual(getClassItemCoords('rogue'), [0, 15]);
  assert.deepEqual(getClassItemCoords('huntress'), [0, 9]);
  assert.deepEqual(getClassItemCoords('duelist'), [3, 6]);
  assert.deepEqual(getClassItemCoords('cleric'), [7, 16]);
  assert.equal(getClassItemCoords('rat'), null);
  assert.equal(getClassItemCoords(undefined), null);
});

test('classItems: class armor sprites are ARMOR+5..ARMOR+10', () => {
  assert.deepEqual(getClassArmorCoords('warrior'), [5, 11]);
  assert.deepEqual(getClassArmorCoords('cleric'), [10, 11]);
  assert.equal(getClassArmorCoords(''), null);
});

test('classItems: mastery sprite is MISC_CONSUMABLE+14', () => {
  assert.deepEqual(MASTERY_COORDS, [14, 3]);
});
