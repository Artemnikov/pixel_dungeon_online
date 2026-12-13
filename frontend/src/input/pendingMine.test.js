import test from 'node:test';
import assert from 'node:assert/strict';
import { attemptPendingMine } from './pendingMine';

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
  assert.equal(firstOutcome, 'busy');
  assert.deepEqual(pendingMineTargetRef.current, { x: 4, y: 3, branch: 1 });
  assert.equal(dispatched.length, 0);

  busy = false;
  const secondOutcome = attemptPendingMine(baseParams);
  assert.equal(secondOutcome, 'dispatched');
  assert.equal(pendingMineTargetRef.current, null);
  assert.equal(dispatched.length, 1);
  assert.equal(dispatched[0].res.kind, 'bumped');
  assert.equal(dispatched[0].dx, 1);
  assert.equal(dispatched[0].dy, 0);
});
