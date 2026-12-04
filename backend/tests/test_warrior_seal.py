"""The Broken Seal lives on a specific armor (SPD items/BrokenSeal.java,
items/armor/Armor.java), its shield is the WarriorShield buff, and armor
upgrades risk the glyph per Armor.upgrade."""

import random

import pytest

from app.engine.entities.base import Action
from app.engine.entities.items.broken_seal import BrokenSeal
from app.engine.entities.items.equip import ArmorEnchantment, ClothArmor, LeatherArmor
from app.engine.entities.scroll_predicates import PREDICATE
from app.engine.entities.talent_enum import Talent
from app.engine.game import broken_seal
from app.engine.game.buff_types.warrior import warrior_shield_buff
from app.engine.game.tick_steps import run_buff_turn_upkeep
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance
from app.engine.turn.world import _tick_player_turn


def _warrior(game, pid="w"):
    return game.add_player(pid, "Warrior", "warrior")


def _events(game, kind):
    return [e for e in game.events if e["type"] == kind]


def _spare(armor_cls=LeatherArmor, **kw):
    armor = armor_cls(id=f"spare-{random.random()}", cursed_known=True, **kw)
    return armor


def _stash(p, item):
    assert p.belongings.backpack.collect(item)
    return item


def _seal_state(p):
    return warrior_shield_buff(p).state


# --- the seal belongs to an armor -------------------------------------------

def test_warrior_starts_with_a_sealed_armor_and_the_warrior_shield():
    g = GameInstance("t")
    p = _warrior(g)
    assert p.belongings.armor.check_seal() is not None
    assert warrior_shield_buff(p) is not None
    assert p.get_broken_seal_max_shield() == 3 + 2 * 1


def test_other_classes_start_without_a_seal():
    g = GameInstance("t")
    p = g.add_player("m", "Mage", "mage")
    assert p.belongings.armor is None or p.belongings.armor.check_seal() is None
    assert warrior_shield_buff(p) is None


def test_shield_only_works_while_the_sealed_armor_is_worn():
    g = GameInstance("t")
    p = _warrior(g)
    spare = _stash(p, _spare())
    p.equip_item(spare.id)
    assert p.get_broken_seal_max_shield() == 0
    p.max_hp = p.hp = 20
    p.hp = 5
    p.take_damage(1)
    assert p.get_total_shield() == 0


def test_detach_returns_the_seal_to_the_pack_and_ends_the_shield():
    g = GameInstance("t")
    p = _warrior(g)
    armor = p.belongings.armor
    assert Action.DETACH_SEAL in armor.actions(p)
    g.execute_item_action(p.id, armor.id, Action.DETACH_SEAL)
    assert armor.check_seal() is None
    assert Action.DETACH_SEAL not in armor.actions(p)
    seal = next(i for i in p.belongings.backpack.items if isinstance(i, BrokenSeal))
    assert Action.AFFIX in seal.actions(p)
    assert p.get_broken_seal_max_shield() == 0


def test_a_full_pack_drops_the_detached_seal_on_the_floor(monkeypatch):
    g = GameInstance("t")
    p = _warrior(g)
    monkeypatch.setattr(type(p), "add_to_inventory", lambda self, item: False)
    g.execute_item_action(p.id, p.belongings.armor.id, Action.DETACH_SEAL)
    floor = g._get_or_create_floor(p.floor_id)
    assert any(isinstance(i, BrokenSeal) for i in floor.items.values())


def test_affix_offers_every_armor_then_moves_the_seal_onto_the_chosen_one():
    g = GameInstance("t")
    p = _warrior(g)
    worn = p.belongings.armor
    g.execute_item_action(p.id, worn.id, Action.DETACH_SEAL)
    spare = _stash(p, _spare())
    seal = next(i for i in p.belongings.backpack.items if isinstance(i, BrokenSeal))
    g.execute_item_action(p.id, seal.id, Action.AFFIX)
    offer = _events(g, "SEAL_AFFIX_CHOICE_AVAILABLE")[-1]["data"]
    assert set(offer["candidates"]) == {worn.id, spare.id}
    g.choose_seal_armor(p.id, seal.id, spare.id)
    assert spare.check_seal() is seal
    assert not any(isinstance(i, BrokenSeal) for i in p.belongings.backpack.items)
    assert _events(g, "AFFIX_SEAL")


def test_affix_refuses_unidentified_and_cursed_armor():
    g = GameInstance("t")
    p = _warrior(g)
    g.execute_item_action(p.id, p.belongings.armor.id, Action.DETACH_SEAL)
    seal = next(i for i in p.belongings.backpack.items if isinstance(i, BrokenSeal))
    unknown = _stash(p, LeatherArmor(id="u", cursed_known=False))
    cursed = _stash(p, LeatherArmor(id="c", cursed=True, cursed_known=True))
    broken_seal.affix_to_armor(g, p, seal, unknown, seal)
    broken_seal.affix_to_armor(g, p, seal, cursed, seal)
    assert unknown.check_seal() is None and cursed.check_seal() is None
    assert seal in p.belongings.backpack.items


def test_swapping_armor_offers_to_bring_the_seal_along():
    g = GameInstance("t")
    p = _warrior(g)
    old = p.belongings.armor
    spare = _stash(p, _spare())
    g.execute_item_action(p.id, spare.id, Action.EQUIP)
    prompt = _events(g, "SEAL_PROMPT")[-1]["data"]
    assert prompt["prompt"] == "transfer"
    g.answer_seal_prompt(p.id, 0)
    assert spare.check_seal() is not None and old.check_seal() is None
    assert warrior_shield_buff(p) is not None
    assert p.get_broken_seal_max_shield() == 3 + 2 * spare.tier


def test_declining_the_transfer_leaves_the_seal_behind():
    g = GameInstance("t")
    p = _warrior(g)
    old = p.belongings.armor
    spare = _stash(p, _spare())
    g.execute_item_action(p.id, spare.id, Action.EQUIP)
    g.answer_seal_prompt(p.id, 1)
    assert old.check_seal() is not None and spare.check_seal() is None


def test_no_transfer_offer_for_other_classes_or_cursed_targets():
    g = GameInstance("t")
    m = g.add_player("m", "Mage", "mage")
    spare = _stash(m, _spare())
    g.execute_item_action(m.id, spare.id, Action.EQUIP)
    assert not _events(g, "SEAL_PROMPT")
    p = _warrior(g, "w")
    cursed = _stash(p, LeatherArmor(id="c", cursed=True, cursed_known=True))
    g.execute_item_action(p.id, cursed.id, Action.EQUIP)
    assert not _events(g, "SEAL_PROMPT")


def test_an_answer_with_nothing_pending_changes_nothing():
    g = GameInstance("t")
    p = _warrior(g)
    g.answer_seal_prompt(p.id, 0)
    assert p.belongings.armor.check_seal() is not None


# --- seal upgrade and glyph carry -------------------------------------------

def test_an_upgraded_seal_gives_the_armor_a_level_and_takes_it_back():
    g = GameInstance("t")
    p = _warrior(g)
    armor = p.belongings.armor
    g.execute_item_action(p.id, armor.id, Action.DETACH_SEAL)
    seal = next(i for i in p.belongings.backpack.items if isinstance(i, BrokenSeal))
    seal.upgrade()
    spare = _stash(p, _spare())
    broken_seal.affix_to_armor(g, p, seal, spare, seal)
    assert spare.level == 1
    broken_seal.detach_seal(g, p, spare)
    assert spare.level == 0


def test_upgrading_a_sealed_armor_upgrades_the_seal_once():
    armor = ClothArmor(id="a")
    armor.affix_seal(BrokenSeal(id="s"))
    armor.upgrade()
    assert armor.level == 1 and armor.seal.level == 1
    armor.upgrade()
    assert armor.level == 2 and armor.seal.level == 1


def test_seal_is_a_scroll_of_upgrade_target_only_while_unupgraded():
    seal = BrokenSeal(id="s")
    assert PREDICATE["scroll_of_upgrade"](seal, None)
    seal.upgrade()
    assert not PREDICATE["scroll_of_upgrade"](seal, None)


@pytest.mark.parametrize("pts,glyph,expected", [
    (0, "swiftness", False), (1, "swiftness", True), (1, "flow", True), (1, "thorns", False),
    (2, "thorns", True), (2, "none", False),
])
def test_runic_transference_ranks_decide_which_glyphs_the_seal_carries(pts, glyph, expected):
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.RUNIC_TRANSFERENCE] = pts
    assert BrokenSeal(glyph=glyph).can_transfer_glyph(p) is expected


def test_detaching_with_runic_transference_moves_the_glyph_to_the_seal():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.RUNIC_TRANSFERENCE] = 2
    armor = _spare()
    seal = BrokenSeal(id="s", glyph="thorns")
    armor.affix_seal(seal)
    assert armor.enchantment.type == "thorns"
    armor.detach_seal(p)
    assert armor.enchantment.type == "none" and seal.glyph == "thorns"


def test_an_armors_own_glyph_stays_when_the_seal_carries_none():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.RUNIC_TRANSFERENCE] = 2
    armor = _spare(enchantment=ArmorEnchantment(type="thorns"))
    armor.affix_seal(BrokenSeal(id="s"))
    armor.detach_seal(p)
    assert armor.enchantment.type == "thorns"


def test_detaching_without_the_talent_clears_the_seal_glyph_and_keeps_the_armor_glyph():
    g = GameInstance("t")
    p = _warrior(g)
    armor = _spare()
    seal = BrokenSeal(id="s", glyph="thorns")
    armor.affix_seal(seal)
    armor.detach_seal(p)
    assert seal.glyph == "none"
    assert armor.enchantment.type == "thorns"


def test_two_different_glyphs_ask_which_to_keep():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.RUNIC_TRANSFERENCE] = 2
    armor = _stash(p, _spare(enchantment=ArmorEnchantment(type="flow")))
    seal = _stash(p, BrokenSeal(id="s2", glyph="thorns"))
    broken_seal.affix_to_armor(g, p, seal, armor, seal)
    prompt = _events(g, "SEAL_PROMPT")[-1]["data"]
    assert (prompt["prompt"], prompt["armor_glyph"], prompt["seal_glyph"]) == ("glyph", "flow", "thorns")
    assert armor.check_seal() is None
    g.answer_seal_prompt(p.id, 1)
    assert armor.check_seal() is seal and armor.enchantment.type == "thorns"


def test_keeping_the_armor_glyph_strips_the_seals():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.RUNIC_TRANSFERENCE] = 2
    armor = _stash(p, _spare(enchantment=ArmorEnchantment(type="flow")))
    seal = _stash(p, BrokenSeal(id="s2", glyph="thorns"))
    broken_seal.affix_to_armor(g, p, seal, armor, seal)
    g.answer_seal_prompt(p.id, 0)
    assert armor.enchantment.type == "flow" and seal.glyph == "none"


def test_a_cursed_armor_takes_a_seal_carrying_a_curse_glyph():
    g = GameInstance("t")
    p = _warrior(g)
    armor = _stash(p, LeatherArmor(id="c", cursed=True, cursed_known=True))
    seal = _stash(p, BrokenSeal(id="s2", glyph="stench"))
    broken_seal.affix_to_armor(g, p, seal, armor, seal)
    assert armor.check_seal() is seal


# --- Armor.upgrade glyph loss -----------------------------------------------

def _glyphed(level, glyph="thorns", **kw):
    return ClothArmor(id="a", level=level, enchantment=ArmorEnchantment(type=glyph), **kw)


def _roll(monkeypatch, value):
    monkeypatch.setattr(random, "random", lambda: value)


@pytest.mark.parametrize("level,roll,kept", [
    (3, 0.0, True),
    (4, 0.09, False), (4, 0.11, True),
    (5, 0.19, False), (5, 0.21, True),
    (6, 0.39, False), (6, 0.41, True),
    (7, 0.79, False), (7, 0.81, True),
    (8, 0.99, False),
])
def test_glyph_loss_chance_doubles_each_level_from_plus_four(monkeypatch, level, roll, kept):
    _roll(monkeypatch, roll)
    armor = _glyphed(level)
    armor.upgrade()
    assert (armor.enchantment.type != "none") is kept
    assert armor.level == level + 1


def test_a_hardened_glyph_loses_its_hardening_first_from_plus_six(monkeypatch):
    _roll(monkeypatch, 0.0)
    armor = _glyphed(5, glyph_hardened=True)
    armor.upgrade()
    assert armor.glyph_hardened and armor.enchantment.type == "thorns"
    armor = _glyphed(6, glyph_hardened=True)
    armor.upgrade()
    assert not armor.glyph_hardened and armor.enchantment.type == "thorns"


def test_a_curse_glyph_lifts_one_upgrade_in_three(monkeypatch):
    armor = _glyphed(0, glyph="stench", cursed=True)
    monkeypatch.setattr(random, "randint", lambda a, b: 0)
    armor.upgrade()
    assert armor.enchantment.type == "none" and not armor.cursed
    armor = _glyphed(0, glyph="stench", cursed=True)
    monkeypatch.setattr(random, "randint", lambda a, b: 1)
    armor.upgrade()
    assert armor.enchantment.type == "stench" and not armor.cursed


def test_an_armor_without_a_glyph_just_levels_up(monkeypatch):
    _roll(monkeypatch, 0.0)
    armor = ClothArmor(id="a", level=9, cursed=True)
    armor.upgrade()
    assert armor.level == 10 and not armor.cursed


def test_metamorphed_runic_transference_delays_the_loss_window(monkeypatch):
    g = GameInstance("t")
    mage = g.add_player("m", "Mage", "mage")
    mage.subclass_info.talent_info.talents[Talent.RUNIC_TRANSFERENCE] = 1
    _roll(monkeypatch, 0.0)
    armor = _glyphed(5)
    armor.upgrade(mage)
    assert armor.enchantment.type == "thorns"
    armor = _glyphed(6)
    armor.upgrade(mage)
    assert armor.enchantment.type == "none"


def test_a_warriors_runic_transference_does_not_delay_the_loss(monkeypatch):
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.RUNIC_TRANSFERENCE] = 2
    _roll(monkeypatch, 0.0)
    armor = _glyphed(4)
    armor.upgrade(p)
    assert armor.enchantment.type == "none"


def test_scroll_of_upgrade_runs_the_armor_rules(monkeypatch):
    from app.engine.entities.scroll_actions import _apply_upgrade_target
    g = GameInstance("t")
    p = _warrior(g)
    armor = _glyphed(4)
    _roll(monkeypatch, 0.0)
    _apply_upgrade_target(g, p, armor)
    assert armor.level == 5 and armor.enchantment.type == "none" and armor.level_known


def test_the_seal_keeps_its_glyph_when_the_armor_loses_its_own(monkeypatch):
    armor = _glyphed(4)
    seal = BrokenSeal(id="s", glyph="thorns")
    armor.affix_seal(seal)
    _roll(monkeypatch, 0.0)
    armor.upgrade()
    assert armor.enchantment.type == "none" and seal.glyph == "thorns"


# --- the WarriorShield buff -------------------------------------------------

def test_shield_arms_below_half_hp_and_cools_down():
    g = GameInstance("t")
    p = _warrior(g)
    p.max_hp = p.hp = 20
    p.hp = 11
    p.take_damage(2)
    assert p.get_shield("broken_seal").amount > 0
    assert _seal_state(p).cooldown == 150
    assert _seal_state(p).initial_shield == p.get_broken_seal_max_shield()


def test_cooldown_counts_down_once_per_turn_and_shield_fades_after_five_quiet_turns():
    g = GameInstance("t")
    p = _warrior(g)
    p.max_hp = p.hp = 20
    p.hp = 11
    p.take_damage(2)
    p.shields = [s for s in p.shields if s.name == "broken_seal"]
    for _ in range(4):
        run_buff_turn_upkeep(g, p, True)
    assert p.get_shield("broken_seal") is not None
    assert _seal_state(p).cooldown == 146
    run_buff_turn_upkeep(g, p, True)
    assert p.get_shield("broken_seal") is None


def test_the_buff_ends_when_nothing_is_left_to_track():
    g = GameInstance("t")
    p = _warrior(g)
    g.execute_item_action(p.id, p.belongings.armor.id, Action.DETACH_SEAL)
    run_buff_turn_upkeep(g, p, True)
    assert warrior_shield_buff(p) is None


def test_the_buff_outlives_the_armor_while_it_cools_down():
    g = GameInstance("t")
    p = _warrior(g)
    _seal_state(p).cooldown = 30
    g.execute_item_action(p.id, p.belongings.armor.id, Action.DETACH_SEAL)
    run_buff_turn_upkeep(g, p, True)
    assert warrior_shield_buff(p) is not None
    assert _seal_state(p).cooldown == 29


def test_metamorphosis_into_iron_will_grants_the_buff():
    g = GameInstance("t")
    m = g.add_player("m", "Mage", "mage")
    m.subclass_info.talent_info.talents[Talent.IRON_WILL] = 0
    m.talents.impl(Talent.IRON_WILL).on_upgraded(m, 1, g)
    assert warrior_shield_buff(m) is not None


def test_turn_rooms_tick_the_seal_once_per_game_turn():
    g = TurnBasedGameInstance("seal-turns")
    p = _warrior(g)
    _seal_state(p).cooldown = 10
    for _ in range(3):
        _tick_player_turn(g, p, 1.0)
    assert _seal_state(p).cooldown == 7
