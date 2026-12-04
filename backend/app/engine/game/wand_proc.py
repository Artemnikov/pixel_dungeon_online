# Copyright (C) 2026 ArtemNikov
#
"""SPD `Wand.wandProc`: what a hero's zap does to a character it reaches."""

from app.engine.entities.talent_enum import Subclass
from app.engine.game.buff_types.mage import try_soul_mark


def wand_proc(game, hero, wand, target) -> None:
    """Called once per character a zap of `wand` reaches, before its damage."""
    level = wand.buffed_lvl()
    charges_used = wand.charges_per_cast()
    hero.talents.fire("on_wand_proc", game, target, level, charges_used)
    if target is not hero and hero.subclass_info.subclass == Subclass.WARLOCK:
        try_soul_mark(hero, target, level, charges_used)
