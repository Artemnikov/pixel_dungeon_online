# Copyright (C) 2026 ArtemNikov
#
"""Scroll of Metamorphosis (`items/scrolls/exotic/ScrollOfMetamorphosis.java`).

Reading opens `WndMetamorphChoose` (pick a class talent), which opens
`WndMetamorphReplace` (pick one of the random replacements). The scroll is used
up when the replacement window opens, or at once when reading it identified it;
cancelling after that still spends the time.
"""

from __future__ import annotations

import random
from app.engine.entities.base import consume_backpack_item
from app.engine.entities.talent_data.metamorphosis import choosable_talents, replacement_options
from app.engine.game.constants import METAMORPH_TALENT_FACTOR


class MetamorphosisMixin:
    def begin_metamorph(self, player, scroll, by_id: bool, anonymous: bool = False) -> None:
        """`ScrollOfMetamorphosis.doRead`: `by_id` when reading identified (and used up) the scroll;
        `anonymous` for a scroll recalled by Recall Inscription."""
        player._pending_metamorph = {"scroll": scroll, "by_id": by_id, "anonymous": anonymous,
                                     "replacing": None, "tier": 0, "options": []}
        self._emit_metamorph_window(player)

    def _choices(self, player):
        info = player.subclass_info
        return choosable_talents(player.class_type, info.metamorphed_talents, player.level,
                                 info.subclass is not None, bool(player.armor_ability))

    def _emit_metamorph_window(self, player) -> None:
        pending = player._pending_metamorph
        if pending["replacing"] is None:
            self.add_event("METAMORPH_OPEN", {
                "player": player.id, "by_id": pending["by_id"],
                "choices": [list(tier) for tier in self._choices(player)],
            }, floor_id=player.floor_id, player_id=player.id)
        else:
            self.add_event("METAMORPH_OPTIONS", {
                "player": player.id, "old_talent": pending["replacing"], "tier": pending["tier"],
                "options": list(pending["options"]),
            }, floor_id=player.floor_id, player_id=player.id)

    def reemit_pending_metamorph(self, player) -> None:
        if getattr(player, "_pending_metamorph", None) is not None:
            self._emit_metamorph_window(player)

    def metamorph_choose(self, player_id: str, old_talent: str) -> bool:
        """`WndMetamorphReplace(replacing, tier)`: use up the scroll and roll one replacement per other class."""
        player = self.players.get(player_id)
        pending = getattr(player, "_pending_metamorph", None)
        if pending is None or pending["replacing"] is not None:
            return False
        tier = next((i for i, ids in enumerate(self._choices(player), 1) if old_talent in ids), 0)
        if tier == 0:
            return False
        if not pending["by_id"] and not pending["anonymous"]:
            scroll = player.belongings.get_item(pending["scroll"].id)
            if scroll is None:
                player._pending_metamorph = None
                return False
            consume_backpack_item(player, scroll)
        pending.update(replacing=old_talent, tier=tier, options=replacement_options(
            player.talents.tiers()[tier - 1], tier, old_talent, random))
        self._emit_metamorph_window(player)
        return True

    def metamorph_replace(self, player_id: str, old_talent: str, new_talent: str) -> bool:
        """`TalentButton` METAMORPH_REPLACE, then `ScrollOfMetamorphosis.onMetamorph`."""
        player = self.players.get(player_id)
        pending = getattr(player, "_pending_metamorph", None)
        if pending is None or pending["replacing"] != old_talent or new_talent not in pending["options"]:
            return False
        player._pending_metamorph = None
        points = player.subclass_info.metamorphose(old_talent, new_talent)
        self._recompute_talent_points(player)
        scroll = pending["scroll"]
        if not pending["anonymous"]:
            player.talents.fire("on_scroll_used", self, METAMORPH_TALENT_FACTOR)
            player.talents.fire("on_scroll_item_used", self, scroll)
        self.add_event("READ", {"player": player.id, "item": scroll.id, "sound": "READ", "visual": "CHANGE"},
                       floor_id=player.floor_id)
        self.add_event("TALENT_METAMORPHED", {
            "player": player.id, "old_talent": old_talent, "new_talent": new_talent, "tier": pending["tier"],
        }, floor_id=player.floor_id, player_id=player.id)
        if points > 0:
            player.talents.impl(new_talent).on_upgraded(player, points, self)
        return True

    def metamorph_cancel(self, player_id: str) -> bool:
        """Closing either window; true when it costs the read time (the scroll is already gone)."""
        player = self.players.get(player_id)
        pending = getattr(player, "_pending_metamorph", None)
        if pending is None:
            return False
        player._pending_metamorph = None
        return pending["replacing"] is not None or pending["by_id"]
