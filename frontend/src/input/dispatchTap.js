import { resolveTapAction } from './resolveTap';
import { isTurnRoom, sendTurnRoomTap } from './turnTap';
import { clearPendingMine, setPendingMine } from './pendingMine';
import * as movementPredictor from '../net/movementPredictor';
import { defaultMoveResultDispatcher } from '../net/movement/MoveResultDispatcher';
import { startLocalPlayerMeleeAnim } from '../net/events/combat';

const MOVE_DELTAS = {
  UP: [0, -1],
  DOWN: [0, 1],
  LEFT: [-1, 0],
  RIGHT: [1, 0],
  UP_LEFT: [-1, -1],
  UP_RIGHT: [1, -1],
  DOWN_LEFT: [-1, 1],
  DOWN_RIGHT: [1, 1],
};

export function dispatchTap({
  tileX,
  tileY,
  socketRef,
  entitiesRef,
  myPlayerIdRef,
  gridRef,
  visionRef,
  branchRef,
  talentLevelsRef,
  gameModeRef,
  canActRef,
  pendingMineTargetRef,
  onOpenAlchemyRef,
  playerAnimRef,
  isCameraDetachedRef,
  panOffsetRef,
  isRefocusingRef,
}) {
  const socket = socketRef.current;
  const branch = branchRef?.current ?? 0;
  const myPlayer = entitiesRef?.current?.players?.[myPlayerIdRef?.current];
  if (myPlayer?.is_downed || myPlayer?.is_alive === false) return;
  const playerTile = myPlayer ? (myPlayer.targetPos || myPlayer.renderPos) : null;
  const { action, mineTarget } = resolveTapAction({
    tileX, tileY, playerTile,
    mobs: entitiesRef?.current?.mobs,
    grid: gridRef?.current,
    playerFaction: myPlayer?.faction,
    talentLevels: talentLevelsRef?.current,
    branch,
    discovered: visionRef?.current?.discovered ?? null,
  });
  if (action.type === 'OPEN_ALCHEMY') {
    if (pendingMineTargetRef) clearPendingMine(pendingMineTargetRef);
    onOpenAlchemyRef?.current?.();
    return;
  }
  if (pendingMineTargetRef) setPendingMine(pendingMineTargetRef, mineTarget, branch);
  if (action.type === 'MOVE' || action.type === 'TAP_CELL') {
    if (isCameraDetachedRef) isCameraDetachedRef.current = false;
    if (panOffsetRef) panOffsetRef.current = { x: 0, y: 0 };
    if (isRefocusingRef) isRefocusingRef.current = false;
  }
  if (isTurnRoom(gameModeRef)) {
    if (canActRef?.current === false) return;
    sendTurnRoomTap(socket, action);
    return;
  }
  if (action.type === 'TAP_CELL') {
    socket.send(JSON.stringify({ type: 'TAP_CELL', x: action.x, y: action.y }));
  } else if (!myPlayer || action.type === 'WAIT' || action.type === 'NPC_INTERACT' || action.type === 'ALLY_INTERACT') {
    socket.send(JSON.stringify(action));
  }
  if (myPlayer && action.type === 'MOVE') {
    const d = MOVE_DELTAS[action.direction];
    if (!d) return;
    const res = movementPredictor.predictMove(myPlayer, d[0], d[1], myPlayerIdRef.current, gridRef.current, entitiesRef.current, branch);
    defaultMoveResultDispatcher.dispatch(res, {
      myPlayer,
      playerAnimRef,
      onOpenAlchemyRef,
      onMeleeAttack: () => startLocalPlayerMeleeAnim(myPlayer, playerAnimRef),
      socket,
      dx: d[0],
      dy: d[1],
    });
  }
}
