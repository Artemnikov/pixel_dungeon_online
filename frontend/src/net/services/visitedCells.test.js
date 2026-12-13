import test from 'node:test';
import assert from 'node:assert/strict';
import { decodeVisited } from './visitedCells';
import { WorldManager } from './WorldManager';
import { tilesForDepth } from '../../rendering/regions';
import { getItemSpriteCoords, coordsForKind } from '../../rendering/sprites';

test('decodeVisited: inverts the server pack_visited encoding', () => {
  assert.deepEqual(
    decodeVisited('kUg=', 5, 3),
    [[0, 0], [4, 0], [2, 1], [1, 2], [4, 2]],
  );
  assert.deepEqual(
    decodeVisited('AQQEAEAAAAAgEA==', 11, 7),
    [[0, 0], [10, 0], [7, 1], [5, 3], [3, 6], [10, 6]],
  );
  assert.deepEqual(decodeVisited('AAA=', 5, 3), []);
});

test('WorldManager.initFloor: seeds discovered from visited, with the wall shell', () => {
  const gridRef = { current: [] };
  const setGrid = (next) => { gridRef.current = next; };
  const visionRef = { current: { visible: new Set(), discovered: new Set(['9,9']) } };
  const world = new WorldManager({ gridRef, setGrid, visionRef });

  world.initFloor({
    grid: [
      [1, 1, 3, 1, 1],
      [1, 2, 2, 2, 1],
      [1, 1, 1, 1, 1],
    ],
    visited: 'QAA=',
  });

  assert.deepEqual(
    [...visionRef.current.discovered].sort(),
    ['0,0', '0,1', '0,2', '1,0', '1,1', '1,2', '2,0', '2,2'],
  );

  world.initFloor({ grid: [[2]] });
  assert.equal(visionRef.current.discovered.size, 0);
});

test('WorldManager.initFloor: stores and resets branch and region', () => {
  const gridRef = { current: [] };
  const visionRef = { current: { visible: new Set(), discovered: new Set() } };
  const branchRef = { current: 0 };
  const regionRef = { current: null };
  const world = new WorldManager({
    gridRef,
    setGrid: (next) => { gridRef.current = next; },
    visionRef,
    branchRef,
    regionRef,
  });

  world.initFloor({
    grid: [[2]],
    depth: 12,
    branch: 1,
    region: 'caves_crystal',
  });
  assert.equal(world.branch, 1);
  assert.equal(world.region, 'caves_crystal');

  world.initFloor({ grid: [[2]], depth: 12 });
  assert.equal(world.branch, 0);
  assert.equal(world.region, null);
});

test('tilesForDepth prefers explicit region tileset over depth fallback', () => {
  const fakeAssets = {
    tilesByRegion: {
      sewers: 'sewers-img',
      caves: 'caves-img',
      caves_crystal: 'crystal-img',
      caves_gnoll: 'gnoll-img',
    },
  };
  assert.equal(tilesForDepth(fakeAssets, 12, 'caves_crystal'), 'crystal-img');
  assert.equal(tilesForDepth(fakeAssets, 12, 'caves_gnoll'), 'gnoll-img');
  assert.equal(tilesForDepth(fakeAssets, 12, null), 'caves-img');
  assert.equal(tilesForDepth(fakeAssets, 12, 'unknown_region'), 'caves-img');
});

test('item sprite lookup maps Pickaxe, Dark Gold Ore, and Petal to exact SPD sheet cells', () => {
  assert.deepEqual(getItemSpriteCoords('Pickaxe', 'weapon'), [4, 29]);
  assert.deepEqual(getItemSpriteCoords('Dark Gold Ore', 'misc'), [5, 29]);
  assert.deepEqual(getItemSpriteCoords('Dark Gold', 'misc'), [5, 29]);
  assert.deepEqual(getItemSpriteCoords('dark gold ore', 'misc'), [5, 29]);
  assert.deepEqual(getItemSpriteCoords('Petal', 'misc'), [6, 1]);
  assert.deepEqual(getItemSpriteCoords('Rose Petal', 'misc'), [6, 1]);
  assert.deepEqual(coordsForKind('pickaxe'), [4, 29]);
  assert.deepEqual(coordsForKind('dark_gold'), [5, 29]);
  assert.deepEqual(coordsForKind('petal'), [6, 1]);
});

test('WorldManager.initFloor: clears the pending mine target on floor change', () => {
  const pendingMineTargetRef = { current: { x: 4, y: 3, branch: 1 } };
  const world = new WorldManager({
    gridRef: { current: [] },
    setGrid: () => {},
    visionRef: { current: { visible: new Set(), discovered: new Set() } },
    pendingMineTargetRef,
  });

  world.initFloor({ grid: [[2]], depth: 12, branch: 1 });
  assert.equal(pendingMineTargetRef.current, null);
});
