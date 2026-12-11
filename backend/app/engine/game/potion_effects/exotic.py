# Copyright (C) 2026 ArtemNikov
#
"""Exotic potions (SPD items/potions/exotic/)."""

from __future__ import annotations

import math

from app.engine.entities.base import consume_backpack_item as _consume_item
from app.engine.game.potion_effects.base import PotionEffect, register
from app.engine.game.blobs import seed_storm_clouds
from app.engine.game.terrain_primitives import _create_gas


@register
class Cleansing(PotionEffect):
    key = "cleansing"

    def apply(self, game, player, item, tx, ty):
        from app.engine.game.cleanse import cleanse
        cleanse(player)


@register
class CorrosiveGas(PotionEffect):
    # Drink: release at player's feet (like throwing at self)
    key = "corrosive_gas"

    def apply(self, game, player, item, tx, ty):
        floor = game._get_or_create_floor(player.floor_id)
        _create_gas(floor, (player.pos.x, player.pos.y), 5 + player.floor_id // 2, "corrosive_gas",
                    gas_strength=2 + game.scaling_depth(player.floor_id) // 5, owner=player.id)
        dmg = max(1, player.hp // 4)
        player.take_damage(dmg)
        from app.engine.game.ooze import apply_ooze
        apply_ooze(player, 10.0)
        game.add_event("DAMAGE", {"target": player.id, "amount": dmg}, floor_id=player.floor_id)
        game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)


@register
class DragonsBreath(PotionEffect):
    # Breathe fire in 3 tiles in a line toward tx/ty (or random direction)
    key = "dragons_breath"

    def apply(self, game, player, item, tx, ty):
        floor = game._get_or_create_floor(player.floor_id)
        if tx is not None and ty is not None and (tx != player.pos.x or ty != player.pos.y):
            dx = tx - player.pos.x
            dy = ty - player.pos.y
            mag = max(1, math.hypot(dx, dy))
            sx, sy = dx/mag, dy/mag
        else:
            sx, sy = 1.0, 0.0
        fire_cells = set()
        fire_vol = {}
        strength = 3 + player.floor_id
        for step in range(1, 4):
            nx, ny = round(player.pos.x + sx*step), round(player.pos.y + sy*step)
            if not (0 <= nx < floor.width and 0 <= ny < floor.height):
                break
            if not (floor.flags and floor.flags.passable[ny][nx]):
                break
            fire_cells.add((nx, ny))
            fire_vol[(nx, ny)] = strength
            for mob in floor.mobs.values():
                if mob.is_alive and mob.pos.x == nx and mob.pos.y == ny:
                    mob.add_buff("burning", duration=8.0, level=1, stack_mode="extend")
                    from app.engine.game.dot_death import tag_dot_source
                    tag_dot_source(mob, player.id, "burning")
        if fire_cells:
            blob_id = f"fire_breath_{player.id}"
            floor.blob_areas[blob_id] = {"type": "fire", "cells": fire_cells, "volume": fire_vol,
                                           "owner": player.id}
            game.add_event("FLAME_BURST", {"x": player.pos.x, "y": player.pos.y}, floor_id=player.floor_id)


@register
class EarthenArmor(PotionEffect):
    key = "earthen_armor"

    def apply(self, game, player, item, tx, ty):
        from app.engine.game.barkskin import apply_barkskin
        apply_barkskin(player, 2 + player.level // 3, 50)


@register
class MagicalSight(PotionEffect):
    key = "magical_sight"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("magical_sight", duration=50.0, level=12)


@register
class Mastery(PotionEffect):
    # Stub: open item selection dialog for strength reduction
    key = "mastery"

    def apply(self, game, player, item, tx, ty):
        game.add_event("MASTERY_SELECT", {"player": player.id}, floor_id=player.floor_id, player_id=player.id)


@register
class Shielding(PotionEffect):
    key = "shielding"

    def apply(self, game, player, item, tx, ty):
        shield_amount = round(0.6 * player.get_total_max_hp() + 10)
        player.shield_hp = getattr(player, "shield_hp", 0) + shield_amount
        player.add_buff("shielded", duration=999.0, level=shield_amount)


@register
class ShroudingFog(PotionEffect):
    key = "shrouding_fog"

    def apply(self, game, player, item, tx, ty):
        floor = game._get_or_create_floor(player.floor_id)
        _create_gas(floor, (player.pos.x, player.pos.y), 8 + player.floor_id // 2, "smoke_screen")
        game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)


@register
class SnapFreeze(PotionEffect):
    key = "snap_freeze"

    def apply(self, game, player, item, tx, ty):
        cx, cy = player.pos.x, player.pos.y
        floor = game._get_or_create_floor(player.floor_id)
        for mob in floor.mobs.values():
            if not mob.is_alive or mob.faction == player.faction:
                continue
            if abs(mob.pos.x - cx) <= 3 and abs(mob.pos.y - cy) <= 3:
                mob.add_buff("frost", duration=10.0, level=1)
                mob.add_buff("roots", duration=10.0)
        player.add_buff("frost", duration=5.0, level=1)
        game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)


@register
class Stamina(PotionEffect):
    key = "stamina"

    def apply(self, game, player, item, tx, ty):
        player.add_buff("stamina", duration=100.0)


@register
class StormClouds(PotionEffect):
    key = "storm_clouds"

    def apply(self, game, player, item, tx, ty):
        floor = game._get_or_create_floor(player.floor_id)
        seed_storm_clouds(floor, (player.pos.x, player.pos.y))
        game.add_event("PLAY_SOUND", {"sound": "SHATTER"}, floor_id=player.floor_id)


@register
class DivineInspiration(PotionEffect):
    """`PotionOfDivineInspiration.drink`: no time passes and the potion is not used up until a tier is picked."""

    key = "divine_inspiration"

    def drink(self, game, player, item, tx=None, ty=None):
        by_id = item.kind not in game.identified_kinds
        game.identify_kind(item, player)
        if by_id:
            _consume_item(player, item)
        game.begin_divine_inspiration(player, item, by_id)
