import type {
  SerializedItem,
  BlacksmithDialogueEvent,
  BlacksmithMinePromptEvent,
  BlacksmithExitPromptEvent,
  TrinityUseEvent,
  TrinitySelectEvent,
  AlchemyPreviewResultEvent,
  AlchemyBrewedEvent,
  AlchemyEnergizedEvent,
  TrinketChoiceEvent,
  ToolkitEnergizePromptEvent,
  ScoreBreakdown,
  VictoryEvent,
  RunEndedEvent,
  AmuletSceneEvent,
  BadgeUnlockedEvent,
} from '../../types/contract';

export interface GameCallbacksConfig {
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
  onYogJoinPrompt?: (data: { initiator_id: string; initiator_name: string }) => void;
  onYogPartyStatus?: (data: { initiator_id: string; pending_names: string[]; declined_names: string[]; approved_names: string[]; can_decide: boolean }) => void;
  onYogPromptClose?: () => void;
  onYogPhaseChange?: (data: { mob: string; phase: number }) => void;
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
  onRunVictory?: (data: VictoryEvent['data']) => void;
  onRunEnded?: (data: RunEndedEvent['data']) => void;
  onAmuletScene?: (data: AmuletSceneEvent['data']) => void;
  onAscendPrompt?: () => void;
  onBadgeUnlocked?: (data: BadgeUnlockedEvent['data']) => void;
  onPlayerDeath?: (data: {
    score_breakdown?: ScoreBreakdown;
    can_resurrect?: boolean;
    has_ankh?: boolean;
    respawns_used?: number;
    max_respawns?: number;
    loot_dropped?: boolean;
    death_cause?: string;
  }) => void;
  onAlchemyPreviewResult?: (data: AlchemyPreviewResultEvent['data']) => void;
  onAlchemyBrewed?: (data: AlchemyBrewedEvent['data']) => void;
  onAlchemyEnergized?: (data: AlchemyEnergizedEvent['data']) => void;
  onTrinketChoice?: (data: TrinketChoiceEvent['data']) => void;
  onToolkitEnergizePrompt?: (data: ToolkitEnergizePromptEvent['data']) => void;
  onOpenAlchemy?: () => void;
  onLoreNeeded?: (depth: number, finishTransition: () => void) => void;
}

export class GameCallbacks {
  private config: GameCallbacksConfig;

  constructor(config: GameCallbacksConfig = {}) {
    this.config = config;
  }

  public levelUp(data: { level: number; tier_unlocked?: number | null; talent_points?: Record<string, number>; can_choose_subclass: boolean; can_choose_armor_ability: boolean }): void {
    this.config.onLevelUp?.(data);
  }

  public subclassChoiceAvailable(data: { options: string[] }): void {
    this.config.onSubclassChoiceAvailable?.(data);
  }

  public armorAbilityChoiceAvailable(data: { options: string[] }): void {
    this.config.onArmorAbilityChoiceAvailable?.(data);
  }

  public imbueWandChoiceAvailable(data: { staff_id: string; candidates: string[] }): void {
    this.config.onImbueWandChoiceAvailable?.(data);
  }

  public sealAffixChoiceAvailable(data: { seal_id: string; candidates: string[] }): void {
    this.config.onSealAffixChoiceAvailable?.(data);
  }

  public sealPrompt(data: { prompt: string; armor_glyph: string; seal_glyph: string }): void {
    this.config.onSealPrompt?.(data);
  }

  public metamorphOpen(data: { by_id: boolean; choices: string[][] }): void {
    this.config.onMetamorphOpen?.(data);
  }

  public metamorphOptions(data: { old_talent: string; tier: number; options: string[] }): void {
    this.config.onMetamorphOptions?.(data);
  }

  public divineInspiration(data: { item: string; by_id: boolean; enabled: number[] }): void {
    this.config.onDivineInspiration?.(data);
  }

  public gooFightStarted(data: { mob: string }): void {
    this.config.onGooFightStarted?.(data);
  }

  public tenguFightStarted(data: { mob: string }): void {
    this.config.onTenguFightStarted?.(data);
  }

  public tenguJoinPrompt(data: { initiator_id: string; initiator_name: string }): void {
    this.config.onTenguJoinPrompt?.(data);
  }

  public tenguPartyStatus(data: { initiator_id: string; pending_names: string[]; declined_names: string[]; approved_names: string[]; can_decide: boolean }): void {
    this.config.onTenguPartyStatus?.(data);
  }

  public tenguPromptClose(): void {
    this.config.onTenguPromptClose?.();
  }

  public dwarfKingJoinPrompt(data: { initiator_id: string; initiator_name: string }): void {
    this.config.onDwarfKingJoinPrompt?.(data);
  }

  public dwarfKingPartyStatus(data: { initiator_id: string; pending_names: string[]; declined_names: string[]; approved_names: string[]; can_decide: boolean }): void {
    this.config.onDwarfKingPartyStatus?.(data);
  }

  public dwarfKingPromptClose(): void {
    this.config.onDwarfKingPromptClose?.();
  }

  public yogJoinPrompt(data: { initiator_id: string; initiator_name: string }): void {
    this.config.onYogJoinPrompt?.(data);
  }

  public yogPartyStatus(data: { initiator_id: string; pending_names: string[]; declined_names: string[]; approved_names: string[]; can_decide: boolean }): void {
    this.config.onYogPartyStatus?.(data);
  }

  public yogPromptClose(): void {
    this.config.onYogPromptClose?.();
  }

  public yogPhaseChange(data: { mob: string; phase: number }): void {
    this.config.onYogPhaseChange?.(data);
  }

  public dm300FightStarted(data: { mob: string }): void {
    this.config.onDM300FightStarted?.(data);
  }

  public dwarfKingFightStarted(data: { mob: string }): void {
    this.config.onDwarfKingFightStarted?.(data);
  }

  public dwarfKingPhase2(data: { mob: string }): void {
    this.config.onDwarfKingPhase2?.(data);
  }

  public dwarfKingPhase3(data: { mob: string }): void {
    this.config.onDwarfKingPhase3?.(data);
  }

  public yogFightStarted(data: { mob: string }): void {
    this.config.onYogFightStarted?.(data);
  }

  public yogFinalPhase(data: { mob: string }): void {
    this.config.onYogFinalPhase?.(data);
  }

  public bossSlain(data: { mob: string; depth: number; badge_image: number }): void {
    this.config.onBossSlain?.(data);
  }

  public shopOpen(data: { npc: string; stock: SerializedItem[]; gold: number }): void {
    this.config.onShopOpen?.(data);
  }

  public impDialogue(data: { npc: string; text: string; can_claim: boolean; tokens?: number | null }): void {
    this.config.onImpDialogue?.(data);
  }

  public ratKingDialogue(data: { npc: string }): void {
    this.config.onRatKingDialogue?.(data);
  }

  public ghostDialogue(data: { npc: string; text: string; can_claim: boolean; weapon?: SerializedItem | null; armor?: SerializedItem | null }): void {
    this.config.onGhostDialogue?.(data);
  }

  public ghostQuestGiven(): void {
    this.config.onGhostQuestGiven?.();
  }

  public ghostQuestProcessed(): void {
    this.config.onGhostQuestProcessed?.();
  }

  public ghostQuestComplete(): void {
    this.config.onGhostQuestComplete?.();
  }

  public wandmakerDialogue(data: { npc: string; text: string; can_claim: boolean; wand1?: SerializedItem | null; wand2?: SerializedItem | null }): void {
    this.config.onWandmakerDialogue?.(data);
  }

  public blacksmithDialogue(data: BlacksmithDialogueEvent['data']): void {
    this.config.onBlacksmithDialogue?.(data);
  }

  public blacksmithMinePrompt(data: BlacksmithMinePromptEvent['data']): void {
    this.config.onBlacksmithMinePrompt?.(data);
  }

  public blacksmithExitPrompt(data: BlacksmithExitPromptEvent['data']): void {
    this.config.onBlacksmithExitPrompt?.(data);
  }

  public ghostGearOpen(data: {
    player: string; rose_id: string; ghost_id: string;
    ghost_hp: number; ghost_max_hp: number;
    weapon?: Record<string, unknown> | null; armor?: Record<string, unknown> | null;
  }): void {
    this.config.onGhostGearOpen?.(data);
  }

  public chasmPrompt(data: { x: number; y: number }): void {
    this.config.onChasmPrompt?.(data);
  }

  public openAlchemy(): void {
    this.config.onOpenAlchemy?.();
  }

  public scrollSelectTarget(data: { player: string; scroll_id: string; scroll_kind: string; candidates: string[] }): void {
    this.config.onScrollSelectTarget?.(data);
  }

  public stoneSelectTarget(data: { player: string; stone_id: string; stone_kind: string; candidates: string[] }): void {
    this.config.onStoneSelectTarget?.(data);
  }

  public dartOptions(data: { player: string; mode: 'tip' | 'clean'; dart_id: string; seed_id?: string; result_name: string; result_locale_key?: string | null; result_desc?: string; dart_quantity: number; max_to_tip?: number; max_seeds?: number; single_darts?: number; can_tip_all?: boolean }): void {
    this.config.onDartOptions?.(data);
  }

  public stoneIntuitionPickItem(data: { player: string; stone_id: string; candidates: string[] }): void {
    this.config.onStoneIntuitionPickItem?.(data);
  }

  public stoneIntuitionGuessKind(data: { player: string; stone_id: string; item_id: string; possible_kinds: string[] }): void {
    this.config.onStoneIntuitionGuessKind?.(data);
  }

  public stoneAugmentSelect(data: { player: string; stone_id: string; candidates: string[] }): void {
    this.config.onStoneAugmentSelect?.(data);
  }

  public stoneAugmentPickItem(data: { player: string; stone_id: string; candidates: string[] }): void {
    this.config.onStoneAugmentPickItem?.(data);
  }

  public enchantChoiceAvailable(data: { scroll_id: string; target_id: string; is_weapon: boolean; options: string[] }): void {
    this.config.onEnchantChoiceAvailable?.(data);
  }

  public trinityUse(data: TrinityUseEvent['data']): void {
    this.config.onTrinityUse?.(data);
  }

  public trinitySelect(data: TrinitySelectEvent['data']): void {
    this.config.onTrinitySelect?.(data);
  }

  public alchemyPreviewResult(data: AlchemyPreviewResultEvent['data']): void {
    this.config.onAlchemyPreviewResult?.(data);
  }

  public alchemyBrewed(data: AlchemyBrewedEvent['data']): void {
    this.config.onAlchemyBrewed?.(data);
  }

  public alchemyEnergized(data: AlchemyEnergizedEvent['data']): void {
    this.config.onAlchemyEnergized?.(data);
  }

  public trinketChoice(data: TrinketChoiceEvent['data']): void {
    this.config.onTrinketChoice?.(data);
  }

  public toolkitEnergizePrompt(data: ToolkitEnergizePromptEvent['data']): void {
    this.config.onToolkitEnergizePrompt?.(data);
  }

  public runVictory(data: VictoryEvent['data']): void {
    this.config.onRunVictory?.(data);
  }

  public runEnded(data: RunEndedEvent['data']): void {
    this.config.onRunEnded?.(data);
  }

  public amuletScene(data: AmuletSceneEvent['data']): void {
    this.config.onAmuletScene?.(data);
  }

  public ascendPrompt(): void {
    this.config.onAscendPrompt?.();
  }

  public badgeUnlocked(data: BadgeUnlockedEvent['data']): void {
    this.config.onBadgeUnlocked?.(data);
  }

  public playerDeath(data: {
    score_breakdown?: ScoreBreakdown;
    can_resurrect?: boolean;
    has_ankh?: boolean;
    respawns_used?: number;
    max_respawns?: number;
    loot_dropped?: boolean;
    death_cause?: string;
  }): void {
    this.config.onPlayerDeath?.(data);
  }

  public loreNeeded(depth: number, finishTransition: () => void): void {
    this.config.onLoreNeeded?.(depth, finishTransition);
  }
}
