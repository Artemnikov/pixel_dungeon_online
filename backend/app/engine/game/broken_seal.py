# Copyright (C) 2026 ArtemNikov
#
"""Affixing, detaching and moving the Broken Seal (SPD `items/BrokenSeal.java`,
`Armor.doEquip`/`AC_DETACH`). The seal's shield itself is the `warrior_shield` buff."""

from __future__ import annotations

from typing import Optional

from app.engine.entities.items.broken_seal import BrokenSeal
from app.engine.entities.items.equip import Armor
from app.engine.game.buff_types.warrior import affect_warrior_shield

PROMPT_GLYPH = "glyph"
PROMPT_TRANSFER = "transfer"


def _say(game, player, text: str) -> None:
    game.add_event("MESSAGE", {"text": text}, floor_id=player.floor_id, player_id=player.id)


def _armors(player) -> list:
    return [it for it in player.belongings.all_items() if isinstance(it, Armor)]


def request_affix(game, player, seal: BrokenSeal) -> None:
    """`BrokenSeal.execute(AC_AFFIX)`: ask which armor gets the seal."""
    candidates = [a.id for a in _armors(player)]
    if not candidates:
        return
    game.add_event("SEAL_AFFIX_CHOICE_AVAILABLE",
                   {"player": player.id, "seal_id": seal.id, "candidates": candidates},
                   floor_id=player.floor_id, player_id=player.id)


def choose_affix_target(game, player, seal_id: str, armor_id: str) -> None:
    seal = player.belongings.get_item(seal_id)
    armor = player.belongings.get_item(armor_id)
    if isinstance(seal, BrokenSeal) and isinstance(armor, Armor):
        affix_to_armor(game, player, seal, armor, seal)


def _outgoing(player, outgoing_id: str):
    return player.belongings.get_item(outgoing_id)


def affix_to_armor(game, player, seal: BrokenSeal, armor: Armor, outgoing) -> None:
    """`BrokenSeal.affixToArmor`: `outgoing` is the seal item itself or the
    armor it is moving off."""
    if not armor.cursed_known:
        _say(game, player, "You must identify whether that armor is cursed or not first.")
    elif armor.cursed and not (seal.has_glyph() and seal.glyph in _curse_glyphs()):
        _say(game, player, "The seal won't apply to cursed armor.")
    elif (armor.enchantment.type != "none" and seal.has_glyph() and seal.can_transfer_glyph(player)
            and armor.enchantment.type != seal.glyph):
        player._pending_seal = {"prompt": PROMPT_GLYPH, "seal_id": seal.id, "armor_id": armor.id,
                                "outgoing_id": outgoing.id}
        game.add_event("SEAL_PROMPT",
                       {"player": player.id, "prompt": PROMPT_GLYPH,
                        "armor_glyph": armor.enchantment.type, "seal_glyph": seal.glyph},
                       floor_id=player.floor_id, player_id=player.id)
    else:
        _finish_affix(game, player, seal, armor, outgoing)


def _curse_glyphs():
    from app.engine.entities.armors.armor_glyphs import CURSE_GLYPHS
    return CURSE_GLYPHS


def _finish_affix(game, player, seal: BrokenSeal, armor: Armor, outgoing, keep_armor_glyph: bool = False) -> None:
    if outgoing is seal:
        player.belongings.backpack.detach_all(seal.id)
        player.quickslot.clear_item(seal.id)
    elif isinstance(outgoing, Armor):
        outgoing.detach_seal(player)
    if keep_armor_glyph:
        seal.glyph = "none"
    armor.affix_seal(seal)
    if player.belongings.armor is armor:
        affect_warrior_shield(player)
    _say(game, player, "You affix the seal to your armor!")
    game.add_event("PLAY_SOUND", {"sound": "UNLOCK"}, floor_id=player.floor_id, player_id=player.id)
    game.add_event("AFFIX_SEAL", {"player": player.id, "armor": armor.id},
                   floor_id=player.floor_id, source_player_id=player.id)


def detach_seal(game, player, armor: Armor) -> Optional[BrokenSeal]:
    """`Armor.AC_DETACH`: the seal goes to the pack, or to the floor when it is full."""
    seal = armor.detach_seal(player)
    if seal is None:
        return None
    _say(game, player, "You detach the seal from your armor.")
    if not player.add_to_inventory(seal):
        seal.pos = player.pos.model_copy()
        game._get_or_create_floor(player.floor_id).items[seal.id] = seal
    return seal


def offer_transfer(game, player, old_armor: Optional[Armor], new_armor: Armor) -> None:
    """`Armor.doEquip`: a warrior who swaps into an unsealed armor may bring the seal along."""
    from app.engine.entities.player import CharacterClass
    if player.class_type != CharacterClass.WARRIOR or new_armor.check_seal() is not None or old_armor is None:
        return
    seal = old_armor.check_seal()
    if seal is None or (new_armor.cursed and not (seal.has_glyph() and seal.glyph in _curse_glyphs())):
        return
    player._pending_seal = {"prompt": PROMPT_TRANSFER, "seal_id": seal.id, "armor_id": new_armor.id,
                            "outgoing_id": old_armor.id}
    game.add_event("SEAL_PROMPT", {"player": player.id, "prompt": PROMPT_TRANSFER,
                                   "armor_glyph": "none", "seal_glyph": seal.glyph},
                   floor_id=player.floor_id, player_id=player.id)


def answer_prompt(game, player, index: int) -> None:
    """The player's answer to a `SEAL_PROMPT`: glyph prompt options are 0 = keep
    the armor's glyph, 1 = take the seal's; transfer options are 0 = yes, 1 = no."""
    pending, player._pending_seal = player._pending_seal, None
    if pending is None or index not in (0, 1):
        return
    armor = player.belongings.get_item(pending["armor_id"])
    outgoing = _outgoing(player, pending["outgoing_id"])
    if not isinstance(armor, Armor) or outgoing is None:
        return
    if isinstance(outgoing, Armor):
        seal = outgoing.check_seal()
    else:
        seal = outgoing
    if not isinstance(seal, BrokenSeal) or seal.id != pending["seal_id"]:
        return
    if pending["prompt"] == PROMPT_TRANSFER:
        if index == 0:
            affix_to_armor(game, player, seal, armor, outgoing)
        return
    _finish_affix(game, player, seal, armor, outgoing, keep_armor_glyph=index == 0)
