# Copyright (C) 2026 ArtemNikov
#
"""SPD `Statistics.itemTypesDiscovered`: the item types a hero has identified this run.

Keys are the item `kind`, or `enchant:<name>` / `glyph:<name>` for a weapon enchantment or armor glyph
that identified gear carried. Recorded when the hero picks something up (`Item.collect`) and when
Trinity lists its options (`Item.identify` / `Weapon.enchant` cover the rest).
"""
from __future__ import annotations

from typing import Any, List

ENCHANT_PREFIX = "enchant:"
GLYPH_PREFIX = "glyph:"


def _identified(item: Any) -> bool:
    return bool(getattr(item, "level_known", False) and getattr(item, "cursed_known", False))


def item_type_keys(item: Any) -> List[str]:
    """`Item.collect` / `Weapon.collect` / `Armor.collect`: the types an identified item reveals."""
    if not _identified(item):
        return []
    keys = [item.kind]
    enchantment = getattr(item, "enchantment", None)
    if isinstance(enchantment, str) and enchantment:
        keys.append(ENCHANT_PREFIX + enchantment)
    elif getattr(enchantment, "type", "none") not in ("none", None):
        keys.append(GLYPH_PREFIX + enchantment.type)
    return keys


def record_item_type_discoveries(hero: Any) -> None:
    for item in hero.belongings.all_items():
        hero.item_types_discovered.update(item_type_keys(item))


def discovered_item_types(hero: Any) -> set:
    record_item_type_discoveries(hero)
    return hero.item_types_discovered | hero.discovered_kinds
