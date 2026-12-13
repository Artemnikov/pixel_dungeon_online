import test from 'node:test';
import assert from 'node:assert/strict';
import { dispatchTap } from './dispatchTap';

function makeMineGrid() {
  const grid = Array.from({ length: 8 }, () => Array(8).fill(2));
  for (let i = 0; i < 8; i += 1) {
    grid[0][i] = 1;
    grid[7][i] = 1;
    grid[i][0] = 1;
    grid[i][7] = 1;
  }
  grid[2][5] = 36;
  return grid;
}

function setup({ grid = makeMineGrid(), branch = 1, gameMode = 'realtime', myPlayer } = {}) {
  const sent = [];
  const player = myPlayer === undefined
    ? { id: 'hero', is_alive: true, is_downed: false, renderPos: { x: 2, y: 2 }, targetPos: { x: 2, y: 2 } }
    : myPlayer;
  return {
    sent,
    opened: { count: 0 },
    params: {
      tileX: 5,
      tileY: 2,
      socketRef: { current: { send: (payload) => sent.push(JSON.parse(payload)) } },
      entitiesRef: { current: { players: player ? { hero: player } : {}, mobs: {} } },
      myPlayerIdRef: { current: 'hero' },
      gridRef: { current: grid },
      visionRef: { current: { discovered: null } },
      branchRef: { current: branch },
      talentLevelsRef: { current: {} },
      gameModeRef: { current: gameMode },
      canActRef: { current: true },
      pendingMineTargetRef: { current: null },
      onOpenAlchemyRef: { current: null },
      playerAnimRef: { current: {} },
      isCameraDetachedRef: { current: true },
      panOffsetRef: { current: { x: 9, y: 9 } },
      isRefocusingRef: { current: true },
    },
  };
}

test('a far tap sends TAP_CELL and recentres the camera', () => {
  const { sent, params } = setup({ branch: 0 });
  dispatchTap(params);
  assert.deepEqual(sent, [{ type: 'TAP_CELL', x: 5, y: 2 }]);
  assert.equal(params.pendingMineTargetRef.current, null);
  assert.equal(params.isCameraDetachedRef.current, false);
  assert.deepEqual(params.panOffsetRef.current, { x: 0, y: 0 });
  assert.equal(params.isRefocusingRef.current, false);
});

test('a far tap on a mineable tile walks to the adjacent cell and records the pending mine target', () => {
  const { sent, params } = setup();
  dispatchTap(params);
  assert.deepEqual(sent, [{ type: 'TAP_CELL', x: 4, y: 2 }]);
  assert.deepEqual(params.pendingMineTargetRef.current, { x: 5, y: 2, branch: 1 });
});

test('a later non-mining tap clears a previous pending mine target', () => {
  const { params } = setup();
  params.pendingMineTargetRef.current = { x: 5, y: 2, branch: 1 };
  params.tileX = 3;
  params.tileY = 6;
  dispatchTap(params);
  assert.equal(params.pendingMineTargetRef.current, null);
});

test('a downed or dead player sends nothing and keeps the pending target untouched', () => {
  for (const flags of [{ is_downed: true }, { is_alive: false }]) {
    const { sent, params } = setup({
      myPlayer: { id: 'hero', renderPos: { x: 2, y: 2 }, ...flags },
    });
    params.pendingMineTargetRef.current = { x: 5, y: 2, branch: 1 };
    dispatchTap(params);
    assert.deepEqual(sent, []);
    assert.deepEqual(params.pendingMineTargetRef.current, { x: 5, y: 2, branch: 1 });
  }
});

test('a tap on the player cell sends WAIT', () => {
  const { sent, params } = setup();
  params.tileX = 2;
  params.tileY = 2;
  dispatchTap(params);
  assert.deepEqual(sent, [{ type: 'WAIT' }]);
});

test('a turn room holds the tap while the hero cannot act and still records the target', () => {
  const { sent, params } = setup({ gameMode: 'turnbased' });
  params.canActRef.current = false;
  dispatchTap(params);
  assert.deepEqual(sent, []);
  assert.deepEqual(params.pendingMineTargetRef.current, { x: 5, y: 2, branch: 1 });
});

test('a turn room sends the tap as one TAP_CELL', () => {
  const { sent, params } = setup({ gameMode: 'turnbased' });
  dispatchTap(params);
  assert.deepEqual(sent, [{ type: 'TAP_CELL', x: 4, y: 2 }]);
});

test('an alchemy tap opens the pot and clears the pending mine target', () => {
  const grid = makeMineGrid();
  grid[2][3] = 23;
  const { sent, params } = setup({ grid });
  let opened = 0;
  params.onOpenAlchemyRef.current = () => { opened += 1; };
  params.pendingMineTargetRef.current = { x: 5, y: 2, branch: 1 };
  params.tileX = 3;
  params.tileY = 2;
  dispatchTap(params);
  assert.equal(opened, 1);
  assert.equal(params.pendingMineTargetRef.current, null);
  assert.deepEqual(sent, []);
});
