# Copyright (C) 2026 ArtemNikov
#
"""The BuffType registry and BuffList index: hooks, lifecycle on every
attach/detach path, and the hero/mob shared pipelines."""

import pytest

from app.engine.entities.buff_type import buff_type
from app.engine.entities.buffs import BuffList, add_buff, remove_buff
from app.engine.entities.mobs import Rat
from app.engine.game.tick_steps import run_buff_upkeep
from tests.conftest import make_open_game


def _game_with_rat():
    g = make_open_game()
    p = g.add_player("p1", "Hero")
    remove_buff(p.buffs, "warrior_shield")
    rat = g._spawn_mob_at(Rat, 3, 3)
    rat.hp = rat.max_hp = 100
    g.floors[1].mobs[rat.id] = rat
    return g, p, rat


def test_alias_attaches_one_canonical_buff_indexed_by_hook():
    _, p, _ = _game_with_rat()
    p.add_buff("frozen", duration=3.0)
    assert [b.type for b in p.buffs] == ["frost"]
    assert [entry[3].type for entry in p.buffs.hooked("immobilizes")] == ["frost"]
    p.remove_buff("frost")
    assert not p.buffs.hooked("immobilizes")


def test_unknown_stack_mode_is_rejected():
    _, p, _ = _game_with_rat()
    p.add_buff("haste", duration=3.0)
    with pytest.raises(ValueError):
        p.add_buff("haste", duration=3.0, stack_mode="bogus")
    assert len(p.buffs) == 1


def test_list_mutation_keeps_index_consistent():
    buffs = BuffList()
    add_buff(buffs, "haste", duration=1.0)
    with pytest.raises(TypeError):
        buffs.insert(0, buffs[0])
    with pytest.raises(ValueError):
        buffs.append(buffs[0])
    remove_buff(buffs, "haste")
    assert buffs.get("haste") is None and not buffs.hooked("speed_factor")


def test_attach_and_detach_run_on_module_calls_and_expiry():
    g, p, _ = _game_with_rat()
    add_buff(p.buffs, "invisibility", duration=1.0)
    assert p.invisible == 1
    floor = g.floors[p.floor_id]
    run_buff_upkeep(g, p, floor, p.floor_id, True, 2.0)
    assert not p.has_buff("invisibility") and p.invisible == 0


def test_natural_expiry_resets_burning_state():
    g, p, _ = _game_with_rat()
    p.add_buff("burning", duration=1.0).state.total_seconds = 3.0
    run_buff_upkeep(g, p, g.floors[p.floor_id], p.floor_id, True, 2.0)
    assert not p.has_buff("burning")
    assert p.add_buff("burning", duration=1.0).state.total_seconds == 0.0


def test_entity_copies_rebind_their_buff_owner():
    _, _, rat = _game_with_rat()
    rat.add_buff("frost", duration=5.0)
    clone = rat.model_copy(deep=True)
    assert clone.buffs.owner is clone
    assert clone.buffs.hooked("immobilizes")[0][3] is clone.buffs.get("frost")


def test_one_state_effect_per_aliased_buff():
    g, p, _ = _game_with_rat()
    p.add_buff("frozen", duration=5.0)
    p.add_buff("poisoned", duration=5.0)
    g.events.clear()
    g._check_state_buff(p, p.pos.x, p.pos.y, p.floor_id)
    effects = sorted(e["data"]["effect"] for e in g.events if e["type"] == "STATE_EFFECT")
    assert effects == ["frozen", "poisoned"]


def test_mobs_share_the_damage_pipeline():
    _, _, rat = _game_with_rat()
    rat.add_buff("rock_armor", duration=1e9, level=10)
    assert rat.take_damage(10) == 5
    armor = rat.get_buff("rock_armor")
    assert armor is not None and armor.level == 5
    rat.remove_buff("rock_armor")
    rat.add_buff("challenge_arena", duration=10.0, level=1)
    assert rat.take_damage(10) == 6
    rat.add_buff("invulnerability", duration=10.0)
    assert rat.take_damage(10) == 0


def test_magic_damage_reduction_applies_to_mobs():
    _, _, rat = _game_with_rat()
    from app.engine.game.barkskin import apply_arcane_armor
    apply_arcane_armor(rat, 50, 10)
    dealt = [rat.take_magic_damage(10) for _ in range(30)]
    assert min(dealt) < 10 and all(0 <= d <= 10 for d in dealt)


def test_registry_types_declare_only_hooks_they_implement():
    assert buff_type("haste").hooks == frozenset({"speed_factor"})
    assert "blocks" in buff_type("frost_imbue").hooks
    assert buff_type("not_a_real_buff").hooks == frozenset()


def _melee(attacker, defender):
    from app.engine.systems.combat import resolve_melee_attack
    return resolve_melee_attack(attacker, defender, {}, attacker.pos.x, attacker.pos.y,
                                is_in_los=lambda a, b: True)


def test_parry_hooks_run_in_order_and_consume():
    _, p, rat = _game_with_rat()
    rat.add_buff("guard_tracker", duration=10.0)
    rat.add_buff("focus_parry_buff", duration=10.0)
    assert _melee(p, rat)["defense_verb"] == "parried"
    assert not rat.has_buff("focus_parry_buff")
    assert _melee(p, rat)["defense_verb"] == "guarded"
    assert rat.get_buff("guard_tracker").state.has_blocked
    rat.remove_buff("guard_tracker")
    rat.add_buff("liquid_agility_evasion", duration=10.0, level=2)
    assert _melee(p, rat)["defense_verb"] == "dodged"
    assert rat.has_buff("liquid_agility_evasion")


def test_sure_hit_trackers_land_and_are_spent():
    _, p, rat = _game_with_rat()
    rat.defense_skill = 10 ** 6
    p.add_buff("precise_assault_tracker", duration=5.0, level=3)
    assert _melee(p, rat)["hit"]
    assert not p.has_buff("precise_assault_tracker")


def test_spin_and_physical_empower_add_flat_melee_damage():
    from app.engine.game.physical_empower import set_physical_empower
    _, p, rat = _game_with_rat()
    from app.engine.entities.items.equip import make_named_melee_weapon
    p.belongings.weapon = make_named_melee_weapon("Flail")
    p.add_buff("spin_tracker", duration=5.0, level=2)
    set_physical_empower(p, 3, 1)
    bonus = 0
    for _p, _s, bt, buff in tuple(p.buffs.hooked("melee_bonus")):
        bonus = bt.melee_bonus(p, buff, bonus)
    assert bonus == 2 * (8 + 2 * p.belongings.weapon.level) + 3
    assert not p.has_buff("spin_tracker") and not p.has_buff("physical_empower")


def test_buff_state_lives_with_the_buff():
    from app.engine.game.corrosion import apply_corrosion
    from app.engine.game.rock_armor import add_rock_armor
    _, _, rat = _game_with_rat()
    apply_corrosion(rat, 5.0, damage=4)
    clone = rat.model_copy(deep=True)
    clone.get_buff("corrosion").state.damage = 9.0
    assert rat.get_buff("corrosion").state.damage == 4.0
    assert "state" not in rat.get_buff("corrosion").model_dump()
    add_rock_armor(rat, 5, 1)
    rat.remove_buff("rock_armor")
    add_rock_armor(rat, 0, 100)
    assert rat.get_buff("rock_armor").level == 16


def test_dwarf_king_phase_pool_survives_generic_upkeep():
    from app.engine.entities.mobs.city import DwarfKing
    g, _, _ = _game_with_rat()
    dk = g._spawn_mob_at(DwarfKing, 5, 5)
    g.floors[1].mobs[dk.id] = dk
    dk.deferred_damage = 40
    run_buff_upkeep(g, dk, g.floors[1], 1, False, 0.025)
    assert dk.deferred_damage == 40
