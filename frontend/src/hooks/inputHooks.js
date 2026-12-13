import { useCallback, useEffect, useRef } from 'react';
import { TILE_SIZE } from '../constants';
import useKeyboardControls from '../input/useKeyboardControls';
import useCanvasControls from '../input/useCanvasControls';
import useScaledCursor from '../input/useScaledCursor';
import { dispatchTap } from '../input/dispatchTap';
import { attemptPendingMine, clearPendingMine, startPendingMineAttempts } from '../input/pendingMine';
import * as movementPredictor from '../net/movementPredictor';
import { defaultMoveResultDispatcher } from '../net/movement/MoveResultDispatcher';
import { startLocalPlayerMeleeAnim } from '../net/events/combat';
import { isTurnRoom, sendTurnRoomTap } from '../input/turnTap';
import { isFloorFadeActive } from '../rendering/floorTransition';

export default function useInputHooks({
  gameState, showTutorial, loreOverlay, myStats,
  gridRef, entitiesRef, myPlayerIdRef, visionRef,
  branchRef, turnState, pendingMineTargetRef,
  socketRef, canvasRef, zoomRef, cameraLerpRef,
  isDraggingRef, isRefocusingRef, isPinchingRef,
  isCameraDetachedRef, detachedCameraRef, floorFadeRef,
  panOffsetRef, onOpenAlchemyRef, hoveredCellRef,
  playerAnimRef,
  targeting, modals, talent,
  handleToolbarClick, handleToolbarDoubleClick,
  handleEscape, quickslot, itemsById,
  send, emergencyHealItem, drinkEmergencyHeal,
  viewport,
  gameModeRef,
  canActRef,
  onCycleEnemy,
}) {
  const talentLevelsRef = useRef(myStats.talentLevels);
  useEffect(() => {
    talentLevelsRef.current = myStats.talentLevels;
  }, [myStats.talentLevels]);

  const onManualMove = useCallback(() => clearPendingMine(pendingMineTargetRef), [pendingMineTargetRef]);

  const isDowned = myStats.isDowned;
  useEffect(() => startPendingMineAttempts(() => attemptPendingMine({
    pendingMineTargetRef,
    branch: branchRef?.current ?? 0,
    pos: myStats.pos,
    grid: gridRef.current,
    socket: socketRef.current,
    myPlayer: entitiesRef.current.players[myPlayerIdRef.current],
    myPlayerId: myPlayerIdRef.current,
    entities: entitiesRef.current,
    isTurnMode: isTurnRoom(gameModeRef),
    canAct: canActRef?.current,
    predictMove: movementPredictor.predictMove,
    dispatchMoveResult: (res, ctx) => defaultMoveResultDispatcher.dispatch(res, ctx),
    sendTurnTap: sendTurnRoomTap,
    playerAnimRef,
    onOpenAlchemyRef,
    onMeleeAttack: () => {
      const p = entitiesRef.current.players[myPlayerIdRef.current];
      if (p) startLocalPlayerMeleeAnim(p, playerAnimRef);
    },
  })), [myStats.pos, isDowned, turnState, pendingMineTargetRef, branchRef, gridRef, socketRef, entitiesRef, myPlayerIdRef, gameModeRef, canActRef, playerAnimRef, onOpenAlchemyRef]);

  const { hasDraggedRef } = useCanvasControls({
    enabled: gameState === 'PLAYING',
    talentLevelsRef,
    canvasRef, socketRef,
    panOffsetRef, zoomRef, cameraLerpRef,
    isDraggingRef, isRefocusingRef, isPinchingRef,
    isCameraDetachedRef, detachedCameraRef,
    targetingModeRef: targeting.targetingModeRef,
    onTargetTapRef: targeting.onTargetTapRef,
    examineModeRef: targeting.examineModeRef,
    onExamineTapRef: targeting.onExamineTapRef,
    entitiesRef, myPlayerIdRef, visionRef,
    hoveredCellRef,
    floorFadeRef,
    gridRef, branchRef, pendingMineTargetRef, onOpenAlchemyRef,
    playerAnimRef,
    gameModeRef,
    canActRef,
  });

  useKeyboardControls({
    socketRef, inventory: [], setShowInventory: modals.setShowInventory,
    handleToolbarClick, handleToolbarDoubleClick,
    onExamineOrReveal: targeting.handleExamineOrReveal, onCancelModes: handleEscape,
    onCycleEnemy,
    triggerWait: () => send({ type: 'WAIT' }),
    isRefocusingRef, isDraggingRef, floorFadeRef,
    isCameraDetachedRef, panOffsetRef,
    quickslot, itemsById,
    gameMenuOpenRef: modals.gameMenuOpenRef,
    showItemBrowserRef: modals.showItemBrowserRef,
    onOpenTalents: () => {
      if (gameState !== 'PLAYING' || showTutorial || loreOverlay) return;
      if (talent.showHeroWindow) {
        talent.closeHero();
      } else {
        talent.openHero(1);
      }
    },
    onOpenItemBrowser: () => {
      if (!myStats.isAdmin) return;
      if (!modals.showItemBrowser) modals.setShowItemBrowser(true);
    },
    onCloseItemBrowser: () => {
      modals.setShowItemBrowser(false);
    },
    gridRef, entitiesRef, myPlayerIdRef,
    branchRef,
    onManualMove,
    onOpenAlchemy: modals.onOpenAlchemy,
    onOpenAlchemyRef,
    playerAnimRef,
    emergencyDrinkItem: emergencyHealItem,
    onEmergencyDrink: drinkEmergencyHeal,
    gameModeRef,
    canActRef,
  });

  const resolveTapAtScreen = useCallback((clientX, clientY) => {
    if (!canvasRef.current) return;

    const rect = canvasRef.current.getBoundingClientRect();
    const clickX = clientX - rect.left;
    const clickY = clientY - rect.top;

    const cw = rect.width, ch = rect.height;
    const z = zoomRef.current;
    const worldX = (clickX - cw / 2) / z + cameraLerpRef.current.x + cw / 2;
    const worldY = (clickY - ch / 2) / z + cameraLerpRef.current.y + ch / 2;

    const tileX = Math.floor(worldX / TILE_SIZE);
    const tileY = Math.floor(worldY / TILE_SIZE);

    if (targeting.examineModeRef.current) {
      targeting.resolveExamineTap(tileX, tileY);
      return;
    }

    targeting.clearInspect();

    if (targeting.targetingModeRef.current) {
      targeting.resolveTargetingTap(tileX, tileY);
      return;
    }

    if (socketRef.current?.readyState === WebSocket.OPEN) {
      dispatchTap({
        tileX, tileY,
        socketRef, entitiesRef, myPlayerIdRef, gridRef, visionRef, branchRef,
        talentLevelsRef, gameModeRef, canActRef, pendingMineTargetRef, onOpenAlchemyRef,
        playerAnimRef, isCameraDetachedRef, panOffsetRef, isRefocusingRef,
      });
    }
  }, [targeting, onOpenAlchemyRef, isRefocusingRef, isCameraDetachedRef, panOffsetRef, canvasRef, socketRef, zoomRef, cameraLerpRef, entitiesRef, myPlayerIdRef, visionRef, gridRef, branchRef, playerAnimRef, gameModeRef, canActRef, pendingMineTargetRef]);

  const handleCanvasClick = useCallback((e) => {
    if (isFloorFadeActive(floorFadeRef)) return;
    if (hasDraggedRef.current) return;
    resolveTapAtScreen(e.clientX, e.clientY);
  }, [hasDraggedRef, floorFadeRef, resolveTapAtScreen]);

  const isMac = /Macintosh|MacIntel|MacPPC|Mac68K/.test(navigator.userAgent);
  const { mouseCursorVal, controllerCursorVal } = useScaledCursor(viewport.width, viewport.height, viewport.dpr, isMac);

  return { hasDraggedRef, handleCanvasClick, isMac, mouseCursorVal, controllerCursorVal };
}
