import AudioManager from '../audio/AudioManager';
import type { GameEvent } from '../types/contract';
import type { HandlerCtx } from './types';
import { WorldManager } from './services/WorldManager';
import { EntityManager } from './services/EntityManager';
import { VisualEffectsManager } from './services/VisualEffectsManager';
import { GameCallbacks } from './services/GameCallbacks';
import { defaultEventDispatcher } from './events/defaultDispatcher';
import type { GameEventContext } from './events/IGameEventHandler';

export function handleEvent(event: GameEvent, ctx: HandlerCtx): void {
  const world = new WorldManager({
    gridRef: ctx.gridRef,
    setGrid: ctx.setGrid,
    visionRef: ctx.visionRef,
    depthRef: ctx.depth !== undefined ? { current: ctx.depth } : undefined,
    blobAreasRef: ctx.blobAreasRef,
    customTilesRef: ctx.customTilesRef,
  });

  const entities = new EntityManager({
    entitiesRef: ctx.entitiesRef,
    dyingMobsRef: ctx.dyingMobsRef,
    myPlayerIdRef: ctx.myPlayerIdRef,
    selectedEnemyIdRef: ctx.selectedEnemyIdRef,
  });

  const effects = new VisualEffectsManager({
    projectilesRef: ctx.projectilesRef,
    mobAnimRef: ctx.mobAnimRef,
    playerAnimRef: ctx.playerAnimRef,
    particlesRef: ctx.particlesRef,
    searchEffectsRef: ctx.searchEffectsRef,
    floatingTextRef: ctx.floatingTextRef,
    warnedTilesRef: ctx.warnedTilesRef,
    rockfallTelegraphRef: ctx.rockfallTelegraphRef,
    screenFlashRef: ctx.screenFlashRef,
    transmuteEffectsRef: ctx.transmuteEffectsRef,
    flareEffectsRef: ctx.flareEffectsRef,
    spellSpriteEffectsRef: ctx.spellSpriteEffectsRef,
    lightningRef: ctx.lightningRef,
    shieldHaloRef: ctx.shieldHaloRef,
    stateEffectsRef: ctx.stateEffectsRef,
    screenShakeRef: ctx.screenShakeRef,
    magicMissileRef: ctx.magicMissileRef,
    beamRef: ctx.beamRef,
    surpriseRef: ctx.surpriseRef,
    flyingItemsRef: ctx.flyingItemsRef,
  });

  const ui = new GameCallbacks({
    onLevelUp: ctx.onLevelUp,
    onSubclassChoiceAvailable: ctx.onSubclassChoiceAvailable,
    onArmorAbilityChoiceAvailable: ctx.onArmorAbilityChoiceAvailable,
    onImbueWandChoiceAvailable: ctx.onImbueWandChoiceAvailable,
    onSealAffixChoiceAvailable: ctx.onSealAffixChoiceAvailable,
    onSealPrompt: ctx.onSealPrompt,
    onMetamorphOpen: ctx.onMetamorphOpen,
    onMetamorphOptions: ctx.onMetamorphOptions,
    onDivineInspiration: ctx.onDivineInspiration,
    onGooFightStarted: ctx.onGooFightStarted,
    onTenguFightStarted: ctx.onTenguFightStarted,
    onChasmPrompt: ctx.onChasmPrompt,
    onDM300FightStarted: ctx.onDM300FightStarted,
    onDwarfKingFightStarted: ctx.onDwarfKingFightStarted,
    onDwarfKingPhase2: ctx.onDwarfKingPhase2,
    onDwarfKingPhase3: ctx.onDwarfKingPhase3,
    onYogFightStarted: ctx.onYogFightStarted,
    onYogFinalPhase: ctx.onYogFinalPhase,
    onShopOpen: ctx.onShopOpen,
    onImpDialogue: ctx.onImpDialogue,
    onRatKingDialogue: ctx.onRatKingDialogue,
    onGhostDialogue: ctx.onGhostDialogue,
    onWandmakerDialogue: ctx.onWandmakerDialogue,
    onBlacksmithDialogue: ctx.onBlacksmithDialogue,
    onBlacksmithMinePrompt: ctx.onBlacksmithMinePrompt,
    onBlacksmithExitPrompt: ctx.onBlacksmithExitPrompt,
    onGhostQuestGiven: ctx.onGhostQuestGiven,
    onGhostQuestProcessed: ctx.onGhostQuestProcessed,
    onGhostQuestComplete: ctx.onGhostQuestComplete,
    onScrollSelectTarget: ctx.onScrollSelectTarget,
    onStoneSelectTarget: ctx.onStoneSelectTarget,
    onDartOptions: ctx.onDartOptions,
    onStoneIntuitionPickItem: ctx.onStoneIntuitionPickItem,
    onStoneIntuitionGuessKind: ctx.onStoneIntuitionGuessKind,
    onStoneAugmentSelect: ctx.onStoneAugmentSelect,
    onStoneAugmentPickItem: ctx.onStoneAugmentPickItem,
    onGhostGearOpen: ctx.onGhostGearOpen,
    onEnchantChoiceAvailable: ctx.onEnchantChoiceAvailable,
    onTrinityUse: ctx.onTrinityUse,
    onTrinitySelect: ctx.onTrinitySelect,
    onBossSlain: ctx.onBossSlain,
    onPlayerDeath: ctx.onPlayerDeath,
    onRunVictory: ctx.onRunVictory,
    onRunEnded: ctx.onRunEnded,
    onAmuletScene: ctx.onAmuletScene,
    onAscendPrompt: ctx.onAscendPrompt,
    onBadgeUnlocked: ctx.onBadgeUnlocked,
    onAlchemyPreviewResult: ctx.onAlchemyPreviewResult,
    onAlchemyBrewed: ctx.onAlchemyBrewed,
    onAlchemyEnergized: ctx.onAlchemyEnergized,
    onTrinketChoice: ctx.onTrinketChoice,
    onToolkitEnergizePrompt: ctx.onToolkitEnergizePrompt,
    onOpenAlchemy: ctx.onOpenAlchemy,
  });

  const eventContext: GameEventContext = {
    myPlayerId: ctx.myPlayerIdRef.current,
    world,
    entities,
    effects,
    ui,
    audio: AudioManager,
  };

  defaultEventDispatcher.dispatch(event, eventContext);
}
