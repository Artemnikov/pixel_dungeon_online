import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveTapAction as resolveTap } from './resolveTap';

const resolveTapAction = (args) => resolveTap(args).action;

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
  assert.equal(resolveTapAction({ ...base, tileX: 6, tileY: 2, talentLevels: {} }).type, 'TAP_CELL');
  assert.equal(resolveTapAction({ ...base, tileX: 6, tileY: 2, talentLevels: { ally_warp: 1 } }).type, 'TAP_CELL');
});

test('a far tap on an enemy is never an ally interaction', () => {
  const mobs = { e1: { id: 'e1', faction: 'dungeon', type: 'mob', pos: { x: 4, y: 2 }, is_alive: true } };
  assert.equal(resolveTapAction({ ...base, mobs, tileX: 4, tileY: 2, talentLevels: { ally_warp: 3 } }).type, 'TAP_CELL');
});

test('a far tap on the Shadow Clone within Perfect Copy range sends ALLY_INTERACT', () => {
  const mobs = { c1: { id: 'c1', faction: 'player', type: 'shadow_clone', pos: { x: 5, y: 2 }, is_alive: true } };
  const action = resolveTapAction({ ...base, mobs, tileX: 5, tileY: 2, talentLevels: { perfect_copy: 3 } });
  assert.deepEqual(action, { type: 'ALLY_INTERACT', ally_id: 'c1' });
  assert.equal(resolveTapAction({ ...base, mobs, tileX: 5, tileY: 2, talentLevels: { perfect_copy: 2 } }).type, 'TAP_CELL');
});

test('Perfect Copy range does not reach other allies', () => {
  assert.equal(resolveTapAction({ ...base, tileX: 6, tileY: 2, talentLevels: { perfect_copy: 3 } }).type, 'TAP_CELL');
});

test('a far tap sends the tapped cell as TAP_CELL', () => {
  assert.deepEqual(resolveTapAction({ ...base, tileX: 9, tileY: 7, talentLevels: {} }), { type: 'TAP_CELL', x: 9, y: 7 });
});

test('a far tap on a hostile mob or an NPC is still TAP_CELL', () => {
  const mobs = {
    e1: { id: 'e1', faction: 'dungeon', type: 'mob', pos: { x: 6, y: 2 }, is_alive: true },
    n1: { id: 'n1', type: 'npc', pos: { x: 2, y: 8 }, is_alive: true },
  };
  assert.deepEqual(resolveTapAction({ ...base, mobs, tileX: 6, tileY: 2, talentLevels: {} }), { type: 'TAP_CELL', x: 6, y: 2 });
  assert.deepEqual(resolveTapAction({ ...base, mobs, tileX: 2, tileY: 8, talentLevels: {} }), { type: 'TAP_CELL', x: 2, y: 8 });
});

test('an adjacent NPC and the same cell keep their local actions', () => {
  const mobs = { n1: { id: 'n1', type: 'npc', pos: { x: 3, y: 2 }, is_alive: true } };
  assert.deepEqual(resolveTapAction({ ...base, mobs, tileX: 3, tileY: 2, talentLevels: {} }), { type: 'NPC_INTERACT', npc_id: 'n1' });
  assert.deepEqual(resolveTapAction({ ...base, tileX: 2, tileY: 2, talentLevels: {} }), { type: 'WAIT' });
  assert.deepEqual(resolveTapAction({ ...base, mobs: {}, tileX: 3, tileY: 3, talentLevels: {} }), { type: 'MOVE', direction: 'DOWN_RIGHT' });
});

test('mining floor: far tap on interior mineable tile routes to nearest adjacent passable tile and returns mineTarget separately', () => {
  const mineGrid = Array.from({ length: 8 }, () => Array.from({ length: 8 }, () => 2));
  for (let i = 0; i < 8; i++) {
    mineGrid[0][i] = 1;
    mineGrid[7][i] = 1;
    mineGrid[i][0] = 1;
    mineGrid[i][7] = 1;
  }
  mineGrid[2][5] = 36; // MINE_CRYSTAL
  const result = resolveTap({
    tileX: 5,
    tileY: 2,
    playerTile: { x: 2, y: 2 },
    mobs: {},
    grid: mineGrid,
    playerFaction: 'player',
    talentLevels: {},
    branch: 1,
  });
  assert.deepEqual(result.action, { type: 'TAP_CELL', x: 4, y: 2 });
  assert.deepEqual(result.mineTarget, { x: 5, y: 2 });

  // Outer border wall is not mineable
  const borderResult = resolveTap({
    tileX: 0,
    tileY: 2,
    playerTile: { x: 2, y: 2 },
    mobs: {},
    grid: mineGrid,
    playerFaction: 'player',
    talentLevels: {},
    branch: 1,
  });
  assert.deepEqual(borderResult.action, { type: 'TAP_CELL', x: 0, y: 2 });
  assert.equal(borderResult.mineTarget, null);

  // Normal floor (branch 0) has no mineTarget
  const normalResult = resolveTap({
    tileX: 5,
    tileY: 2,
    playerTile: { x: 2, y: 2 },
    mobs: {},
    grid: mineGrid,
    playerFaction: 'player',
    talentLevels: {},
    branch: 0,
  });
  assert.deepEqual(normalResult.action, { type: 'TAP_CELL', x: 5, y: 2 });
  assert.equal(normalResult.mineTarget, null);
});

test('clicking a neutral Crystal Spire or sleeping Gnoll Geomancer targets the mob cell', () => {
  const mobs = {
    s1: { id: 's1', name: 'Crystal Spire', type: 'boss', faction: 'neutral', pos: { x: 6, y: 2 }, is_alive: true },
    g1: { id: 'g1', name: 'Gnoll Geomancer', type: 'boss', faction: 'dungeon', ai_state: 'sleeping', pos: { x: 3, y: 2 }, is_alive: true },
  };
  assert.deepEqual(
    resolveTapAction({ ...base, mobs, tileX: 6, tileY: 2, talentLevels: {}, branch: 1 }),
    { type: 'TAP_CELL', x: 6, y: 2 },
  );
  assert.deepEqual(
    resolveTapAction({ ...base, mobs, tileX: 3, tileY: 2, talentLevels: {}, branch: 1 }),
    { type: 'MOVE', direction: 'RIGHT' },
  );
});
