# Copyright (C) 2026 ArtemNikov
#
"""Standard potions (SPD items/potions/)."""

from __future__ import annotations

from app.engine.game.potion_effects.base import PotionEffect, register
from app.engine.game.terrain_primitives import _create_fire_blob, _create_gas

# PotionOfPurity's debuff list; Cleansing/HoneyedHealing cure that same set
# plus the five debuffs Purity leaves untouched (SPD PotionOfCleansing).
PURITY_DEBUFFS = ("poison", "blindness", "bleeding", "weakness", "slow", "burning", "cripple")
FULL_DEBUFF_CLEANSE = PURITY_DEBUFFS + ("paralysis", "terror", "drowsy", "frost", "ooze")
HEALING_POTION_CLEANSE = ("poison", "bleeding", "cripple", "ooze")


@register
class Healing(PotionEffect):
    # Mirrors PotionOfHealing: heal 0.8*maxHP+14 over time, 25% of the remaining
    # pool per heal-tick. Reviving potions are consumed by reviving a downed ally
    # (see move_entity), not by self-drinking, so they no-op here.
    key = "regen"

    def apply(self, game, player, item, tx, ty):
        player.cleanse(HEALING_POTION_CLEANSE)
        amount = round(0.8 * player.get_total_max_hp() + 14)
        player.set_heal(amount, 0.25, 0)


@register
class Fury(PotionEffect):
    key = "fury"

    def apply(self, game, player, item, tx, ty):
        player.has_fury = True
        player.fury_turns_remaining = 10


@register
class AquaRejuvenation(PotionEffect):
    key = "aqua_rejuv"

    def apply(self, game, player, item, tx, ty):
        pool = round(player.get_total_max_hp() * 1.5)
        player.aqua_heal_left = max(player.aqua_heal_left, pool)


@register
class MindVision(PotionEffect):
    # SPD MindVision: 20-turn buff revealing every mob's position through walls.
    key = "mind_vision"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("mind_vision", duration=20.0)


@register
class Invisibility(PotionEffect):
    # SPD Invisibility: 20-turn buff. Attacking breaks invisibility (see
    # combat._dispel_stealth). Reference-counted on Entity.invisible.
    key = "invisibility"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("invisibility", duration=20.0)


@register
class LiquidFlame(PotionEffect):
    key = "liquid_flame"

    def apply(self, game, player, item, tx, ty):
        dmg = max(1, player.hp // 3)
        player.take_damage(dmg)
        player.add_buff("burning", duration=8.0, level=1, stack_mode="extend")
        game.add_event("DAMAGE", {"target": player.id, "amount": dmg, "burning": True}, floor_id=player.floor_id)
        game.add_event("FLAME_BURST", {"x": player.pos.x, "y": player.pos.y}, floor_id=player.floor_id)
        floor = game._get_or_create_floor(player.floor_id)
        if _create_fire_blob(floor, (player.pos.x, player.pos.y), 1 + player.floor_id, f"fire_drink_{player.id}",
                         owner=player.id):
            game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)
            game.add_event("PLAY_SOUND", {"sound": "BURNING"}, floor_id=player.floor_id)


@register
class ToxicGas(PotionEffect):
    key = "toxic_gas"

    def apply(self, game, player, item, tx, ty):
        dmg = max(1, player.hp // 4)
        player.take_damage(dmg)
        player.add_buff("poison", duration=10.0, level=1, stack_mode="extend")
        game.add_event("DAMAGE", {"target": player.id, "amount": dmg}, floor_id=player.floor_id)
        floor = game._get_or_create_floor(player.floor_id)
        _create_gas(floor, (player.pos.x, player.pos.y), 4 + player.floor_id // 2, "toxic_gas")
        game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)


@register
class ParalyticGas(PotionEffect):
    key = "paralytic_gas"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("paralysis", duration=5.0, level=1, stack_mode="extend")
        floor = game._get_or_create_floor(player.floor_id)
        _create_gas(floor, (player.pos.x, player.pos.y), 4 + player.floor_id // 2, "paralytic_gas")
        game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)


@register
class Levitation(PotionEffect):
    key = "levitation"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("levitation", duration=20.0)


@register
class Haste(PotionEffect):
    key = "haste"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("haste", duration=20.0)


@register
class Frost(PotionEffect):
    key = "frost"

    def apply(self, game, player, item, tx, ty):
        dmg = max(1, round(player.get_total_max_hp() * 0.1))
        player.take_damage(dmg)
        player.add_buff("frost", duration=10.0, level=1)
        game.add_event("DAMAGE", {"target": player.id, "amount": dmg}, floor_id=player.floor_id)
        game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)


@register
class Purity(PotionEffect):
    # PotionOfPurity.apply: BlobImmunity for its full duration.
    key = "purity"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("blob_immunity", duration=20.0, stack_mode="extend")


@register
class Experience(PotionEffect):
    key = "experience"

    def apply(self, game, player, item, tx, ty):
        amount = max(1, round((player.get_total_max_hp() - player.hp) * 2))
        if player.earn_exp(amount):
            game.add_event("LEVEL_UP", {"player": player.id, "level": player.level}, floor_id=player.floor_id)


@register
class Strength(PotionEffect):
    key = "strength"

    def apply(self, game, player, item, tx, ty):
        player.strength = min(player.strength + 1, 30)
