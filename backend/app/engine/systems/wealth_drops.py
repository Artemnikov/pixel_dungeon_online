# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `items/rings/RingOfWealth.java`'s drop generation: the consumables and equipment a Ring of
Wealth (and the Lucky enchantment) drops, and the per-hero counters that pace them. Items SPD has and the
port lacks are noted where they are replaced."""

import random
from typing import List, Optional

from app.engine.entities.base import ItemBase, normal_int_range
from app.engine.entities.items.bombs import Bomb
from app.engine.entities.items.consumables import Gold
from app.engine.entities.items.equip import ArmorEnchantment
from app.engine.entities.items.potions import UnstableBrew
from app.engine.entities.items.scrolls import (
    ExoticScrollOfEnchantment, ScrollOfAntiMagic, ScrollOfChallenge, ScrollOfDivination, ScrollOfDread,
    ScrollOfForesight, ScrollOfMetamorphosis, ScrollOfMysticalEnergy, ScrollOfPassage, ScrollOfPrismaticImage,
    ScrollOfPsionicBlast, ScrollOfSirensSong,
)
from app.engine.entities.items.potions import (
    PotionOfCleansing, PotionOfCorrosiveGas, PotionOfDivineInspiration, PotionOfDragonsBreath,
    PotionOfEarthenArmor, PotionOfMagicalSight, PotionOfMastery, PotionOfShielding, PotionOfShroudingFog,
    PotionOfSnapFreeze, PotionOfStamina, PotionOfStormClouds,
)
from app.engine.entities.armors.armor_glyphs import CURSE_GLYPHS, GLYPH_RARITY, roll_armor_glyph
from app.engine.entities.rings.rings import solo_buffed_bonus
from app.engine.entities.weapons.weapon_enchants import CURSES, ENCHANT_RARITY, roll_weapon_enchant
from app.engine.game.constants import (
    WEALTH_CONSUMABLE_LOW_CHANCE, WEALTH_CONSUMABLE_LOW_CHANCE_PER_LEVEL,
    WEALTH_CONSUMABLE_MID_CHANCE_PER_LEVEL, WEALTH_CONSUMABLE_MID_THRESHOLD, WEALTH_DROP_CHANCE_BASE,
)

_RING_KINDS = (
    "ring_accuracy", "ring_evasion", "ring_haste", "ring_furor", "ring_might", "ring_tenacity",
    "ring_energy", "ring_arcana", "ring_sharpshooting", "ring_force", "ring_elements", "ring_wealth",
)

# ExoticPotion.regToExo / ExoticScroll.regToExo over the Generator's POTION and SCROLL class orders.
_EXOTIC_POTIONS = (
    PotionOfMastery, PotionOfShielding, PotionOfMagicalSight, PotionOfSnapFreeze, PotionOfDragonsBreath,
    PotionOfCorrosiveGas, PotionOfStamina, PotionOfShroudingFog, PotionOfStormClouds, PotionOfEarthenArmor,
    PotionOfCleansing, PotionOfDivineInspiration,
)
_EXOTIC_SCROLLS = (
    ExoticScrollOfEnchantment, ScrollOfDivination, ScrollOfAntiMagic, ScrollOfPrismaticImage,
    ScrollOfMysticalEnergy, ScrollOfPassage, ScrollOfSirensSong, ScrollOfForesight, ScrollOfChallenge,
    ScrollOfPsionicBlast, ScrollOfDread, ScrollOfMetamorphosis,
)


def _weighted_index(weights) -> int:
    from app.engine.systems.loot import _weighted_choice
    return _weighted_choice(list(weights))


def _exotic_chance(hero) -> float:
    from app.engine.entities.trinkets import ExoticCrystals, trinket_level
    return ExoticCrystals.consumable_exotic_chance(trinket_level(hero, "exotic_crystals")) if hero is not None else 0.0


def _default_potion_index() -> int:
    from app.engine.dungeon.spd_levelgen.run_state import POTION_DEFAULT_PROBS_TOTAL
    return _weighted_index(POTION_DEFAULT_PROBS_TOTAL)


def _default_scroll_index() -> int:
    from app.engine.dungeon.spd_levelgen.run_state import SCROLL_DEFAULT_PROBS_TOTAL
    return _weighted_index(SCROLL_DEFAULT_PROBS_TOTAL)


def _regular_potion(index: int) -> ItemBase:
    from app.engine.game.spd_adapter import POTION_CLASS_BY_INDEX
    return POTION_CLASS_BY_INDEX[index]()


def _regular_scroll(index: int) -> ItemBase:
    from app.engine.entities.items.catalog import make_catalog_item
    from app.engine.game.spd_adapter import _SPD_SCROLL_INDEX_TO_KIND
    return make_catalog_item(_SPD_SCROLL_INDEX_TO_KIND[index])


def _random_stone() -> ItemBase:
    from app.engine.systems.loot import _STONE_DEFAULTS, _random_using_defaults
    return _random_using_defaults(_STONE_DEFAULTS)


def _low_value_consumable(depth: int) -> ItemBase:
    """`genLowValueConsumable`: half a gold pile, a runestone, a potion or a scroll."""
    pick = random.randrange(4)
    if pick == 1:
        return _random_stone()
    if pick == 2:
        return _regular_potion(_default_potion_index())
    if pick == 3:
        return _regular_scroll(_default_scroll_index())
    gold = Gold(name="Gold", quantity=random.randint(30 + depth * 10, 60 + depth * 20))
    gold.quantity //= 2
    return gold


def _mid_value_consumable(depth: int) -> ItemBase:
    """`genMidValueConsumable`: twice the low value, an exotic potion or scroll, an unstable brew or
    spell, or a bomb or honeypot. The port has no Unstable Spell or Honeypot: they are an Unstable Brew
    and a Bomb."""
    pick = random.randrange(6)
    if pick == 1:
        return _EXOTIC_POTIONS[_default_potion_index()]()
    if pick == 2:
        return _EXOTIC_SCROLLS[_default_scroll_index()]()
    if pick == 3:
        return UnstableBrew()
    if pick == 4 or pick == 5:
        return Bomb()
    item = _low_value_consumable(depth)
    item.quantity *= 2
    return item


def _high_value_consumable(depth: int, hero) -> ItemBase:
    """`genHighValueConsumable`: twice the mid value (a bomb pair for a bomb), a Stone of Enchantment,
    Experience or Divine Inspiration, or Transmutation or Metamorphosis."""
    from app.engine.entities.items.catalog import make_catalog_item
    from app.engine.entities.items.potions import PotionOfExperience
    from app.engine.entities.items.scrolls import ScrollOfTransmutation
    pick = random.randrange(4)
    if pick == 1:
        return make_catalog_item("stone_enchantment")
    if pick == 2:
        return PotionOfDivineInspiration() if random.random() < _exotic_chance(hero) else PotionOfExperience()
    if pick == 3:
        return ScrollOfMetamorphosis() if random.random() < _exotic_chance(hero) else ScrollOfTransmutation()
    item = _mid_value_consumable(depth)
    if isinstance(item, Bomb) and type(item) is Bomb:
        return Bomb(quantity=2)
    item.quantity *= 2
    return item


def gen_consumable_drop(level: int, depth: int, hero=None) -> ItemBase:
    """`RingOfWealth.genConsumableDrop`: 60% low value, 30% mid, 10% high at level 0; each level moves
    4% from low and 2% from mid to the tiers above."""
    roll = random.random()
    if roll < WEALTH_CONSUMABLE_LOW_CHANCE - WEALTH_CONSUMABLE_LOW_CHANCE_PER_LEVEL * level:
        return _low_value_consumable(depth)
    if roll < WEALTH_CONSUMABLE_MID_THRESHOLD - WEALTH_CONSUMABLE_MID_CHANCE_PER_LEVEL * level:
        return _mid_value_consumable(depth)
    return _high_value_consumable(depth, hero)


def lucky_loot(hero, depth: int, level: int = -5) -> ItemBase:
    """`Lucky.genLoot` / `LuckProc.genLoot`: a consumable drop at the proc's ring level (80% common, 20%
    uncommon, none rare by default)."""
    return gen_consumable_drop(level, depth, hero)


def _random_artifact(run_state) -> Optional[ItemBase]:
    """`Generator.random(ARTIFACT)`: the run's artifact deck (no duplicates), a ring once it runs dry."""
    from app.engine.dungeon.spd_levelgen import generator as gen
    from app.engine.dungeon.spd_random import SPDRandom
    from app.engine.game.spd_adapter import _rolled_item_to_item
    state = getattr(run_state, "generator_state", None)
    if state is None:
        index = _weighted_index(gen._ARTIFACT)
        return _rolled_item_to_item(gen.RolledItem(category="ARTIFACT", level=0, is_artifact=True, item_index=index), 0, 0)
    rolled = gen._random_artifact(state, SPDRandom())
    return _rolled_item_to_item(rolled, 0, 0) if rolled is not None else None


def _random_ring():
    from app.engine.entities.items.catalog import make_catalog_item
    ring = make_catalog_item(random.choice(_RING_KINDS))
    if random.randrange(3) == 0:
        ring.level = 1
        if random.randrange(5) == 0:
            ring.level = 2
    return ring


def _random_good_enchant() -> str:
    name, _cursed = roll_weapon_enchant(random, enchant_mult=10.0, curse_mult=0.0)
    return name


def _floor_set(depth: int, level: int) -> int:
    from app.engine.dungeon.spd_levelgen.generator import _FLOOR_SET_TIER_PROBS
    return max(0, min(int((depth + level) / 5), len(_FLOOR_SET_TIER_PROBS) - 1))


def _random_weapon(depth: int, level: int) -> ItemBase:
    """`Generator.randomWeapon(floorSet, true)`, then Wealth's enchant fix-up: no curse, and a chance
    of an enchantment growing with the drop level."""
    from app.engine.dungeon.spd_levelgen import generator as gen
    from app.engine.game.spd_adapter import _rolled_item_to_item
    from app.engine.entities.weapons.weapon_enchants import roll_weapon_level
    tier = _weighted_index(gen._FLOOR_SET_TIER_PROBS[_floor_set(depth, level)])
    category = f"WEP_T{tier + 1}"
    index = _weighted_index(getattr(gen, f"_{category}"))
    weapon = _rolled_item_to_item(
        gen.RolledItem(category=category, level=roll_weapon_level(), item_index=index, is_upgradable=True), 0, 0)
    if weapon.enchantment not in ENCHANT_RARITY and random.randrange(10) < level:
        weapon.enchantment = _random_good_enchant()
    elif weapon.enchantment in CURSES:
        weapon.enchantment = None
    return weapon


def _random_armor(depth: int, level: int) -> ItemBase:
    """`Generator.randomArmor(floorSet)`, then Wealth's glyph fix-up."""
    from app.engine.dungeon.spd_levelgen import generator as gen
    from app.engine.entities.weapons.weapon_enchants import roll_weapon_level
    from app.engine.game.spd_adapter import _rolled_item_to_item
    tier = _weighted_index(gen._FLOOR_SET_TIER_PROBS[_floor_set(depth, level)])
    armor = _rolled_item_to_item(
        gen.RolledItem(category="ARMOR", level=roll_weapon_level(), tier=tier + 1, is_upgradable=True), 0, 0)
    glyph = armor.enchantment.type
    if glyph not in GLYPH_RARITY and random.randrange(10) < level:
        armor.enchantment.type = roll_armor_glyph(random, glyph_mult=10.0, curse_mult=0.0)[0] or "none"
    elif glyph in CURSE_GLYPHS:
        armor.enchantment = ArmorEnchantment()
    return armor


def gen_equipment_drop(level: int, depth: int, run_state=None) -> ItemBase:
    """`RingOfWealth.genEquipmentDrop`: a weapon (40%), armor (20%), ring (20%) or artifact (20%), never
    cursed, at least +(level+1)/2."""
    pick = random.randrange(5)
    if pick <= 1:
        result = _random_weapon(depth, level)
    elif pick == 2:
        result = _random_armor(depth, level)
    elif pick == 3:
        result = _random_ring()
    else:
        result = _random_artifact(run_state) or _random_ring()
    min_level = (level + 1) // 2
    if result.level < min_level:
        result.level = min_level
    result.cursed = False
    result.cursed_known = True
    return result


def drop_chance_multiplier(hero) -> float:
    """`RingOfWealth.dropChanceMultiplier`: 1.2 per level of the hero's Wealth rings, on a mob's loot chance."""
    from app.engine.entities.rings.rings import ring_buffed_bonus
    return WEALTH_DROP_CHANCE_BASE ** ring_buffed_bonus(hero, "wealth")


def try_for_bonus_drop(hero, tries: int, run_state=None) -> List[ItemBase]:
    """`RingOfWealth.tryForBonusDrop`: each try counts the hero's Wealth counters down; whenever one runs
    out an item drops, equipment every 5-10 drops and a consumable otherwise."""
    from app.engine.entities.rings.rings import ring_buffed_bonus
    bonus = ring_buffed_bonus(hero, "wealth")
    if bonus <= 0:
        return []
    if hero._wealth_tries_to_drop is None:
        hero._wealth_tries_to_drop = float(normal_int_range(0, 20))
    if hero._wealth_drops_to_equip is None:
        hero._wealth_drops_to_equip = float(normal_int_range(5, 10))

    drops: List[ItemBase] = []
    hero._wealth_tries_to_drop -= tries
    while hero._wealth_tries_to_drop <= 0:
        if hero._wealth_drops_to_equip <= 0:
            drops.append(gen_equipment_drop(_equipment_bonus(hero) - 1, hero.floor_id, run_state))
            hero._wealth_drops_to_equip += normal_int_range(5, 10)
        else:
            drops.append(gen_consumable_drop(bonus - 1, hero.floor_id, hero))
            hero._wealth_drops_to_equip -= 1
        hero._wealth_tries_to_drop += normal_int_range(0, 20)
    return drops


def _equipment_bonus(hero) -> int:
    """The level equipment drops scale with: a second Ring of Wealth adds at most two levels, so an upgraded
    one cannot farm another (RingOfWealth.tryForBonusDrop)."""
    from app.engine.entities.items.equip import Ring
    equip_bonus = 0
    for slot in ("ring", "misc"):
        ring = getattr(hero.belongings, slot, None)
        if isinstance(ring, Ring) and ring.buff_class == "wealth":
            level = solo_buffed_bonus(ring, hero)
            if level > equip_bonus:
                equip_bonus = level + min(equip_bonus, 2)
            else:
                equip_bonus += min(level, 2)
    return equip_bonus
