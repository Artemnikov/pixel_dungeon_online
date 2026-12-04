from typing import Dict, Optional

from app.engine.entities.talent_enum import Subclass, Talent


# Maps talent name → (max_points, tier, subclass_required_or_None)
ROGUE_TALENT_DEFS: Dict[str, tuple[int, int, Optional[str]]] = {
    # Tier 1
    Talent.CACHED_RATIONS: (2, 1, None),
    Talent.THIEFS_INTUITION: (2, 1, None),
    Talent.SUCKER_PUNCH: (2, 1, None),
    Talent.PROTECTIVE_SHADOWS: (2, 1, None),
    # Tier 2
    Talent.MYSTICAL_MEAL: (2, 2, None),
    Talent.INSCRIBED_STEALTH: (2, 2, None),
    Talent.WIDE_SEARCH: (2, 2, None),
    Talent.SILENT_STEPS: (2, 2, None),
    Talent.ROGUES_FORESIGHT: (2, 2, None),
    # Tier 3 — class
    Talent.ENHANCED_RINGS: (3, 3, None),
    Talent.LIGHT_CLOAK: (3, 3, None),
    # Tier 3 — Assassin
    Talent.ENHANCED_LETHALITY: (3, 3, Subclass.ASSASSIN),
    Talent.ASSASSINS_REACH: (3, 3, Subclass.ASSASSIN),
    Talent.BOUNTY_HUNTER: (3, 3, Subclass.ASSASSIN),
    # Tier 3 — Freerunner
    Talent.EVASIVE_ARMOR: (3, 3, Subclass.FREERUNNER),
    Talent.PROJECTILE_MOMENTUM: (3, 3, Subclass.FREERUNNER),
    Talent.SPEEDY_STEALTH: (3, 3, Subclass.FREERUNNER),
    # Tier 4 — Smoke Bomb
    Talent.HASTY_RETREAT: (4, 4, None),
    Talent.BODY_REPLACEMENT: (4, 4, None),
    Talent.SHADOW_STEP: (4, 4, None),
    # Tier 4 — Death Mark
    Talent.FEAR_THE_REAPER: (4, 4, None),
    Talent.DEATHLY_DURABILITY: (4, 4, None),
    Talent.DOUBLE_MARK: (4, 4, None),
    # Tier 4 — Shadow Clone
    Talent.SHADOW_BLADE: (4, 4, None),
    Talent.CLONED_ARMOR: (4, 4, None),
    Talent.PERFECT_COPY: (4, 4, None),
}

ROGUE_TALENT_CLASS_REQ: Dict[str, str] = {
    Talent.CACHED_RATIONS: "rogue", Talent.THIEFS_INTUITION: "rogue",
    Talent.SUCKER_PUNCH: "rogue", Talent.PROTECTIVE_SHADOWS: "rogue",
    Talent.MYSTICAL_MEAL: "rogue", Talent.INSCRIBED_STEALTH: "rogue",
    Talent.WIDE_SEARCH: "rogue", Talent.SILENT_STEPS: "rogue", Talent.ROGUES_FORESIGHT: "rogue",
    Talent.ENHANCED_RINGS: "rogue", Talent.LIGHT_CLOAK: "rogue",
    Talent.HASTY_RETREAT: "rogue", Talent.BODY_REPLACEMENT: "rogue", Talent.SHADOW_STEP: "rogue",
    Talent.FEAR_THE_REAPER: "rogue", Talent.DEATHLY_DURABILITY: "rogue", Talent.DOUBLE_MARK: "rogue",
    Talent.SHADOW_BLADE: "rogue", Talent.CLONED_ARMOR: "rogue", Talent.PERFECT_COPY: "rogue",
}

ROGUE_TALENT_TITLES: Dict[str, str] = {
    Talent.CACHED_RATIONS: "Cached Rations",
    Talent.THIEFS_INTUITION: "Thief's Intuition",
    Talent.SUCKER_PUNCH: "Sucker Punch",
    Talent.PROTECTIVE_SHADOWS: "Protective Shadows",
    Talent.MYSTICAL_MEAL: "Mystical Meal",
    Talent.INSCRIBED_STEALTH: "Inscribed Stealth",
    Talent.WIDE_SEARCH: "Wide Search",
    Talent.SILENT_STEPS: "Silent Steps",
    Talent.ROGUES_FORESIGHT: "Rogue's Foresight",
    Talent.ENHANCED_RINGS: "Enhanced Rings",
    Talent.LIGHT_CLOAK: "Light Cloak",
    Talent.ENHANCED_LETHALITY: "Enhanced Lethality",
    Talent.ASSASSINS_REACH: "Assassin's Reach",
    Talent.BOUNTY_HUNTER: "Bounty Hunter",
    Talent.EVASIVE_ARMOR: "Evasive Armor",
    Talent.PROJECTILE_MOMENTUM: "Projectile Momentum",
    Talent.SPEEDY_STEALTH: "Speedy Stealth",
    Talent.HASTY_RETREAT: "Hasty Retreat",
    Talent.BODY_REPLACEMENT: "Body Replacement",
    Talent.SHADOW_STEP: "Shadow Step",
    Talent.FEAR_THE_REAPER: "Fear the Reaper",
    Talent.DEATHLY_DURABILITY: "Deathly Durability",
    Talent.DOUBLE_MARK: "Double Mark",
    Talent.SHADOW_BLADE: "Shadow Blade",
    Talent.CLONED_ARMOR: "Cloned Armor",
    Talent.PERFECT_COPY: "Perfect Copy",
}

ROGUE_TALENT_DESCRIPTIONS: Dict[str, str] = {
    Talent.CACHED_RATIONS: "Chests with supply rations on early floors",
    Talent.THIEFS_INTUITION: "Rings identify faster and on sight",
    Talent.SUCKER_PUNCH: "First surprise hit on a foe deals bonus damage",
    Talent.PROTECTIVE_SHADOWS: "Gain shielding while invisible",
    Talent.MYSTICAL_MEAL: "Food recharges artifacts",
    Talent.INSCRIBED_STEALTH: "Reading a scroll grants invisibility",
    Talent.WIDE_SEARCH: "Search reaches further",
    Talent.SILENT_STEPS: "Sleeping enemies don't notice you from afar",
    Talent.ROGUES_FORESIGHT: "Sense secret rooms on a floor",
    Talent.ENHANCED_RINGS: "Using an artifact boosts your rings",
    Talent.LIGHT_CLOAK: "Use the cloak unequipped, charging slower",
    Talent.ENHANCED_LETHALITY: "Preparation assassinates sturdier foes",
    Talent.ASSASSINS_REACH: "Preparation blinks further",
    Talent.BOUNTY_HUNTER: "Prepared kills drop more loot",
    Talent.EVASIVE_ARMOR: "Freerunning: evasion from excess strength",
    Talent.PROJECTILE_MOMENTUM: "Freerunning: thrown weapons hit harder",
    Talent.SPEEDY_STEALTH: "Invisibility builds momentum and speed",
    Talent.HASTY_RETREAT: "Smoke Bomb grants haste and invisibility",
    Talent.BODY_REPLACEMENT: "Smoke Bomb leaves a wooden decoy",
    Talent.SHADOW_STEP: "Smoke Bomb while invisible is cheap and instant",
    Talent.FEAR_THE_REAPER: "Marked foes at 0 HP are crippled and feared",
    Talent.DEATHLY_DURABILITY: "Marked kills shield you",
    Talent.DOUBLE_MARK: "A second mark is cheaper",
    Talent.SHADOW_BLADE: "Clone deals more damage",
    Talent.CLONED_ARMOR: "Clone gains your armor",
    Talent.PERFECT_COPY: "Clone has more HP",
}
