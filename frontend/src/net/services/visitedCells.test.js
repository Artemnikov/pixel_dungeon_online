import test from 'node:test';
import assert from 'node:assert/strict';
import { decodeVisited } from './visitedCells';
import { WorldManager } from './WorldManager';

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
