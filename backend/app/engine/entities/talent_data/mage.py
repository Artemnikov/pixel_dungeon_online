from typing import Dict, Optional

from app.engine.entities.talent_enum import Subclass, Talent


# Maps talent name → (max_points, tier, subclass_required_or_None)
MAGE_TALENT_DEFS: Dict[str, tuple[int, int, Optional[str]]] = {
    # Tier 1
    Talent.EMPOWERING_MEAL: (2, 1, None),
    Talent.SCHOLARS_INTUITION: (2, 1, None),
    Talent.LINGERING_MAGIC: (2, 1, None),
    Talent.BACKUP_BARRIER: (2, 1, None),
    # Tier 2
    Talent.ENERGIZING_MEAL: (2, 2, None),
    Talent.INSCRIBED_POWER: (2, 2, None),
    Talent.WAND_PRESERVATION: (2, 2, None),
    Talent.ARCANE_VISION: (2, 2, None),
    Talent.SHIELD_BATTERY: (2, 2, None),
    # Tier 3 — class
    Talent.DESPERATE_POWER: (3, 3, None),
    Talent.ALLY_WARP: (3, 3, None),
    # Tier 3 — Battlemage
    Talent.EMPOWERED_STRIKE: (3, 3, Subclass.BATTLEMAGE),
    Talent.MYSTICAL_CHARGE: (3, 3, Subclass.BATTLEMAGE),
    Talent.EXCESS_CHARGE: (3, 3, Subclass.BATTLEMAGE),
    # Tier 3 — Warlock
    Talent.SOUL_EATER: (3, 3, Subclass.WARLOCK),
    Talent.SOUL_SIPHON: (3, 3, Subclass.WARLOCK),
    Talent.NECROMANCERS_MINIONS: (3, 3, Subclass.WARLOCK),
    # Tier 4 — Elemental Blast
    Talent.BLAST_RADIUS: (4, 4, None),
    Talent.ELEMENTAL_POWER_TALENT: (4, 4, None),
    Talent.REACTIVE_BARRIER: (4, 4, None),
    # Tier 4 — Wild Magic
    Talent.WILD_POWER: (4, 4, None),
    Talent.FIRE_EVERYTHING: (4, 4, None),
    Talent.CONSERVED_MAGIC: (4, 4, None),
    # Tier 4 — Warp Beacon
    Talent.TELEFRAG: (4, 4, None),
    Talent.REMOTE_BEACON: (4, 4, None),
    Talent.LONGRANGE_WARP: (4, 4, None),
}

MAGE_TALENT_CLASS_REQ: Dict[str, str] = {
    Talent.EMPOWERING_MEAL: "mage", Talent.SCHOLARS_INTUITION: "mage",
    Talent.LINGERING_MAGIC: "mage", Talent.BACKUP_BARRIER: "mage",
    Talent.ENERGIZING_MEAL: "mage", Talent.INSCRIBED_POWER: "mage",
    Talent.WAND_PRESERVATION: "mage", Talent.ARCANE_VISION: "mage", Talent.SHIELD_BATTERY: "mage",
    Talent.DESPERATE_POWER: "mage", Talent.ALLY_WARP: "mage",
    Talent.BLAST_RADIUS: "mage", Talent.ELEMENTAL_POWER_TALENT: "mage", Talent.REACTIVE_BARRIER: "mage",
    Talent.WILD_POWER: "mage", Talent.FIRE_EVERYTHING: "mage", Talent.CONSERVED_MAGIC: "mage",
    Talent.TELEFRAG: "mage", Talent.REMOTE_BEACON: "mage", Talent.LONGRANGE_WARP: "mage",
}

MAGE_TALENT_TITLES: Dict[str, str] = {
    Talent.EMPOWERING_MEAL: "Empowering Meal",
    Talent.SCHOLARS_INTUITION: "Scholar's Intuition",
    Talent.LINGERING_MAGIC: "Lingering Magic",
    Talent.BACKUP_BARRIER: "Backup Barrier",
    Talent.ENERGIZING_MEAL: "Energizing Meal",
    Talent.INSCRIBED_POWER: "Inscribed Power",
    Talent.WAND_PRESERVATION: "Wand Preservation",
    Talent.ARCANE_VISION: "Arcane Vision",
    Talent.SHIELD_BATTERY: "Shield Battery",
    Talent.DESPERATE_POWER: "Desperate Power",
    Talent.ALLY_WARP: "Ally Warp",
    Talent.EMPOWERED_STRIKE: "Empowered Strike",
    Talent.MYSTICAL_CHARGE: "Mystical Charge",
    Talent.EXCESS_CHARGE: "Excess Charge",
    Talent.SOUL_EATER: "Soul Eater",
    Talent.SOUL_SIPHON: "Soul Siphon",
    Talent.NECROMANCERS_MINIONS: "Necromancer's Minions",
    Talent.BLAST_RADIUS: "Blast Radius",
    Talent.ELEMENTAL_POWER_TALENT: "Elemental Power",
    Talent.REACTIVE_BARRIER: "Reactive Barrier",
    Talent.WILD_POWER: "Wild Power",
    Talent.FIRE_EVERYTHING: "Fire Everything",
    Talent.CONSERVED_MAGIC: "Conserved Magic",
    Talent.TELEFRAG: "Telefrag",
    Talent.REMOTE_BEACON: "Remote Beacon",
    Talent.LONGRANGE_WARP: "Longrange Warp",
}

MAGE_TALENT_DESCRIPTIONS: Dict[str, str] = {
    Talent.EMPOWERING_MEAL: "Eating food empowers your next 3 wand zaps with +2/+3 damage.",
    Talent.SCHOLARS_INTUITION: "At two points a wand identifies on its first zap.",
    Talent.LINGERING_MAGIC: "Zapping a wand empowers your next attack with 1-2 / 2 bonus damage for a few turns.",
    Talent.BACKUP_BARRIER: "Zapping a wand's last charge grants 3/5 shielding.",
    Talent.ENERGIZING_MEAL: "Eating food grants 5/8 turns of wand recharging.",
    Talent.INSCRIBED_POWER: "Using a scroll empowers your next 2/3 wand zaps by 2 levels.",
    Talent.WAND_PRESERVATION: "Imbuing a staff keeps the old wand, once (once per level at two points).",
    Talent.ARCANE_VISION: "A wand zap reveals what it hits for 10/15 turns.",
    Talent.SHIELD_BATTERY: "Zapping a wand at yourself turns its charges into a shield (4%/6% of max HP per charge).",
    Talent.DESPERATE_POWER: "A wand on its last charge casts at +1/+2/+3 levels.",
    Talent.ALLY_WARP: "Swap places instantly with allies up to 2/4/6 tiles away.",
    Talent.EMPOWERED_STRIKE: "Zapping the staff empowers your next staff hit with +17%/33%/50% damage and wand effects.",
    Talent.MYSTICAL_CHARGE: "Staff hits recharge your artifacts by 0.5/1/1.5 turns.",
    Talent.EXCESS_CHARGE: "Zapping a fully charged staff shields you for 67%/133%/200% of the wand's level.",
    Talent.SOUL_EATER: "Damage to soul-marked enemies feeds you, and their death may digest a meal's talents.",
    Talent.SOUL_SIPHON: "Allies' physical damage to soul-marked enemies heals you too.",
    Talent.NECROMANCERS_MINIONS: "Soul-marked enemies may rise as corrupted wraiths when they die.",
    Talent.BLAST_RADIUS: "Elemental Blast affects a larger area.",
    Talent.ELEMENTAL_POWER_TALENT: "Elemental Blast deals more damage.",
    Talent.REACTIVE_BARRIER: "Using Elemental Blast grants a shield.",
    Talent.WILD_POWER: "Wild Magic triggers more effects.",
    Talent.FIRE_EVERYTHING: "Wild Magic fires additional projectiles.",
    Talent.CONSERVED_MAGIC: "Wild Magic has a chance to not consume charge.",
    Talent.TELEFRAG: "Teleporting onto an enemy damages them.",
    Talent.REMOTE_BEACON: "Can trigger the beacon from a distance.",
    Talent.LONGRANGE_WARP: "Warp Beacon has unlimited range.",
}
