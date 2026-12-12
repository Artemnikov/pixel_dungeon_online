import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import './styles/index.css';

import { TILE_SIZE, MAX_DPR } from './constants';
import { RESUME, clearResumeBundle, RESUME_SESSION_KEY, RESUME_RUN_KEY } from './game/useResumeBundle';
import { removeSavedRoomSession } from './game/savedRoomSessions';
import useGameHooks from './hooks/gameHooks';
import useInputHooks from './hooks/inputHooks';
import useRenderingHooks from './hooks/renderingHooks';
import useSpdZoom from './hooks/useSpdZoom';
import WndWarpBeacon from './ui/WndWarpBeacon';
import Screens from './screens';

import LoadingOverlay from './ui/LoadingOverlay';
import TutorialOverlay from './ui/TutorialOverlay';
import BossHealthBar from './ui/BossHealthBar';
import KeyDisplay from './ui/KeyDisplay';
import SideTags from './ui/SideTags';
import AttackIndicator from './ui/AttackIndicator';
import ActionIndicator from './ui/ActionIndicator';
import ClericQuickSpellTag from './ui/ClericQuickSpellTag';
import ResumeIndicator from './ui/ResumeIndicator';
import TurnIndicator from './ui/TurnIndicator';
import { canActNow, isAwaitingMyInput } from './net/services/TurnStateSync';
import DangerIndicator from './ui/DangerIndicator';
import LootIndicator from './ui/LootIndicator';
import StatusPane from './ui/StatusPane';
import EmergencyHealPrompt from './ui/EmergencyHealPrompt';
import TargetingPrompt from './ui/TargetingPrompt';
import GameHud from './ui/GameHud';
import GameModals from './ui/GameModals';
import TalentLayer from './ui/TalentLayer';
import GameOverlay from './ui/GameOverlay';
import GameLog from './ui/GameLog';
import ToastOverlay from './ui/ToastOverlay';
import BossSlainBanner from './ui/BossSlainBanner';
import LoreOverlay from './ui/LoreOverlay';
import WndInfoBuff from './ui/WndInfoBuff';

// Refs that must live in App.jsx (used as JSX ref props — lint rules forbid
// passing refs returned from hooks directly to JSX).
const canvasRef = { current: null };
const inspectPopupRef = { current: null };
const inspectSubRef = { current: null };

function App() {
  const { t } = useTranslation();

  // --- screen flow / session state ---
  const [gameState, setGameState] = useState(RESUME ? 'PLAYING' : 'WELCOME');
  const [selectedClass, setSelectedClass] = useState(RESUME?.class || '');
  const [playerName, setPlayerName] = useState(RESUME?.name || '');
  const [difficulty, setDifficulty] = useState('normal');
  const [faction, setFaction] = useState(RESUME?.faction || 'player');
  const [allowDungeon, setAllowDungeon] = useState(true);
  const [gameId, setGameId] = useState(RESUME?.gameId || 'public');
  const [roomPassword, setRoomPassword] = useState(RESUME?.roomPassword || '');
  const [roomJoinError, setRoomJoinError] = useState('');
  const [claimPlayerId, setClaimPlayerId] = useState('');
  const [savedHeroes, setSavedHeroes] = useState([]);
  const resumingSavedRoomRef = useRef(false);
  const setResumingSavedRoom = useCallback((value) => {
    resumingSavedRoomRef.current = !!value;
  }, []);
  const [sessionId, setSessionId] = useState(
    () => sessionStorage.getItem(RESUME_SESSION_KEY) || ''
  );
  const [connectionStatus, setConnectionStatus] = useState(null);
  const [showTutorial, setShowTutorial] = useState(false);

  // --- game state ---
  const [grid, setGrid] = useState([]);
  const [myPlayerId, setMyPlayerId] = useState(null);
  const [viewport, setViewport] = useState({
    width: window.innerWidth,
    height: window.innerHeight,
    dpr: Math.min(window.devicePixelRatio || 1, MAX_DPR),
  });
  const [inventory, setInventory] = useState([]);
  const [equippedItems, setEquippedItems] = useState({ weapon: null, wearable: null });
  const [belongings, setBelongings] = useState(null);
  const [quickslot, setQuickslot] = useState(null);
  const [myStats, setMyStats] = useState({
    hp: 0,
    maxHp: 10,
    name: '',
    isDowned: false,
    isAdmin: false,
    isRegen: false,
    exp: 0,
    level: 1,
    maxExp: 10,
    effects: [],
    classType: '',
    armorTier: 0,
    shield: 0,
    strength: 10,
    subclass: null,
    armorAbility: null,
    armorCharge: 0,
    armorAbilityCost: null,
    berserkPower: 0,
    invisible: 0,
    prepTurns: 0,
    momentumStacks: 0,
    snipersMarkAction: null,
    comboCount: 0,
    talentLevels: {},
    talentPoints: {},
    bonusTalentPoints: {},
    metamorphedTalents: {},
    pos: null,
    keys: [],
    guidePages: [],
    respawnsUsed: 0,
    faction: 'player',
  });
  const [bossInfo, setBossInfo] = useState(null);
  const [bossFightActive, setBossFightActive] = useState(false);
  const [bossBleeding, setBossBleeding] = useState(false);
  const [depth, setDepth] = useState(1);
  const [gameMode, setGameMode] = useState('realtime');
  const [turnState, setTurnState] = useState(null);
  // The input layer reads this synchronously on every key event, so it is a
  // ref rather than the state value itself. Always defined: `undefined` would
  // mean "real-time, never gate" to the input code, so a turn room that has
  // not reported a turn yet must start out refusing input.
  const canActRef = useRef(true);
  useEffect(() => {
    canActRef.current = canActNow(gameMode, turnState);
  }, [gameMode, turnState]);
  const gameModeRef = useRef(gameMode);
  useEffect(() => {
    gameModeRef.current = gameMode;
  }, [gameMode]);
  const [gold, setGold] = useState(0);
  const [energy, setEnergy] = useState(0);
  const [amuletState, setAmuletState] = useState(null);
  const [bossLurking, setBossLurking] = useState(false);
  const [exitPos, setExitPos] = useState(null);
  const [entrancePos, setEntrancePos] = useState(null);
  const [scoreBreakdown, setScoreBreakdown] = useState(null);
  const [canResurrect, setCanResurrect] = useState(false);
  const [hasAnkh, setHasAnkh] = useState(false);
  const [keptItems, setKeptItems] = useState([]);
  const [victory, setVictory] = useState(null);
  const [respawnsUsed, setRespawnsUsed] = useState(0);
  const [maxRespawns, setMaxRespawns] = useState(3);
  const [lootDropped, setLootDropped] = useState(false);
  const [deathCause, setDeathCause] = useState(null);
  const [ghostQuestGiven, setGhostQuestGiven] = useState(false);
  const [showBossSlainBanner, setShowBossSlainBanner] = useState(false);
  const [bossSlainData, setBossSlainData] = useState(null);
  const [badgeQueue, setBadgeQueue] = useState([]);
  const [loreOverlay, setLoreOverlay] = useState(null);
  const [inspectBuff, setInspectBuff] = useState(null);
  const [inventoryPos, setInventoryPos] = useState(null);

  // --- game hooks ---
  const game = useGameHooks({
    canvasRef, inspectPopupRef, inspectSubRef,
    gameState, setGameState, selectedClass, setSelectedClass,
    playerName, setPlayerName, difficulty, setDifficulty,
    faction, setFaction, gameId, setGameId,
    roomPassword, setRoomPassword, sessionId, setSessionId,
    claimPlayerId, setClaimPlayerId,
    resumingSavedRoomRef,
    setConnectionStatus, showTutorial, setShowTutorial,
    grid, setGrid, myPlayerId, setMyPlayerId,
    viewport, setViewport,
    inventory, setInventory, equippedItems, setEquippedItems,
    belongings, setBelongings, quickslot, setQuickslot,
    myStats, setMyStats, bossInfo, setBossInfo,
    bossFightActive, setBossFightActive, bossBleeding, setBossBleeding,
    depth, setDepth,
    gameMode, setGameMode, turnState, setTurnState,
    gold, setGold, energy, setEnergy, amuletState, setAmuletState,
    bossLurking, setBossLurking, exitPos, setExitPos, setEntrancePos,
    scoreBreakdown, setScoreBreakdown,
    canResurrect, setCanResurrect, hasAnkh, setHasAnkh,
    keptItems, setKeptItems, victory, setVictory,
    respawnsUsed, setRespawnsUsed, maxRespawns, setMaxRespawns,
    lootDropped, setLootDropped, deathCause, setDeathCause,
    ghostQuestGiven, setGhostQuestGiven,
    showBossSlainBanner, setShowBossSlainBanner,
    bossSlainData, setBossSlainData,
    setBadgeQueue,
    loreOverlay, setLoreOverlay,
    roomJoinError, setRoomJoinError,
  });

  const input = useInputHooks({
    gameState, showTutorial, loreOverlay, myStats,
    gridRef: game.gridRef, entitiesRef: game.entitiesRef,
    myPlayerIdRef: game.myPlayerIdRef,
    visionRef: game.visionRef, socketRef: game.socketRef,
    playerAnimRef: game.playerAnimRef,
    canvasRef, zoomRef: game.zoomRef,
    cameraLerpRef: game.cameraLerpRef,
    isDraggingRef: game.isDraggingRef, isRefocusingRef: game.isRefocusingRef,
    isPinchingRef: game.isPinchingRef,
    isCameraDetachedRef: game.isCameraDetachedRef,
    detachedCameraRef: game.detachedCameraRef, floorFadeRef: game.floorFadeRef,
    panOffsetRef: game.panOffsetRef, onOpenAlchemyRef: game.onOpenAlchemyRef,
    hoveredCellRef: game.hoveredCellRef,
    targeting: game.targeting, modals: game.modals, talent: game.talent,
    handleToolbarClick: game.handleToolbarClick,
    handleToolbarDoubleClick: game.handleToolbarDoubleClick,
    handleEscape: game.handleEscape, quickslot, itemsById: game.itemsById,
    send: game.send, emergencyHealItem: game.emergencyHealItem,
    drinkEmergencyHeal: game.drinkEmergencyHeal,
    viewport,
    gameModeRef, canActRef,
  });

  const rendering = useRenderingHooks({
    canvasRef, inspectPopupRef, inspectSubRef,
    grid, myPlayerId, depth: game.depth,
    floorFadeRef: game.floorFadeRef,
    assetImages: game.assetImages,
    entitiesRef: game.entitiesRef, visionRef: game.visionRef,
    openDoorsRef: game.openDoorsRef, projectilesRef: game.projectilesRef,
    customTilesRef: game.customTilesRef,
    customWallsRef: game.customWallsRef, torchesRef: game.torchesRef,
    mobAnimRef: game.mobAnimRef, dyingMobsRef: game.dyingMobsRef,
    playerAnimRef: game.playerAnimRef, particlesRef: game.particlesRef,
    searchEffectsRef: game.searchEffectsRef,
    floatingTextRef: game.floatingTextRef, screenFlashRef: game.screenFlashRef,
    screenShakeRef: game.screenShakeRef, myPlayerIdRef: game.myPlayerIdRef,
    warnedTilesRef: game.warnedTilesRef, rockfallTelegraphRef: game.rockfallTelegraphRef, transmuteEffectsRef: game.transmuteEffectsRef,
    flareEffectsRef: game.flareEffectsRef, spellSpriteEffectsRef: game.spellSpriteEffectsRef,
    lightningRef: game.lightningRef, shieldHaloRef: game.shieldHaloRef,
    stateEffectsRef: game.stateEffectsRef, magicMissileRef: game.magicMissileRef,
    staffAmbientRef: game.staffAmbientRef, surpriseRef: game.surpriseRef,
    flyingItemsRef: game.flyingItemsRef, selectedEnemyIdRef: game.selectedEnemyIdRef,
    hoveredCellRef: game.hoveredCellRef, beamRef: game.beamRef,
    blobAreasRef: game.blobAreasRef,
    panOffsetRef: game.panOffsetRef, cameraLerpRef: game.cameraLerpRef,
    zoomRef: game.zoomRef,
    isRefocusingRef: game.isRefocusingRef, isDraggingRef: game.isDraggingRef,
    isPinchingRef: game.isPinchingRef,
    isCameraDetachedRef: game.isCameraDetachedRef,
    detachedCameraRef: game.detachedCameraRef,
    targeting: game.targeting,
    quickslot, itemsById: game.itemsById,
  });

  // Destructure hook returns so the linter doesn't flag property access on
  // the hook-returned objects (react-hooks/refs).
  const {
    wrapperRef, isDesktop: gameDesktop, assetImages, bossBleedingEffective,
    interfaceSize, isBusy, send, executeItemAction, assignQuickslot,
    handleToolbarClick, handleToolbarDoubleClick, handleLoreDismiss,
    handleReplayTutorial, handleLeaveGame, resetForRestart, cycleEnemyCamera,
    emergencyHealItem, drinkEmergencyHeal, itemsById,
    visionRef, entitiesRef, myPlayerIdRef, modals, talent, targeting,
    sendSelectScrollTarget, sendStoneTarget, effects,
  } = game;

  useSpdZoom(interfaceSize);

  const showYourTurn = gameDesktop && isAwaitingMyInput(turnState, myPlayerId);

  const { handleCanvasClick, mouseCursorVal, controllerCursorVal } = input;

  const {
    examineMode, inspectInfo, handleExamineOrReveal,
    sendUseAbility, sendPrepStrike, sendUseComboMove,
    sendDuelistFinisher, sendCastSpell, sendSetClericQuickSpell, toolbarItems,
    beaconWindow, sendBeaconOption,
  } = rendering;

  // --- screen flow ---
  if (gameState !== 'PLAYING') {
    return (
      <Screens
        gameState={gameState} isDesktop={gameDesktop}
        mouseCursorVal={mouseCursorVal}
        roomJoinError={roomJoinError} setRoomJoinError={setRoomJoinError}
        setGameId={setGameId} roomPassword={roomPassword} setRoomPassword={setRoomPassword}
        setGameState={setGameState} gameId={gameId}
        setSelectedClass={setSelectedClass} setPlayerName={setPlayerName}
        setSessionId={setSessionId}
        faction={faction} setFaction={setFaction}
        allowDungeon={allowDungeon} setAllowDungeon={setAllowDungeon}
        savedHeroes={savedHeroes} setSavedHeroes={setSavedHeroes}
        setClaimPlayerId={setClaimPlayerId}
        setResumingSavedRoom={setResumingSavedRoom}
      />
    );
  }

  const cursorStyle = (targeting.targetingMode || examineMode)
    ? gameDesktop ? controllerCursorVal : 'crosshair'
    : gameDesktop ? mouseCursorVal.replace(', pointer', ', auto') : 'default';

  return (
    <>
      <title>{t('app.titlePlaying', { depth })}</title>
      <meta name="description" content={t('app.descPlaying', { depth })} />
      <div className={`game-container ${gameDesktop ? 'desktop-mode' : ''}`}
           style={gameDesktop ? { '--cursor-mouse': mouseCursorVal } : {}}>

        <LoadingOverlay visible={grid.length === 0} />

        {showTutorial && (
          <TutorialOverlay onComplete={() => {
            localStorage.setItem('opd-tutorial-completed', '1');
            setShowTutorial(false);
          }} />
        )}

        {connectionStatus === 'reconnecting' && (
          <div className="reconnect-banner" role="status">
            {t('app.reconnecting')}
          </div>
        )}

        <BossHealthBar boss={bossInfo} bleeding={bossBleedingEffective} interfaceSize={interfaceSize} assetImages={assetImages} />
        <KeyDisplay keys={myStats.keys} depth={depth} />

        <TurnIndicator turn={turnState} myPlayerId={myPlayerId} />

        <SideTags>
          <AttackIndicator
            myStats={myStats}
            canAct={canActNow(gameMode, turnState)}
            onAttack={(targetId) => send({ type: 'ATTACK', target_id: targetId })}
          />
          <ActionIndicator
            myStats={myStats}
            onAction={(action) => {
              const weapon = myStats?.belongings?.weapon;
              if (weapon) executeItemAction(weapon.id, action);
            }}
          />
          <ClericQuickSpellTag
            myStats={myStats}
            onCastSpell={sendCastSpell}
            setTargetingMode={targeting.setTargetingMode}
          />
          <ResumeIndicator
            myStats={myStats}
            onResume={() => send({ type: 'RESUME' })}
          />
          <DangerIndicator
            visionRef={visionRef}
            entitiesRef={entitiesRef}
            myPlayerIdRef={myPlayerIdRef}
            onCycleEnemy={() => {
              const visible = visionRef.current.visible;
              if (!visible) return;
              const myId = myPlayerIdRef.current;
              const myFaction = myStats?.faction || entitiesRef.current.players?.[myId]?.faction || 'player';
              const hostileMobs = Object.values(entitiesRef.current.mobs).filter(m =>
                m.is_alive !== false && (m.faction || 'dungeon') !== myFaction && m.renderPos && visible.has(`${Math.round(m.renderPos.x)},${Math.round(m.renderPos.y)}`)
              );
              const hostilePlayers = Object.values(entitiesRef.current.players).filter(p =>
                p.id !== myId && p.is_alive !== false && !p.is_downed && (p.faction || 'player') !== myFaction && p.renderPos && visible.has(`${Math.round(p.renderPos.x)},${Math.round(p.renderPos.y)}`)
              );
              cycleEnemyCamera([...hostileMobs, ...hostilePlayers]);
            }}
          />
        </SideTags>

        <LootIndicator
          entitiesRef={entitiesRef}
          myPlayerIdRef={myPlayerIdRef}
          onPickup={() => send({ type: 'PICKUP_FLOOR' })}
          position={inventoryPos}
        />

        <StatusPane
          myStats={myStats}
          interfaceSize={interfaceSize}
          depth={depth}
          exitPos={amuletState?.obtained ? entrancePos : exitPos}
          isAdmin={myStats.isAdmin}
          hasTalentPoints={Object.values(talent.talentPoints || {}).some(p => p > 0)}
          onOpenHeroInfo={() => talent.openHero(0)}
          onTeleport={(floor) => send({ type: 'ADMIN_TELEPORT', target_floor: floor })}
          onAdminSetHp={(hpPct) => send({ type: 'ADMIN_SET_HP', hp_pct: hpPct })}
          isBusy={isBusy}
          onBuffClick={(buff) => setInspectBuff(buff)}
          assetImages={assetImages}
        />

        {emergencyHealItem && (
          <EmergencyHealPrompt
            item={emergencyHealItem}
            onDrink={() => drinkEmergencyHeal(emergencyHealItem)}
          />
        )}

        <TargetingPrompt
          targetingMode={targeting.targetingMode}
          itemsById={itemsById}
          onCancel={targeting.setTargetingMode}
        />

        <div className="canvas-wrapper" ref={wrapperRef}>
          <canvas
            ref={canvasRef}
            width={Math.round(viewport.width * viewport.dpr)}
            height={Math.round(viewport.height * viewport.dpr)}
            className="game-canvas"
            style={{ cursor: cursorStyle }}
            onClick={handleCanvasClick}
          />
        </div>

        {inspectInfo && (
          <div
            ref={inspectPopupRef}
            className={`inspect-popup${inspectInfo.cellInfo?.kind === 'player' ? ' inspect-popup-stack' : ''}`}
            style={{ display: 'none' }}
          >
            <span className="inspect-popup-name">{inspectInfo.name}</span>
            <span className="inspect-popup-sub" ref={inspectSubRef} style={{ display: 'none' }} />
          </div>
        )}

        {inspectBuff && (
          <WndInfoBuff
            buff={inspectBuff}
            onClose={() => setInspectBuff(null)}
          />
        )}

        {!myStats.isDowned && (
          <GameHud
            interfaceSize={interfaceSize}
            isDesktop={gameDesktop}
            canvasWidth={viewport.width}
            assetImages={assetImages}
            toolbarItems={toolbarItems}
            equippedItems={equippedItems}
            targetingMode={targeting.targetingMode}
            swappedQuickslots={modals.swappedQuickslots}
            showInventory={modals.showInventory}
            belongings={belongings}
            gold={gold}
            energy={energy}
            strength={myStats.strength}
            myStats={myStats}
            onSearch={handleExamineOrReveal}
            onInventory={() => modals.setShowInventory(v => !v)}
            onQuickBag={modals.handleQuickBag}
            onSwap={modals.handleSwap}
            onSlotClick={(item, idx, rect) => {
              if (item && item.kind === 'holy_tome') {
                modals.openClericCastBar(rect);
              } else if (!item || item.is_placeholder || item.default_action == null) {
                modals.openQuickslotPicker(idx);
              } else {
                handleToolbarClick(item);
              }
            }}
            onSlotDoubleClick={handleToolbarDoubleClick}
            onSlotLongPress={(item, idx) => modals.openQuickslotPicker(idx)}
            onSlotContextMenu={(item, idx) => modals.openQuickslotPicker(idx)}
            onUseAbility={sendUseAbility}
            onTriggerBerserk={() => send({ type: 'TRIGGER_BERSERK' })}
            onTriggerMomentum={() => send({ type: 'TRIGGER_MOMENTUM' })}
            onTriggerSnipersMark={() => send({ type: 'TRIGGER_SNIPERS_MARK' })}
            onPrepStrike={sendPrepStrike}
            onUseComboMove={sendUseComboMove}
            onDuelistFinisher={sendDuelistFinisher}
            onOpenItem={modals.setUseItemTarget}
            onContextMenu={(item, x, y) => modals.setCtxMenu({ item, x, y })}
            onDefaultAction={(item) => executeItemAction(item.id, item.default_action)}
            onCloseInventory={() => modals.setShowInventory(false)}
            onLayout={setInventoryPos}
          />
        )}

        {beaconWindow && (
          <WndWarpBeacon
            depth={beaconWindow.depth}
            onTeleport={() => sendBeaconOption('teleport')}
            onClear={() => sendBeaconOption('clear')}
            onCancel={() => sendBeaconOption(null)}
          />
        )}

        <GameLog
          send={send}
          yourTurn={showYourTurn}
          yourTurnSteps={turnState?.steps_per_turn > 0 ? turnState.steps_left : undefined}
        />
        <ToastOverlay />

        {showBossSlainBanner && bossSlainData && (
          <BossSlainBanner
            badgeImage={bossSlainData.badge_image}
            onDismiss={() => setShowBossSlainBanner(false)}
          />
        )}
        {!showBossSlainBanner && badgeQueue.length > 0 && (
          <BossSlainBanner
            key={badgeQueue[0].key}
            badgeImage={badgeQueue[0].image}
            showFrame={false}
            onDismiss={() => setBadgeQueue((q) => q.slice(1))}
          />
        )}

        <GameModals
          modals={modals}
          itemsById={itemsById}
          toolbarItems={toolbarItems}
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={myStats.strength}
          myStats={myStats}
          depth={depth}
          guidePages={myStats.guidePages || []}
          executeItemAction={executeItemAction}
          assignQuickslot={assignQuickslot}
          sendSelectScrollTarget={sendSelectScrollTarget}
          sendStoneTarget={sendStoneTarget}
          send={send}
          handleToolbarClick={handleToolbarClick}
          onCastSpell={sendCastSpell}
          setTargetingMode={targeting.setTargetingMode}
          onSetQuickSpell={sendSetClericQuickSpell}
        />

        <TalentLayer
          talent={talent}
          myStats={myStats}
          gameState={gameState}
          depth={depth}
          gold={gold}
          showItemBrowser={modals.showItemBrowser}
          setShowItemBrowser={modals.setShowItemBrowser}
          itemCatalog={modals.itemCatalog}
          effects={effects}
          send={send}
        />

        {loreOverlay && (
          <LoreOverlay key={loreOverlay.depth} depth={loreOverlay.depth} body={loreOverlay.body} onContinue={handleLoreDismiss} />
        )}

        <GameOverlay
          gameMenuOpen={modals.gameMenuOpen}
          onCloseMenu={() => modals.setGameMenuOpen(false)}
          onLeaveGame={() => {
            resumingSavedRoomRef.current = false;
            handleLeaveGame();
          }}
          isDowned={myStats.isDowned}
          playerName={myStats.name}
          classType={myStats.classType}
          level={myStats.level}
          depth={depth}
          guidePages={myStats.guidePages || []}
          gold={gold}
          subclass={myStats.subclass}
          armorAbility={myStats.armorAbility}
          talentLevels={myStats.talentLevels}
          talentDefs={talent.talentDefs}
          inventory={inventory}
          selectedClass={selectedClass}
          scoreBreakdown={scoreBreakdown}
          canResurrect={canResurrect}
          hasAnkh={hasAnkh}
          keptItems={keptItems}
          onToggleItem={(itemId) => setKeptItems(prev =>
            prev.includes(itemId) ? prev.filter(id => id !== itemId) : [...prev, itemId].slice(0, 2)
          )}
          victory={victory}
          respawnsUsed={respawnsUsed}
          maxRespawns={maxRespawns}
          lootDropped={lootDropped}
          deathCause={deathCause}
          onResurrect={() => {
            if (hasAnkh && keptItems.length === 2) {
              send({ type: 'ANKH_CHOICE', kept_item_ids: keptItems });
            } else if (hasAnkh) {
              const autoSelect = inventory
                .filter(item => item.kind !== 'ankh' && item.kind !== 'lost_backpack' && !item.is_bag)
                .slice(0, 2)
                .map(i => i.id);
              if (autoSelect.length === 2) {
                send({ type: 'ANKH_CHOICE', kept_item_ids: autoSelect });
              }
            } else {
              send({ type: 'RESURRECT' });
            }
          }}
          onAnkhChoice={(ids) => send({ type: 'ANKH_CHOICE', kept_item_ids: ids })}
          onNewGame={() => {
            removeSavedRoomSession(gameId);
            resumingSavedRoomRef.current = false;
            clearResumeBundle();
            resetForRestart();
            setClaimPlayerId('');
            setSavedHeroes([]);
            setGameState('SELECT');
          }}
          onMenu={() => {
            removeSavedRoomSession(gameId);
            resumingSavedRoomRef.current = false;
            clearResumeBundle();
            resetForRestart();
            setClaimPlayerId('');
            setSavedHeroes([]);
            setGameState('WELCOME');
          }}
          onReplayTutorial={handleReplayTutorial}
        />
      </div>
    </>
  );
}

export default App;
