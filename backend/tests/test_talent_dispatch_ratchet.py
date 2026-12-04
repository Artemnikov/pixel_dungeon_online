"""Inline talent reads outside the talent layer may only go down."""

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
ALLOWED = {
    "engine/entities/items/actions.py": 1,
    "engine/entities/items/artifacts.py": 2,
    "engine/entities/mobs/transmog_rat.py": 1,
    "engine/entities/player.py": 6,
    "engine/entities/rings/rings.py": 1,
    "engine/game/artifacts.py": 2,
    "engine/game/buff_types/expiry.py": 1,
    "engine/game/buff_types/mage.py": 1,
    "engine/game/buff_types/rogue.py": 1,
    "engine/game/buff_types/warrior.py": 1,
    "engine/game/cleric_spells.py": 43,
    "engine/game/duelist.py": 2,
    "engine/game/duelist_armor_abilities.py": 9,
    "engine/game/duelist_monk.py": 1,
    "engine/game/duelist_weapon_skills.py": 6,
    "engine/game/huntress_armor_abilities.py": 4,
    "engine/game/mage_ability_base.py": 1,
    "engine/game/mob_ai_movement.py": 1,
    "engine/game/movement/chest.py": 1,
    "engine/game/movement/ranged.py": 4,
    "engine/game/ratmogrify.py": 4,
    "engine/game/rogue_armor_abilities.py": 1,
    "engine/game/serialization.py": 1,
    "engine/game/talents.py": 4,
    "engine/game/tick_steps.py": 2,
    "engine/game/warrior_armor_abilities.py": 1,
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


def test_no_new_inline_talent_checks():
    over = {}
    for rel, n in _counts().items():
        if n > ALLOWED.get(rel, 0):
            over[rel] = (n, ALLOWED.get(rel, 0))
    assert not over, f"inline talent checks grew (found, allowed): {over}"
