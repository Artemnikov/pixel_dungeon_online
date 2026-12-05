from typing import Dict, Optional

from app.engine.entities.talent_enum import Subclass, Talent


# Maps talent name → (max_points, tier, subclass_required_or_None)
HUNTRESS_TALENT_DEFS: Dict[str, tuple[int, int, Optional[str]]] = {
    # Tier 1
    Talent.NATURES_BOUNTY: (2, 1, None),
    Talent.SURVIVALISTS_INTUITION: (2, 1, None),
    Talent.FOLLOWUP_STRIKE: (2, 1, None),
    Talent.NATURES_AID: (2, 1, None),
    # Tier 2
    Talent.INVIGORATING_MEAL: (2, 2, None),
    Talent.LIQUID_NATURE: (2, 2, None),
    Talent.REJUVENATING_STEPS: (2, 2, None),
    Talent.HEIGHTENED_SENSES: (2, 2, None),
    Talent.DURABLE_PROJECTILES: (2, 2, None),
    # Tier 3 — class
    Talent.POINT_BLANK: (3, 3, None),
    Talent.SEER_SHOT: (3, 3, None),
    # Tier 3 — Sniper
    Talent.FARSIGHT: (3, 3, Subclass.SNIPER),
    Talent.SHARED_ENCHANTMENT: (3, 3, Subclass.SNIPER),
    Talent.SHARED_UPGRADES: (3, 3, Subclass.SNIPER),
    # Tier 3 — Warden
    Talent.DURABLE_TIPS: (3, 3, Subclass.WARDEN),
    Talent.BARKSKIN: (3, 3, Subclass.WARDEN),
    Talent.SHIELDING_DEW: (3, 3, Subclass.WARDEN),
    # Tier 4 — Spectral Blades
    Talent.FAN_OF_BLADES: (4, 4, None),
    Talent.PROJECTING_BLADES: (4, 4, None),
    Talent.SPIRIT_BLADES: (4, 4, None),
    # Tier 4 — Natures Power
    Talent.GROWING_POWER: (4, 4, None),
    Talent.NATURES_WRATH: (4, 4, None),
    Talent.WILD_MOMENTUM: (4, 4, None),
    # Tier 4 — Spirit Hawk
    Talent.EAGLE_EYE: (4, 4, None),
    Talent.GO_FOR_THE_EYES: (4, 4, None),
    Talent.SWIFT_SPIRIT: (4, 4, None),
}

HUNTRESS_TALENT_CLASS_REQ: Dict[str, str] = {
    Talent.NATURES_BOUNTY: "huntress", Talent.SURVIVALISTS_INTUITION: "huntress",
    Talent.FOLLOWUP_STRIKE: "huntress", Talent.NATURES_AID: "huntress",
    Talent.INVIGORATING_MEAL: "huntress", Talent.LIQUID_NATURE: "huntress",
    Talent.REJUVENATING_STEPS: "huntress", Talent.HEIGHTENED_SENSES: "huntress", Talent.DURABLE_PROJECTILES: "huntress",
    Talent.POINT_BLANK: "huntress", Talent.SEER_SHOT: "huntress",
    Talent.FAN_OF_BLADES: "huntress", Talent.PROJECTING_BLADES: "huntress", Talent.SPIRIT_BLADES: "huntress",
    Talent.GROWING_POWER: "huntress", Talent.NATURES_WRATH: "huntress", Talent.WILD_MOMENTUM: "huntress",
    Talent.EAGLE_EYE: "huntress", Talent.GO_FOR_THE_EYES: "huntress", Talent.SWIFT_SPIRIT: "huntress",
}

HUNTRESS_TALENT_TITLES: Dict[str, str] = {
    Talent.NATURES_BOUNTY: "Nature's Bounty",
    Talent.SURVIVALISTS_INTUITION: "Survivalist's Intuition",
    Talent.FOLLOWUP_STRIKE: "Followup Strike",
    Talent.NATURES_AID: "Nature's Aid",
    Talent.INVIGORATING_MEAL: "Invigorating Meal",
    Talent.LIQUID_NATURE: "Liquid Nature",
    Talent.REJUVENATING_STEPS: "Rejuvenating Steps",
    Talent.HEIGHTENED_SENSES: "Heightened Senses",
    Talent.DURABLE_PROJECTILES: "Durable Projectiles",
    Talent.POINT_BLANK: "Point Blank",
    Talent.SEER_SHOT: "Seer Shot",
    Talent.FARSIGHT: "Farsight",
    Talent.SHARED_ENCHANTMENT: "Shared Enchantment",
    Talent.SHARED_UPGRADES: "Shared Upgrades",
    Talent.DURABLE_TIPS: "Durable Tips",
    Talent.BARKSKIN: "Barkskin",
    Talent.SHIELDING_DEW: "Shielding Dew",
    Talent.FAN_OF_BLADES: "Fan of Blades",
    Talent.PROJECTING_BLADES: "Projecting Blades",
    Talent.SPIRIT_BLADES: "Spirit Blades",
    Talent.GROWING_POWER: "Growing Power",
    Talent.NATURES_WRATH: "Nature's Wrath",
    Talent.WILD_MOMENTUM: "Wild Momentum",
    Talent.EAGLE_EYE: "Eagle Eye",
    Talent.GO_FOR_THE_EYES: "Go for the Eyes",
    Talent.SWIFT_SPIRIT: "Swift Spirit",
}

HUNTRESS_TALENT_DESCRIPTIONS: Dict[str, str] = {
    Talent.NATURES_BOUNTY: "Tall grass hides up to 4/6 berries",
    Talent.SURVIVALISTS_INTUITION: "Thrown weapons identify 3x faster, on hit at +2",
    Talent.FOLLOWUP_STRIKE: "Bow or thrown hit: next melee hit deals +2/+3",
    Talent.NATURES_AID: "Plants triggering in sight grant barkskin",
    Talent.INVIGORATING_MEAL: "Eating is quicker and hastes for 1/2 turns",
    Talent.LIQUID_NATURE: "Potions sprout grass and root adjacent foes",
    Talent.REJUVENATING_STEPS: "Short grass underfoot springs up and is furrowed",
    Talent.HEIGHTENED_SENSES: "Senses characters within 2/3 tiles",
    Talent.DURABLE_PROJECTILES: "Thrown weapons last 50%/75% longer",
    Talent.POINT_BLANK: "Smaller bow and thrown accuracy penalty up close",
    Talent.SEER_SHOT: "Arrows at the ground reveal a 3x3 area",
    Talent.FARSIGHT: "Vision range +25%/50%/75%",
    Talent.SHARED_ENCHANTMENT: "Thrown weapons may use the bow's enchantment",
    Talent.SHARED_UPGRADES: "Thrown weapon levels strengthen the sniper's mark",
    Talent.DURABLE_TIPS: "Tipped darts last 2x/3x/4x longer",
    Talent.BARKSKIN: "Stepping in grass grants barkskin",
    Talent.SHIELDING_DEW: "Dew shields at full health, up to 20%/40%/60%",
    Talent.FAN_OF_BLADES: "Spectral Blades hit extra targets in a 30/60/90/120 degree cone for half damage.",
    Talent.PROJECTING_BLADES: "Spectral Blades gain 25-100% accuracy and pierce 2/4/6/8 solid tiles.",
    Talent.SPIRIT_BLADES: "Spectral Blades have a 30/60/90/100% chance to use the Spirit Bow's enchantment; at +4 it is 10% stronger.",
    Talent.GROWING_POWER: "Nature's Power grants 38-50% faster shooting and 125-200% movement speed.",
    Talent.NATURES_WRATH: "Bow shots during Nature's Power have an 8/17/25/33% chance to trigger a harmful plant.",
    Talent.WILD_MOMENTUM: "Bow kills prolong Nature's Power by 1-4 turns, up to twice.",
    Talent.EAGLE_EYE: "The hawk's vision range rises to 7-10; from +3 it senses nearby enemies.",
    Talent.GO_FOR_THE_EYES: "The hawk blinds enemies for 2-5 turns, and from +3 cripples them.",
    Talent.SWIFT_SPIRIT: "The hawk moves 2.5-4 tiles per turn and dodges its first 2/4/6/8 attacks.",
}
