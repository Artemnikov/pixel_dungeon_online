import test from 'node:test';
import assert from 'node:assert/strict';
import { BlockerResolver } from './BlockerResolver.ts';

const CHASM = 33;
const VOID = 0;

function hero(buffs = []) {
  return {
    id: 'p1', faction: 'player', pos: { x: 0, y: 0 }, renderPos: { x: 0, y: 0 },
    facing: 'RIGHT', flipX: false, buffs,
  };
}

const grid = [[2, CHASM, VOID]];
const entities = { mobs: {}, players: {}, items: [], traps: [] };

test('stepping onto a chasm bumps a walking hero into the jump prompt', () => {
  const result = new BlockerResolver().bumpedOrNull(hero(), 1, 0, 'p1', grid, entities);
  assert.equal(result.kind, 'bumped');
  assert.equal(result.blockers[0].action, 'chasm-jump');
});

test('a levitating hero steps over a chasm without bumping', () => {
  const result = new BlockerResolver().bumpedOrNull(hero([{ type: 'levitation' }]), 1, 0, 'p1', grid, entities);
  assert.equal(result, null);
});

test('levitation does not carry a hero over the void outside the map', () => {
  const result = new BlockerResolver().bumpedOrNull(hero([{ type: 'levitation' }]), 2, 0, 'p1', grid, entities);
  assert.equal(result.kind, 'bumped');
});
