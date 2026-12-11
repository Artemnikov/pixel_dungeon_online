# Copyright (C) 2026 ArtemNikov
#
"""Damage-over-time ticking (ooze, burning, poison/corrosion -- see
game/buff_types/dot.py) and their side effects (inventory burning, igniting
flammable floor tiles).
"""

import random
from typing import List

from app.engine.entities.buff_type import buff_type
from app.engine.entities.items.consumables import ChargrilledMeat, FrozenCarpaccio, MysteryMeat
from app.engine.entities.player import Player
from app.engine.game.buff_types.dot import DOT_PHASES
from app.engine.game.floor_state import FloorState


class DamageOverTimeMixin:
    def _process_dots(self, floor_id: int, active_players: List[Player]):
        """Every DoT buff's turn on this floor, phase by phase (DOT_PHASES):
        active heroes first, then living mobs."""
        floor = self._get_or_create_floor(floor_id)
        for phase in DOT_PHASES:
            types = [buff_type(key) for key in phase]
            for player in active_players:
                self._dot_entity(player, types, "dot_player", floor, floor_id)
            for mob in list(floor.mobs.values()):
                if mob.is_alive:
                    self._dot_entity(mob, types, "dot_mob", floor, floor_id)

    def _dot_entity(self, entity, types, hook, floor, floor_id):
        for bt in types:
            buff = entity.buffs.get(bt.key)
            if buff is not None:
                getattr(bt, hook)(self, entity, buff, floor, floor_id)

    def _burn_player_inventory(self, player: Player, burning, floor_id: int):
        burning.total_seconds += 1.0
        if burning.total_seconds < 4.0:
            return

        chance = (burning.total_seconds - 3.0) / 3.0
        if random.random() >= chance:
            return

        burning.total_seconds = 0.0

        inv = player.inventory
        for item in list(inv):
            if item.kind == "scroll" and not item.unique:
                inv.remove(item)
                self.add_event("PLAY_SOUND", {"sound": "BURNING"}, floor_id=floor_id)
                return

        for item in list(inv):
            if isinstance(item, (MysteryMeat, FrozenCarpaccio)):
                idx = inv.index(item)
                cooked = ChargrilledMeat(id=item.id, quantity=item.quantity)
                inv[idx] = cooked
                self.add_event("PLAY_SOUND", {"sound": "BURNING"}, floor_id=floor_id)
                return

    def _ignite_floor_if_flammable(self, entity, floor: FloorState, floor_id: int):
        """Seed fire under a burning entity standing on a flammable tile w/o fire.
        Mirrors SPD Burning.act() lines 161-163."""
        x, y = entity.pos.x, entity.pos.y
        if not (floor.flags and floor.flags.flamable[y][x]):
            return
        has_fire = any(
            b.get("type") == "fire" and (x, y) in b.get("cells", set())
            for b in floor.blob_areas.values()
        )
        if has_fire:
            return
        blob_id = f"burning_footprint_{entity.id}"
        floor.blob_areas[blob_id] = {
            "type": "fire",
            "cells": {(x, y)},
            "volume": {(x, y): 4},
        }
        burning = entity.buffs.get("burning")
        if burning is not None and burning.source_id:
            floor.blob_areas[blob_id]["owner"] = burning.source_id
