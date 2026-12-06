# Copyright (C) 2026 ArtemNikov
#
"""Potion of Divine Inspiration (`items/potions/exotic/PotionOfDivineInspiration.java`).

Drinking asks for a talent tier; the potion is used up (at once when drinking
identified it) and the tier gets two bonus talent points, once per tier.
"""

from __future__ import annotations

from app.engine.entities.base import consume_backpack_item
from app.engine.game.buff_types.divine_inspiration import enabled_tiers, set_boosted


class DivineInspirationMixin:
    def begin_divine_inspiration(self, player, potion, by_id: bool) -> None:
        """`PotionOfDivineInspiration.drink`: the tier window, unless every tier is boosted already."""
        enabled = enabled_tiers(player)
        if not enabled:
            self.add_event("MESSAGE", {
                "key": "talent.divineInspirationNoMore",
                "text": "You can't gain any more bonus talent points.",
            }, floor_id=player.floor_id, player_id=player.id)
            return
        player._pending_divine_inspiration = {"potion": potion, "by_id": by_id}
        self._emit_divine_inspiration_window(player)

    def _emit_divine_inspiration_window(self, player) -> None:
        pending = player._pending_divine_inspiration
        self.add_event("DIVINE_INSPIRATION", {
            "player": player.id, "item": pending["potion"].id, "by_id": pending["by_id"],
            "enabled": enabled_tiers(player),
        }, floor_id=player.floor_id, player_id=player.id)

    def reemit_pending_divine_inspiration(self, player) -> None:
        if getattr(player, "_pending_divine_inspiration", None) is not None:
            self._emit_divine_inspiration_window(player)

    def choose_divine_inspiration_tier(self, player_id: str, tier: int) -> bool:
        """The window's pick: two bonus points in `tier`; costs the drinking time."""
        player = self.players.get(player_id)
        pending = getattr(player, "_pending_divine_inspiration", None)
        if pending is None or tier not in enabled_tiers(player):
            return False
        potion = pending["potion"]
        if not pending["by_id"]:
            held = player.belongings.get_item(potion.id)
            if held is None:
                player._pending_divine_inspiration = None
                return False
            consume_backpack_item(player, held)
        player._pending_divine_inspiration = None
        set_boosted(player, tier)
        self._recompute_talent_points(player)
        self.emit_drink(player, "divine_inspiration", tier=tier)
        self.add_event("MESSAGE", {
            "key": "talent.divineInspirationBonus", "text": "+2 Talent Points!", "color": "positive",
        }, floor_id=player.floor_id, player_id=player.id)
        self.on_potion_drunk(player, potion)
        return True

    def cancel_divine_inspiration(self, player_id: str) -> None:
        """The window may be closed only when the potion was already identified."""
        player = self.players.get(player_id)
        pending = getattr(player, "_pending_divine_inspiration", None)
        if pending is not None and not pending["by_id"]:
            player._pending_divine_inspiration = None
