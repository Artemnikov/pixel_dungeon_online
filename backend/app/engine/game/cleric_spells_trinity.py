# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/spells/{BodyForm,MindForm,SpiritForm}.java`: imbue a Trinity form.

SPD opens `WndItemtypeSelect` then `WndItemConfirm`; here a cast without `item_id` lists the options
(`TRINITY_SELECT` event, no time, no charge) and a cast with the chosen effect confirms it.
"""
from __future__ import annotations

from typing import Any, Optional

from app.engine.entities.items.artifacts import HolyTome
from app.engine.game.buff_types.cleric_trinity import trinity_forms
from app.engine.game.cleric_spell_base import ClericSpell, register_spell
from app.engine.game.cleric_trinity import effect_name, form_options
from app.engine.game.constants import BODY_FORM_CHARGE, MIND_FORM_CHARGE, SPIRIT_FORM_CHARGE


class _FormSpell(ClericSpell):
    """`InventoryClericSpell` of a Trinity form: assigns it the chosen item type's effect."""

    tier = 4
    targeting = "effect"
    form = ""
    charge = 1

    def charge_use(self, hero: Any) -> float:
        return self.charge

    def on_cast(self, game: Any, hero: Any, tome: HolyTome, tx: Optional[int], ty: Optional[int],
                item_id: Optional[str] = None) -> bool:
        options = form_options(hero, self.form)
        if item_id is None:
            game.add_event("TRINITY_SELECT", {"player": hero.id, "spell": self.id, "options": options},
                           player_id=hero.id)
            return False
        if item_id not in {option["id"] for option in options}:
            return False
        setattr(trinity_forms(hero), self.form, item_id)
        game.spend_hero(hero, 0.0)
        self.finish_cast(game, hero, tome)
        game.add_event("TRINITY_FORM", {"player": hero.id, "form": self.form, "effect": item_id,
                                        "name": effect_name(item_id)},
                       floor_id=hero.floor_id, source_player_id=hero.id)
        game.add_event("PLAY_SOUND", {"sound": "TELEPORT"}, floor_id=hero.floor_id)
        return True


@register_spell
class BodyForm(_FormSpell):
    id = "body_form"
    form = "body"
    charge = BODY_FORM_CHARGE


@register_spell
class MindForm(_FormSpell):
    id = "mind_form"
    form = "mind"
    charge = MIND_FORM_CHARGE


@register_spell
class SpiritForm(_FormSpell):
    id = "spirit_form"
    form = "spirit"
    charge = SPIRIT_FORM_CHARGE
