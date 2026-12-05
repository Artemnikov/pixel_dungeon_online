# Copyright (C) 2026 ArtemNikov
#
"""Duelist talent definitions, requirements, titles, and descriptions."""
from typing import Dict, Optional

from app.engine.entities.talent_enum import Subclass, Talent


# Maps talent name → (max_points, tier, subclass_required_or_None)
DUELIST_TALENT_DEFS: Dict[str, tuple[int, int, Optional[str]]] = {
    # Tier 1 (2 max points, tier 1)
    Talent.STRENGTHENING_MEAL: (2, 1, None),
    Talent.ADVENTURERS_INTUITION: (2, 1, None),
    Talent.PATIENT_STRIKE: (2, 1, None),
    Talent.AGGRESSIVE_BARRIER: (2, 1, None),

    # Tier 2 (2 max points, tier 2)
    Talent.FOCUSED_MEAL: (2, 2, None),
    Talent.LIQUID_AGILITY: (2, 2, None),
    Talent.WEAPON_RECHARGING: (2, 2, None),
    Talent.LETHAL_HASTE: (2, 2, None),
    Talent.SWIFT_EQUIP: (2, 2, None),

    # Tier 3 — Class Universal (3 max points, tier 3)
    Talent.PRECISE_ASSAULT: (3, 3, None),
    Talent.DEADLY_FOLLOWUP: (3, 3, None),

    # Tier 3 — Champion Subclass (3 max points, tier 3)
    Talent.VARIED_CHARGE: (3, 3, Subclass.CHAMPION),
    Talent.TWIN_UPGRADES: (3, 3, Subclass.CHAMPION),
    Talent.COMBINED_LETHALITY: (3, 3, Subclass.CHAMPION),

    # Tier 3 — Monk Subclass (3 max points, tier 3)
    Talent.UNENCUMBERED_SPIRIT: (3, 3, Subclass.MONK),
    Talent.MONASTIC_VIGOR: (3, 3, Subclass.MONK),
    Talent.COMBINED_ENERGY: (3, 3, Subclass.MONK),

    # Tier 3 — Armor Ability Unlocks

    # Tier 4 — Challenge Talents (4 max points, tier 4)
    Talent.CLOSE_THE_GAP: (4, 4, None),
    Talent.INVIGORATING_VICTORY: (4, 4, None),
    Talent.ELIMINATION_MATCH: (4, 4, None),

    # Tier 4 — Elemental Strike Talents (4 max points, tier 4)
    Talent.ELEMENTAL_REACH: (4, 4, None),
    Talent.STRIKING_FORCE: (4, 4, None),
    Talent.DIRECTED_POWER: (4, 4, None),

    # Tier 4 — Feint Talents (4 max points, tier 4)
    Talent.FEIGNED_RETREAT: (4, 4, None),
    Talent.EXPOSE_WEAKNESS: (4, 4, None),
    Talent.COUNTER_ABILITY: (4, 4, None),
}

DUELIST_TALENT_CLASS_REQ: Dict[str, str] = {
    # Tier 1
    Talent.STRENGTHENING_MEAL: "duelist",
    Talent.ADVENTURERS_INTUITION: "duelist",
    Talent.PATIENT_STRIKE: "duelist",
    Talent.AGGRESSIVE_BARRIER: "duelist",

    # Tier 2
    Talent.FOCUSED_MEAL: "duelist",
    Talent.LIQUID_AGILITY: "duelist",
    Talent.WEAPON_RECHARGING: "duelist",
    Talent.LETHAL_HASTE: "duelist",
    Talent.SWIFT_EQUIP: "duelist",

    # Tier 3
    Talent.PRECISE_ASSAULT: "duelist",
    Talent.DEADLY_FOLLOWUP: "duelist",
    Talent.VARIED_CHARGE: "duelist",
    Talent.TWIN_UPGRADES: "duelist",
    Talent.COMBINED_LETHALITY: "duelist",
    Talent.UNENCUMBERED_SPIRIT: "duelist",
    Talent.MONASTIC_VIGOR: "duelist",
    Talent.COMBINED_ENERGY: "duelist",

    # Tier 4
    Talent.CLOSE_THE_GAP: "duelist",
    Talent.INVIGORATING_VICTORY: "duelist",
    Talent.ELIMINATION_MATCH: "duelist",
    Talent.ELEMENTAL_REACH: "duelist",
    Talent.STRIKING_FORCE: "duelist",
    Talent.DIRECTED_POWER: "duelist",
    Talent.FEIGNED_RETREAT: "duelist",
    Talent.EXPOSE_WEAKNESS: "duelist",
    Talent.COUNTER_ABILITY: "duelist",
}

DUELIST_TALENT_TITLES: Dict[str, str] = {
    # Tier 1
    Talent.STRENGTHENING_MEAL: "Strengthening Meal",
    Talent.ADVENTURERS_INTUITION: "Adventurer's Intuition",
    Talent.PATIENT_STRIKE: "Patient Strike",
    Talent.AGGRESSIVE_BARRIER: "Aggressive Barrier",

    # Tier 2
    Talent.FOCUSED_MEAL: "Focused Meal",
    Talent.LIQUID_AGILITY: "Liquid Agility",
    Talent.WEAPON_RECHARGING: "Weapon Recharging",
    Talent.LETHAL_HASTE: "Lethal Haste",
    Talent.SWIFT_EQUIP: "Swift Equip",

    # Tier 3
    Talent.PRECISE_ASSAULT: "Precise Assault",
    Talent.DEADLY_FOLLOWUP: "Deadly Followup",
    Talent.VARIED_CHARGE: "Varied Charge",
    Talent.TWIN_UPGRADES: "Twin Upgrades",
    Talent.COMBINED_LETHALITY: "Combined Lethality",
    Talent.UNENCUMBERED_SPIRIT: "Unencumbered Spirit",
    Talent.MONASTIC_VIGOR: "Monastic Vigor",
    Talent.COMBINED_ENERGY: "Combined Energy",

    # Tier 4
    Talent.CLOSE_THE_GAP: "Close the Gap",
    Talent.INVIGORATING_VICTORY: "Invigorating Victory",
    Talent.ELIMINATION_MATCH: "Elimination Match",
    Talent.ELEMENTAL_REACH: "Elemental Reach",
    Talent.STRIKING_FORCE: "Striking Force",
    Talent.DIRECTED_POWER: "Directed Power",
    Talent.FEIGNED_RETREAT: "Feigned Retreat",
    Talent.EXPOSE_WEAKNESS: "Expose Weakness",
    Talent.COUNTER_ABILITY: "Counter Ability",
}

DUELIST_TALENT_DESCRIPTIONS: Dict[str, str] = {
    # Tier 1
    Talent.STRENGTHENING_MEAL: "Eating gives +3 damage on the next 2/3 hits",
    Talent.ADVENTURERS_INTUITION: "Weapons identify 2.5x faster, armor 1.75x; +2: weapons on equip, armor 2.5x",
    Talent.PATIENT_STRIKE: "Waiting before a melee attack: +1-2/+2 damage",
    Talent.AGGRESSIVE_BARRIER: "Using a weapon ability at half health or less: 3/5 shielding",

    # Tier 2
    Talent.FOCUSED_MEAL: "Eating takes 1 turn and gives 0.67/1 weapon charge",
    Talent.LIQUID_AGILITY: "Potions: 3x/infinite evasion, and 3x/infinite accuracy on the next attack",
    Talent.WEAPON_RECHARGING: "While wands or artifacts recharge: a weapon charge every 15/10 turns",
    Talent.LETHAL_HASTE: "Killing with a weapon ability: 3/5 turns of instant movement",
    Talent.SWIFT_EQUIP: "Switch weapons instantly once/twice every 20 turns",

    # Tier 3
    Talent.PRECISE_ASSAULT: "After a weapon ability, next melee attack: 2x/5x/infinite accuracy",
    Talent.DEADLY_FOLLOWUP: "A thrown hit makes melee hits on that foe deal +10/20/30% for 5 turns",
    Talent.VARIED_CHARGE: "Two different weapon abilities in a row restore 0.17/0.33/0.5 charge",
    Talent.TWIN_UPGRADES: "A weapon 2/1/0 tiers lower takes on the other weapon's level",
    Talent.COMBINED_LETHALITY: "A different weapon's attack after an ability executes foes below 13/27/40% HP",
    Talent.UNENCUMBERED_SPIRIT: "More energy per kill from light gear (tier 3/2/1 or lower); +3: free cloth armor and gloves",
    Talent.MONASTIC_VIGOR: "Abilities are empowered at 100/80/60% energy",
    Talent.COMBINED_ENERGY: "A weapon ability and a 4+/3+/2+ energy ability within 5 turns refund 1 energy",

    # Tier 4
    Talent.CLOSE_THE_GAP: "Challenge blinks up to 2/3/4/5 tiles toward the foe",
    Talent.INVIGORATING_VICTORY: "Winning a duel heals 5/10/15/20 HP plus 30/50/65/75% of damage taken",
    Talent.ELIMINATION_MATCH: "Challenging again within 3 turns of a duel costs 16/30/40/50% less",
    Talent.ELEMENTAL_REACH: "Elemental Strike range 5-8 tiles, width 75-105 degrees",
    Talent.STRIKING_FORCE: "Elemental Strike effects +30/60/90/120% stronger",
    Talent.DIRECTED_POWER: "The strike's enchantment gains +30/60/90/120% per enemy in range",
    Talent.FEIGNED_RETREAT: "An attacked afterimage hastes you for 2/4/6/8 turns",
    Talent.EXPOSE_WEAKNESS: "Foes attacking the afterimage are weak and vulnerable for 2/4/6/8 turns",
    Talent.COUNTER_ABILITY: "A weapon ability within 3 turns of an attacked afterimage refunds 0.38/0.77/1.13/1.5 charge",
}

# Legacy alias mapping dict for backward-compatibility migrations
DUELIST_LEGACY_TALENT_MAP: Dict[str, str] = {
    "aggressive_approach": Talent.STRENGTHENING_MEAL,
    "lightweight_combat": Talent.ADVENTURERS_INTUITION,
    "duelist_lethal_momentum": Talent.PATIENT_STRIKE,
    "stick_and_move": Talent.AGGRESSIVE_BARRIER,
    "dual_strike": Talent.FOCUSED_MEAL,
    "circle_of_slaughter": Talent.LIQUID_AGILITY,
    "finisher": Talent.WEAPON_RECHARGING,
    "ferocity": Talent.LETHAL_HASTE,
    "charged_attack": Talent.PRECISE_ASSAULT,
    "champion_power": Talent.VARIED_CHARGE,
    "champion_endurance": Talent.TWIN_UPGRADES,
    "champion_reach": Talent.COMBINED_LETHALITY,
    "monks_spirit": Talent.COMBINED_ENERGY,
    "lasting_challenge": Talent.CLOSE_THE_GAP,
    "heightened_challenge": Talent.INVIGORATING_VICTORY,
    "dual_challenge": Talent.ELIMINATION_MATCH,
    "searing_strike": Talent.ELEMENTAL_REACH,
    "chilling_strike": Talent.STRIKING_FORCE,
    "charged_strike": Talent.DIRECTED_POWER,
    "shadow_feint": Talent.FEIGNED_RETREAT,
    "reactive_feint": Talent.EXPOSE_WEAKNESS,
    "phantasmal_feint": Talent.COUNTER_ABILITY,
}
