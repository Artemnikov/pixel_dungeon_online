import { isInteriorMineableTile } from '../constants';
import { vectorToDirection } from './directionUtils';

export const PENDING_MINE_RETRY_MS = 50;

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
  if (!target) return 'idle';
  if (branch <= 0 || branch !== target.branch) {
    pendingMineTargetRef.current = null;
    return 'cleared';
  }
  if (!pos) return 'waiting';
  if (!isInteriorMineableTile(grid, target.x, target.y)) {
    pendingMineTargetRef.current = null;
    return 'cleared';
  }
  const dx = target.x - Math.round(pos.x);
  const dy = target.y - Math.round(pos.y);
  if (Math.max(Math.abs(dx), Math.abs(dy)) !== 1) return 'waiting';

  const openState = typeof WebSocket !== 'undefined' ? WebSocket.OPEN : 1;
  if (!socket || socket.readyState !== openState) {
    pendingMineTargetRef.current = null;
    return 'cleared';
  }
  if (!myPlayer || myPlayer.is_downed || myPlayer.is_alive === false) {
    pendingMineTargetRef.current = null;
    return 'cleared';
  }
  const direction = vectorToDirection(dx, dy);
  if (!direction) {
    pendingMineTargetRef.current = null;
    return 'cleared';
  }
  if (isTurnMode) {
    if (canAct === false) return 'waiting';
    pendingMineTargetRef.current = null;
    sendTurnTap(socket, { type: 'MOVE', direction });
    return 'sent';
  }
  const res = predictMove(
    myPlayer, dx, dy, myPlayerId, grid, entities, branch,
  );
  if (res.kind === 'busy') {
    return 'busy';
  }
  pendingMineTargetRef.current = null;
  dispatchMoveResult(res, {
    myPlayer,
    playerAnimRef,
    onOpenAlchemyRef,
    onMeleeAttack,
    socket,
    dx,
    dy,
  });
  return 'dispatched';
}
