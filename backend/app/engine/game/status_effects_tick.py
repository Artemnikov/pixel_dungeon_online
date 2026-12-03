# Copyright (C) 2026 ArtemNikov
#
"""Client-facing status effect bookkeeping: STATE_EFFECT event emission and
the player active_effects list synced to the frontend HUD each tick.
"""

from typing import List

from app.engine.entities.buff_type import buff_type
from app.engine.entities.player import Effect, Player
from app.engine.game.buff_icons import collect_effects


class StatusEffectRegistry:
    """The hero BuffIndicator: SPD icon specs (see `game/buff_icons`)."""

    def collect(self, entity) -> List[Effect]:
        return collect_effects(entity, getattr(entity, "active_effects", None))


DEFAULT_STATUS_EFFECT_REGISTRY = StatusEffectRegistry()


class StatusEffectsTickMixin:
    def _emit_state_effects(self):
        for player in self.players.values():
            if not player.is_alive:
                continue
            self._check_state_buff(player, player.pos.x, player.pos.y, player.floor_id)
        for floor_id in self.active_floor_ids:
            floor = self.floors[floor_id]
            for mob in floor.mobs.values():
                if not mob.is_alive:
                    continue
                self._check_state_buff(mob, mob.pos.x, mob.pos.y, floor_id)

    def _check_state_buff(self, entity, x, y, floor_id):
        """One STATE_EFFECT per attached buff whose SPD class shows a state
        particle (`BuffType.state_effect`), plus the Barrier shield's."""
        barrier_buff = False
        for buff in entity.buffs:
            bt = buff_type(buff.type)
            effect = bt.state_effect
            if effect is None:
                continue
            barrier_buff = barrier_buff or bt.key == "barrier"
            self._emit_state_effect(entity, effect, x, y, floor_id)
        if not barrier_buff and entity.shields and entity.get_shield("barrier") is not None:
            self._emit_state_effect(entity, buff_type("barrier").state_effect, x, y, floor_id)

    def _emit_state_effect(self, entity, effect, x, y, floor_id):
        self.add_event("STATE_EFFECT", {
            "entity_id": entity.id,
            "effect": effect,
            "x": x,
            "y": y,
        }, floor_id=floor_id)

    def _sync_effects(self, player: Player):
        player.active_effects = DEFAULT_STATUS_EFFECT_REGISTRY.collect(player)

