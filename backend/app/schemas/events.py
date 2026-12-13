"""Typed payloads for the per-tick game events placed in STATE_UPDATE.events.

Mirrors the `GameEvent` union in frontend/src/types/contract.ts and the
add_event(...) call sites across engine/game/*.py and engine/entities/item_actions.py.

These models do NOT change the wire format: `add_event` still appends plain dicts.
They exist as a single source of truth and to power an opt-in development check
(see EventsMixin.add_event, gated on the PXD_VALIDATE_EVENTS env var) that validates
each event's `data` against the model below and warns on drift — catching payload
mistakes while building new features without touching production behaviour.
"""

from typing import List, Optional, Tuple

from pydantic import BaseModel, ConfigDict


class _EventData(BaseModel):
    # Events may carry extra context fields; only flag missing/mistyped known ones.
    model_config = ConfigDict(extra="allow")


class AttackData(_EventData):
    source: str
    target: str
    damage: int
    surprise: bool
    crit: bool
    grim_proc: bool
    next_attack_in_ms: Optional[int] = None


class MissData(_EventData):
    source: str
    target: str
    defense_verb: str


class DamageData(_EventData):
    target: str
    amount: int
    # "ascension": the amulet's curse (SPD FloatingText.AMULET icon).
    source: Optional[str] = None
    crit: Optional[bool] = None
    grim_proc: Optional[bool] = None
    bleed: Optional[bool] = None
    projectile: Optional[str] = None
    splash_count: Optional[int] = None
    source_x: Optional[int] = None
    source_y: Optional[int] = None
    beam_type: Optional[str] = None
    # Present on blob-evolved damage (electricity traps/wands): the effect cell,
    # used to LOS-scope the event to players who can see it.
    x: Optional[int] = None
    y: Optional[int] = None


class DeathData(_EventData):
    target: str
    score_breakdown: Optional[dict] = None
    can_resurrect: Optional[bool] = None
    has_ankh: Optional[bool] = None
    loot_dropped: Optional[bool] = None
    respawns_used: Optional[int] = None
    max_respawns: Optional[int] = None
    # SPD Hero.Doom cause flavour ("fall" -> "You fell to death..."). None for
    # ordinary combat deaths; mirrors Chasm.onDeath vs. the default death path.
    death_cause: Optional[str] = None
    # Present on blob-evolved deaths (electricity), for LOS scoping.
    x: Optional[int] = None
    y: Optional[int] = None


class VictoryData(_EventData):
    target: str
    kind: str
    holder_id: str
    holder_name: str
    score_breakdown: dict


class RunEndedData(VictoryData):
    pass


class AmuletSceneData(_EventData):
    show_text: bool


class AscendPromptData(_EventData):
    pass


class ElmoBurstData(_EventData):
    x: int
    y: int
    count: int


class BadgeUnlockedData(_EventData):
    badge: str
    image: int


class MoveData(_EventData):
    entity: str
    x: int
    y: int


class MoveResultData(_EventData):
    entity: str
    x: int
    y: int
    ok: bool


class RangedAttackData(_EventData):
    source: str
    x: int
    y: int
    target_x: int
    target_y: int
    projectile: str
    crit: bool
    grim_proc: bool
    beam_type: Optional[str] = None
    sound: Optional[str] = None
    is_wand: Optional[bool] = None
    # Present for thrown inventory items (not wands); a serialized item dict.
    item: Optional[dict] = None
    next_attack_in_ms: Optional[int] = None


class PlaySoundData(_EventData):
    sound: str
    rate: Optional[float] = None
    x: Optional[int] = None
    y: Optional[int] = None


class SearchData(_EventData):
    player: str
    x: int
    y: int
    cells: List[Tuple[int, int]]
    revealed_tiles: int


class HealData(_EventData):
    target: str
    amount: int
    x: int
    y: int


class TrapTriggeredData(_EventData):
    player: str
    trap: str
    damage: int


class PlantTriggeredData(_EventData):
    plant: str
    x: int
    y: int
    player: Optional[str] = None


class DrinkData(_EventData):
    player: str
    type: str


class ReadData(_EventData):
    player: str
    item: str


class PlayAnimationData(_EventData):
    player: str
    animation: str
    glow: Optional[str] = None
    spell: Optional[str] = None
    x: Optional[int] = None
    y: Optional[int] = None


class _Tile(_EventData):
    x: int
    y: int
    tile: int


class MapPatchData(_EventData):
    tiles: List[_Tile]


class ItemsDestroyedData(_EventData):
    tiles: List[dict]


class PickupData(_EventData):
    player: str
    item: str
    x: int
    y: int
    item_type: str = "item"
    # The item's true kind, so per-recipient event masking can hide the name
    # from players who haven't discovered the type yet.
    item_kind: Optional[str] = None


class DropData(_EventData):
    player: str
    item: str
    item_name: str
    item_kind: Optional[str] = None
    item_type: Optional[str] = None


class GoldDropData(_EventData):
    x: int
    y: int


class CollectDewData(_EventData):
    player: str
    item: str


class PickupGoldData(_EventData):
    player: str
    amount: int


class PickupEnergyData(_EventData):
    player: str
    amount: int


class PickupKeyData(_EventData):
    player: str
    key_id: str
    name: str


class ToastData(_EventData):
    text: str


class BombLitData(_EventData):
    x: int
    y: int
    kind: str


class BombBlastData(_EventData):
    x: int
    y: int
    kind: str
    cells: List[List[int]]


class AlchemyPreviewEntry(BaseModel):
    recipe_index: int
    cost: int
    affordable: bool
    output_kind: Optional[str] = None
    output_name: str
    output_quantity: int
    known: bool


class AlchemyPreviewResultData(_EventData):
    player: str
    ingredient_ids: List[str]
    recipes: List[AlchemyPreviewEntry]
    available_energy: int


class AlchemyBrewedData(_EventData):
    player: str
    item_id: str
    item_kind: str
    item_name: str
    quantity: int
    cost: int
    energy: int


class AlchemyEnergizedData(_EventData):
    player: str
    amount: int
    energy: int


class TrinketChoiceData(_EventData):
    player: str
    catalyst_id: str
    kinds: List[str]


class ToolkitBrewData(_EventData):
    player: str
    item_id: str
    charges: int


class ToolkitEnergizePromptData(_EventData):
    player: str
    toolkit_id: str
    max_levels: int


class ToolkitEnergizedData(_EventData):
    player: str
    toolkit_id: str
    levels: int
    level: int


class ShopOpenData(_EventData):
    player: str
    npc: str
    stock: List[dict]
    gold: int


class OpenAlchemyData(_EventData):
    player: str


class ShopBuyData(_EventData):
    player: str
    item: str
    price: int


class ShopSellData(_EventData):
    player: str
    item: str
    price: int


class StairsDownData(_EventData):
    player: str
    first_visit: bool


class StairsUpData(_EventData):
    player: str


class ReviveData(_EventData):
    target: str
    source: str


class UnlockData(_EventData):
    player: str
    x: int
    y: int


class LevelUpData(_EventData):
    player: str
    level: int = 0
    tier_unlocked: Optional[int] = None
    talent_points: Optional[dict] = None
    can_choose_subclass: bool = False
    can_choose_armor_ability: bool = False


class SubclassChosenData(_EventData):
    player: str
    subclass: str


class TalentUpgradedData(_EventData):
    player: str
    talent: str
    level: int


class SubclassChoiceAvailableData(_EventData):
    player: str
    options: List[str]


class ArmorAbilityChoiceAvailableData(_EventData):
    player: str
    options: List[str]


class ComboUpdateData(_EventData):
    player: str
    count: int


class ComboMoveUnlockedData(_EventData):
    player: str
    move: str


class BerserkActivatedData(_EventData):
    player: str


class RageChangedData(_EventData):
    player: str
    power: float


class AffixSealData(_EventData):
    player: str
    armor: str


class SealAffixChoiceAvailableData(_EventData):
    player: str
    seal_id: str
    candidates: List[str]


class SealPromptData(_EventData):
    player: str
    prompt: str
    armor_glyph: str
    seal_glyph: str


class MetamorphOpenData(_EventData):
    player: str
    by_id: bool
    choices: List[List[str]]
    """The class talents that can be metamorphosed, per unlocked tier."""


class MetamorphOptionsData(_EventData):
    player: str
    old_talent: str
    tier: int
    options: List[str]
    """The replacement talents to pick from."""


class TalentMetamorphData(_EventData):
    player: str
    old_talent: str
    new_talent: str
    tier: int


class DivineInspirationData(_EventData):
    player: str
    item: str
    by_id: bool
    enabled: List[int]
    """The talent tiers that can still be boosted."""


class BossSlainData(_EventData):
    mob: str
    depth: int
    badge_image: int


class TenguBadgeQualifiedData(_EventData):
    pass  # no required payload


class GooBadgeQualifiedData(_EventData):
    pass  # no required payload


class ChasmPromptData(_EventData):
    x: int
    y: int


class TenguJoinPromptData(_EventData):
    initiator_id: str
    initiator_name: str


class TenguPartyStatusData(_EventData):
    initiator_id: str
    pending_names: List[str]
    declined_names: List[str]
    approved_names: List[str]
    can_decide: bool


class TenguPromptCloseData(_EventData):
    pass


class DwarfKingJoinPromptData(_EventData):
    initiator_id: str
    initiator_name: str


class DwarfKingPartyStatusData(_EventData):
    initiator_id: str
    pending_names: List[str]
    declined_names: List[str]
    approved_names: List[str]
    can_decide: bool


class DwarfKingPromptCloseData(_EventData):
    pass


class ChasmFallData(_EventData):
    # SPD Chasm.heroFall -> InterlevelScene.Mode.FALL -> heroLand. Carries
    # everything the client needs to drive the fall transition: who fell, whether
    # it's a new-deepest floor (so GameScene.java's DESCEND sound plays on land),
    # whether the ElixirOfFeatherFall buff negated the impact, and the WeakFloorRoom
    # flag threaded from Chasm.heroFall (fall_into_pit biases the landing cell in
    # RegularLevel.fallCell; stubbed false until PitRoom generation exists).
    player: str
    first_visit: bool
    feather: bool = False
    fall_into_pit: bool = False


class ScreenShakeData(_EventData):
    # SPD PixelScene.shake(magnitude, durationSec). Emitted for chasm-land impact
    # and any other server-driven camera shake; the client spawns a screen-shake
    # effect of matching intensity/duration.
    intensity: int
    duration_ms: int


class MobChasmFallData(_EventData):
    # SPD Chasm.mobFall: mob dies and MobSprite.fall() plays a shrink animation.
    # Carries the mob id + cell so the client can play the fall VFX + FALLING sound.
    mob: str
    x: int
    y: int


class MessageData(_EventData):
    text: str
    color: Optional[str] = None
    key: Optional[str] = None


class ChatData(_EventData):
    player: str
    name: str
    channel: str
    text: str


class ImpDialogueData(_EventData):
    player: str
    npc: str
    text: str
    can_claim: bool
    tokens: Optional[int] = None


class RatKingDialogueData(_EventData):
    player: str
    npc: str


class MobNoticeData(_EventData):
    mob: str


class RatlomacyData(_EventData):
    mob: str
    x: int
    y: int


class ImpRewardData(_EventData):
    player: str
    npc: str
    item: str


class GhostDialogueData(_EventData):
    player: str
    npc: str
    text: str
    can_claim: bool
    weapon: Optional[dict] = None
    armor: Optional[dict] = None


class GhostRewardData(_EventData):
    player: str
    npc: str
    item: str


class WandmakerDialogueData(_EventData):
    player: str
    npc: str
    text: str
    can_claim: bool
    wand1: Optional[dict] = None
    wand2: Optional[dict] = None


class WandmakerRewardData(_EventData):
    player: str
    npc: str
    item: str


class BlacksmithDialogueData(_EventData):
    player: str
    npc: str
    phase: str
    quest_type: int = 0
    text: str = ""
    favor: int = 0
    can_enter_mine: Optional[bool] = None
    pickaxe_cost: Optional[int] = None
    pickaxe_available: Optional[bool] = None
    free_pickaxe: Optional[bool] = None
    reforge_cost: Optional[int] = None
    harden_cost: Optional[int] = None
    upgrade_cost: Optional[int] = None
    smith_cost: Optional[int] = None
    can_smith: Optional[bool] = None
    dark_gold_max: Optional[int] = None
    reforge_item_ids: Optional[List[str]] = None
    harden_item_ids: Optional[List[str]] = None
    upgrade_item_ids: Optional[List[str]] = None
    smith_rewards: Optional[List[dict]] = None


class BlacksmithMinePromptData(_EventData):
    player: str
    npc: Optional[str] = None
    quest_type: int
    text: str


class BlacksmithExitPromptData(_EventData):
    player: str
    dark_gold: int
    dark_gold_max: int
    boss_beaten: bool
    quest_type: int
    text: str


class BlacksmithResultData(_EventData):
    player: str
    action: str
    favor: int
    npc: Optional[str] = None
    dark_gold: Optional[int] = None
    boss_beaten: Optional[bool] = None
    free_pickaxe: Optional[bool] = None
    item: Optional[str] = None
    item_name: Optional[str] = None
    consumed: Optional[str] = None
    level: Optional[int] = None
    cost: Optional[int] = None
    choice_index: Optional[int] = None
    gold: Optional[int] = None


class GhostQuestProcessedData(_EventData):
    # Ghost.Quest.process() (Ghost.java:367-385): fires when the quest boss
    # dies, not when the reward is claimed. This is the client's cue to stop
    # the sewers_tense music and resume the ambient track (SewerLevel.
    # playLevelMusic() gates on Quest.active(), which turns false here).
    pass


class TeleportData(_EventData):
    player: Optional[str] = None
    mob: Optional[str] = None
    x: int
    y: int


class MirrorImageData(_EventData):
    player: str
    clones: List[str]


class GhostSummonData(_EventData):
    player: str
    ghost_id: str
    x: int
    y: int


class GhostDirectData(_EventData):
    player: str
    ghost_id: str
    x: int
    y: int


class GhostGearOpenData(_EventData):
    player: str
    rose_id: str
    ghost_id: str
    ghost_hp: int
    ghost_max_hp: int
    weapon: Optional[dict] = None
    armor: Optional[dict] = None


class ScrollSelectTargetData(_EventData):
    player: str
    scroll_id: str
    scroll_kind: str
    candidates: List[str]


class DartOptionsData(_EventData):
    player: str
    mode: str
    dart_id: str
    result_name: str
    dart_quantity: int
    seed_id: Optional[str] = None
    result_locale_key: Optional[str] = None
    result_desc: Optional[str] = None
    max_to_tip: Optional[int] = None
    max_seeds: Optional[int] = None
    single_darts: Optional[int] = None
    can_tip_all: Optional[bool] = None


class ShockingProcData(_EventData):
    source: str
    defender: str
    defender_x: int
    defender_y: int
    chain_targets: List[dict]


class LightningArcData(_EventData):
    source_x: int
    source_y: int
    target_x: int
    target_y: int


class SummonData(_EventData):
    id: str
    x: int
    y: int
    name: str


class ZapData(_EventData):
    player: str
    item: str
    cursed_effect: str


class CorruptedData(_EventData):
    target: str


class CursedWandStubData(_EventData):
    effect: str
    player: str


class PushData(_EventData):
    target: str
    x: int
    y: int


class TerrainChangeData(_EventData):
    x: int
    y: int
    tile: int


class ItemDropData(_EventData):
    x: int
    y: int
    item: str
    kind: str


class BlobUpdateData(_EventData):
    id: str
    type: str
    cells: List[Tuple[int, int, int]]
    # Origin cell of the blob; LOS-scopes the update to players who can see it.
    x: Optional[int] = None
    y: Optional[int] = None


class BlobDepletedData(_EventData):
    id: str
    x: Optional[int] = None
    y: Optional[int] = None


class StateEffectData(_EventData):
    entity_id: str
    effect: str
    x: int
    y: int


class FireImbueActivatedData(_EventData):
    player: str
    x: int
    y: int


class InfernoActivatedData(_EventData):
    x: int
    y: int


class SacrificialFireData(_EventData):
    x: int
    y: int


class SacrificeUnworthyData(_EventData):
    x: int
    y: int


class SacrificeFeedData(_EventData):
    x: int
    y: int


class SacrificeRewardData(_EventData):
    x: int
    y: int


class LeafBurstData(_EventData):
    x: int
    y: int


class GeyserSplashData(_EventData):
    x: int
    y: int


class SpellSpriteData(_EventData):
    x: int
    y: int
    index: int


class EyeChargeData(_EventData):
    mob: str
    target_x: int
    target_y: int


class EyeDeathRayData(_EventData):
    mob: str
    source_x: int
    source_y: int
    target_x: int
    target_y: int


class SpawnData(_EventData):
    target: str
    floor_id: int
    is_resurrect: Optional[bool] = None
    hp: Optional[int] = None
    respawns_used: Optional[int] = None
    max_respawns: Optional[int] = None


class EquipCursedData(_EventData):
    player_id: str = ""
    x: int = 0
    y: int = 0


class YogJoinPromptData(_EventData):
    initiator_id: str
    initiator_name: str


class YogPartyStatusData(_EventData):
    initiator_id: str
    pending_names: List[str]
    declined_names: List[str]
    approved_names: List[str]
    can_decide: bool


class YogPromptCloseData(_EventData):
    pass


class YogArenaSealedData(_EventData):
    x: int
    y: int


class YogArenaUnsealedData(_EventData):
    custom_tiles: list
    custom_walls: list


class YogFightStartedData(_EventData):
    mob: str


class YogPhaseChangeData(_EventData):
    mob: str
    phase: int
    view_distance: Optional[int] = None


class YogFinalPhaseData(_EventData):
    mob: str


class YogViewDistanceData(_EventData):
    view_distance: int


class YogShadowBurstData(_EventData):
    # [[x, y, particle count], ...] -- CellEmitter.burst(ShadowParticle.UP, n)
    cells: List[List[int]]


class YogFistSpawnData(_EventData):
    mob: str
    fist: str
    cls: str
    x: int
    y: int
    from_x: int
    from_y: int


class YogTargetedCellsData(_EventData):
    mob: str
    cells: List[List[int]]
    color: int
    duration_ms: int


class TargetedCellsData(_EventData):
    cells: List[List[int]]
    color: str
    duration: float


class YogDeathRayData(_EventData):
    mob: str
    sx: int
    sy: int
    ends: List[List[int]]
    hits: List[str]


class MobSpawnData(_EventData):
    mob: str
    cls: str
    x: int
    y: int
    from_x: Optional[int] = None
    from_y: Optional[int] = None


class FistZapData(_EventData):
    mob: str
    kind: str
    bolt: str
    x: int
    y: int
    target_x: int
    target_y: int


class StatusTextData(_EventData):
    target: str
    key: str
    kind: str
    x: int
    y: int
    value: Optional[str] = None


class TerrainBurstData(_EventData):
    cells: List[List[int]]
    kind: str


class RipperLeapPrepData(_EventData):
    mob: str
    x: int
    y: int
    color: int
    duration_ms: int


class RipperLeapData(_EventData):
    mob: str
    from_x: int
    from_y: int
    x: int
    y: int
    end_x: int
    end_y: int
    victim: Optional[str] = None
    hit: Optional[bool] = None


# event "type" -> payload model. Used by the opt-in dev validation hook.
EVENT_MODELS = {
    "ATTACK": AttackData,
    "MISS": MissData,
    "DAMAGE": DamageData,
    "DEATH": DeathData,
    "MOVE": MoveData,
    "MOVE_RESULT": MoveResultData,
    "RANGED_ATTACK": RangedAttackData,
    "PLAY_SOUND": PlaySoundData,
    "SEARCH": SearchData,
    "HEAL": HealData,
    "TRAP_TRIGGERED": TrapTriggeredData,
    "PLANT_TRIGGERED": PlantTriggeredData,
    "DRINK": DrinkData,
    "READ": ReadData,
    "PLAY_ANIMATION": PlayAnimationData,
    "MAP_PATCH": MapPatchData,
    "ITEMS_DESTROYED": ItemsDestroyedData,
    "PICKUP": PickupData,
    "DROP": DropData,
    "COLLECT_DEW": CollectDewData,
    "PICKUP_GOLD": PickupGoldData,
    "PICKUP_ENERGY": PickupEnergyData,
    "GOLD_DROP": GoldDropData,
    "PICKUP_KEY": PickupKeyData,
    "SHOP_OPEN": ShopOpenData,
    "OPEN_ALCHEMY": OpenAlchemyData,
    "SHOP_BUY": ShopBuyData,
    "SHOP_SELL": ShopSellData,
    "STAIRS_DOWN": StairsDownData,
    "STAIRS_UP": StairsUpData,
    "REVIVE": ReviveData,
    "UNLOCK": UnlockData,
    "LEVEL_UP": LevelUpData,
    "SUBCLASS_CHOSEN": SubclassChosenData,
    "TALENT_UPGRADED": TalentUpgradedData,
    "SUBCLASS_CHOICE_AVAILABLE": SubclassChoiceAvailableData,
    "ARMOR_ABILITY_CHOICE_AVAILABLE": ArmorAbilityChoiceAvailableData,
    "COMBO_UPDATE": ComboUpdateData,
    "COMBO_MOVE_UNLOCKED": ComboMoveUnlockedData,
    "BERSERK_ACTIVATED": BerserkActivatedData,
    "RAGE_CHANGED": RageChangedData,
    "AFFIX_SEAL": AffixSealData,
    "SEAL_AFFIX_CHOICE_AVAILABLE": SealAffixChoiceAvailableData,
    "SEAL_PROMPT": SealPromptData,
    "METAMORPH_OPEN": MetamorphOpenData,
    "METAMORPH_OPTIONS": MetamorphOptionsData,
    "TALENT_METAMORPHED": TalentMetamorphData,
    "DIVINE_INSPIRATION": DivineInspirationData,
    "BOSS_SLAIN": BossSlainData,
    "TENGU_BADGE_QUALIFIED": TenguBadgeQualifiedData,
    "GOO_BADGE_QUALIFIED": GooBadgeQualifiedData,
    "CHASM_PROMPT": ChasmPromptData,
    "TENGU_JOIN_PROMPT": TenguJoinPromptData,
    "TENGU_PARTY_STATUS": TenguPartyStatusData,
    "TENGU_PROMPT_CLOSE": TenguPromptCloseData,
    "DWARF_KING_JOIN_PROMPT": DwarfKingJoinPromptData,
    "DWARF_KING_PARTY_STATUS": DwarfKingPartyStatusData,
    "DWARF_KING_PROMPT_CLOSE": DwarfKingPromptCloseData,
    "YOG_JOIN_PROMPT": YogJoinPromptData,
    "YOG_PARTY_STATUS": YogPartyStatusData,
    "YOG_PROMPT_CLOSE": YogPromptCloseData,
    "YOG_ARENA_SEALED": YogArenaSealedData,
    "YOG_ARENA_UNSEALED": YogArenaUnsealedData,
    "YOG_FIGHT_STARTED": YogFightStartedData,
    "YOG_PHASE_CHANGE": YogPhaseChangeData,
    "YOG_FINAL_PHASE": YogFinalPhaseData,
    "YOG_VIEW_DISTANCE": YogViewDistanceData,
    "YOG_SHADOW_BURST": YogShadowBurstData,
    "YOG_FIST_SPAWN": YogFistSpawnData,
    "YOG_TARGETED_CELLS": YogTargetedCellsData,
    "TARGETED_CELLS": TargetedCellsData,
    "YOG_DEATH_RAY": YogDeathRayData,
    "MOB_SPAWN": MobSpawnData,
    "FIST_ZAP": FistZapData,
    "STATUS_TEXT": StatusTextData,
    "TERRAIN_BURST": TerrainBurstData,
    "RIPPER_LEAP_PREP": RipperLeapPrepData,
    "RIPPER_LEAP": RipperLeapData,
    "CHASM_FALL": ChasmFallData,
    "SCREEN_SHAKE": ScreenShakeData,
    "MOB_CHASM_FALL": MobChasmFallData,
    "IMP_DIALOGUE": ImpDialogueData,
    "RAT_KING_DIALOGUE": RatKingDialogueData,
    "MOB_NOTICE": MobNoticeData,
    "RATLOMACY": RatlomacyData,
    "IMP_REWARD": ImpRewardData,
    "GHOST_DIALOGUE": GhostDialogueData,
    "GHOST_REWARD": GhostRewardData,
    "WANDMAKER_DIALOGUE": WandmakerDialogueData,
    "WANDMAKER_REWARD": WandmakerRewardData,
    "BLACKSMITH_DIALOGUE": BlacksmithDialogueData,
    "BLACKSMITH_MINE_PROMPT": BlacksmithMinePromptData,
    "BLACKSMITH_EXIT_PROMPT": BlacksmithExitPromptData,
    "BLACKSMITH_RESULT": BlacksmithResultData,
    "GHOST_QUEST_PROCESSED": GhostQuestProcessedData,
    "GHOST_SUMMON": GhostSummonData,
    "GHOST_DIRECT": GhostDirectData,
    "GHOST_GEAR_OPEN": GhostGearOpenData,
    "SCROLL_SELECT_TARGET": ScrollSelectTargetData,
    "DART_OPTIONS": DartOptionsData,
    "TELEPORT": TeleportData,
    "MIRROR_IMAGE": MirrorImageData,
    "SHOCKING_PROC": ShockingProcData,
    "LIGHTNING_ARC": LightningArcData,
    "SUMMON": SummonData,
    "ZAP": ZapData,
    "CORRUPTED": CorruptedData,
    "CURSED_WAND_STUB": CursedWandStubData,
    "PUSH": PushData,
    "TERRAIN_CHANGE": TerrainChangeData,
    "ITEM_DROP": ItemDropData,
    "MESSAGE": MessageData,
    "CHAT": ChatData,
    "BLOB_UPDATE": BlobUpdateData,
    "BLOB_DEPLETED": BlobDepletedData,
    "STATE_EFFECT": StateEffectData,
    "FIRE_IMBUE_ACTIVATED": FireImbueActivatedData,
    "INFERNO_ACTIVATED": InfernoActivatedData,
    "SACRIFICIAL_FIRE": SacrificialFireData,
    "SACRIFICE_UNWORTHY": SacrificeUnworthyData,
    "SACRIFICE_FEED": SacrificeFeedData,
    "SACRIFICE_REWARD": SacrificeRewardData,
    "LEAF_BURST": LeafBurstData,
    "GEYSER_SPLASH": GeyserSplashData,
    "SPELL_SPRITE": SpellSpriteData,
    "EYE_CHARGE": EyeChargeData,
    "EYE_DEATH_RAY": EyeDeathRayData,
    "TOAST": ToastData,
    "ALCHEMY_PREVIEW_RESULT": AlchemyPreviewResultData,
    "ALCHEMY_BREWED": AlchemyBrewedData,
    "ALCHEMY_ENERGIZED": AlchemyEnergizedData,
    "TRINKET_CHOICE": TrinketChoiceData,
    "TOOLKIT_BREW": ToolkitBrewData,
    "TOOLKIT_ENERGIZE_PROMPT": ToolkitEnergizePromptData,
    "TOOLKIT_ENERGIZED": ToolkitEnergizedData,
    "BOMB_LIT": BombLitData,
    "BOMB_BLAST": BombBlastData,
    "SPAWN": SpawnData,
    "EQUIP_CURSED": EquipCursedData,
    "VICTORY": VictoryData,
    "RUN_ENDED": RunEndedData,
    "AMULET_SCENE": AmuletSceneData,
    "ASCEND_PROMPT": AscendPromptData,
    "BADGE_UNLOCKED": BadgeUnlockedData,
    "ELMO_BURST": ElmoBurstData,
}
