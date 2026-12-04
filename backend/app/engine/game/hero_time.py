# Copyright (C) 2026 ArtemNikov
#
"""SPD `Hero.spend` / `Hero.cooldown` / `Hero.rest` seam: how long a hero's
action takes and what resting does.

Real-time rooms pace heroes on the wall clock, so spending is a no-op there;
turn rooms override these on the SPD scheduler.
"""

import time

from app.engine.game.constants import SHORT_FOOD_EATING_TIME, SHORT_FOOD_KINDS, TIME_TO_EAT


class HeroTimeMixin:
    def spend_hero(self, player, turns: float) -> None:
        """SPD `hero.spend(turns)`: charge the hero's current action extra time."""
        return None

    def refund_hero_turn(self, player) -> None:
        """SPD `hero.spend(-hero.cooldown())`: the current action costs no time."""
        return None

    def hero_cooldown(self, player) -> float:
        """SPD `hero.cooldown()`: turns until the hero's next action."""
        return max(1.0, getattr(player, "action_until", 0.0) - time.time())

    def rest(self, player) -> None:
        """SPD `Hero.rest`: waiting fires the talents that trigger on rest."""
        player.talents.fire("on_rest", self)

    def eating_time(self, player, food_item) -> float:
        """SPD `Food.eatingTime`, in turns."""
        base = SHORT_FOOD_EATING_TIME if getattr(food_item, "kind", "") in SHORT_FOOD_KINDS else TIME_TO_EAT
        return player.talents.fold("eating_time", base, food_item)

    def hero_attack_done(self, player, target, hit: bool) -> None:
        """SPD `Hero.onAttackComplete`: the attack costs its delay (nothing
        after a Lethal Momentum kill), then a landed hit on an enemy extends
        a Gladiator's combo."""
        if player.get_attack_delay() <= 0:
            player.last_attack_time = 0.0
            self.refund_hero_turn(player)
        if hit and player.subclass_info.subclass == "gladiator" and target.faction != player.faction:
            from app.engine.game.buff_types.warrior import combo_hit
            combo_hit(self, player, target)
