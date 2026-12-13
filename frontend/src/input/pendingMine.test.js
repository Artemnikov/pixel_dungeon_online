import test from 'node:test';
import assert from 'node:assert/strict';
import {
  attemptPendingMine,
  clearPendingMine,
  PendingMineOutcome,
  PENDING_MINE_RETRY_MS,
  setPendingMine,
  startPendingMineAttempts,
} from './pendingMine';

function makeMineGrid() {
  const grid = Array.from({ length: 7 }, () => Array(7).fill(2));
  for (let i = 0; i < 7; i += 1) {
    grid[0][i] = 1;
    grid[6][i] = 1;
    grid[i][0] = 1;
    grid[i][6] = 1;
  }
  grid[3][4] = 36;
  return grid;
}

test('attemptPendingMine retains pendingMineTargetRef when predictMove returns busy and retries cleanly', () => {
  const pendingMineTargetRef = { current: { x: 4, y: 3, branch: 1 } };
  const dispatched = [];
  let busy = true;

  const baseParams = {
    pendingMineTargetRef,
    branch: 1,
    pos: { x: 3, y: 3 },
    grid: makeMineGrid(),
    socket: { readyState: 1 },
    myPlayer: { id: 'hero', is_alive: true, is_downed: false },
    myPlayerId: 'hero',
    entities: { players: {}, mobs: {}, items: [], traps: [], plants: [] },
    isTurnMode: false,
    canAct: true,
    predictMove: () => (
      busy
        ? { kind: 'busy' }
        : { kind: 'bumped', x: 4, y: 3, blockers: [{ kind: 'wall', tile: 36, action: 'mine-tile' }] }
    ),
    dispatchMoveResult: (res, ctx) => dispatched.push({ res, dx: ctx.dx, dy: ctx.dy }),
    sendTurnTap: () => {},
    playerAnimRef: { current: {} },
    onOpenAlchemyRef: { current: null },
    onMeleeAttack: () => {},
  };

  const firstOutcome = attemptPendingMine(baseParams);
  assert.equal(firstOutcome, PendingMineOutcome.BUSY);
  assert.deepEqual(pendingMineTargetRef.current, { x: 4, y: 3, branch: 1 });
  assert.equal(dispatched.length, 0);

  busy = false;
  const secondOutcome = attemptPendingMine(baseParams);
  assert.equal(secondOutcome, PendingMineOutcome.DISPATCHED);
  assert.equal(pendingMineTargetRef.current, null);
  assert.equal(dispatched.length, 1);
  assert.equal(dispatched[0].res.kind, 'bumped');
  assert.equal(dispatched[0].dx, 1);
  assert.equal(dispatched[0].dy, 0);
});

function makeParams(overrides = {}) {
  return {
    pendingMineTargetRef: { current: { x: 4, y: 3, branch: 1 } },
    branch: 1,
    pos: { x: 3, y: 3 },
    grid: makeMineGrid(),
    socket: { readyState: 1 },
    myPlayer: { id: 'hero', is_alive: true, is_downed: false },
    myPlayerId: 'hero',
    entities: { players: {}, mobs: {}, items: [], traps: [], plants: [] },
    isTurnMode: false,
    canAct: true,
    predictMove: () => ({ kind: 'bumped', x: 4, y: 3, blockers: [] }),
    dispatchMoveResult: () => {},
    sendTurnTap: () => {},
    playerAnimRef: { current: {} },
    onOpenAlchemyRef: { current: null },
    onMeleeAttack: () => {},
    ...overrides,
  };
}

test('setPendingMine stores target with branch and clears on null; clearPendingMine empties it', () => {
  const ref = { current: null };
  setPendingMine(ref, { x: 4, y: 3 }, 2);
  assert.deepEqual(ref.current, { x: 4, y: 3, branch: 2 });
  setPendingMine(ref, null, 2);
  assert.equal(ref.current, null);
  setPendingMine(ref, { x: 1, y: 1 }, 1);
  clearPendingMine(ref);
  assert.equal(ref.current, null);
});

test('attemptPendingMine is idle without a target', () => {
  const params = makeParams({ pendingMineTargetRef: { current: null } });
  assert.equal(attemptPendingMine(params), PendingMineOutcome.IDLE);
});

test('attemptPendingMine clears the target when the local player dies or is downed, even when not adjacent', () => {
  for (const myPlayer of [{ id: 'hero', is_alive: false }, { id: 'hero', is_alive: true, is_downed: true }]) {
    const params = makeParams({ myPlayer, pos: { x: 1, y: 1 } });
    assert.equal(attemptPendingMine(params), PendingMineOutcome.CLEARED);
    assert.equal(params.pendingMineTargetRef.current, null);
  }
});

test('attemptPendingMine clears a target recorded on another branch', () => {
  const params = makeParams({ branch: 0 });
  assert.equal(attemptPendingMine(params), PendingMineOutcome.CLEARED);
  assert.equal(params.pendingMineTargetRef.current, null);
});

test('attemptPendingMine waits while the target is not adjacent and keeps the target', () => {
  const params = makeParams({ pos: { x: 1, y: 3 } });
  assert.equal(attemptPendingMine(params), PendingMineOutcome.WAITING);
  assert.deepEqual(params.pendingMineTargetRef.current, { x: 4, y: 3, branch: 1 });
});

test('attemptPendingMine sends one MOVE in a turn room and clears', () => {
  const sent = [];
  const params = makeParams({ isTurnMode: true, sendTurnTap: (_s, action) => sent.push(action) });
  assert.equal(attemptPendingMine(params), PendingMineOutcome.SENT);
  assert.deepEqual(sent, [{ type: 'MOVE', direction: 'RIGHT' }]);
  assert.equal(params.pendingMineTargetRef.current, null);
});

test('PendingMineOutcome is frozen', () => {
  assert.ok(Object.isFrozen(PendingMineOutcome));
});

test('startPendingMineAttempts retries after a busy outcome and stops once cancelled', async () => {
  const outcomes = [PendingMineOutcome.BUSY, PendingMineOutcome.BUSY, PendingMineOutcome.DISPATCHED];
  let calls = 0;
  const cancel = startPendingMineAttempts(() => outcomes[calls++]);
  assert.equal(calls, 1);
  await new Promise((resolve) => setTimeout(resolve, PENDING_MINE_RETRY_MS * 4));
  assert.equal(calls, 3);
  cancel();

  let busyCalls = 0;
  const cancelBusy = startPendingMineAttempts(() => { busyCalls += 1; return PendingMineOutcome.BUSY; });
  cancelBusy();
  await new Promise((resolve) => setTimeout(resolve, PENDING_MINE_RETRY_MS * 3));
  assert.equal(busyCalls, 1);
});
