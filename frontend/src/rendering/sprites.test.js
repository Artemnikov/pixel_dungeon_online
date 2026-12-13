import test from 'node:test';
import assert from 'node:assert/strict';
import { getItemSpriteCoords } from './sprites';

test('getItemSpriteCoords maps SPD missile weapons to exact MISSILE_WEP row-9 coordinates', () => {
  const expected = {
    'Spirit Bow': [0, 9],
    'Throwing Spike': [1, 9],
    'Throwing Knife': [2, 9],
    'Throwing Stone': [3, 9],
    'Fishing Spear': [4, 9],
    'Shuriken': [5, 9],
    'Throwing Club': [6, 9],
    'Throwing Spear': [7, 9],
    'Bolas': [8, 9],
    'Kunai': [9, 9],
    'Javelin': [10, 9],
    'Tomahawk': [11, 9],
    'Heavy Boomerang': [12, 9],
    'Trident': [13, 9],
    'Throwing Hammer': [14, 9],
    'Force Cube': [15, 9],
  };

  for (const [name, coords] of Object.entries(expected)) {
    assert.deepEqual(
      getItemSpriteCoords(name, 'throwable'),
      coords,
      `expected ${name} to map to [${coords.join(', ')}]`,
    );
  }
});

test('missile weapon keys do not shadow melee weapons or generic stones', () => {
  assert.deepEqual(getItemSpriteCoords('Spear', 'weapon'), [10, 6]);
  assert.deepEqual(getItemSpriteCoords('War Hammer', 'weapon'), [1, 8]);
  assert.deepEqual(getItemSpriteCoords('Dagger', 'weapon'), [4, 6]);
  assert.deepEqual(getItemSpriteCoords('Stone', 'throwable'), [3, 9]);
});
