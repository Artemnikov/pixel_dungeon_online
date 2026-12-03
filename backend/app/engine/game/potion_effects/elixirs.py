# Copyright (C) 2026 ArtemNikov
#
"""Elixirs (SPD items/potions/elixirs/)."""

from __future__ import annotations

from app.engine.game.potion_effects.base import PotionEffect, register
from app.engine.game.potion_effects.potions import FULL_DEBUFF_CLEANSE


@register
class ArcaneArmor(PotionEffect):
    key = "arcane_armor"

    def apply(self, game, player, item, tx, ty):
        from app.engine.game.barkskin import apply_arcane_armor
        apply_arcane_armor(player, 5 + player.level // 2, 80)


@register
class DragonsBlood(PotionEffect):
    key = "dragons_blood"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("fire_imbue", duration=50.0)


@register
class FeatherFall(PotionEffect):
    key = "feather_fall"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("feather_fall", duration=50.0)


@register
class HoneyedHealing(PotionEffect):
    key = "honeyed_healing"

    def apply(self, game, player, item, tx, ty):
        max_hp = player.get_total_max_hp()
        player.hp = max_hp
        player.cleanse(FULL_DEBUFF_CLEANSE)
        game.add_event("HEAL", {"target": player.id, "amount": max_hp}, floor_id=player.floor_id)


@register
class IcyTouch(PotionEffect):
    key = "icy_touch"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("frost_imbue", duration=50.0, stack_mode="extend")


@register
class Might(PotionEffect):
    # ElixirOfMight.apply: +1 STR and a fresh 5-level HTBoost; HP rises
    # with the new max (Hero.updateHT(true)).
    key = "might"

    def apply(self, game, player, item, tx, ty):
        player.strength += 1
        old_ht = player.get_total_max_hp()
        player.add_buff("ht_boost", duration=1.0e9, level=5)
        gained = max(0, player.get_total_max_hp() - old_ht)
        player.hp = min(player.get_total_max_hp(), player.hp + gained)
        return {"str_gained": 1, "hp_gained": gained}


@register
class ToxicEssence(PotionEffect):
    key = "toxic_essence"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("toxic_imbue", duration=50.0)
