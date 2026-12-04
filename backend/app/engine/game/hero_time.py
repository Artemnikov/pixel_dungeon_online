# Copyright (C) 2026 ArtemNikov
#
"""SPD `Hero.spend` / `Hero.cooldown` seam: how long a hero's action takes.

Real-time rooms pace heroes on the wall clock, so spending is a no-op there;
turn rooms override these on the SPD scheduler.
"""

import time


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
