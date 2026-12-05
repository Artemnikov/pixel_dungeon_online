# Copyright (C) 2026 ArtemNikov
#
"""SPD `Wand.wandProc`: what a hero's zap does to a character it reaches."""

from typing import Optional

from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Subclass
from app.engine.game.buff_types.mage import try_soul_mark


def wand_proc(game, hero, wand, target, charges_used: Optional[int] = None) -> None:
    """Called once per character a zap of `wand` reaches, before its damage.

    `charges_used` defaults to the wand's cast cost; a cursed zap always
    counts as 1 (SPD `CursedWand.tryForWandProc`).
    """
    level = wand.buffed_lvl()
    if charges_used is None:
        charges_used = wand.charges_per_cast()
    from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
    get_cleric_subclass_strategy(hero).detonate_illuminated(game, hero, target)
    hero.talents.fire("on_wand_proc", game, target, level, charges_used)
    if not isinstance(target, Player) and hero.subclass_info.subclass == Subclass.WARLOCK:
        try_soul_mark(hero, target, level, charges_used)


def wand_refusal(hero, wand) -> Optional[str]:
    """`Wand.tryToZap`: why a zap is refused (magic immunity, too few charges), or None."""
    if hero.has_buff("magic_immune"):
        return "Your wand fizzles; you cannot use wands while magic immune."
    if wand.charges < wand.charges_per_cast():
        return "Your wand fizzles; it must not have enough charge."
    return None
