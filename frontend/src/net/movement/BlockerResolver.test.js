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

test('interior mineable tiles resolve as mine-tile bump on mining floors only', () => {
  const mineGrid = [
    [1, 1, 1, 1],
    [1, 2, 36, 1],
    [1, 37, 17, 1],
    [1, 1, 1, 1],
  ];
  const resolver = new BlockerResolver();
  const crystalMine = resolver.bumpedOrNull(hero(), 2, 1, 'p1', mineGrid, entities, 1);
  assert.equal(crystalMine.kind, 'bumped');
  assert.equal(crystalMine.blockers[0].action, 'mine-tile');

  const boulderMine = resolver.bumpedOrNull(hero(), 1, 2, 'p1', mineGrid, entities, 1);
  assert.equal(boulderMine.blockers[0].action, 'mine-tile');

  const borderWall = resolver.bumpedOrNull(hero(), 0, 1, 'p1', mineGrid, entities, 1);
  assert.equal(borderWall.blockers[0].action, 'none');

  const normalFloor = resolver.bumpedOrNull(hero(), 2, 1, 'p1', mineGrid, entities, 0);
  assert.equal(normalFloor.blockers[0].action, 'none');
});

test('bumping a neutral Crystal Spire resolves as melee-attack', () => {
  const spireEntities = {
    mobs: {
      s1: { id: 's1', name: 'Crystal Spire', type: 'boss', faction: 'neutral', pos: { x: 1, y: 0 }, is_alive: true },
    },
    players: {},
    items: [],
    traps: [],
  };
  const floorGrid = [[2, 2, 2]];
  const result = new BlockerResolver().bumpedOrNull(hero(), 1, 0, 'p1', floorGrid, spireEntities, 1);
  assert.equal(result.kind, 'bumped');
  assert.equal(result.blockers[0].action, 'melee-attack');
});
