# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/cleric/Trinity.java`.

The ability's three forms are imbued by the Body / Mind / Spirit Form spells (`cleric_spells_trinity.py`);
using the armor ability (`WndUseTrinity`) first lists them (`TRINITY_USE` event, no time, no charge) and
the client then picks one with `option` = `body` / `mind` / `spirit` (and a target cell for the mind form).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from app.engine.entities.base import ItemBase
from app.engine.entities.buffs import add_buff, get_buff
from app.engine.entities.player import Player
from app.engine.entities.weapons.weapon_enchants import CURSES, ENCHANTS
from app.engine.entities.armors.armor_glyphs import CURSE_GLYPHS, GLYPHS
from app.engine.game.buff_types.cleric_trinity import (
    BODY_FORM_BUFF,
    SPIRIT_FORM_BUFF,
    TrinityFormsState,
    artifact_level,
    body_form_duration,
    mind_form_level,
    ring_level,
    trinity_forms,
)
from app.engine.game.buff_types.rogue import dispel_invisibility
from app.engine.game.cleric_ability_base import ClericArmorAbility
from app.engine.game.cleric_trinity_artifacts import (
    ARTIFACT_EFFECTS,
    PASSIVE_ARTIFACTS,
    TARGETED_ARTIFACTS,
    EffectFailed,
)
from app.engine.game.constants import (
    ACTOR_TICK,
    SPIRIT_FORM_DURATION,
    TIME_TO_THROW,
    TRINITY_ARTIFACT_MID_COST_FACTOR,
    TRINITY_COST,
    TRINITY_DOUBLE_COST_FACTOR,
)
from app.engine.game.item_types_discovered import ENCHANT_PREFIX, GLYPH_PREFIX, discovered_item_types

NO_IMBUE = "Trinity has no effect set for any of its forms currently, use one of its spells!"
NO_DUPLICATE = "Trinity cannot duplicate an effect that you already have equipped!"
LOW_CHARGE = "Your armor does not have enough charge."

RARE_ENCHANTS = ("corrupting", "grim", "vampiric")
RARE_GLYPHS = ("affection", "anti_magic", "thorns")
MULTI_WANDS = ("wand_fireblast", "wand_regrowth")
DOUBLE_COST_ARTIFACTS = ("dried_rose", "unstable_spellbook", "skeleton_key")
MID_COST_ARTIFACTS = ("ethereal_chains", "talisman_of_foresight", "timekeepers_hourglass")

BODY_CATALOG: Tuple[str, ...] = (
    tuple(ENCHANT_PREFIX + name for name in ENCHANTS + CURSES)
    + tuple(GLYPH_PREFIX + name for name in GLYPHS + CURSE_GLYPHS)
)
WAND_KINDS: Tuple[str, ...] = (
    "wand_magic_missile", "wand_fireblast", "wand_frost", "wand_lightning", "wand_disintegration",
    "wand_prismatic_light", "wand_blast_wave", "wand_transfusion", "wand_corrosion", "wand_corruption",
    "wand_regrowth", "wand_warding", "wand_living_earth",
)
THROWN_KINDS: Tuple[str, ...] = ("dart", "throwing_knife", "shuriken")
TIPPED_DART_KINDS: Tuple[str, ...] = (
    "rot_dart", "incendiary_dart", "adrenaline_dart", "healing_dart", "chilling_dart", "shocking_dart",
    "poison_dart", "cleansing_dart", "paralytic_dart", "holy_dart", "displacing_dart", "blinding_dart",
)
MIND_CATALOG: Tuple[str, ...] = WAND_KINDS + THROWN_KINDS + TIPPED_DART_KINDS
RING_KINDS: Tuple[str, ...] = (
    "ring_accuracy", "ring_evasion", "ring_haste", "ring_furor", "ring_might", "ring_tenacity", "ring_energy",
    "ring_arcana", "ring_sharpshooting", "ring_force", "ring_elements", "ring_wealth",
)
ARTIFACT_KINDS: Tuple[str, ...] = tuple(ARTIFACT_EFFECTS) + tuple(PASSIVE_ARTIFACTS)
SPIRIT_CATALOG: Tuple[str, ...] = RING_KINDS + ARTIFACT_KINDS
FORM_CATALOGS: Dict[str, Tuple[str, ...]] = {"body": BODY_CATALOG, "mind": MIND_CATALOG, "spirit": SPIRIT_CATALOG}


def _subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from _subclasses(sub)


def make_item(kind: str) -> Optional[ItemBase]:
    """`Reflection.newInstance(cls)` for an item kind."""
    for cls in _subclasses(ItemBase):
        field = cls.model_fields.get("kind")
        if field is not None and field.default == kind:
            return cls()
    return None


def effect_name(effect: str) -> str:
    if effect.startswith((ENCHANT_PREFIX, GLYPH_PREFIX)):
        return effect.split(":", 1)[1].replace("_", " ").title()
    item = make_item(effect)
    return item.name if item is not None else effect


def form_options(hero: Any, form: str) -> List[Dict[str, Any]]:
    """`WndItemtypeSelect`: the discovered effects a form can be imbued with."""
    discovered = discovered_item_types(hero)
    return [{"id": effect, "name": effect_name(effect), "use": use_text(hero, effect)}
            for effect in FORM_CATALOGS[form] if effect in discovered]


def form_of(effect: str) -> str:
    for form, catalog in FORM_CATALOGS.items():
        if effect in catalog:
            return form
    raise KeyError(effect)


def charge_use(hero: Any, effect: str) -> float:
    """`Trinity.trinityChargeUsePerEffect`."""
    cost = TrinityArmorAbility.cost(hero)
    name = effect.split(":", 1)[-1]
    if effect.startswith(ENCHANT_PREFIX) and name in RARE_ENCHANTS:
        return TRINITY_DOUBLE_COST_FACTOR * cost
    if effect.startswith(GLYPH_PREFIX) and name in RARE_GLYPHS:
        return TRINITY_DOUBLE_COST_FACTOR * cost
    if effect in MULTI_WANDS or effect in DOUBLE_COST_ARTIFACTS:
        return TRINITY_DOUBLE_COST_FACTOR * cost
    if effect in MID_COST_ARTIFACTS:
        return TRINITY_ARTIFACT_MID_COST_FACTOR * cost
    return cost


def use_key(effect: str) -> str:
    """`Trinity.trinityItemUseText`: which of its messages describes the effect."""
    name = effect.split(":", 1)[-1]
    if effect.startswith(ENCHANT_PREFIX) and name in RARE_ENCHANTS or effect.startswith(GLYPH_PREFIX) and name in RARE_GLYPHS:
        return "rare_ench_glyph_use"
    if effect.startswith((ENCHANT_PREFIX, GLYPH_PREFIX)):
        return "ench_glyph_use"
    if effect in MULTI_WANDS:
        return "wand_multi_use"
    if effect in WAND_KINDS:
        return "wand_use"
    if effect in THROWN_KINDS or effect in TIPPED_DART_KINDS:
        return "thrown_use"
    if effect in RING_KINDS:
        return "ring_use"
    return effect.replace("_", "") + "_use"


def use_text(hero: Any, effect: str) -> Dict[str, Any]:
    """`Trinity.trinityItemUseText`: the message key and the numbers it is built from."""
    form = form_of(effect)
    level = {"body": body_form_duration, "mind": mind_form_level}.get(form)
    if form == "spirit":
        level = ring_level if effect in RING_KINDS else artifact_level
    return {"key": use_key(effect), "charge": charge_use(hero, effect), "level": level(hero)}


def _slot_kinds(hero: Any) -> List[str]:
    belongings = hero.belongings
    return [item.kind for item in (belongings.ring, belongings.misc, belongings.artifact) if item is not None]


class TrinityArmorAbility(ClericArmorAbility):
    """`Trinity`: use the effects its three forms are imbued with."""

    base_cost = TRINITY_COST

    @classmethod
    def cost(cls, hero: Any) -> float:
        return TrinityArmorAbility().get_cost(hero)

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        """`Trinity.activate`: the list of the imbued forms (`WndUseTrinity`)."""
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        forms = trinity_forms(player)
        if forms.body is None and forms.mind is None and forms.spirit is None:
            return self.refuse(game, player, NO_IMBUE)
        game.add_event("TRINITY_USE", {"player": player.id, "forms": self._form_info(player, forms)},
                       player_id=player.id)
        return self.refuse(game, player, "")

    def _form_info(self, player: Player, forms: TrinityFormsState) -> Dict[str, Any]:
        info = {}
        for form in ("body", "mind", "spirit"):
            effect = getattr(forms, form)
            if effect is None:
                continue
            cost = charge_use(player, effect)
            immune = player.has_buff("magic_immune") and not (form == "mind" and effect not in WAND_KINDS)
            info[form] = {"id": effect, "name": effect_name(effect), "use": use_text(player, effect),
                          "enabled": player.armor_charge >= cost and not immune,
                          "targeted": form == "mind" or effect in TARGETED_ARTIFACTS}
        return info

    def use_with_option(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int],
                        option: str) -> bool:
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        effect = getattr(trinity_forms(player), option, None) if option in FORM_CATALOGS else None
        if effect is None:
            return self.refuse(game, player, NO_IMBUE)
        cost = charge_use(player, effect)
        if player.armor_charge < cost:
            return self.refuse(game, player, LOW_CHARGE)
        if option == "body":
            return self._use_body(game, player, effect, cost)
        if option == "mind":
            return self._use_mind(game, player, effect, cost, tx, ty)
        return self._use_spirit(game, player, effect, cost, tx, ty)

    def perform(self, game, player, tx, ty) -> None:
        raise NotImplementedError

    def _imbued(self, game: Any, player: Player) -> None:
        game.add_event("PLAY_SOUND", {"sound": "TELEPORT"}, floor_id=player.floor_id)
        game.add_event("TRINITY_FORM_USED", {"player": player.id}, floor_id=player.floor_id,
                       source_player_id=player.id)

    def _use_body(self, game: Any, player: Player, effect: str, cost: float) -> bool:
        if player.has_buff("magic_immune"):
            return self.refuse(game, player, LOW_CHARGE)
        if effect.startswith(ENCHANT_PREFIX):
            weapon = player.belongings.weapon
            held = getattr(weapon, "enchantment", None) if weapon is not None else None
            duplicate = held == effect[len(ENCHANT_PREFIX):]
        else:
            armor = player.belongings.armor
            duplicate = armor is not None and armor.enchantment.type == effect[len(GLYPH_PREFIX):]
        if duplicate:
            return self.refuse(game, player, NO_DUPLICATE)
        buff = add_buff(player.buffs, BODY_FORM_BUFF, float(body_form_duration(player)), 1, player.id, "extend")
        buff.state.effect = effect
        self._imbued(game, player)
        game.spend_hero(player, ACTOR_TICK)
        player.armor_charge -= cost
        dispel_invisibility(player)
        return True

    def _use_spirit(self, game: Any, player: Player, effect: str, cost: float,
                    tx: Optional[int] = None, ty: Optional[int] = None) -> bool:
        if player.has_buff("magic_immune"):
            return self.refuse(game, player, LOW_CHARGE)
        if effect in _slot_kinds(player):
            return self.refuse(game, player, NO_DUPLICATE)
        if effect in TARGETED_ARTIFACTS and (tx is None or ty is None):
            return self.refuse(game, player, "")
        dispel_invisibility(player)
        if effect in RING_KINDS or effect in PASSIVE_ARTIFACTS:
            self._lend_passive(game, player, effect)
            game.spend_hero(player, ACTOR_TICK)
        else:
            try:
                ARTIFACT_EFFECTS[effect](game, player, tx, ty)
            except EffectFailed:
                return self.refuse(game, player, "")
        self._imbued(game, player)
        player.armor_charge -= cost
        return True

    def _lend_passive(self, game: Any, player: Player, effect: str) -> None:
        from app.engine.entities.rings.rings import ring_buff_class_for_kind
        previous = get_buff(player.buffs, SPIRIT_FORM_BUFF)
        was_might = previous is not None and previous.state.buff_class == "might"
        buff = add_buff(player.buffs, SPIRIT_FORM_BUFF, SPIRIT_FORM_DURATION, 1, player.id, "extend")
        buff.state.effect = effect
        buff.state.buff_class = ring_buff_class_for_kind(effect) if effect in RING_KINDS else None
        if buff.state.buff_class == "might" or was_might:
            player.update_ht()

    def _use_mind(self, game: Any, player: Player, effect: str, cost: float,
                  tx: Optional[int], ty: Optional[int]) -> bool:
        """`MindForm.targetSelector.onSelect`: one zap or throw of the item at `mind_form_level`."""
        if tx is None or ty is None:
            return self.refuse(game, player, "")
        is_wand = effect in WAND_KINDS
        if is_wand and player.has_buff("magic_immune"):
            return self.refuse(game, player, LOW_CHARGE)
        if (tx, ty) == (player.pos.x, player.pos.y):
            return self.refuse(game, player, "You cannot target yourself.")
        item = make_item(effect)
        item.level = mind_form_level(player)
        item.level_known = item.cursed_known = True
        if is_wand:
            item.update_max_charges()
            item.charges = item.max_charges
            item.cur_charge_known = True
        floor = game._get_or_create_floor(player.floor_id)
        before = set(floor.items)
        player.belongings.backpack.items.append(item)
        try:
            result = game.perform_ranged_attack(player.id, item.id, tx, ty)
        finally:
            player.belongings.backpack.detach_all(item.id)
            for item_id in set(floor.items) - before:
                floor.items.pop(item_id, None)
            for mob in floor.mobs.values():
                mob.pin_cushion = [s for s in mob.pin_cushion if s.id != item.id]
        if result is None:
            return self.refuse(game, player, "")
        game.spend_hero(player, ACTOR_TICK if is_wand else TIME_TO_THROW)
        player.armor_charge -= cost
        self._imbued(game, player)
        return True
