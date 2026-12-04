import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveTapAction } from './resolveTap';

const grid = Array.from({ length: 12 }, () => Array.from({ length: 12 }, () => 1));
const base = {
  playerTile: { x: 2, y: 2 },
  grid,
  playerFaction: 'player',
  mobs: { a1: { id: 'a1', faction: 'player', type: 'mob', pos: { x: 6, y: 2 }, is_alive: true } },
};

test('a far tap on an ally within Ally Warp range sends ALLY_INTERACT', () => {
  const action = resolveTapAction({ ...base, tileX: 6, tileY: 2, talentLevels: { ally_warp: 2 } });
  assert.deepEqual(action, { type: 'ALLY_INTERACT', ally_id: 'a1' });
});

test('a far tap on an ally walks toward it without Ally Warp or beyond its range', () => {
  assert.equal(resolveTapAction({ ...base, tileX: 6, tileY: 2, talentLevels: {} }).type, 'PATH_STEPS');
  assert.equal(resolveTapAction({ ...base, tileX: 6, tileY: 2, talentLevels: { ally_warp: 1 } }).type, 'PATH_STEPS');
});

test('a far tap on an enemy is never an ally interaction', () => {
  const mobs = { e1: { id: 'e1', faction: 'dungeon', type: 'mob', pos: { x: 4, y: 2 }, is_alive: true } };
  assert.equal(resolveTapAction({ ...base, mobs, tileX: 4, tileY: 2, talentLevels: { ally_warp: 3 } }).type, 'PATH_STEPS');
});
