"""Inline talent reads outside the talent layer live only in the one accessor of the
mechanic that owns the talent (SPD `hero.pointsInTalent` / `hasTalent` in that class).
Everything else goes through `talents.fold` / `talents.fire` hooks."""

import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
PATTERN = re.compile(r"talent_info\.(level|has|get)\(|\.talents\.(points|has)\(")
EXCLUDED = (
    "engine/entities/subclasses.py",
    "engine/entities/talent_list.py",
    "engine/entities/talent_type.py",
    "engine/entities/talent_data/",
    "engine/game/talent_types/",
)
ACCESSORS = {
    "engine/entities/items/artifacts.py": ("CloakOfShadows.light_cloak", "HolyTome.light_reading"),
    "engine/entities/mobs/transmog_rat.py": ("TransmogRat.adjust_damage_roll",),
    "engine/game/buff_icons/core.py": ("buff icon specs (Buff.icon / Buff.desc)",),
    "engine/game/buff_types/cleric_trinity.py": ("Trinity forms (BodyForm, MindForm, SpiritForm)",),
    "engine/game/buff_types/duelist.py": ("Duelist buffs (Charger, Challenge, Patient Strike, ...)",),
    "engine/game/buff_types/duelist_armor.py": ("Duelist armor ability buffs",),
    "engine/game/buff_types/mage.py": ("Mage buffs (WandEmpower, ScrollEmpower, SoulMark, ...)",),
    "engine/game/buff_types/rogue.py": ("Rogue buffs (Preparation, Momentum, Cloak, ...)",),
    "engine/game/buff_types/warrior.py": ("Warrior buffs (Berserk, Combo, HoldFast, ...)",),
    "engine/game/cleric_blobs.py": ("WallOfLight.LightWall, HallowedGround.HallowedTerrain",),
    "engine/game/cleric_spells_ascended.py": ("Ascended Form spells",),
    "engine/game/cleric_spells_power.py": ("Power of Many spells",),
    "engine/game/cleric_spells_t1.py": ("Tier 1 Holy Tome spells",),
    "engine/game/cleric_spells_t2.py": ("Tier 2 Holy Tome spells",),
    "engine/game/cleric_spells_t3.py": ("Tier 3 Holy Tome spells",),
    "engine/game/duelist_armor_abilities.py": ("Challenge, Elemental Strike, Feint",),
    "engine/game/huntress_ability_base.py": ("Huntress armor abilities",),
    "engine/game/mage_ability_base.py": ("Mage armor abilities",),
    "engine/game/ratmogrify.py": ("Ratmogrify",),
    "engine/game/rogue_armor_abilities.py": ("Smoke Bomb, Death Mark, Shadow Clone",),
    "engine/game/warrior_armor_abilities.py": ("Heroic Leap, Shockwave, Endure",),
}


def _counts():
    counts = {}
    for path in sorted(APP.rglob("*.py")):
        rel = path.relative_to(APP).as_posix()
        if rel.startswith(EXCLUDED):
            continue
        n = len(PATTERN.findall(path.read_text()))
        if n:
            counts[rel] = n
    return counts


def test_inline_talent_reads_are_only_the_owning_mechanics_accessors():
    found = _counts()
    allowed = {rel: len(owners) for rel, owners in ACCESSORS.items()}
    over = {rel: (n, allowed.get(rel, 0)) for rel, n in found.items() if n > allowed.get(rel, 0)}
    assert not over, f"inline talent reads outside the owning accessors (found, allowed): {over}"
    stale = {rel: (found.get(rel, 0), n) for rel, n in allowed.items() if found.get(rel, 0) < n}
    assert not stale, f"an accessor is gone, shrink ACCESSORS (found, allowed): {stale}"
