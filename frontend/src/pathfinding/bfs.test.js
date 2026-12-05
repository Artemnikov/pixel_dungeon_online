import test from 'node:test';
import assert from 'node:assert/strict';
import { bfsPath } from './bfs';
import { isLevitating } from './passableLookup';

const FLOOR = 2;
const CHASM = 33;

function strip(width) {
  const row = Array.from({ length: width }, () => FLOOR);
  row[2] = CHASM;
  row[3] = CHASM;
  return [row];
}

test('a walking hero cannot path across a chasm', () => {
  const grid = strip(6);
  assert.deepEqual(bfsPath(grid, 6, 1, 0, 0, 5, 0), []);
});

test('a levitating hero paths straight across a chasm', () => {
  const grid = strip(6);
  const steps = bfsPath(grid, 6, 1, 0, 0, 5, 0, { flying: true });
  assert.equal(steps.length, 5);
  assert.ok(steps.every(([dx, dy]) => dx === 1 && dy === 0));
});

test('a tap on the chasm cell itself still paths to it', () => {
  const grid = strip(6);
  assert.equal(bfsPath(grid, 6, 1, 0, 0, 2, 0).length, 2);
});

test('isLevitating reads the levitation buff', () => {
  assert.equal(isLevitating({ buffs: [{ type: 'levitation' }] }), true);
  assert.equal(isLevitating({ buffs: [{ type: 'haste' }] }), false);
  assert.equal(isLevitating(undefined), false);
});
