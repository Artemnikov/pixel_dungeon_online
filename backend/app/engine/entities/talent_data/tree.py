"""SPD talent trees: which talents a hero has, by tier, in SPD order.

Mirrors `Talent.initClassTalents` / `initSubclassTalents` / `initArmorTalents`
and each `ArmorAbility.talents()`. A hero's tree is rebuilt from these tables
(plus Scroll of Metamorphosis replacements), never stored; points live
separately in `TalentInfo.talents`.
"""

from __future__ import annotations

from typing import Dict, Mapping, Optional, Tuple

from app.engine.entities.talent_enum import ArmorAbilityType, Subclass, Talent

T = Talent
A = ArmorAbilityType
S = Subclass

CLASS_TALENTS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]]] = {
    "warrior": (
        (T.HEARTY_MEAL, T.VETERANS_INTUITION, T.PROVOKED_ANGER, T.IRON_WILL),
        (T.IRON_STOMACH, T.LIQUID_WILLPOWER, T.RUNIC_TRANSFERENCE, T.LETHAL_MOMENTUM, T.IMPROVISED_PROJECTILES),
        (T.HOLD_FAST, T.STRONGMAN),
    ),
    "mage": (
        (T.EMPOWERING_MEAL, T.SCHOLARS_INTUITION, T.LINGERING_MAGIC, T.BACKUP_BARRIER),
        (T.ENERGIZING_MEAL, T.INSCRIBED_POWER, T.WAND_PRESERVATION, T.ARCANE_VISION, T.SHIELD_BATTERY),
        (T.DESPERATE_POWER, T.ALLY_WARP),
    ),
    "rogue": (
        (T.CACHED_RATIONS, T.THIEFS_INTUITION, T.SUCKER_PUNCH, T.PROTECTIVE_SHADOWS),
        (T.MYSTICAL_MEAL, T.INSCRIBED_STEALTH, T.WIDE_SEARCH, T.SILENT_STEPS, T.ROGUES_FORESIGHT),
        (T.ENHANCED_RINGS, T.LIGHT_CLOAK),
    ),
    "huntress": (
        (T.NATURES_BOUNTY, T.SURVIVALISTS_INTUITION, T.FOLLOWUP_STRIKE, T.NATURES_AID),
        (T.INVIGORATING_MEAL, T.LIQUID_NATURE, T.REJUVENATING_STEPS, T.HEIGHTENED_SENSES, T.DURABLE_PROJECTILES),
        (T.POINT_BLANK, T.SEER_SHOT),
    ),
    "duelist": (
        (T.STRENGTHENING_MEAL, T.ADVENTURERS_INTUITION, T.PATIENT_STRIKE, T.AGGRESSIVE_BARRIER),
        (T.FOCUSED_MEAL, T.LIQUID_AGILITY, T.WEAPON_RECHARGING, T.LETHAL_HASTE, T.SWIFT_EQUIP),
        (T.PRECISE_ASSAULT, T.DEADLY_FOLLOWUP),
    ),
    "cleric": (
        (T.SATIATED_SPELLS, T.HOLY_INTUITION, T.SEARING_LIGHT, T.SHIELD_OF_LIGHT),
        (T.ENLIGHTENING_MEAL, T.RECALL_INSCRIPTION, T.SUNRAY, T.DIVINE_SENSE, T.BLESS),
        (T.CLEANSE, T.LIGHT_READING),
    ),
}

CLASS_SUBCLASSES: Dict[str, Tuple[str, ...]] = {
    "warrior": (S.BERSERKER, S.GLADIATOR),
    "mage": (S.BATTLEMAGE, S.WARLOCK),
    "rogue": (S.ASSASSIN, S.FREERUNNER),
    "huntress": (S.SNIPER, S.WARDEN),
    "duelist": (S.CHAMPION, S.MONK),
    "cleric": (S.PRIEST, S.PALADIN),
}

SUBCLASS_TALENTS: Dict[str, Tuple[str, ...]] = {
    S.BERSERKER: (T.ENDLESS_RAGE, T.DEATHLESS_FURY, T.ENRAGED_CATALYST),
    S.GLADIATOR: (T.CLEAVE, T.LETHAL_DEFENSE, T.ENHANCED_COMBO),
    S.BATTLEMAGE: (T.EMPOWERED_STRIKE, T.MYSTICAL_CHARGE, T.EXCESS_CHARGE),
    S.WARLOCK: (T.SOUL_EATER, T.SOUL_SIPHON, T.NECROMANCERS_MINIONS),
    S.ASSASSIN: (T.ENHANCED_LETHALITY, T.ASSASSINS_REACH, T.BOUNTY_HUNTER),
    S.FREERUNNER: (T.EVASIVE_ARMOR, T.PROJECTILE_MOMENTUM, T.SPEEDY_STEALTH),
    S.SNIPER: (T.FARSIGHT, T.SHARED_ENCHANTMENT, T.SHARED_UPGRADES),
    S.WARDEN: (T.DURABLE_TIPS, T.BARKSKIN, T.SHIELDING_DEW),
    S.CHAMPION: (T.VARIED_CHARGE, T.TWIN_UPGRADES, T.COMBINED_LETHALITY),
    S.MONK: (T.UNENCUMBERED_SPIRIT, T.MONASTIC_VIGOR, T.COMBINED_ENERGY),
    S.PRIEST: (T.HOLY_LANCE, T.HALLOWED_GROUND, T.MNEMONIC_PRAYER),
    S.PALADIN: (T.LAY_ON_HANDS, T.AURA_OF_PROTECTION, T.WALL_OF_LIGHT),
}

# SPD HeroClass.armorAbilities().
CLASS_ABILITIES: Dict[str, Tuple[str, ...]] = {
    "warrior": (A.HEROIC_LEAP, A.SHOCKWAVE, A.ENDURE),
    "mage": (A.ELEMENTAL_BLAST, A.WILD_MAGIC, A.WARP_BEACON),
    "rogue": (A.SMOKE_BOMB, A.DEATH_MARK, A.SHADOW_CLONE),
    "huntress": (A.SPECTRAL_BLADES, A.NATURES_POWER, A.SPIRIT_HAWK),
    "duelist": (A.CHALLENGE, A.ELEMENTAL_STRIKE, A.FEINT),
    "cleric": (A.ASCENDED_FORM, A.TRINITY, A.POWER_OF_MANY),
}

# SPD ArmorAbility.talents().
ARMOR_ABILITY_TALENTS: Dict[str, Tuple[str, ...]] = {
    A.HEROIC_LEAP: (T.BODY_SLAM, T.IMPACT_WAVE, T.DOUBLE_JUMP, T.HEROIC_ENERGY),
    A.SHOCKWAVE: (T.EXPANDING_WAVE, T.STRIKING_WAVE, T.SHOCK_FORCE, T.HEROIC_ENERGY),
    A.ENDURE: (T.SUSTAINED_RETRIBUTION, T.SHRUG_IT_OFF, T.EVEN_THE_ODDS, T.HEROIC_ENERGY),
    A.ELEMENTAL_BLAST: (T.BLAST_RADIUS, T.ELEMENTAL_POWER_TALENT, T.REACTIVE_BARRIER, T.HEROIC_ENERGY),
    A.WILD_MAGIC: (T.WILD_POWER, T.FIRE_EVERYTHING, T.CONSERVED_MAGIC, T.HEROIC_ENERGY),
    A.WARP_BEACON: (T.TELEFRAG, T.REMOTE_BEACON, T.LONGRANGE_WARP, T.HEROIC_ENERGY),
    A.SMOKE_BOMB: (T.HASTY_RETREAT, T.BODY_REPLACEMENT, T.SHADOW_STEP, T.HEROIC_ENERGY),
    A.DEATH_MARK: (T.FEAR_THE_REAPER, T.DEATHLY_DURABILITY, T.DOUBLE_MARK, T.HEROIC_ENERGY),
    A.SHADOW_CLONE: (T.SHADOW_BLADE, T.CLONED_ARMOR, T.PERFECT_COPY, T.HEROIC_ENERGY),
    A.SPECTRAL_BLADES: (T.FAN_OF_BLADES, T.PROJECTING_BLADES, T.SPIRIT_BLADES, T.HEROIC_ENERGY),
    A.NATURES_POWER: (T.GROWING_POWER, T.NATURES_WRATH, T.WILD_MOMENTUM, T.HEROIC_ENERGY),
    A.SPIRIT_HAWK: (T.EAGLE_EYE, T.GO_FOR_THE_EYES, T.SWIFT_SPIRIT, T.HEROIC_ENERGY),
    A.CHALLENGE: (T.CLOSE_THE_GAP, T.INVIGORATING_VICTORY, T.ELIMINATION_MATCH, T.HEROIC_ENERGY),
    A.ELEMENTAL_STRIKE: (T.ELEMENTAL_REACH, T.STRIKING_FORCE, T.DIRECTED_POWER, T.HEROIC_ENERGY),
    A.FEINT: (T.FEIGNED_RETREAT, T.EXPOSE_WEAKNESS, T.COUNTER_ABILITY, T.HEROIC_ENERGY),
    A.ASCENDED_FORM: (T.DIVINE_INTERVENTION, T.JUDGEMENT, T.FLASH, T.HEROIC_ENERGY),
    A.TRINITY: (T.BODY_FORM, T.MIND_FORM, T.SPIRIT_FORM, T.HEROIC_ENERGY),
    A.POWER_OF_MANY: (T.BEAMING_RAY, T.LIFE_LINK, T.STASIS, T.HEROIC_ENERGY),
    A.RATMOGRIFY: (T.RATSISTANCE, T.RATLOMACY, T.RATFORCEMENTS, T.HEROIC_ENERGY),
}

# Remake hero variants that play with a base class's talents.
CLASS_TALENT_BASE: Dict[str, str] = {
    "gnoll": "warrior",
    "skeleton": "warrior",
    "thief": "rogue",
    "rat": "rogue",
    "necromancer": "mage",
}

# SPD Talent.tierLevelThresholds.
TIER_THRESHOLDS: Tuple[int, ...] = (0, 2, 7, 13, 21, 31)
MAX_TALENT_TIERS = 4
TIER_MAX_POINTS: Dict[int, int] = {1: 2, 2: 2, 3: 3, 4: 4}

Tree = Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]]
_EMPTY: Tuple[str, ...] = ()


def base_class(class_type: str) -> str:
    return CLASS_TALENT_BASE.get(class_type, class_type)


def _tables() -> Tuple[Dict[str, int], Dict[str, Optional[str]], Dict[str, int]]:
    tier: Dict[str, int] = {}
    owner: Dict[str, Optional[str]] = {}
    order: Dict[str, int] = {}

    def put(tid: str, t: int, cls: Optional[str]) -> None:
        if tid not in order:
            order[tid] = len(order)
            tier[tid] = t
            owner[tid] = cls

    for cls, tiers in CLASS_TALENTS.items():
        for t, talents in enumerate(tiers, start=1):
            for tid in talents:
                put(tid, t, cls)
        for sub in CLASS_SUBCLASSES[cls]:
            for tid in SUBCLASS_TALENTS[sub]:
                put(tid, 3, cls)
        for ability in CLASS_ABILITIES[cls]:
            for tid in ARMOR_ABILITY_TALENTS[ability]:
                if tid != T.HEROIC_ENERGY:
                    put(tid, 4, cls)
    for tid in ARMOR_ABILITY_TALENTS[A.RATMOGRIFY]:
        put(tid, 4, None)
    return tier, owner, order


TALENT_TIER, TALENT_OWNER, SPD_ORDER = _tables()

SUBCLASS_OF: Dict[str, str] = {
    tid: sub for sub, talents in SUBCLASS_TALENTS.items() for tid in talents
}


def max_points(tid: str) -> int:
    return TIER_MAX_POINTS.get(TALENT_TIER.get(tid, 0), 0)


def build_tree(
    class_type: str,
    subclass: Optional[str],
    armor_ability: Optional[str],
    replacements: Mapping[str, str] = {},
) -> Tree:
    cls_tiers = CLASS_TALENTS.get(base_class(class_type))
    if cls_tiers is None:
        cls_tiers = (_EMPTY, _EMPTY, _EMPTY)
    t1, t2, t3 = (
        tuple(replacements.get(tid, tid) for tid in tier) for tier in cls_tiers
    )
    if subclass:
        t3 = t3 + SUBCLASS_TALENTS.get(subclass, _EMPTY)
    t4 = ARMOR_ABILITY_TALENTS.get(armor_ability, _EMPTY) if armor_ability else _EMPTY
    return t1, t2, t3, t4
