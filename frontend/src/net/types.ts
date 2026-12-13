import type { Dispatch, SetStateAction } from 'react';
import type {
  Player,
  Mob,
  MobState,
  Difficulty,
  GameEvent,
  BlacksmithDialogueEvent,
  BlacksmithMinePromptEvent,
  BlacksmithExitPromptEvent,
  TrinityUseEvent,
  TrinitySelectEvent,
  SerializedItem,
  TrapInfo,
  PlantInfo,
  CustomTileLayer,
  GameMode,
  TurnState,
  AlchemyPreviewResultEvent,
  AlchemyBrewedEvent,
  AlchemyEnergizedEvent,
  TrinketChoiceEvent,
  ToolkitEnergizePromptEvent,
  AmuletState,
  ScoreBreakdown,
  VictoryEvent,
  RunEndedEvent,
  AmuletSceneEvent,
  BadgeUnlockedEvent,
  InitMessage,
} from '../types/contract';

export type { Player, Mob, Difficulty, GameEvent, SerializedItem, TrapInfo, PlantInfo, CustomTileLayer };

export interface ClericSpellState {
  id: string;
  tier: number;
  targeting: string;
  charge_use: number;
  can_cast: boolean;
}

export interface RenderVec {
  x: number;
  y: number;
}

export interface RenderPlayer extends Player {
  /** HeroDisguise: the hero class whose sprite is shown. */
  appearance_class?: string;
  renderPos: RenderVec;
  animStartPos: RenderVec;
  animStartTime: number | null;
  targetPos?: RenderVec;
  moveDuration?: number;
  step_duration_ms?: number;
  last_processed_seq?: number;
  facing: string;
  flipX: boolean;
  deathStart: number | null;
  fadeAlpha?: number;
  fadeStartAlpha?: number;
  fadeTargetAlpha?: number;
  fadeStartTime?: number | null;
  faded?: boolean;
}

export interface RenderMob extends MobState {
  renderPos: RenderVec;
  animStartPos: RenderVec;
  animStartTime: number | null;
  targetPos?: RenderVec;
  moveDuration?: number;
  facing: string;
  flipX?: boolean;
  fadeAlpha?: number;
  fadeStartAlpha?: number;
  fadeTargetAlpha?: number;
  fadeStartTime?: number | null;
  faded?: boolean;
}

export type DyingMob = RenderMob & { deathStart: number };

export interface AnimState {
  attackUntil?: number;
  flashUntil?: number;
  operateUntil?: number;
  readUntil?: number;
  pumpUntil?: number;
  chargeUntil?: number;
  zapUntil?: number;
  prepUntil?: number;
  leapUntil?: number;
  attackKind?: string;
}

export interface Projectile {
  x: number;
  y: number;
  startX: number;
  startY: number;
  targetX: number;
  targetY: number;
  type: string;
  spriteCoords: unknown;
  progress: number;
  rotation: number;
  finished: boolean;
  onComplete?: () => void;
}

export interface MagicMissileState {
  startX: number;
  startY: number;
  endX: number;
  endY: number;
  color?: string | null;
  size?: number;
  duration: number;
  trailCount?: number;
  arcHeight?: number;
  driftY?: number;
  colorEnd?: string;
  rainbow?: boolean;
  startTime: number;
  impactData?: unknown;
  onImpact?: ((impactData?: unknown) => void) | null;
}

export interface RenderTrap extends TrapInfo {
  renderPos?: RenderVec;
  revealStartTime?: number | null;
}

export interface RenderPlant extends PlantInfo {
  renderPos?: RenderVec;
  revealStartTime?: number | null;
}

export interface EntitiesState {
  players: Record<string, RenderPlayer>;
  mobs: Record<string, RenderMob>;
  items: SerializedItem[];
  traps: RenderTrap[];
  plants: RenderPlant[];
}

/** The local flow a bumped entity should trigger when the player walks into it.
 *
 * 'melee-attack' is the only one with local work today (the client predicts the
 * slash before the server ATTACK confirmation). The interaction flows are
 * server-driven — bumping a Shopkeeper/Ghost pushes SHOP_OPEN/dialogue, a
 * chest pushes OPEN_CHEST — so those branches are no-ops by design, kept as
 * explicit slots for future local behaviour. Bumping an alchemy pot opens its
 * UI locally (no server round-trip). */
export type BumpAction =
  | 'melee-attack'
  | 'npc-interact'
  | 'open-chest'
  | 'open-alchemy'
  | 'chasm-jump'
  | 'unlock-door'
  | 'mine-tile'
  | 'face-only'
  | 'none';

/** Everything notable on a bumped tile, tagged with the action its bump should
 * trigger. `item` and `trap` entries are informational: a lone potion or trap
 * on a passable tile still yields a `moved` step. An *owned* ally (mirror
 * image / ghost hero) is never listed — the server pushes the hero through it. */
export type BlockingEntity =
  | { kind: 'wall'; tile?: number; action: 'none' | 'mine-tile' }
  | { kind: 'door'; tile?: number; action: 'unlock-door' }
  | { kind: 'chasm'; tile?: number; action: 'chasm-jump' }
  | { kind: 'alchemy-table'; action: 'open-alchemy' }
  | { kind: 'item'; id?: string; action: 'none' }
  | { kind: 'chest'; id?: string; chestType?: string; opened?: boolean; action: 'open-chest' }
  | { kind: 'mob'; id: string; name?: string; action: 'melee-attack' }
  | { kind: 'merchant'; id: string; name?: string; action: 'npc-interact' }
  | { kind: 'quest-npc'; id: string; name?: string; action: 'npc-interact' }
  | { kind: 'player'; id: string; action: 'face-only' | 'melee-attack' }
  | { kind: 'ally'; id: string; name?: string; action: 'face-only' }
  | { kind: 'trap'; trapType?: string; action: 'none' };

export type MoveResult =
  | { kind: 'moved' }
  | { kind: 'busy' }
  | { kind: 'bumped'; x: number; y: number; blockers: BlockingEntity[] };

export interface VisionState {
  visible: Set<string>;
  discovered: Set<string>;
}

export interface Ref<T> {
  current: T;
}

export interface BossInfo {
  name: string;
  hp: number;
  maxHp: number;
  shield?: number;
  supercharged?: boolean;
  pylonsActivated?: number;
  effects?: import('../types/generated/entities').Effect[];
}

export interface MyStats {
  hp: number;
  maxHp: number;
  name: string;
  isDowned: boolean | undefined;
  isAdmin: boolean;
  isRegen: boolean;
  exp: number;
  level: number;
  maxExp: number;
  effects: Player['active_effects'];
  classType: string;
  avatarClass?: string;
  armorTier: number;
  shield: number;
  strength: number;
  subclass?: string | null;
  armorAbility?: string | null;
  armorCharge?: number;
  armorAbilityCost?: number | null;
  berserkPower?: number;
  invisible?: number;
  prepTurns?: number;
  momentumStacks?: number;
  snipersMarkAction?: string | null;
  comboCount?: number;
  weaponCharge?: number;
  maxWeaponCharges?: number;
  finisherReady?: boolean;
  clericSpells?: ClericSpellState[];
  clericQuickSpell?: string | null;
  talentLevels?: Record<string, number>;
  talentPoints?: Record<string, number>;
  bonusTalentPoints?: Record<string, number>;
  metamorphedTalents?: Record<string, string>;
  talentTree?: string[][];
  pos?: { x: number; y: number } | null;
  keys?: Player['keys'];
  guidePages?: string[];
  respawnsUsed?: number;
  faction?: string;
}

export interface HookProps {
  enabled: boolean;
  gameId: string;
  roomPassword?: string;
  sessionId: string;
  selectedClass: string;
  playerName: string;
  faction?: string;
  claimPlayerId?: string;
  setConnectionStatus?: (status: string) => void;
  onRoomRejected?: (reason: string) => void;
  onInit?: (data: InitMessage) => void;
  socketRef: Ref<WebSocket | null>;
  gridRef: Ref<number[][]>;
  myPlayerIdRef: Ref<string | null>;
  entitiesRef: Ref<EntitiesState>;
  visionRef: Ref<VisionState>;
  openDoorsRef: Ref<Set<string>>;
  projectilesRef: Ref<Projectile[]>;
  customTilesRef: Ref<CustomTileLayer[]>;
  customWallsRef: Ref<CustomTileLayer[]>;
  torchesRef: Ref<[number, number][]>;
  mobAnimRef: Ref<Record<string, AnimState>>;
  dyingMobsRef: Ref<Record<string, DyingMob>>;
  playerAnimRef: Ref<Record<string, AnimState>>;
  particlesRef: Ref<unknown[]>;
  searchEffectsRef: Ref<unknown[]>;
  floatingTextRef: Ref<unknown[]>;
  warnedTilesRef?: Ref<{ tiles: [number, number][]; untilMs: number } | null>;
  rockfallTelegraphRef?: Ref<{ cells: [number, number][]; untilMs: number; durationMs: number } | null>;
  screenFlashRef?: Ref<{ until: number; durationMs?: number; color?: string | number; light?: boolean } | null>;
  transmuteEffectsRef?: Ref<unknown[]>;
  flareEffectsRef?: Ref<unknown[]>;
  spellSpriteEffectsRef?: Ref<unknown[]>;
  lightningRef?: Ref<unknown[]>;
  shieldHaloRef?: Ref<unknown[]>;
  stateEffectsRef?: Ref<unknown[]>;
  screenShakeRef?: Ref<{ intensity: number; until: number } | null>;
  magicMissileRef?: Ref<MagicMissileState[]>;
  beamRef?: Ref<unknown[]>;
  blobAreasRef?: Ref<Record<string, { type: string; cells: Map<string, number> }>>;
  wasDownedRef: Ref<boolean | undefined>;
  surpriseRef?: Ref<unknown[]>;
  flyingItemsRef?: Ref<unknown[]>;
  selectedEnemyIdRef?: Ref<string | null>;
  floorFadeRef?: Ref<unknown>;
  onLoreNeeded?: (depth: number, finishTransition: () => void) => void;
  cameraLerpRef?: Ref<{ x: number; y: number }>;
  isCameraDetachedRef?: Ref<boolean>;
  setGrid: Dispatch<SetStateAction<number[][]>>;
  setDepth: (depth: number) => void;
  setBranch?: (branch: number) => void;
  setRegion?: (region: string | null) => void;
  setBranchExitPos?: (pos: [number, number] | null) => void;
  setBranchEntrancePos?: (pos: [number, number] | null) => void;
  branchRef?: Ref<number>;
  regionRef?: Ref<string | null>;
  branchExitPosRef?: Ref<[number, number] | null>;
  branchEntrancePosRef?: Ref<[number, number] | null>;
  setGameMode?: (mode: GameMode) => void;
  setTurnState?: Dispatch<SetStateAction<TurnState | null>>;
  setMyPlayerId: (id: string) => void;
  setInventory: Dispatch<SetStateAction<Player['inventory']>>;
  setEquippedItems: Dispatch<SetStateAction<{ weapon: Player['equipped_weapon']; wearable: Player['equipped_wearable'] }>>;
  setMyStats: Dispatch<SetStateAction<MyStats>>;
  setDifficulty: (difficulty: Difficulty) => void;
  setBossInfo?: Dispatch<SetStateAction<BossInfo | null>>;
  setGold?: (gold: number) => void;
  setEnergy?: (energy: number) => void;
  setAmuletState?: (amuletState: AmuletState) => void;
  setBossLurking?: (bossLurking: boolean) => void;
  setExitPos?: (pos: [number, number] | null) => void;
  setEntrancePos?: (pos: [number, number] | null) => void;
  setBelongings?: Dispatch<SetStateAction<Player['belongings'] | null>>;
  setQuickslot?: Dispatch<SetStateAction<Player['quickslot'] | null>>;
  onLevelUp?: (data: { level: number; tier_unlocked?: number | null; talent_points?: Record<string, number>; can_choose_subclass: boolean; can_choose_armor_ability: boolean }) => void;
  onSubclassChoiceAvailable?: (data: { options: string[] }) => void;
  onArmorAbilityChoiceAvailable?: (data: { options: string[] }) => void;
  onImbueWandChoiceAvailable?: (data: { staff_id: string; candidates: string[] }) => void;
  onSealAffixChoiceAvailable?: (data: { seal_id: string; candidates: string[] }) => void;
  onSealPrompt?: (data: { prompt: string; armor_glyph: string; seal_glyph: string }) => void;
  onMetamorphOpen?: (data: { by_id: boolean; choices: string[][] }) => void;
  onMetamorphOptions?: (data: { old_talent: string; tier: number; options: string[] }) => void;
  onDivineInspiration?: (data: { item: string; by_id: boolean; enabled: number[] }) => void;
  onGooFightStarted?: (data: { mob: string }) => void;
  onTenguFightStarted?: (data: { mob: string }) => void;
  onTenguJoinPrompt?: (data: { initiator_id: string; initiator_name: string }) => void;
  onTenguPartyStatus?: (data: { initiator_id: string; pending_names: string[]; declined_names: string[]; approved_names: string[]; can_decide: boolean }) => void;
  onTenguPromptClose?: () => void;
  onDwarfKingJoinPrompt?: (data: { initiator_id: string; initiator_name: string }) => void;
  onDwarfKingPartyStatus?: (data: { initiator_id: string; pending_names: string[]; declined_names: string[]; approved_names: string[]; can_decide: boolean }) => void;
  onDwarfKingPromptClose?: () => void;
  onChasmPrompt?: (data: { x: number; y: number }) => void;
  onDM300FightStarted?: (data: { mob: string }) => void;
  onDwarfKingFightStarted?: (data: { mob: string }) => void;
  onDwarfKingPhase2?: (data: { mob: string }) => void;
  onDwarfKingPhase3?: (data: { mob: string }) => void;
  onYogFightStarted?: (data: { mob: string }) => void;
  onYogFinalPhase?: (data: { mob: string }) => void;
  onShopOpen?: (data: { npc: string; stock: SerializedItem[]; gold: number }) => void;
  onImpDialogue?: (data: { npc: string; text: string; can_claim: boolean; tokens?: number | null }) => void;
  onRatKingDialogue?: (data: { npc: string }) => void;
  onGhostQuestGiven?: () => void;
  onGhostQuestProcessed?: () => void;
  onGhostQuestComplete?: () => void;
  onGhostDialogue?: (data: { npc: string; text: string; can_claim: boolean; weapon?: SerializedItem | null; armor?: SerializedItem | null }) => void;
  onWandmakerDialogue?: (data: { npc: string; text: string; can_claim: boolean; wand1?: SerializedItem | null; wand2?: SerializedItem | null }) => void;
  onBlacksmithDialogue?: (data: BlacksmithDialogueEvent['data']) => void;
  onBlacksmithMinePrompt?: (data: BlacksmithMinePromptEvent['data']) => void;
  onBlacksmithExitPrompt?: (data: BlacksmithExitPromptEvent['data']) => void;
  onScrollSelectTarget?: (data: { player: string; scroll_id: string; scroll_kind: string; candidates: string[] }) => void;
  onStoneSelectTarget?: (data: { player: string; stone_id: string; stone_kind: string; candidates: string[] }) => void;
  onDartOptions?: (data: { player: string; mode: 'tip' | 'clean'; dart_id: string; seed_id?: string; result_name: string; result_locale_key?: string | null; result_desc?: string; dart_quantity: number; max_to_tip?: number; max_seeds?: number; single_darts?: number; can_tip_all?: boolean }) => void;
  onStoneIntuitionPickItem?: (data: { player: string; stone_id: string; candidates: string[] }) => void;
  onStoneIntuitionGuessKind?: (data: { player: string; stone_id: string; item_id: string; possible_kinds: string[] }) => void;
  onStoneAugmentSelect?: (data: { player: string; stone_id: string; candidates: string[] }) => void;
  onStoneAugmentPickItem?: (data: { player: string; stone_id: string; candidates: string[] }) => void;
  onEnchantChoiceAvailable?: (data: { scroll_id: string; target_id: string; is_weapon: boolean; options: string[] }) => void;
  onTrinityUse?: (data: TrinityUseEvent['data']) => void;
  onTrinitySelect?: (data: TrinitySelectEvent['data']) => void;
  onGhostGearOpen?: (data: {
    player: string; rose_id: string; ghost_id: string;
    ghost_hp: number; ghost_max_hp: number;
    weapon?: Record<string, unknown> | null; armor?: Record<string, unknown> | null;
  }) => void;
  onBossSlain?: (data: { mob: string; depth: number; badge_image: number }) => void;
  onPlayerDeath?: (data: { score_breakdown?: ScoreBreakdown; can_resurrect?: boolean; has_ankh?: boolean; respawns_used?: number; max_respawns?: number; loot_dropped?: boolean; death_cause?: string }) => void;
  onRunVictory?: (data: VictoryEvent['data']) => void;
  onRunEnded?: (data: RunEndedEvent['data']) => void;
  onAmuletScene?: (data: AmuletSceneEvent['data']) => void;
  onAscendPrompt?: () => void;
  onBadgeUnlocked?: (data: BadgeUnlockedEvent['data']) => void;
  onAlchemyPreviewResult?: (data: AlchemyPreviewResultEvent['data']) => void;
  onAlchemyBrewed?: (data: AlchemyBrewedEvent['data']) => void;
  onAlchemyEnergized?: (data: AlchemyEnergizedEvent['data']) => void;
  onTrinketChoice?: (data: TrinketChoiceEvent['data']) => void;
  onToolkitEnergizePrompt?: (data: ToolkitEnergizePromptEvent['data']) => void;
  onOpenAlchemy?: () => void;
}

export type HandlerCtx = Pick<
  HookProps,
  | 'myPlayerIdRef'
  | 'gridRef'
  | 'setGrid'
  | 'entitiesRef'
  | 'visionRef'
  | 'projectilesRef'
  | 'mobAnimRef'
  | 'dyingMobsRef'
  | 'playerAnimRef'
  | 'particlesRef'
  | 'searchEffectsRef'
  | 'floatingTextRef'
  | 'warnedTilesRef'
  | 'rockfallTelegraphRef'
  | 'screenFlashRef'
  | 'transmuteEffectsRef'
  | 'flareEffectsRef'
  | 'spellSpriteEffectsRef'
  | 'lightningRef'
  | 'shieldHaloRef'
  | 'stateEffectsRef'
  | 'magicMissileRef'
  | 'surpriseRef'
  | 'flyingItemsRef'
  | 'selectedEnemyIdRef'
  | 'screenShakeRef'
  | 'beamRef'
  | 'blobAreasRef'
> & {
  customTilesRef?: HookProps['customTilesRef'];
  onLevelUp?: HookProps['onLevelUp'];
  onSubclassChoiceAvailable?: HookProps['onSubclassChoiceAvailable'];
  onArmorAbilityChoiceAvailable?: HookProps['onArmorAbilityChoiceAvailable'];
  onImbueWandChoiceAvailable?: HookProps['onImbueWandChoiceAvailable'];
  onSealAffixChoiceAvailable?: HookProps['onSealAffixChoiceAvailable'];
  onSealPrompt?: HookProps['onSealPrompt'];
  onMetamorphOpen?: HookProps['onMetamorphOpen'];
  onMetamorphOptions?: HookProps['onMetamorphOptions'];
  onDivineInspiration?: HookProps['onDivineInspiration'];
  onGooFightStarted?: HookProps['onGooFightStarted'];
  onTenguFightStarted?: HookProps['onTenguFightStarted'];
  onTenguJoinPrompt?: HookProps['onTenguJoinPrompt'];
  onTenguPartyStatus?: HookProps['onTenguPartyStatus'];
  onTenguPromptClose?: HookProps['onTenguPromptClose'];
  onDwarfKingJoinPrompt?: HookProps['onDwarfKingJoinPrompt'];
  onDwarfKingPartyStatus?: HookProps['onDwarfKingPartyStatus'];
  onDwarfKingPromptClose?: HookProps['onDwarfKingPromptClose'];
  onChasmPrompt?: HookProps['onChasmPrompt'];
  onDM300FightStarted?: HookProps['onDM300FightStarted'];
  onDwarfKingFightStarted?: HookProps['onDwarfKingFightStarted'];
  onDwarfKingPhase2?: HookProps['onDwarfKingPhase2'];
  onDwarfKingPhase3?: HookProps['onDwarfKingPhase3'];
  onYogFightStarted?: HookProps['onYogFightStarted'];
  onYogFinalPhase?: HookProps['onYogFinalPhase'];
  onShopOpen?: HookProps['onShopOpen'];
  onImpDialogue?: HookProps['onImpDialogue'];
  onRatKingDialogue?: HookProps['onRatKingDialogue'];
  onGhostDialogue?: HookProps['onGhostDialogue'];
  onWandmakerDialogue?: HookProps['onWandmakerDialogue'];
  onBlacksmithDialogue?: HookProps['onBlacksmithDialogue'];
  onBlacksmithMinePrompt?: HookProps['onBlacksmithMinePrompt'];
  onBlacksmithExitPrompt?: HookProps['onBlacksmithExitPrompt'];
  onGhostQuestGiven?: HookProps['onGhostQuestGiven'];
  onGhostQuestProcessed?: HookProps['onGhostQuestProcessed'];
  onGhostQuestComplete?: HookProps['onGhostQuestComplete'];
  onScrollSelectTarget?: HookProps['onScrollSelectTarget'];
  onStoneSelectTarget?: HookProps['onStoneSelectTarget'];
  onDartOptions?: HookProps['onDartOptions'];
  onStoneIntuitionPickItem?: HookProps['onStoneIntuitionPickItem'];
  onStoneIntuitionGuessKind?: HookProps['onStoneIntuitionGuessKind'];
  onStoneAugmentSelect?: HookProps['onStoneAugmentSelect'];
  onStoneAugmentPickItem?: HookProps['onStoneAugmentPickItem'];
  onGhostGearOpen?: HookProps['onGhostGearOpen'];
  onEnchantChoiceAvailable?: HookProps['onEnchantChoiceAvailable'];
  onTrinityUse?: HookProps['onTrinityUse'];
  onTrinitySelect?: HookProps['onTrinitySelect'];
  onBossSlain?: HookProps['onBossSlain'];
  onPlayerDeath?: HookProps['onPlayerDeath'];
  onRunVictory?: HookProps['onRunVictory'];
  onRunEnded?: HookProps['onRunEnded'];
  onAmuletScene?: HookProps['onAmuletScene'];
  onAscendPrompt?: HookProps['onAscendPrompt'];
  onBadgeUnlocked?: HookProps['onBadgeUnlocked'];
  onAlchemyPreviewResult?: HookProps['onAlchemyPreviewResult'];
  onAlchemyBrewed?: HookProps['onAlchemyBrewed'];
  onAlchemyEnergized?: HookProps['onAlchemyEnergized'];
  onTrinketChoice?: HookProps['onTrinketChoice'];
  onToolkitEnergizePrompt?: HookProps['onToolkitEnergizePrompt'];
  onOpenAlchemy?: HookProps['onOpenAlchemy'];
  depth?: number;
};

export type SyncCtx = Pick<
  HookProps,
  | 'myPlayerIdRef'
  | 'gridRef'
  | 'entitiesRef'
  | 'visionRef'
  | 'openDoorsRef'
  | 'dyingMobsRef'
  | 'wasDownedRef'
  | 'setInventory'
  | 'setEquippedItems'
  | 'setMyStats'
  | 'setBossInfo'
  | 'setBelongings'
  | 'setQuickslot'
  | 'setGold'
  | 'setEnergy'
  | 'setGameMode'
  | 'setTurnState'
  | 'setAmuletState'
  | 'setBossLurking'
>;
