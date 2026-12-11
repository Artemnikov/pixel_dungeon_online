import type { Dispatch, SetStateAction } from 'react';
import type { Player, Mob, Difficulty, AmuletState } from '../../types/contract';
import type { BossInfo, MyStats, ClericSpellState } from '../types';
import type { Effect } from '../../types/generated/entities';
import { calculateMaxCharges } from '../../data/weaponSkills';

export interface HeroStateSetters {
  setMyStats: Dispatch<SetStateAction<MyStats>>;
  setInventory: Dispatch<SetStateAction<Player['inventory']>>;
  setEquippedItems: Dispatch<SetStateAction<{ weapon: Player['equipped_weapon']; wearable: Player['equipped_wearable'] }>>;
  setBelongings?: Dispatch<SetStateAction<Player['belongings'] | null>>;
  setQuickslot?: Dispatch<SetStateAction<Player['quickslot'] | null>>;
  setGold?: (gold: number) => void;
  setEnergy?: (energy: number) => void;
  setAmuletState?: (amuletState: AmuletState) => void;
  setBossInfo?: Dispatch<SetStateAction<BossInfo | null>>;
  setBossLurking?: (bossLurking: boolean) => void;
  setDifficulty?: (difficulty: Difficulty) => void;
}

function keepIfEqual<T>(next: T): (prev: T) => T {
  return (prev) => (prev === next || JSON.stringify(prev) === JSON.stringify(next) ? prev : next);
}

export class HeroStateSync {
  private setters: HeroStateSetters;

  constructor(setters: HeroStateSetters) {
    this.setters = setters;
  }

  public syncGold(gold: number): void {
    this.setters.setGold?.(gold);
  }

  public syncEnergy(energy: number): void {
    this.setters.setEnergy?.(energy);
  }

  public setDifficulty(difficulty: Difficulty): void {
    this.setters.setDifficulty?.(difficulty);
  }

  public syncAmulet(state: AmuletState): void {
    this.setters.setAmuletState?.(state);
  }

  public syncSelfPlayer(sp: Player): void {
    this.setters.setInventory(keepIfEqual<Player['inventory']>(sp.inventory || []));
    this.setters.setEquippedItems(keepIfEqual<{ weapon: Player['equipped_weapon']; wearable: Player['equipped_wearable'] }>({
      weapon: sp.equipped_weapon,
      wearable: sp.equipped_wearable,
    }));
    if (this.setters.setBelongings) this.setters.setBelongings(keepIfEqual<Player['belongings'] | null>(sp.belongings || null));
    if (this.setters.setQuickslot) this.setters.setQuickslot(keepIfEqual<Player['quickslot'] | null>(sp.quickslot || null));

    if (typeof sp.gold === 'number' && this.setters.setGold) this.setters.setGold(sp.gold);
    if (typeof sp.energy === 'number' && this.setters.setEnergy) this.setters.setEnergy(sp.energy);


    this.setters.setMyStats(keepIfEqual<MyStats>({
      hp: sp.hp,
      maxHp: sp.max_hp,
      name: sp.name,
      isDowned: sp.is_downed,
      isAdmin: sp.is_admin || false,
      isRegen: (sp.heal_left || 0) > 0,
      exp: sp.experience || 0,
      level: sp.level || 1,
      maxExp: 5 + (sp.level || 1) * 5,
      effects: sp.active_effects || [],
      classType: sp.class_type || 'warrior',
      avatarClass: (sp as { appearance_class?: string }).appearance_class || sp.class_type || 'warrior',
      armorTier: (() => { const a = sp.belongings?.armor; return a && 'tier' in a ? a.tier ?? 0 : 0; })(),
      shield: (sp.shields || []).reduce((sum: number, s: { amount?: number }) => sum + (s.amount || 0), 0),
      strength: sp.strength ?? 10,
      subclass: sp.subclass_info?.subclass || null,
      armorAbility: sp.armor_ability || null,
      armorCharge: sp.armor_charge || 0,
      armorAbilityCost: (sp as { armor_ability_cost?: number | null }).armor_ability_cost ?? null,
      berserkPower: sp.berserk_power || 0,
      invisible: sp.invisible || 0,
      prepTurns: sp.prep_turns || 0,
      momentumStacks: sp.momentum_stacks || 0,
      snipersMarkAction: sp.snipers_mark_action || null,
      comboCount: sp.combo_count || 0,
      weaponCharge: sp.weapon_charge || 0,
      maxWeaponCharges: (sp as { max_weapon_charges?: number }).max_weapon_charges ?? calculateMaxCharges(sp.level || 1, sp.subclass_info?.subclass),
      finisherReady: sp.finisher_ready || false,
      clericSpells: (sp as { cleric_spells?: ClericSpellState[] }).cleric_spells || [],
      clericQuickSpell: sp.cleric_quick_spell || null,
      pos: sp.pos ? { x: sp.pos.x, y: sp.pos.y } : null,
      talentLevels: sp.subclass_info?.talent_info?.talents || {},
      talentPoints: sp.subclass_info?.talent_points || {},
      bonusTalentPoints: sp.subclass_info?.bonus_talent_points || {},
      metamorphedTalents: sp.subclass_info?.metamorphed_talents || {},
      talentTree: (sp as { talent_tree?: string[][] }).talent_tree || [],
      keys: sp.keys || [],
      guidePages: sp.guide_pages || [],
      respawnsUsed: sp.respawns_used ?? 0,
      faction: sp.faction || 'player',
    }));
  }

  public syncStatsFromPlayer(p: Player): void {
    this.setters.setMyStats(prev => {
      const level = p.level || prev.level;
      const next = {
        hp: p.hp,
        maxHp: p.max_hp,
        level,
        maxExp: 5 + level * 5,
        isDowned: p.is_downed,
        isRegen: (p.heal_left || 0) > 0,
        shield: (p.shields || []).reduce((sum: number, s: { amount?: number }) => sum + (s.amount || 0), 0),
        faction: p.faction || prev.faction || 'player',
      };
      const pos = p.pos ? { x: p.pos.x, y: p.pos.y } : prev.pos;
      const unchanged =
        (Object.keys(next) as Array<keyof typeof next>).every(k => prev[k] === next[k]) &&
        pos?.x === prev.pos?.x &&
        pos?.y === prev.pos?.y;
      return unchanged ? prev : { ...prev, ...next, pos };
    });
  }

  public syncBossInfo(mobs: Mob[]): void {
    if (!this.setters.setBossInfo) return;
    // Yog's fists are type "boss" too; SPD's boss bar stays on Yog-Dzewa.
    // ...and BossHealthBar.assignBoss only happens in YogDzewa.notice().
    const bosses = (mobs || []).filter(m => m.type === 'boss' && m.is_alive !== false
      && !(m.name === 'Yog-Dzewa' && (m as { fight_started?: boolean }).fight_started === false));
    const boss = bosses.find(m => !(m as { yog_id?: string }).yog_id) ?? bosses[0];
    this.setters.setBossInfo(keepIfEqual<BossInfo | null>(boss ? {
      name: boss.name,
      hp: boss.hp,
      maxHp: boss.max_hp,
      shield: (boss.shields || []).reduce((sum, s) => sum + (s.amount || 0), 0),
      supercharged: (boss as { supercharged?: boolean }).supercharged,
      pylonsActivated: (boss as { pylons_activated?: number }).pylons_activated,
      effects: (boss as { effects?: Effect[] }).effects || [],
    } : null));
  }

  /** `hallsArenaPending`: the Halls boss arena is not yet won and Yog-Dzewa
   *  has not noticed anyone (HallsBossLevel.playLevelMusic: silent until then). */
  public syncBossLurking(mobs: Mob[], hallsArenaPending = false): void {
    if (!this.setters.setBossLurking) return;
    const isBossLurking = hallsArenaPending
      || (mobs || []).some(m => m.is_alive !== false && (m as { fight_started?: boolean }).fight_started === false);
    this.setters.setBossLurking(isBossLurking);
  }
}
