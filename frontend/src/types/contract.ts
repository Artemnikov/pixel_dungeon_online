/**
 * Client <-> server WebSocket contract.
 *
 * The entity shapes (Player, Mob, every item variant) are auto-generated from the
 * backend Pydantic models into ./generated/entities.ts -- regenerate with
 * `npm run gen:types` whenever those models change.
 *
 * This file hand-writes the parts that are NOT Pydantic models: the message
 * envelopes (INIT / STATE_UPDATE), the per-tick event payloads, and the outgoing
 * client messages. Those are assembled as plain dicts in backend/app/main.py,
 * engine/game/*.py and engine/game/serialization.py, so they have no schema to
 * generate from and must be kept in sync by hand.
 */
import type {
  Player,
  Mob,
  Effect,
  MeleeWeapon,
  Dagger,
  Bow,
  Staff,
  MissileWeapon,
  Armor,
  Ring,
  Artifact,
  Wand,
  HealthPotion,
  RevivingPotion,
  FuryPotion,
  Potion,
  Scroll,
  WornShortsword,
  BrokenSeal,
  ScrollOfRage,
  ScrollOfMetamorphosis,
  Gold,
  Food,
  MysteryMeat,
  Key,
  TenguMask,
  KingsCrown,
  Seed,
  Stone,
  Boomerang,
  ThrowingKnife,
  Throwable,
  VelvetPouch,
  ScrollHolder,
  MagicalHolster,
  PotionBandolier,
  Bag,
} from './generated/entities';

export type { Player, Mob } from './generated/entities';

/** A mob in a state frame: the model plus its BuffIndicator icons
 * (serialization.py `_serialize_mob`). */
export type MobState = Mob & { effects?: Effect[] };

/** A grid cell coordinate pair `[x, y]` as sent in `visible_tiles` / `open_doors`. */
export type Vec2 = [number, number];

// --- items -----------------------------------------------------------------

/** The `AnyItem` discriminated union (on `kind`), mirroring base.py's AnyItem. */
export type GeneratedItem =
  | MeleeWeapon
  | Dagger
  | WornShortsword
  | Bow
  | Staff
  | MissileWeapon
  | Armor
  | Ring
  | Artifact
  | BrokenSeal
  | Wand
  | HealthPotion
  | RevivingPotion
  | FuryPotion
  | Potion
  | Scroll
  | ScrollOfRage
  | ScrollOfMetamorphosis
  | Gold
  | Food
  | MysteryMeat
  | Key
  | TenguMask
  | KingsCrown
  | Seed
  | Stone
  | Boomerang
  | ThrowingKnife
  | Throwable
  | VelvetPouch
  | ScrollHolder
  | MagicalHolster
  | PotionBandolier
  | Bag;

/**
 * Fields the server attaches during serialization (serialization.py) that are not
 * on the Pydantic item models: the per-player action menu, and the per-run
 * colour/rune sprite for potions/scrolls.
 */
export interface SerializationExtras {
  actions: string[];
  default_action: string | null;
  description: string;
  /** Sprite cell for a potion/scroll's per-run appearance; only on those kinds. */
  appearance?: { col: number; row: number };
  /** Alchemical energy this item converts to at a pot (energy.py). */
  energy_value?: number;
  /** Energy granted by converting exactly one unit (flat-valued items differ from energy_value/quantity). */
  energy_value_one?: number;
  /** Buffed upgrade level (SPD buffedVisiblyUpgraded); differs from `level` only for temporary modifiers e.g. an imbued staff. */
  buffed_level?: number;
  /** True for a short window after a genuine chest-open/monster-death drop (not FOV reveal); gates the client drop-bounce animation. */
  just_dropped: boolean;
}

/** An item as it actually arrives over the wire (model + serialization extras). */
export type SerializedItem = GeneratedItem & SerializationExtras;

// --- shared small shapes ---------------------------------------------------

export type Difficulty = 'normal' | 'easy' | 'hard';

export type Direction =
  | 'UP'
  | 'DOWN'
  | 'LEFT'
  | 'RIGHT'
  | 'UP_LEFT'
  | 'UP_RIGHT'
  | 'DOWN_LEFT'
  | 'DOWN_RIGHT';

export interface TrapInfo {
  x: number;
  y: number;
  trap_type: string;
}

export interface PlantInfo {
  x: number;
  y: number;
  plant_type: string;
}

/** A single tile mutation in a MAP_PATCH event. */
export interface TilePatch {
  x: number;
  y: number;
  tile: number;
  fx?: 'rock' | 'blast';
}

export interface CustomTilePatch {
  texture: string;
  layer_y: number;
  row: number;
  col: number;
  tile: number;
}

// --- server -> client: events ----------------------------------------------
// Payloads mirror the add_event(...) call sites across engine/game/*.py and
// engine/entities/item_actions.py.

export interface AttackEvent {
  type: 'ATTACK';
  data: {
    source: string;
    target: string;
    damage: number;
    surprise: boolean;
    crit: boolean;
    grim_proc: boolean;
    next_attack_in_ms?: number;
    /** A Yog fist ranged zap (not a melee swing): no attack hop. */
    fist_zap?: boolean;
  };
}

export interface MissEvent {
  type: 'MISS';
  data: { source: string; target: string; defense_verb: string };
}

export interface DamageEvent {
  type: 'DAMAGE';
  data: {
    target: string;
    amount: number;
    crit?: boolean;
    grim_proc?: boolean;
    bleed?: boolean;
    projectile?: string;
    splash_count?: number;
    source_x?: number;
    source_y?: number;
    beam_type?: string;
    /** "ascension": damage from the amulet's curse. */
    source?: string;
  };
}

export interface SpellSpriteEvent {
  type: 'SPELL_SPRITE';
  data: {
    index: number;
    x: number;
    y: number;
  };
}

export interface DeathEvent {
  type: 'DEATH';
  data: {
    target: string;
    score_breakdown?: ScoreBreakdown;
    can_resurrect?: boolean;
    has_ankh?: boolean;
    loot_dropped?: boolean;
    respawns_used?: number;
    max_respawns?: number;
    /** SPD Hero.Doom cause flavour: "fall" -> "You fell to death..." */
    death_cause?: string;
  };
}

export interface SpawnEvent {
  type: 'SPAWN';
  data: {
    target: string;
    floor_id: number;
    is_resurrect?: boolean;
    hp?: number;
    respawns_used?: number;
    max_respawns?: number;
  };
}

export interface EquipCursedEvent {
  type: 'EQUIP_CURSED';
  data: {
    player_id: string;
    x: number;
    y: number;
  };
}

export interface PushEvent {
  type: 'PUSH';
  data: { target: string; x: number; y: number };
}

export interface SummonEvent {
  type: 'SUMMON';
  data: { id: string; x: number; y: number; name: string };
}

export interface MoveEvent {
  type: 'MOVE';
  data: { entity: string; x: number; y: number };
}

export interface MoveResultEvent {
  type: 'MOVE_RESULT';
  data: { entity: string; seq?: number; x: number; y: number; ok: boolean };
}

export interface RangedAttackEvent {
  type: 'RANGED_ATTACK';
  data: {
    source: string;
    x: number;
    y: number;
    target_x: number;
    target_y: number;
    projectile: string;
    crit: boolean;
    grim_proc: boolean;
    beam_type?: string;
    target_hp_ratio?: number;
    sound?: string;
    is_wand?: boolean;
    is_bow?: boolean;
    /** Serialized thrown item, present for thrown inventory items (not wands). */
    item?: SerializedItem;
    next_attack_in_ms?: number;
  };
}

export interface PlaySoundEvent {
  type: 'PLAY_SOUND';
  data: { sound: string; rate?: number; x?: number; y?: number };
}

/** Request one hero sprite play an animation / glow (e.g. cleric spell casts
 *  emitting SPD's hero.sprite.operate + Enchanting glow). */
export interface PlayAnimationEvent {
  type: 'PLAY_ANIMATION';
  data: {
    player: string;
    /** Hero sprite animation state name: 'operate', 'read', ... */
    animation: string;
    /** Optional VFX glow over the hero cell (e.g. 'golden'). */
    glow?: string;
    /** Spell id that produced the animation. */
    spell?: string;
    x?: number;
    y?: number;
  };
}

export interface ShockingProcEvent {
  type: 'SHOCKING_PROC';
  data: {
    source: string;
    defender: string;
    defender_x: number;
    defender_y: number;
    chain_targets: Array<{ id: string; x: number; y: number }>;
  };
}

export interface SearchEvent {
  type: 'SEARCH';
  data: {
    player: string;
    x: number;
    y: number;
    cells: Vec2[];
    revealed_tiles: number;
  };
}

export interface HealEvent {
  type: 'HEAL';
  data: { target: string; amount: number; x: number; y: number };
}

export interface TrapTriggeredEvent {
  type: 'TRAP_TRIGGERED';
  data: { player: string; trap: string; damage: number; x?: number; y?: number };
}

export interface PlantTriggeredEvent {
  type: 'PLANT_TRIGGERED';
  data: { plant: string; x: number; y: number; player?: string };
}

/** Single lightning arc from source cell to target cell. */
export interface LightningArcEvent {
  type: 'LIGHTNING_ARC';
  data: { source_x: number; source_y: number; target_x: number; target_y: number };
}

/** DM-300 stepped on an inactive trap and gained a barrier. */
export interface DM300TrapStepEvent {
  type: 'DM300_TRAP_STEP';
  data: { mob: string; x: number; y: number; shield?: number; warn?: boolean };
}

export interface DrinkEvent {
  type: 'DRINK';
  data: { player: string; type: string };
}

export interface ReadEvent {
  type: 'READ';
  data: {
    player: string;
    item: string;
    sound?: string;
    visual?: string;
    shadow_particles?: boolean;
    beckoned_ids?: string[];
    affected_mobs?: Array<{ x: number; y: number }>;
    old_kind?: string;
    new_kind?: string;
    discover_positions?: Array<{ x: number; y: number }>;
  };
}

export interface EatEvent {
  type: 'EAT';
  data: { player: string; item: string };
}

export interface ElementalBlastEvent {
  type: 'ELEMENTAL_BLAST';
  data: { player: string; x: number; y: number; projectile: string; rays: Array<[number, number]> };
}

export interface EnergyBurstEvent {
  type: 'ENERGY_BURST';
  data: { player: string };
}

export interface TeleportEvent {
  type: 'TELEPORT';
  /** `player` for heroes; `mob` for a teleporting mob (ScrollOfTeleportation.appear). */
  data: { player?: string; mob?: string; from_x: number; from_y: number; x: number; y: number };
}

export interface ChainsPullEvent {
  type: 'CHAINS_PULL';
  data: { player: string; target: string; from_x: number; from_y: number; to_x: number; to_y: number };
}

export interface GuardChainPullEvent {
  type: 'GUARD_CHAIN_PULL';
  data: { mob: string; target: string; from_x: number; from_y: number; to_x: number; to_y: number };
}

export interface MirrorImageEvent {
  type: 'MIRROR_IMAGE';
  data: { player: string; clones: { id: string; x: number; y: number }[] };
}

export interface MessageEvent {
  type: 'MESSAGE';
  /** `key` is an i18n key; `text` is the English fallback. */
  data: { text: string; color?: string; key?: string };
}

/** A player chat message. `channel` is 'global' (all floors) or 'direct'
 *  (same floor + line of sight to the speaker). */
export interface ChatEvent {
  type: 'CHAT';
  data: { player: string; name: string; channel: 'global' | 'direct'; text: string };
}

export interface ToastEvent {
  type: 'TOAST';
  data: { text: string };
}

export interface MapPatchEvent {
  type: 'MAP_PATCH';
  data: { tiles: TilePatch[]; custom_tiles?: CustomTilePatch[] };
}

export interface ChasmPromptEvent {
  type: 'CHASM_PROMPT';
  data: { x: number; y: number };
}

export interface TenguJoinPromptEvent {
  type: 'TENGU_JOIN_PROMPT';
  data: { initiator_id: string; initiator_name: string };
}

export interface TenguPartyStatusEvent {
  type: 'TENGU_PARTY_STATUS';
  data: {
    initiator_id: string;
    pending_names: string[];
    declined_names: string[];
    approved_names: string[];
    can_decide: boolean;
  };
}

export interface TenguPromptCloseEvent {
  type: 'TENGU_PROMPT_CLOSE';
  data: Record<string, never>;
}

export interface DwarfKingJoinPromptEvent {
  type: 'DWARF_KING_JOIN_PROMPT';
  data: { initiator_id: string; initiator_name: string };
}

export interface DwarfKingPartyStatusEvent {
  type: 'DWARF_KING_PARTY_STATUS';
  data: {
    initiator_id: string;
    pending_names: string[];
    declined_names: string[];
    approved_names: string[];
    can_decide: boolean;
  };
}

export interface DwarfKingPromptCloseEvent {
  type: 'DWARF_KING_PROMPT_CLOSE';
  data: Record<string, never>;
}

/** SPD Chasm.heroFall: the hero starts falling to the next floor. Drives the
 *  fade + camera snap + FALLING sound on the client. */
export interface ChasmFallEvent {
  type: 'CHASM_FALL';
  data: {
    player: string;
    first_visit: boolean;
    /** ElixirOfFeatherFall active — skip damage/shake, show feather VFX. */
    feather: boolean;
    fall_into_pit: boolean;
  };
}

/** Server-driven camera shake (SPD PixelScene.shake). */
export interface ScreenShakeEvent {
  type: 'SCREEN_SHAKE';
  data: { intensity: number; duration_ms: number };
}

/** SPD Chasm.mobFall: a mob falls into a chasm and dies. Client plays the
 *  shrink/fall animation + FALLING sound. */
export interface MobChasmFallEvent {
  type: 'MOB_CHASM_FALL';
  data: { mob: string; x: number; y: number };
}

export interface PickupEvent {
  type: 'PICKUP';
  data: { player: string; item: string; x: number; y: number; item_type: string; item_kind?: string };
}

export interface DropEvent {
  type: 'DROP';
  data: { player: string; item: string; item_name: string; item_kind?: string; item_type?: string };
}

/** Gold dropped on ground by mob death — triggers coin particles. */
export interface GoldDropEvent {
  type: 'GOLD_DROP';
  data: { x: number; y: number };
}

/** Waterskin auto-collects a Dewdrop underfoot (mirrors Waterskin.collect()). */
export interface CollectDewEvent {
  type: 'COLLECT_DEW';
  data: { player: string; item: string };
}

/** Gold pile picked up — added directly to the gold counter, not the inventory. */
export interface PickupGoldEvent {
  type: 'PICKUP_GOLD';
  data: { player: string; amount: number };
}

/** Key picked up — added directly to the per-floor key counter, not the inventory. */
export interface PickupKeyEvent {
  type: 'PICKUP_KEY';
  data: { player: string; key_id: string; name: string };
}

/** Player interacted with a Shopkeeper NPC — opens the shop window. */
export interface ShopOpenEvent {
  type: 'SHOP_OPEN';
  data: { player: string; npc: string; stock: SerializedItem[]; gold: number };
}

/** Player bought an item from a Shopkeeper. */
export interface ShopBuyEvent {
  type: 'SHOP_BUY';
  data: { player: string; item: string; price: number };
}

/** Player sold an item to a Shopkeeper. */
export interface ShopSellEvent {
  type: 'SHOP_SELL';
  data: { player: string; item: string; price: number };
}

/** Imp NPC dialogue (quest offer / reminder / reward-ready). */
export interface ImpDialogueEvent {
  type: 'IMP_DIALOGUE';
  data: { player: string; npc: string; text: string; can_claim: boolean; tokens?: number | null };
}

/** Hero arrived at an alchemy pot after a far tap; opens the alchemy window. */
export interface OpenAlchemyEvent {
  type: 'OPEN_ALCHEMY';
  data: { player: string };
}

/** Rat King offers Ratmogrify for the Dwarf King's crown (SPD RatKing WndOptions). */
export interface RatKingDialogueEvent {
  type: 'RAT_KING_DIALOGUE';
  data: { player: string; npc: string };
}

/** A mob notices something (SPD Mob.notice → EmoIcon.Alert). */
export interface MobNoticeEvent {
  type: 'MOB_NOTICE';
  data: { mob: string };
}

/** Ratlomacy befriended a ratmogrified enemy (heart particles). */
export interface RatlomacyEvent {
  type: 'RATLOMACY';
  data: { mob: string; x: number; y: number };
}

/** Player claimed the Imp's quest reward; the Imp despawns. */
export interface ImpRewardEvent {
  type: 'IMP_REWARD';
  data: { player: string; npc: string; item: string };
}

/** Ghost NPC dialogue (quest offer / reminder / reward-ready). */
export interface GhostDialogueEvent {
  type: 'GHOST_DIALOGUE';
  data: {
    player: string; npc: string; text: string; can_claim: boolean;
    weapon?: SerializedItem | null; armor?: SerializedItem | null;
  };
}

/** Player claimed the Ghost's quest reward (weapon or armor); the Ghost despawns. */
export interface GhostRewardEvent {
  type: 'GHOST_REWARD';
  data: { player: string; npc: string; item: string };
}

/** Ghost quest boss died -- floor-wide cue to stop the sewers_tense music
 * and resume the ambient track (fires well before the reward is claimed). */
export interface GhostQuestProcessedEvent {
  type: 'GHOST_QUEST_PROCESSED';
  data: Record<string, never>;
}

/** Wandmaker NPC dialogue (quest offer / reminder / reward-ready). */
export interface WandmakerDialogueEvent {
  type: 'WANDMAKER_DIALOGUE';
  data: {
    player: string; npc: string; text: string; can_claim: boolean;
    wand1?: SerializedItem | null; wand2?: SerializedItem | null;
  };
}

/** Player claimed one of the Wandmaker's two reward wands (Wandmaker persists). */
export interface WandmakerRewardEvent {
  type: 'WANDMAKER_REWARD';
  data: { player: string; npc: string; item: string };
}

export interface BlacksmithDialogueEvent {
  type: 'BLACKSMITH_DIALOGUE';
  data: {
    player: string;
    npc: string;
    phase: 'intro' | 'active' | 'smith' | 'services' | 'done';
    quest_type?: number;
    text?: string;
    favor?: number;
    can_enter_mine?: boolean | null;
    pickaxe_cost?: number | null;
    pickaxe_available?: boolean | null;
    free_pickaxe?: boolean | null;
    reforge_cost?: number | null;
    harden_cost?: number | null;
    upgrade_cost?: number | null;
    smith_cost?: number | null;
    can_smith?: boolean | null;
    smith_rewards?: SerializedItem[] | null;
  };
}

export interface BlacksmithMinePromptEvent {
  type: 'BLACKSMITH_MINE_PROMPT';
  data: {
    player: string;
    npc?: string | null;
    quest_type: number;
    text: string;
  };
}

export interface BlacksmithExitPromptEvent {
  type: 'BLACKSMITH_EXIT_PROMPT';
  data: {
    player: string;
    dark_gold: number;
    boss_beaten: boolean;
    quest_type: number;
    text: string;
  };
}

export interface BlacksmithResultEvent {
  type: 'BLACKSMITH_RESULT';
  data: {
    player: string;
    action: string;
    favor: number;
    npc?: string | null;
    dark_gold?: number | null;
    boss_beaten?: boolean | null;
    free_pickaxe?: boolean | null;
    item?: string | null;
    item_name?: string | null;
    consumed?: string | null;
    level?: number | null;
    cost?: number | null;
    choice_index?: number | null;
    gold?: number | null;
  };
}

export interface GhostSummonEvent {
  type: 'GHOST_SUMMON';
  data: { player: string; ghost_id: string; x: number; y: number };
}

export interface GhostDirectEvent {
  type: 'GHOST_DIRECT';
  data: { player: string; ghost_id: string; x: number; y: number };
}

export interface GhostGearOpenEvent {
  type: 'GHOST_GEAR_OPEN';
  data: {
    player: string; rose_id: string; ghost_id: string;
    ghost_hp: number; ghost_max_hp: number;
    weapon?: Record<string, unknown> | null;
    armor?: Record<string, unknown> | null;
  };
}

export interface StairsDownEvent {
  type: 'STAIRS_DOWN';
  data: { player: string; first_visit: boolean };
}

export interface StairsUpEvent {
  type: 'STAIRS_UP';
  data: { player: string };
}

export interface ReviveEvent {
  type: 'REVIVE';
  data: { target: string; source: string };
}

export interface UnlockEvent {
  type: 'UNLOCK';
  data: { player: string; x: number; y: number };
}

export interface LockedEvent {
  type: 'LOCKED';
  data: { player: string; x: number; y: number };
}

export interface OpenChestEvent {
  type: 'OPEN_CHEST';
  data: { player: string; x: number; y: number; chest_type: string };
}

export interface CrystalChestShatterEvent {
  type: 'CRYSTAL_CHEST_SHATTER';
  data: { x: number; y: number };
}

export interface SpawnMobEvent {
  type: 'SPAWN_MOB';
  data: { mob: Record<string, unknown> };
}

export interface LevelUpEvent {
  type: 'LEVEL_UP';
  data: {
    player: string;
    level: number;
    tier_unlocked?: number | null;
    talent_points?: Record<string, number>;
    can_choose_subclass: boolean;
    can_choose_armor_ability: boolean;
  };
}

export interface SubclassChoiceAvailableEvent {
  type: 'SUBCLASS_CHOICE_AVAILABLE';
  data: { player: string; options: string[] };
}

export interface ArmorAbilityChoiceAvailableEvent {
  type: 'ARMOR_ABILITY_CHOICE_AVAILABLE';
  data: { player: string; options: string[] };
}

export interface TrinityEffectOption {
  id: string;
  name: string;
  use: { key: string; charge: number; level: number };
}

export interface TrinityFormInfo extends TrinityEffectOption {
  enabled: boolean;
  targeted: boolean;
}

export interface TrinityUseEvent {
  type: 'TRINITY_USE';
  data: { player: string; forms: { body?: TrinityFormInfo; mind?: TrinityFormInfo; spirit?: TrinityFormInfo } };
}

export interface TrinitySelectEvent {
  type: 'TRINITY_SELECT';
  data: { player: string; spell: string; options: TrinityEffectOption[] };
}

export interface TrinityFormEvent {
  type: 'TRINITY_FORM';
  data: { player: string; form: 'body' | 'mind' | 'spirit'; effect: string; name: string };
}

export interface TrinityFormUsedEvent {
  type: 'TRINITY_FORM_USED';
  data: { player: string };
}

export interface SpellCastEvent {
  type: 'SPELL_CAST';
  data: { player: string; spell: string; cost: number };
}

export interface SpellFailedEvent {
  type: 'SPELL_FAILED';
  data: { player: string; spell: string; reason: string };
}

export interface SpellNoChargesEvent {
  type: 'SPELL_NO_CHARGES';
  data: { player: string; spell?: string };
}

export interface RecallInscriptionEvent {
  type: 'RECALL_INSCRIPTION';
  data: { player: string };
}

export interface AscendedFormEvent {
  type: 'ASCENDED_FORM';
  data: { player: string };
}

export interface ArtifactUsedEvent {
  type: 'ARTIFACT_USED';
  data: { player: string };
}

export interface ImbueWandChoiceAvailableEvent {
  type: 'IMBUE_WAND_CHOICE_AVAILABLE';
  data: { player: string; staff_id: string; candidates: string[] };
}

export interface SealAffixChoiceAvailableEvent {
  type: 'SEAL_AFFIX_CHOICE_AVAILABLE';
  data: { player: string; seal_id: string; candidates: string[] };
}

export interface SealPromptEvent {
  type: 'SEAL_PROMPT';
  data: { player: string; prompt: 'glyph' | 'transfer'; armor_glyph: string; seal_glyph: string };
}

export interface ImbueWandDoneEvent {
  type: 'IMBUE_WAND_DONE';
  data: { player: string; staff_id: string; old_wand_id: string };
}

export interface SubclassChosenEvent {
  type: 'SUBCLASS_CHOSEN';
  data: { player: string; subclass: string };
}

export interface TalentUpgradedEvent {
  type: 'TALENT_UPGRADED';
  data: { player: string; talent: string; level: number };
}

export interface ComboUpdateEvent {
  type: 'COMBO_UPDATE';
  data: { player: string; count: number };
}

export interface ComboMoveUnlockedEvent {
  type: 'COMBO_MOVE_UNLOCKED';
  data: { player: string; move: string };
}

export interface BerserkActivatedEvent {
  type: 'BERSERK_ACTIVATED';
  data: { player: string };
}

export interface RageChangedEvent {
  type: 'RAGE_CHANGED';
  data: { player: string; power: number };
}

export interface AffixSealEvent {
  type: 'AFFIX_SEAL';
  data: { player: string; armor: string };
}

/** Rogue: Cloak of Shadows stealth toggled on/off. */
export interface StealthEvent {
  type: 'STEALTH';
  data: { player: string; active: boolean };
}

/** Rogue: an enemy was Death-Marked. */
export interface DeathMarkEvent {
  type: 'DEATH_MARK';
  data: { player: string; target: string };
}

/** Rogue: a Shadow Clone ally was summoned. */
export interface ShadowCloneEvent {
  type: 'SHADOW_CLONE';
  data: { player: string; clone: string; x: number; y: number };
}

/** A shielding/barrier amount was granted to a player. */
export interface ShieldEvent {
  type: 'SHIELD';
  data: { player: string; amount: number };
}

/** Every event the server can place in `STATE_UPDATE.events`. */
export interface MetamorphOpenEvent {
  type: 'METAMORPH_OPEN';
  data: { player: string; by_id: boolean; choices: string[][] };
}

export interface MetamorphOptionsEvent {
  type: 'METAMORPH_OPTIONS';
  data: { player: string; old_talent: string; tier: number; options: string[] };
}

export interface TalentMetamorphedEvent {
  type: 'TALENT_METAMORPHED';
  data: { player: string; old_talent: string; new_talent: string; tier: number };
}

export interface DivineInspirationEvent {
  type: 'DIVINE_INSPIRATION';
  data: { player: string; item: string; by_id: boolean; enabled: number[] };
}

/** Scroll item-selector flow: server asks the player to pick a target item
 * for a scroll (e.g. Scroll of Upgrade). `candidates` lists valid item ids. */
export interface ScrollSelectTargetEvent {
  type: 'SCROLL_SELECT_TARGET';
  data: { player: string; scroll_id: string; scroll_kind: string; candidates: string[] };
}

/** Stone item-selector flow: server asks the player to pick a target item
 * for a stone (e.g. Stone of Detect Magic, Stone of Enchantment). */
export interface StoneSelectTargetEvent {
  type: 'STONE_SELECT_TARGET';
  data: { player: string; stone_id: string; stone_kind: string; candidates: string[] };
}

/** Dart tipping / cleaning: server offers how many darts to tip with the chosen
 * seed (`mode: 'tip'`), or to strip (`mode: 'clean'`). */
export interface DartOptionsEvent {
  type: 'DART_OPTIONS';
  data: {
    player: string;
    mode: 'tip' | 'clean';
    dart_id: string;
    seed_id?: string;
    result_name: string;
    result_locale_key?: string | null;
    result_desc?: string;
    dart_quantity: number;
    max_to_tip?: number;
    max_seeds?: number;
    single_darts?: number;
    can_tip_all?: boolean;
  };
}

/** Stone of Intuition: server asks the player to pick an unidentified item. */
export interface StoneIntuitionPickItemEvent {
  type: 'STONE_INTUITION_PICK_ITEM';
  data: { player: string; stone_id: string; candidates: string[] };
}

/** Stone of Intuition: after item is chosen, server sends possible kind names. */
export interface StoneIntuitionGuessKindEvent {
  type: 'STONE_INTUITION_GUESS_KIND';
  data: { player: string; stone_id: string; item_id: string; possible_kinds: string[] };
}

/** Stone of Augmentation: server asks the player to pick a weapon or armor. */
export interface StoneAugmentPickItemEvent {
  type: 'STONE_AUGMENT_PICK_ITEM';
  data: { player: string; stone_id: string; candidates: string[] };
}

/** Run-wide Amulet state (SPD Statistics.amuletObtained + holder + ascension). */
export interface AmuletState {
  player_id: string | null;
  depth: number | null;
  obtained: boolean;
  ascending: boolean;
}

/** Server `_score_breakdown` payload (SPD Rankings.calculateScore categories). */
export interface ScoreBreakdown {
  kills: number;
  floors: number;
  gold: number;
  progress_score?: number;
  treasure_score?: number;
  explore_score?: number;
  boss_score?: number;
  quest_score?: number;
  win_multiplier?: number | null;
  challenge_multiplier?: number | null;
  respawn_multiplier?: number | null;
  witness_multiplier?: number | null;
  respawns_used?: number;
  witnessed_respawns?: number;
  total_score?: number;
  victory?: boolean;
  /** Winning record kind (SPD Rankings.Record) when `victory` is true. */
  kind?: VictoryKind | null;
  /** SPD Statistics.highestAscent, when an ascent was started. */
  ascent?: number | null;
}

/** SPD Rankings record kind: "won" (AmuletScene exit) or "ascended" (surface exit). */
export type VictoryKind = 'won' | 'ascended';

/** Party victory (SPD Dungeon.win): the run is over for the whole room. */
export interface VictoryEvent {
  type: 'VICTORY';
  data: {
    target: string;
    kind: VictoryKind;
    holder_id: string;
    holder_name: string;
    score_breakdown: ScoreBreakdown;
  };
}

/** Sent instead of VICTORY to players already finally dead when the party wins. */
export interface RunEndedEvent {
  type: 'RUN_ENDED';
  data: VictoryEvent['data'];
}

/** SPD AmuletScene: shown on first Amulet pickup (with text) and via the END action. */
export interface AmuletSceneEvent {
  type: 'AMULET_SCENE';
  data: { show_text: boolean };
}

/** SPD HallsBossLevel ascent confirmation, sent to the Amulet holder. */
export interface AscendPromptEvent {
  type: 'ASCEND_PROMPT';
  data: Record<string, never>;
}

/** SPD ElmoParticle burst (e.g. a fleeing shopkeeper and its wares). */
export interface ElmoBurstEvent {
  type: 'ELMO_BURST';
  data: { x: number; y: number; count: number };
}

/** A badge was earned this run (banner only; badges are not persisted). */
export interface BadgeUnlockedEvent {
  type: 'BADGE_UNLOCKED';
  data: { badge: string; image: number };
}

/** Boss was slain — shows "BOSS SLAIN" banner + badge icon. */
export interface BossSlainEvent {
  type: 'BOSS_SLAIN';
  data: { mob: string; depth: number; badge_image: number };
}

/** Goo boss: pumped-up charge telegraph. `tiles` lists the threatened cells
 * (cleared with an empty array when the charge is released or cancelled). */
export interface GooChargeEvent {
  type: 'GOO_CHARGE';
  data: { mob: string; tiles: [number, number][]; duration_ms?: number };
}

/** Goo boss crossed the 50% HP enrage threshold. */
export interface GooEnrageEvent {
  type: 'GOO_ENRAGE';
  data: { mob: string };
}

/** Goo boss noticed the hero — the fight begins (mirrors SPD's Goo.notice()/seal()). */
export interface GooFightStartedEvent {
  type: 'GOO_FIGHT_STARTED';
  data: { mob: string };
}

/** DM-300 noticed the hero — the fight begins. */
export interface DM300FightStartedEvent {
  type: 'DM300_FIGHT_STARTED';
  data: { mob: string };
}

/** DM-300 vents toxic gas toward a target position. */
export interface DM300GasEvent {
  type: 'DM300_GAS';
  data: { mob: string; target_x: number; target_y: number };
}

/** DM-300 rockfall telegraph: threatened cells before boulders crash down. */
export interface DM300RockfallWarnEvent {
  type: 'DM300_ROCKFALL_WARN';
  data: { mob: string; tiles: [number, number][]; duration_ms?: number };
}

/** DM-300 rockfall impact: boulders crash down on threatened cells. */
export interface DM300RockfallEvent {
  type: 'DM300_ROCKFALL';
  data: { cells: [number, number][] };
}

/** DM-300 supercharge event: shields up and activates a pylon. */
export interface DM300SuperchargeEvent {
  type: 'DM300_SUPERCHARGE';
  data: { mob: string; x?: number; y?: number; duration_ms?: number };
}

/** Pylon activation event: lightning surges through the pylon. */
export interface PylonActivatedEvent {
  type: 'PYLON_ACTIVATED';
  data: { mob: string; x: number; y: number };
}

/** Dwarf King noticed the hero — the fight begins. */
export interface DwarfKingFightStartedEvent {
  type: 'DWARF_KING_FIGHT_STARTED';
  data: { mob: string };
}

/** Dwarf King enters phase 2: teleports to the throne behind his barrier (HP <= 50, 100 on stronger bosses). */
export interface DwarfKingPhase2Event {
  type: 'DWARF_KING_PHASE2';
  data: { mob: string; x: number; y: number };
}

/** Dwarf King enters phase 3 once his barrier breaks. */
export interface DwarfKingPhase3Event {
  type: 'DWARF_KING_PHASE3';
  data: { mob: string };
}

/** Dwarf King's phase-3 hit was deferred into Viscosity.DeferedDamage (shows "deferred N"). */
export interface DwarfKingDeferredEvent {
  type: 'DWARF_KING_DEFERRED';
  data: { mob: string; amount: number; x: number; y: number };
}

/** Dwarf King summon finishes charging and bursts into a minion. */
export interface DwarfKingSummonBurstEvent {
  type: 'DWARF_KING_SUMMON_BURST';
  data: { x: number; y: number; mob_cls: string };
}

/** Dwarf King's Phase 2 barrier is damaged. */
export interface DwarfKingShieldDamageEvent {
  type: 'DWARF_KING_SHIELD_DAMAGE';
  data: { mob: string; amount: number; barrier_hp: number };
}

/** Yog-Dzewa noticed the hero — the fight begins. */
export interface YogFightStartedEvent {
  type: 'YOG_FIGHT_STARTED';
  data: { mob: string };
}

/** Yog-Dzewa entered a new phase. */
export interface YogPhaseChangeEvent {
  type: 'YOG_PHASE_CHANGE';
  data: { mob: string; phase: number; view_distance?: number | null };
}

/** Yog-Dzewa entered the final phase (phase 5). */
export interface YogFinalPhaseEvent {
  type: 'YOG_FINAL_PHASE';
  data: { mob: string };
}

/** Tengu spawns and the prison cell seals behind it (mirrors PrisonBossLevel's START -> FIGHT_START). */
export interface TenguFightStartedEvent {
  type: 'TENGU_FIGHT_STARTED';
  data: { mob: string };
}

/** Evil Eye begins charging its death gaze. */
export interface EyeChargeEvent {
  type: 'EYE_CHARGE';
  data: { mob: string; target_x: number; target_y: number };
}

/** Evil Eye fires its death gaze beam. */
export interface EyeDeathRayEvent {
  type: 'EYE_DEATH_RAY';
  data: { mob: string; source_x: number; source_y: number; target_x: number; target_y: number };
}

/** Life link green health ray between Dwarf King and minion. */
export interface HealthRayEvent {
  type: 'HEALTH_RAY';
  data: { fx: number; fy: number; tx: number; ty: number };
}

/** Necromancer zaps a cell — summon, heal, or buff its NecroSkeleton (mirrors NecromancerSprite.zap). */
export interface ZapSummonEvent {
  type: 'ZAP_SUMMON';
  data: { mob: string; x: number; y: number };
}

/** Necromancer's NecroSkeleton appears/teleports to a cell. */
export interface NecroSummonEvent {
  type: 'NECRO_SUMMON';
  data: { necromancer: string; skeleton: string; x: number; y: number };
}

/** Tengu boss teleports away after dropping into a new HP/8 bracket (Tengu.jump()). */
export interface TenguJumpEvent {
  type: 'TENGU_JUMP';
  data: { mob: string; x: number; y: number };
}

/** Tengu throws a bomb that detonates after a 3-turn countdown. */
export interface TenguBombEvent {
  type: 'TENGU_BOMB';
  data: { mob: string; x: number; y: number; timer: number };
}

/** Tengu bomb countdown tick (SPD: "3...", "2...", "1..." floating text). */
export interface TenguBombCountdownEvent {
  type: 'TENGU_BOMB_COUNTDOWN';
  data: { mob: string; x: number; y: number; count: number };
}

/** Tengu's bomb detonates, dealing radius-2 AoE damage. */
export interface TenguBlastEvent {
  type: 'TENGU_BLAST';
  data: { mob: string; x: number; y: number };
}

/** Tengu breathes fire in a 3-cell line toward its target. */
export interface TenguFireEvent {
  type: 'TENGU_FIRE';
  data: { mob: string; cells: Vec2[] };
}

/** Tengu calls down a lightning cross centered on its target. */
export interface TenguShockerEvent {
  type: 'TENGU_SHOCKER';
  data: { mob: string; cells: Vec2[]; ordinals?: boolean };
}

/** A boss shouts a taunt; rendered as floating text above its tile. */
export interface BossYellEvent {
  type: 'BOSS_YELL';
  data: { mob: string; text: string; x: number; y: number; key?: string };
}

/** Tengu trap burst — hidden dart traps appear in the arena with a fade overlay. */
export interface TenguTrapBurstEvent {
  type: 'TENGU_TRAP_BURST';
  data: { mob?: string; cells: [number, number][] };
}

/** Persistent blob area (fire, gas, electricity) state update. */
export interface BlobUpdateEvent {
  type: 'BLOB_UPDATE';
  data: { id: string; type: string; cells: [number, number, number][] };
}

/** Blob area fully depleted. */
export interface BlobDepletedEvent {
  type: 'BLOB_DEPLETED';
  data: { id: string };
}

/** State effect (burning, frozen, etc.) triggered from buff. */
export interface StateEffectEvent {
  type: 'STATE_EFFECT';
  data: { entity_id: string; effect: string; x: number; y: number };
}

/** FireImbue activated — flame burst around player. */
export interface FireImbueActivatedEvent {
  type: 'FIRE_IMBUE_ACTIVATED';
  data: { player: string; x: number; y: number };
}

/** Inferno blob activated — green fire burst. */
export interface InfernoActivatedEvent {
  type: 'INFERNO_ACTIVATED';
  data: { x: number; y: number };
}

/** Sacrificial fire — blue flame particles. */
export interface SacrificialFireEvent {
  type: 'SACRIFICIAL_FIRE';
  data: { x: number; y: number };
}

/** Sacrifice unworthy — mob had no exp value. */
export interface SacrificeUnworthyEvent {
  type: 'SACRIFICE_UNWORTHY';
  data: { x: number; y: number };
}

/** Sacrifice feed — mob fed the fire, volume reduced. */
export interface SacrificeFeedEvent {
  type: 'SACRIFICE_FEED';
  data: { x: number; y: number };
}

/** Sacrifice reward — fire consumed, prize dropped. */
export interface SacrificeRewardEvent {
  type: 'SACRIFICE_REWARD';
  data: { x: number; y: number };
}

/** Potion of Liquid Flame shatter — orange flame burst. */
export interface FlameBurstEvent {
  type: 'FLAME_BURST';
  data: { x: number; y: number };
}

/** Grass terrain changed (trampled/regrown) — region-colored leaf particles. */
export interface LeafBurstEvent {
  type: 'LEAF_BURST';
  data: { x: number; y: number };
}

/** Geyser trap or Aqua Brew — a spray of water over the cell. */
export interface GeyserSplashEvent {
  type: 'GEYSER_SPLASH';
  data: { x: number; y: number };
}

/** Sheep spawned from Stone of Flock at each sheep position. */
export interface FlockEvent {
  type: 'FLOCK';
  data: { sheep: Array<{ id: string; x: number; y: number }> };
}

/** Wool particle burst at a single cell (Stone of Flock). */
export interface WoolBurstEvent {
  type: 'WOOL_BURST';
  data: { x: number; y: number };
}

/** A thrown bomb's fuse ignites, or an armed Noisemaker re-alerts, at a cell. */
export interface BombLitEvent {
  type: 'BOMB_LIT';
  data: { x: number; y: number; kind: string };
}

/** A bomb detonates: blast centered at (x,y) covering the affected `cells`. */
export interface BombBlastEvent {
  type: 'BOMB_BLAST';
  data: { x: number; y: number; kind: string; cells: [number, number][] };
}

// --- weapon enchant / armor glyph proc events --------------------------------

export interface VampiricProcEvent {
  type: 'VAMPIRIC_PROC';
  data: { source: string; heal: number };
}

export interface BlockingProcEvent {
  type: 'BLOCKING_PROC';
  data: { source: string; shield: number };
}

export interface ElasticProcEvent {
  type: 'ELASTIC_PROC';
  data: { target: string; from_x: number; from_y: number; to_x: number; to_y: number };
}

export interface BloomingProcEvent {
  type: 'BLOOMING_PROC';
  data: { source: string; defender: string; cells: [number, number][] };
}

export interface CorruptProcEvent {
  type: 'CORRUPT_PROC';
  data: { source: string; target: string };
}

export interface CharmProcEvent {
  type: 'CHARM_PROC';
  data: { source: string; target: string };
}

export interface ExplosiveProcEvent {
  type: 'EXPLOSIVE_PROC';
  data: { x: number; y: number; radius: number };
}

// --- armor glyph proc events -------------------------------------------------

export interface RepulsionProcEvent {
  type: 'REPULSION_PROC';
  data: { target: string; from_x: number; from_y: number; to_x: number; to_y: number };
}

export interface ViscosityProcEvent {
  type: 'VISCOSITY_PROC';
  data: { defender: string; deferred: number };
}

export interface PotentialProcEvent {
  type: 'POTENTIAL_PROC';
  data: { defender: string };
}

export interface EntanglementProcEvent {
  type: 'ENTANGLEMENT_PROC';
  data: { defender: string; absorb: number };
}

export interface ThornsProcEvent {
  type: 'THORNS_PROC';
  data: { defender: string; attacker: string; bleed: number };
}

export interface AntiEntropyProcEvent {
  type: 'ANTI_ENTROPY_PROC';
  data: { defender: string; x: number; y: number };
}

export interface CorrosionProcEvent {
  type: 'CORROSION_PROC';
  data: { defender: string; x: number; y: number };
}

export interface DisplacementProcEvent {
  type: 'DISPLACEMENT_PROC';
  data: { defender: string; attacker: string };
}

export interface MetabolismProcEvent {
  type: 'METABOLISM_PROC';
  data: { defender: string; heal: number };
}

export interface StenchProcEvent {
  type: 'STENCH_PROC';
  data: { defender: string; x: number; y: number };
}

// --- scroll / exotic items --------------------------------------------------

export interface EnchantChoiceAvailableEvent {
  type: 'ENCHANT_CHOICE_AVAILABLE';
  data: {
    player: string;
    scroll_id: string;
    target_id: string;
    is_weapon: boolean;
    options: string[];
  };
}

export interface EnchantEvent {
  type: 'ENCHANT';
  data: { player: string; item: string };
}

export interface PickupEnergyEvent {
  type: 'PICKUP_ENERGY';
  data: { player: string; amount: number };
}

export interface AlchemyPreviewRecipe {
  recipe_index: number;
  cost: number;
  affordable: boolean;
  output_kind: string | null;
  output_name: string;
  output_quantity: number;
  known: boolean;
}

export interface AlchemyPreviewResultEvent {
  type: 'ALCHEMY_PREVIEW_RESULT';
  data: {
    player: string;
    ingredient_ids: string[];
    recipes: AlchemyPreviewRecipe[];
    available_energy: number;
  };
}

export interface AlchemyBrewedEvent {
  type: 'ALCHEMY_BREWED';
  data: {
    player: string; item_id: string; item_kind: string; item_name: string;
    quantity: number; cost: number; energy: number;
  };
}

export interface AlchemyEnergizedEvent {
  type: 'ALCHEMY_ENERGIZED';
  data: { player: string; amount: number; energy: number };
}

export interface TrinketChoiceEvent {
  type: 'TRINKET_CHOICE';
  data: { player: string; catalyst_id: string; kinds: string[] };
}

export interface ToolkitBrewEvent {
  type: 'TOOLKIT_BREW';
  data: { player: string; item_id: string; charges: number };
}

export interface ToolkitEnergizePromptEvent {
  type: 'TOOLKIT_ENERGIZE_PROMPT';
  data: { player: string; toolkit_id: string; max_levels: number };
}

export interface ToolkitEnergizedEvent {
  type: 'TOOLKIT_ENERGIZED';
  data: { player: string; toolkit_id: string; levels: number; level: number };
}

export interface FlareEvent {
  type: 'FLARE';
  data: { x: number; y: number; color?: string; radius?: number; rays?: number; duration?: number };
}

export interface FlashScreenEvent {
  type: 'FLASH_SCREEN';
  /** `color` is ARGB hex ("0x80FFFFFF"); `light` = additive blend (SPD Fader light mode). */
  data: { color?: string; duration?: number; light?: boolean };
}

export interface HolyIntuitionEvent {
  type: 'HOLY_INTUITION';
  data: { player: string; revealed?: boolean };
}

/** SPD HallsBossLevel.seal(): the entrance closes behind the party. */
export interface YogArenaSealedEvent {
  type: 'YOG_ARENA_SEALED';
  data: { x: number; y: number };
}

/** SPD HallsBossLevel.unseal(): stairs reopen and the centre piece changes. */
export interface YogArenaUnsealedEvent {
  type: 'YOG_ARENA_UNSEALED';
  data: { custom_tiles: unknown[]; custom_walls: unknown[] };
}

/** Level.viewDistance changed (Yog-Dzewa's darkening arena). */
export interface YogViewDistanceEvent {
  type: 'YOG_VIEW_DISTANCE';
  data: { view_distance: number };
}

/** CellEmitter.burst(ShadowParticle.UP, n) at each [x, y, n]. */
export interface YogShadowBurstEvent {
  type: 'YOG_SHADOW_BURST';
  data: { cells: [number, number, number][] };
}

/** YogDzewa.addFist: a fist is pushed out of the altar. */
export interface YogFistSpawnEvent {
  type: 'YOG_FIST_SPAWN';
  data: { mob: string; fist: string; cls: string; x: number; y: number; from_x: number; from_y: number };
}

/** Red TargetedCell markers for Yog-Dzewa's next death ray. */
export interface YogTargetedCellsEvent {
  type: 'YOG_TARGETED_CELLS';
  data: { mob: string; cells: [number, number][]; color: number; duration_ms: number };
}

/** Telegraphed cell markers (e.g. Crystal Spire, Gnoll Geomancer/Sapper). */
export interface TargetedCellsEvent {
  type: 'TARGETED_CELLS';
  data: { mob?: string; cells: [number, number][]; color: string | number; duration: number };
}

/** Yog-Dzewa fires its death rays (one Beam.DeathRay per end cell). */
export interface YogDeathRayEvent {
  type: 'YOG_DEATH_RAY';
  data: { mob: string; sx: number; sy: number; ends: [number, number][]; hits: string[] };
}

/** A summoned mob is pushed out from `from` (SPD Pushing). */
export interface MobSpawnEvent {
  type: 'MOB_SPAWN';
  data: { mob: string; cls: string; x: number; y: number; from_x?: number | null; from_y?: number | null };
}

/** A Yog fist's ranged attack (FistSprite.zap bolt, or Bright's light ray). */
export interface FistZapEvent {
  type: 'FIST_ZAP';
  data: { mob: string; kind: string; bolt: string; x: number; y: number; target_x: number; target_y: number };
}

/** CharSprite.showStatus text over a character (`key` is an i18n key). */
export interface StatusTextEvent {
  type: 'STATUS_TEXT';
  data: { target: string; key: string; kind: string; x: number; y: number; value?: string | null };
}

/** Terrain particle bursts: steam (evaporated water) or leaves (grass growth). */
export interface TerrainBurstEvent {
  type: 'TERRAIN_BURST';
  data: { cells: [number, number, number][]; kind: 'steam' | 'leaf' | string };
}

/** Ripper Demon marks its leap target (TargetedCell + leapPrep). */
export interface RipperLeapPrepEvent {
  type: 'RIPPER_LEAP_PREP';
  data: { mob: string; x: number; y: number; color: number; duration_ms: number };
}

/** Ripper Demon leaps (sprite.jump), bouncing off a victim if it hits one. */
export interface RipperLeapEvent {
  type: 'RIPPER_LEAP';
  data: {
    mob: string; from_x: number; from_y: number; x: number; y: number;
    end_x: number; end_y: number; victim?: string | null; hit?: boolean | null;
  };
}

export interface EyeChargeEndEvent {
  type: 'EYE_CHARGE_END';
  data: { mob: string };
}

export interface YogJoinPromptEvent {
  type: 'YOG_JOIN_PROMPT';
  data: { initiator_id: string; initiator_name: string };
}

export interface YogPartyStatusEvent {
  type: 'YOG_PARTY_STATUS';
  data: {
    initiator_id: string;
    pending_names: string[];
    declined_names: string[];
    approved_names: string[];
    can_decide: boolean;
  };
}

export interface YogPromptCloseEvent {
  type: 'YOG_PROMPT_CLOSE';
  data: Record<string, never>;
}

export type GameEvent =
  | FlareEvent
  | FlashScreenEvent
  | HolyIntuitionEvent
  | AttackEvent
  | MissEvent
  | DamageEvent
  | DeathEvent
  | MoveEvent
  | MoveResultEvent
  | RangedAttackEvent
  | PlaySoundEvent
  | PlayAnimationEvent
  | SearchEvent
  | HealEvent
  | TrapTriggeredEvent
  | PlantTriggeredEvent
  | DrinkEvent
  | EatEvent
  | EnergyBurstEvent
  | ElementalBlastEvent
  | ReadEvent
  | MapPatchEvent
  | ChasmPromptEvent
  | ChasmFallEvent
  | ScreenShakeEvent
  | MobChasmFallEvent
  | PickupEvent
  | DropEvent
  | GoldDropEvent
  | CollectDewEvent
  | PickupGoldEvent
  | PickupKeyEvent
  | ShopOpenEvent
  | OpenAlchemyEvent
  | ShopBuyEvent
  | ShopSellEvent
  | ImpDialogueEvent
  | RatKingDialogueEvent
  | MobNoticeEvent
  | RatlomacyEvent
  | ImpRewardEvent
  | GhostDialogueEvent
  | GhostRewardEvent
  | GhostQuestProcessedEvent
  | WandmakerDialogueEvent
  | WandmakerRewardEvent
  | BlacksmithDialogueEvent
  | BlacksmithMinePromptEvent
  | BlacksmithExitPromptEvent
  | BlacksmithResultEvent
  | GhostSummonEvent
  | GhostDirectEvent
  | GhostGearOpenEvent
  | StairsDownEvent
  | StairsUpEvent
  | ReviveEvent
  | UnlockEvent
  | LevelUpEvent
  | SubclassChosenEvent
  | TalentUpgradedEvent
  | ComboUpdateEvent
  | ComboMoveUnlockedEvent
  | BerserkActivatedEvent
  | RageChangedEvent
  | AffixSealEvent
  | StealthEvent
  | DeathMarkEvent
  | ShadowCloneEvent
  | ShieldEvent
  | SubclassChoiceAvailableEvent
  | ArmorAbilityChoiceAvailableEvent
  | TrinityUseEvent
  | TrinitySelectEvent
  | TrinityFormEvent
  | TrinityFormUsedEvent
  | SpellCastEvent
  | SpellFailedEvent
  | SpellNoChargesEvent
  | RecallInscriptionEvent
  | AscendedFormEvent
  | ArtifactUsedEvent
  | ImbueWandChoiceAvailableEvent
  | SealAffixChoiceAvailableEvent
  | SealPromptEvent
  | ImbueWandDoneEvent
  | MetamorphOpenEvent
  | DivineInspirationEvent
  | MetamorphOptionsEvent
  | TalentMetamorphedEvent
  | ScrollSelectTargetEvent
  | StoneSelectTargetEvent
  | DartOptionsEvent
  | StoneIntuitionPickItemEvent
  | StoneIntuitionGuessKindEvent
  | StoneAugmentPickItemEvent
  | GooChargeEvent
  | GooEnrageEvent
  | GooFightStartedEvent
  | DM300FightStartedEvent
  | DM300GasEvent
  | DM300RockfallWarnEvent
  | DM300RockfallEvent
  | DM300SuperchargeEvent
  | PylonActivatedEvent
  | DwarfKingFightStartedEvent
  | DwarfKingPhase2Event
  | DwarfKingPhase3Event
  | DwarfKingDeferredEvent
  | DwarfKingSummonBurstEvent
  | DwarfKingShieldDamageEvent
  | YogFightStartedEvent
  | YogArenaSealedEvent
  | YogArenaUnsealedEvent
  | YogViewDistanceEvent
  | YogShadowBurstEvent
  | YogFistSpawnEvent
  | YogTargetedCellsEvent
  | TargetedCellsEvent
  | YogDeathRayEvent
  | MobSpawnEvent
  | FistZapEvent
  | StatusTextEvent
  | TerrainBurstEvent
  | RipperLeapPrepEvent
  | RipperLeapEvent
  | EyeChargeEndEvent
  | YogJoinPromptEvent
  | YogPartyStatusEvent
  | YogPromptCloseEvent
  | YogPhaseChangeEvent
  | YogFinalPhaseEvent
  | TenguFightStartedEvent
  | EyeChargeEvent
  | EyeDeathRayEvent
  | HealthRayEvent
  | ZapSummonEvent
  | NecroSummonEvent
  | TenguJumpEvent
  | TenguBombEvent
  | TenguBombCountdownEvent
  | TenguBlastEvent
  | TenguFireEvent
  | TenguShockerEvent
  | BossYellEvent
  | TenguTrapBurstEvent
  | TeleportEvent
  | ChainsPullEvent
  | GuardChainPullEvent
  | MirrorImageEvent
  | MessageEvent
  | ChatEvent
  | ToastEvent
  | BossSlainEvent
  | VictoryEvent
  | RunEndedEvent
  | AmuletSceneEvent
  | AscendPromptEvent
  | BadgeUnlockedEvent
  | ElmoBurstEvent
  | ShockingProcEvent
  | BlobUpdateEvent
  | BlobDepletedEvent
  | StateEffectEvent
  | FireImbueActivatedEvent
  | InfernoActivatedEvent
  | SacrificialFireEvent
  | SacrificeUnworthyEvent
  | SacrificeFeedEvent
  | SacrificeRewardEvent
  | FlameBurstEvent
  | LeafBurstEvent
  | GeyserSplashEvent
  | FlockEvent
  | WoolBurstEvent
  | BombLitEvent
  | BombBlastEvent
  | SpellSpriteEvent
  | LockedEvent
  | OpenChestEvent
  | CrystalChestShatterEvent
  | SpawnMobEvent
  | LightningArcEvent
  | DM300TrapStepEvent
  | VampiricProcEvent
  | BlockingProcEvent
  | ElasticProcEvent
  | BloomingProcEvent
  | CorruptProcEvent
  | CharmProcEvent
  | ExplosiveProcEvent
  | RepulsionProcEvent
  | ViscosityProcEvent
  | PotentialProcEvent
  | EntanglementProcEvent
  | ThornsProcEvent
  | AntiEntropyProcEvent
  | CorrosionProcEvent
  | DisplacementProcEvent
  | MetabolismProcEvent
  | StenchProcEvent
  | EnchantChoiceAvailableEvent
  | EnchantEvent
  | PickupEnergyEvent
  | AlchemyPreviewResultEvent
  | AlchemyBrewedEvent
  | AlchemyEnergizedEvent
  | TrinketChoiceEvent
  | ToolkitBrewEvent
  | ToolkitEnergizePromptEvent
  | ToolkitEnergizedEvent
  | SpawnEvent
  | EquipCursedEvent
  | PushEvent
  | SummonEvent
  | TenguJoinPromptEvent
  | TenguPartyStatusEvent
  | TenguPromptCloseEvent
  | DwarfKingJoinPromptEvent
  | DwarfKingPartyStatusEvent
  | DwarfKingPromptCloseEvent;

export type GameEventType = GameEvent['type'];

// --- server -> client: message envelopes -----------------------------------

/** Which game loop a room runs. Decided server-side at room creation. */
export type GameMode = 'realtime' | 'turnbased';

/**
 * One entry of the room-global turn queue, as previewed by the server.
 * `needs_input` marks the actor the room is blocked on. `due` is whether the
 * hero acts now, and `ready_in` the SPD turns until it does.
 */
export interface TurnOrderEntry {
  id: string;
  kind: 'player' | 'mob';
  needs_input: boolean;
  name?: string;
  class_type?: string;
  appearance_class?: string;
  has_acted?: boolean;
  due?: boolean;
  ready_in?: number;
  /** The hero sees no hostile, so it never holds the world clock. */
  exploring?: boolean;
  /** Steps this hero can still take before the next whole turn (0 when busy or immobile). */
  steps_left?: number;
  /** Steps this hero takes per whole turn at its current speed (0 when it cannot move). */
  steps_per_turn?: number;
}

/**
 * Per-viewer turn state, sent only by turn-based rooms. Real-time rooms omit
 * the key entirely, so a real-time client never sees it.
 *
 * `timer` is seconds left before the room auto-Waits, and is only sent to the
 * player the room is currently waiting on -- the client interpolates between
 * frames rather than expecting a countdown per frame.
 *
 * `time` is the world's SPD time, `my_time` the viewer's own time of next act
 * (null without a hero) and `busy_turns` how long the viewer must wait for it.
 */
export interface TurnState {
  game_mode?: string;
  is_my_turn: boolean;
  turn: number;
  order: TurnOrderEntry[];
  timer?: number | null;
  time?: number;
  my_time?: number | null;
  busy_turns?: number;
  /** The viewer sees no hostile: their idle time does not hold the world clock. */
  exploring?: boolean;
  /** The viewer's steps left before the next whole turn. */
  steps_left?: number;
  /** The viewer's steps per whole turn (0 when it cannot move). */
  steps_per_turn?: number;
}

/** Sent on connect and whenever the player changes floor (main.py:154). */
export interface InitMessage {
  type: 'INIT';
  depth: number;
  branch?: number;
  region?: string | null;
  grid: number[][];
  width: number;
  height: number;
  traps: TrapInfo[];
  plants?: PlantInfo[];
  items?: SerializedItem[];
  difficulty?: Difficulty;
  /** Decorative custom tilemaps (e.g. GooNest), cosmetic only. */
  custom_tiles?: CustomTileLayer[];
  /** Custom wall overlays rendered above characters (e.g. SewerExitOverhang). */
  custom_walls?: CustomTileLayer[];
  /** Cosmetic flame VFX positions (SPD's Torch Emitter+Halo), e.g. flanking Goo's boss exit. */
  torches?: [number, number][];
  /** Only present on the very first INIT after connecting. */
  player_id?: string;
  /** True only when this connect spawned a brand-new hero; false on reconnect/resume. Only present alongside player_id. */
  is_new?: boolean;
  entrance_pos?: [number, number] | null;
  exit_pos?: [number, number] | null;
  branch_exit_pos?: [number, number] | null;
  branch_entrance_pos?: [number, number] | null;
  /**
   * Which loop this room runs. Sent on the connect INIT so the client can
   * switch input handling (no movement prediction, turn-gated actions) before
   * the first STATE_UPDATE arrives.
   */
  game_mode?: GameMode;
  self_player?: Player;
  turn?: TurnState | null;
  /** The hero's explored cells on this floor: row-major, LSB-first bitset (i = y*width + x), base64. */
  visited?: string;
}

/** A decorative tilemap overlay (e.g. GooBossRoom's GooNest). */
export interface CustomTileLayer {
  texture: string;
  x: number;
  y: number;
  w: number;
  h: number;
  tiles: number[][];
}

/** The 20Hz per-player snapshot (main.py:168). */
export interface StateUpdateMessage {
  type: 'STATE_UPDATE';
  players: Player[];
  mobs: MobState[];
  /** Omitted when the per-player FOV is unchanged since the last frame (server-side diff). */
  visible_tiles?: Vec2[];
  events: GameEvent[];
  items?: SerializedItem[];
  depth?: number;
  branch?: number;
  region?: string | null;
  branch_exit_pos?: [number, number] | null;
  branch_entrance_pos?: [number, number] | null;
  traps?: TrapInfo[];
  plants?: PlantInfo[];
  mapped_tiles?: Vec2[];
  gold?: number;
  energy?: number;
  has_amulet?: AmuletState | null;
  self_player?: Player;
  /**
   * Read defensively by the client but not currently forwarded in STATE_UPDATE;
   * kept optional to document the consumer's guard.
   */
  open_doors?: Vec2[];
  /**
   * Turn-based rooms only. Absent from real-time frames, which is how the
   * client tells the two modes apart on the state channel.
   */
  turn?: TurnState | null;
}

export interface PongMessage {
  type: 'PONG';
}

/** Compact movement-ack fast lane: sent ahead of the bulk STATE_UPDATE frame. */
export interface MoveResultMessage {
  type: 'MOVE_RESULT';
  data: { entity: string; seq?: number; x: number; y: number; ok: boolean };
}

/** Any frame the client can receive. */
export type ServerMessage = InitMessage | StateUpdateMessage | PongMessage | MoveResultMessage;

// --- client -> server: messages --------------------------------------------
// Mirrors the handlers in backend/app/main.py:211-293.

export type ClientMessage =
  | { type: 'PING' }
  | { type: 'MOVE'; direction: Direction }
  | { type: 'MOVE_INTENT'; dx: number; dy: number }
  | { type: 'MOVE_STEP'; seq: number; dx: number; dy: number; replaces?: number }
  | { type: 'MOVE_STOP'; last_seq?: number }
  | { type: 'TAP_CELL'; x: number; y: number }
  // The main turn action. In a turn-based room this is a turn; in a
  // real-time room the same message only selects the target and the
  // MOVE_STEP bump does the attacking.
  | { type: 'ATTACK'; target_id: string }
  | { type: 'PICKUP_FLOOR' }
  | { type: 'RESUME' }
  | { type: 'RESURRECT' }
  | { type: 'SEND_CHAT'; channel: 'global' | 'direct'; text: string }
  | {
      type: 'EXECUTE_ITEM_ACTION';
      item_id: string;
      action: string;
      target_x?: number;
      target_y?: number;
    }
  | { type: 'SET_QUICKSLOT'; index: number; item_id: string }
  | { type: 'USE_QUICKSLOT'; index: number; target_x?: number; target_y?: number }
  | { type: 'EQUIP_ITEM'; item_id: string; slot?: 'primary' | 'secondary' }
  | { type: 'DROP_ITEM'; item_id: string }
  | { type: 'USE_ITEM'; item_id: string }
  | { type: 'RANGED_ATTACK'; item_id: string; target_x: number; target_y: number; target_entity_id?: string | null }
  | { type: 'CHANGE_DIFFICULTY'; difficulty: Difficulty }
  | { type: 'SEARCH' }
  | { type: 'WAIT' }
  | { type: 'CHOOSE_SUBCLASS'; subclass: string }
  | { type: 'UPGRADE_TALENT'; talent: string }
  | { type: 'USE_ARMOR_ABILITY'; ability: string; target_x?: number; target_y?: number; option?: string }
  | { type: 'CHOOSE_ARMOR_ABILITY'; ability: string }
  | { type: 'USE_WEAPON_ABILITY'; target_x?: number; target_y?: number; use_secondary?: boolean; use_ring?: boolean }
  | { type: 'USE_COMBO_MOVE'; move: string; target_x?: number; target_y?: number }
  | { type: 'DUELIST_FINISHER'; target_x?: number; target_y?: number }
  | { type: 'CAST_CLERIC_SPELL'; spell: string; target_x?: number; target_y?: number; item_id?: string }
  | { type: 'SET_CLERIC_QUICK_SPELL'; spell?: string }
  | { type: 'GHOST_CLAIM_REWARD'; npc_id: string; choice: 'weapon' | 'armor' }
  | { type: 'WANDMAKER_CLAIM_REWARD'; npc_id: string; choice: 'wand1' | 'wand2' }
  | { type: 'RAT_KING_CROWN_CHOICE'; npc_id: string; accept: boolean }
  | { type: 'BLACKSMITH_ENTER_MINE'; npc_id?: string | null }
  | { type: 'BLACKSMITH_EXIT_MINE' }
  | {
      type: 'BLACKSMITH_ACTION';
      npc_id: string;
      action: 'pickaxe' | 'reforge' | 'harden' | 'upgrade' | 'smith' | 'smith_choose' | 'cashout';
      item_id?: string | null;
      item_id_2?: string | null;
      choice_index?: number | null;
    }
  | { type: 'TRIGGER_BERSERK' }
  | { type: 'TRIGGER_MOMENTUM' }
  | { type: 'TRIGGER_SNIPERS_MARK' }
  | { type: 'PREPARATION_STRIKE'; target_x: number; target_y: number }
  | { type: 'CHOOSE_IMBUE_WAND'; staff_id: string; wand_id: string }
  | { type: 'CHOOSE_SEAL_ARMOR'; seal_id: string; armor_id: string }
  | { type: 'ANSWER_SEAL_PROMPT'; index: number }
  | { type: 'EQUIP_GHOST_ITEM'; rose_id: string; slot: 'weapon' | 'armor'; item_id?: string }
  | { type: 'METAMORPH_CHOOSE'; talent: string }
  | { type: 'METAMORPH_REPLACE'; old_talent: string; new_talent: string }
  | { type: 'METAMORPH_CANCEL' }
  | { type: 'CHOOSE_DIVINE_INSPIRATION_TIER'; tier: number }
  | { type: 'CANCEL_DIVINE_INSPIRATION' }
  | { type: 'ADMIN_TELEPORT'; target_floor: number }
  | { type: 'ADMIN_LEVEL_UP' }
  | { type: 'ADMIN_GIVE_ITEM'; item_kind: string; level?: number; cursed?: boolean; enchant?: string }
  | { type: 'ADMIN_SET_HP'; hp?: number; hp_pct?: number }
  | { type: 'NPC_INTERACT'; npc_id: string }
  | { type: 'ALLY_INTERACT'; ally_id: string }
  | { type: 'SHOP_BUY'; npc_id: string; item_id: string }
  | { type: 'SHOP_SELL'; item_id: string }
  | { type: 'IMP_CLAIM_REWARD'; npc_id: string }
  | { type: 'SELECT_SCROLL_TARGET'; scroll_id: string; item_id: string }
  | { type: 'SELECT_STONE_TARGET'; stone_id: string; item_id: string }
  | { type: 'SELECT_DART_SEED'; dart_id: string; seed_id: string }
  | { type: 'TIP_DARTS'; dart_id: string; seed_id: string; all: boolean }
  | { type: 'CLEAN_DARTS'; dart_id: string; all: boolean }
  | { type: 'STONE_INTUITION_CHOOSE_ITEM'; stone_id: string; item_id: string }
  | { type: 'STONE_INTUITION_GUESS'; stone_id: string; item_id: string; guessed_kind: string }
  | { type: 'STONE_AUGMENT_CHOOSE'; stone_id: string; item_id: string; augment_type: string }
  | { type: 'CHOOSE_ENCHANT'; target_id: string; choice_index: number }
  | { type: 'CONFIRM_CHASM_FALL'; x: number; y: number }
  | { type: 'TENGU_JOIN_RESPONSE'; approve: boolean }
  | { type: 'TENGU_START_DECISION'; action: 'start_without' | 'wait' }
  | { type: 'DWARF_KING_JOIN_RESPONSE'; approve: boolean }
  | { type: 'DWARF_KING_START_DECISION'; action: 'start_without' | 'wait' }
  | { type: 'YOG_JOIN_RESPONSE'; approve: boolean }
  | { type: 'YOG_START_DECISION'; action: 'start_without' | 'wait' }
  | { type: 'ALCHEMY_PREVIEW'; ingredient_ids: string[] }
  | { type: 'ALCHEMY_BREW'; ingredient_ids: string[]; recipe_index: number }
  | { type: 'ALCHEMY_ENERGIZE'; item_id: string; all_items: boolean }
  | { type: 'ALCHEMY_TRINKET_CHOOSE'; catalyst_id: string; kind: string }
  | { type: 'TOOLKIT_ENERGIZE'; toolkit_id: string; levels: number }
  | { type: 'ANKH_CHOICE'; kept_item_ids: string[] };
