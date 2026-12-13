import { isInteriorMineableTile } from '../constants';
import { vectorToDirection } from './directionUtils';

export const PENDING_MINE_RETRY_MS = 50;

export const PendingMineOutcome = Object.freeze({
  IDLE: 'idle',
  CLEARED: 'cleared',
  WAITING: 'waiting',
  BUSY: 'busy',
  SENT: 'sent',
  DISPATCHED: 'dispatched',
});

export function setPendingMine(pendingMineTargetRef, mineTarget, branch) {
  pendingMineTargetRef.current = mineTarget
    ? { x: mineTarget.x, y: mineTarget.y, branch }
    : null;
}

export function clearPendingMine(pendingMineTargetRef) {
  pendingMineTargetRef.current = null;
}

export function startPendingMineAttempts(attempt) {
  let retryTimer = null;
  const run = () => {
    retryTimer = null;
    if (attempt() === PendingMineOutcome.BUSY) {
      retryTimer = setTimeout(run, PENDING_MINE_RETRY_MS);
    }
  };
  run();
  return () => {
    if (retryTimer !== null) clearTimeout(retryTimer);
  };
}

export function attemptPendingMine({
  pendingMineTargetRef,
  branch,
  pos,
  grid,
  socket,
  myPlayer,
  myPlayerId,
  entities,
  isTurnMode,
  canAct,
  predictMove,
  dispatchMoveResult,
  sendTurnTap,
  playerAnimRef,
  onOpenAlchemyRef,
  onMeleeAttack,
}) {
  const target = pendingMineTargetRef.current;
  if (!target) return PendingMineOutcome.IDLE;
  if (myPlayer && (myPlayer.is_downed || myPlayer.is_alive === false)) {
    clearPendingMine(pendingMineTargetRef);
    return PendingMineOutcome.CLEARED;
  }
  if (branch <= 0 || branch !== target.branch) {
    clearPendingMine(pendingMineTargetRef);
    return PendingMineOutcome.CLEARED;
  }
  if (!pos) return PendingMineOutcome.WAITING;
  if (!isInteriorMineableTile(grid, target.x, target.y)) {
    clearPendingMine(pendingMineTargetRef);
    return PendingMineOutcome.CLEARED;
  }
  const dx = target.x - Math.round(pos.x);
  const dy = target.y - Math.round(pos.y);
  if (Math.max(Math.abs(dx), Math.abs(dy)) !== 1) return PendingMineOutcome.WAITING;

  const openState = typeof WebSocket !== 'undefined' ? WebSocket.OPEN : 1;
  if (!socket || socket.readyState !== openState) {
    clearPendingMine(pendingMineTargetRef);
    return PendingMineOutcome.CLEARED;
  }
  if (!myPlayer) {
    clearPendingMine(pendingMineTargetRef);
    return PendingMineOutcome.CLEARED;
  }
  const direction = vectorToDirection(dx, dy);
  if (!direction) {
    clearPendingMine(pendingMineTargetRef);
    return PendingMineOutcome.CLEARED;
  }
  if (isTurnMode) {
    if (canAct === false) return PendingMineOutcome.WAITING;
    clearPendingMine(pendingMineTargetRef);
    sendTurnTap(socket, { type: 'MOVE', direction });
    return PendingMineOutcome.SENT;
  }
  const res = predictMove(
    myPlayer, dx, dy, myPlayerId, grid, entities, branch,
  );
  if (res.kind === 'busy') {
    return PendingMineOutcome.BUSY;
  }
  clearPendingMine(pendingMineTargetRef);
  dispatchMoveResult(res, {
    myPlayer,
    playerAnimRef,
    onOpenAlchemyRef,
    onMeleeAttack,
    socket,
    dx,
    dy,
  });
  return PendingMineOutcome.DISPATCHED;
}
