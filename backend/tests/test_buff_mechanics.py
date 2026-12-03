# Copyright (C) 2026 ArtemNikov
#
"""SPD buff mechanics fixed to match the original: aliases, Poison, Corrosion,
Char.speed()/Char.spend() buff effects."""

import pytest

from app.engine.entities.buffs import get_buff, has_buff
from app.engine.entities.char_speed import buff_speed_multiplier, chill_speed_factor, time_scale
from app.engine.game.corrosion import apply_corrosion, corrosion_turn_damage
from app.engine.manager import GameInstance


def _player():
    g = GameInstance("buff-mech")
    return g, g.add_player("p1", "Hero")


def test_alias_keys_resolve_to_one_spd_buff():
    _, p = _player()
    p.add_buff("chilled", duration=5.0)
    assert [b.type for b in p.buffs if b.type in ("chill", "chilled")] == ["chill"]
    assert has_buff(p.buffs, "chilled") and has_buff(p.buffs, "chill")
    p.add_buff("frozen", duration=3.0)
    assert get_buff(p.buffs, "frost") is not None
    p.remove_buff("frost")
    assert not has_buff(p.buffs, "frozen")


def test_chill_trap_slows_the_hero_by_speed_factor():
    _, p = _player()
    base = p.get_movement_speed()
    p.add_buff("chilled", duration=3.0)
    assert chill_speed_factor(p) == pytest.approx(0.7)
    assert p.get_movement_speed() == pytest.approx(base * 0.7)


def test_slow_and_chill_do_not_stack():
    _, p = _player()
    p.add_buff("slow", duration=10.0)
    p.add_buff("chill", duration=10.0)
    assert time_scale(p) == 0.5


def test_char_speed_buff_multipliers():
    _, p = _player()
    p.add_buff("haste", duration=5.0)
    assert buff_speed_multiplier(p) == pytest.approx(3.0)
    p.add_buff("cripple", duration=5.0)
    assert buff_speed_multiplier(p) == pytest.approx(1.5)
    p.add_buff("stamina", duration=5.0)
    assert buff_speed_multiplier(p) == pytest.approx(2.25)


def test_poison_damage_follows_turns_left():
    g, p = _player()
    p.hp = p.max_hp = 100
    p.add_buff("poison", duration=8.0)
    p.buffs[-1].remaining = 8.0
    g.sim_unit = 1.0
    g._process_dots(p.floor_id, [p])
    assert p.hp == 100 - (int(9.0 / 3) + 1)


def test_corrosion_starts_at_one_and_ramps():
    _, p = _player()
    apply_corrosion(p, 2.0)
    assert get_buff(p.buffs, "corrosion").state.damage == 1.0
    assert [corrosion_turn_damage(get_buff(p.buffs, "corrosion"), 10) for _ in range(8)] == [1, 2, 3, 4, 5, 6, 7, 7]
    apply_corrosion(p, 2.0, damage=20)
    assert get_buff(p.buffs, "corrosion").state.damage == 20.0


def test_corrosion_keeps_higher_damage_and_longer_duration():
    _, p = _player()
    apply_corrosion(p, 5.0, damage=4)
    apply_corrosion(p, 2.0, damage=1)
    buff = get_buff(p.buffs, "corrosion")
    assert buff.remaining == 5.0
    assert get_buff(p.buffs, "corrosion").state.damage == 4.0


def test_barkskin_decays_one_level_per_interval_and_adds_dr():
    from app.engine.game.barkskin import apply_barkskin, barkskin_level
    _, p = _player()
    apply_barkskin(p, 4, 5)
    assert barkskin_level(p) == 4
    p.buffs[-1].remaining -= 5.0
    assert barkskin_level(p) == 3
    apply_barkskin(p, 2, 1)
    assert barkskin_level(p) == 3
    apply_barkskin(p, 6, 1)
    assert barkskin_level(p) == 6
    rolls = {p.dr_roll() for _ in range(300)}
    base_max = p.get_dr_max()
    assert max(rolls) > base_max


def test_arcane_armor_decays_and_reduces_magic_damage():
    from app.engine.game.barkskin import apply_arcane_armor, arcane_armor_level
    from app.engine.entities.buff_type import buff_type
    _, p = _player()
    apply_arcane_armor(p, 6, 80)
    assert arcane_armor_level(p) == 6
    p.buffs[-1].remaining -= 80.0
    assert arcane_armor_level(p) == 5
    apply_arcane_armor(p, 2, 80)
    assert arcane_armor_level(p) == 5
    armor = buff_type("arcane_armor")
    buff = p.get_buff("arcane_armor")
    assert min(armor.magic_damage(p, buff, 10) for _ in range(200)) <= 6
    assert max(armor.magic_damage(p, buff, 10) for _ in range(200)) == 10
    hp = p.hp
    p.take_magic_damage(3)
    assert hp - 3 <= p.hp <= hp


def test_barrier_decays_like_spd():
    from app.engine.game.tick_steps import tick_barrier
    _, p = _player()
    p.add_shield("barrier", 10, priority=1, decay=0)
    for _ in range(4):
        tick_barrier(p, 1.0)
    assert p.get_shield("barrier").amount == 9
    p.set_shield("barrier", 40, priority=1, decay=0)
    tick_barrier(p, 1.0)
    assert p.get_shield("barrier").amount == 39


def test_drowsy_puts_an_injured_hero_to_sleep_until_full_hp():
    from app.engine.entities.buff_type import buff_type
    from app.engine.game.tick_steps import run_buff_turn_upkeep
    g, p = _player()
    drowsy = buff_type("drowsy")
    p.hp = p.get_total_max_hp() - 2
    drowsy.expire_player(g, p, None, None, p.floor_id)
    assert p.has_buff("magical_sleep")
    assert p.get_movement_speed() == 0.0
    run_buff_turn_upkeep(g, p, True)
    assert p.has_buff("magical_sleep")
    run_buff_turn_upkeep(g, p, True)
    assert not p.has_buff("magical_sleep")
    drowsy.expire_player(g, p, None, None, p.floor_id)
    assert not p.has_buff("magical_sleep")


def test_ooze_is_one_buff_that_water_washes_off_after_acting():
    from app.engine.dungeon.constants import TileType
    from app.engine.game.ooze import apply_ooze, ooze_turn
    g, p = _player()
    floor = g._get_or_create_floor(p.floor_id)
    apply_ooze(p)
    assert get_buff(p.buffs, "ooze").remaining == 20.0
    ooze_turn(p, floor, 10)
    assert get_buff(p.buffs, "ooze").state.acted and has_buff(p.buffs, "ooze")
    floor.grid[p.pos.y][p.pos.x] = TileType.FLOOR_WATER
    assert ooze_turn(p, floor, 10) == 0
    assert not has_buff(p.buffs, "ooze")


def test_vertigo_redirects_steps_randomly():
    from tests.conftest import make_open_game
    g = make_open_game(9, 9)
    p = g.add_player("p1", "Hero")
    p.floor_id = 1
    seen = set()
    for _ in range(60):
        p.pos.x, p.pos.y = 4, 4
        p.add_buff("vertigo", duration=10.0)
        p.action_until = 0.0
        g.move_entity(p.id, 1, 0)
        seen.add((p.pos.x, p.pos.y))
    assert len(seen) > 2


def test_charm_blocks_attacking_the_charmer_and_recovers_on_hits():
    from app.engine.game.charm import apply_charm, is_charmed_by
    _, p = _player()

    class Succ:
        id = "succ"
    apply_charm(p, "succ", 5.0, ignore_next_hit=True)
    assert is_charmed_by(p, Succ())
    p.take_damage(1)
    assert get_buff(p.buffs, "charm").remaining == 5.0
    p.take_damage(1)
    assert not has_buff(p.buffs, "charm")


def test_magical_sight_sees_through_walls_within_twelve():
    from tests.conftest import make_open_game
    from app.engine.dungeon.constants import TileType
    g = make_open_game(30, 30)
    p = g.add_player("p1", "Hero")
    p.pos.x, p.pos.y = 15, 15
    floor = g._get_or_create_floor(1)
    for y in range(30):
        floor.grid[y][17] = TileType.WALL
    floor.rebuild_flags()
    g._invalidate_fov_cache()
    before = set(g.get_visible_tiles(p.pos, radius=8, floor_id=1, viewer_id=p.id))
    assert (20, 15) not in before
    p.add_buff("magical_sight", duration=50.0)
    g._invalidate_fov_cache()
    after = set(g.get_visible_tiles(p.pos, radius=8, floor_id=1, viewer_id=p.id))
    assert (20, 15) in after and (26, 15) in after


def test_adrenaline_surge_adds_strength():
    from app.engine.game.barkskin import apply_adrenaline_surge
    _, p = _player()
    base = p.get_effective_strength()
    apply_adrenaline_surge(p, 1, 200.0)
    assert p.get_effective_strength() == base + 1


def test_purification_grants_blob_immunity():
    from app.engine.entities.base import is_immune
    _, p = _player()
    assert not is_immune(p, "toxic_gas")
    p.add_buff("blob_immunity", duration=20.0)
    assert is_immune(p, "toxic_gas") and is_immune(p, "fire")
    assert not is_immune(p, "burning")


def test_foresight_reveals_hidden_doors_within_eight():
    from tests.conftest import make_open_game
    from app.engine.dungeon.constants import TileType
    g = make_open_game(30, 30)
    p = g.add_player("p1", "Hero")
    p.pos.x, p.pos.y = 10, 10
    floor = g._get_or_create_floor(1)
    floor.hidden_doors[(16, 10)] = TileType.DOOR
    floor.hidden_doors[(25, 10)] = TileType.DOOR
    p.add_buff("foresight", duration=400.0)
    g.foresight_scan(p)
    assert (16, 10) not in floor.hidden_doors
    assert (25, 10) in floor.hidden_doors


def test_greater_haste_makes_moves_free_and_uses_charges():
    from app.engine.game.greater_haste import apply_greater_haste, spend_greater_haste
    _, p = _player()
    base = p.get_movement_speed()
    apply_greater_haste(p, 2)
    assert p.get_movement_speed() > base * 100
    spend_greater_haste(p)
    assert get_buff(p.buffs, "greater_haste").level == 1
    spend_greater_haste(p)
    assert not has_buff(p.buffs, "greater_haste")


def test_disguise_changes_appearance_class():
    from app.engine.entities.wands.cursed_dispatcher import _hero_shape_shift
    g, p = _player()
    _hero_shape_shift(g, p, None, 0, 0, g._get_or_create_floor(p.floor_id), False)
    assert p.appearance_class() != p.class_type
    assert get_buff(p.buffs, "disguise").remaining == 1000.0
    assert g._serialize_player(p)["appearance_class"] == p.appearance_class()


def test_challenge_arena_reduces_damage_and_ends_on_leaving():
    from tests.conftest import make_open_game
    from app.engine.game.challenge_arena import challenge_arena_turn, setup_challenge_arena
    g = make_open_game(30, 30, depth=2)
    p = g.add_player("p1", "Hero")
    p.floor_id = 2
    p.pos.x, p.pos.y = 15, 15
    setup_challenge_arena(g, p)
    assert (18, 15) in p.challenge_arena_cells and (19, 15) not in p.challenge_arena_cells
    hp = p.hp
    p.take_damage(10)
    assert p.hp == hp - 6
    p.pos.x = 19
    challenge_arena_turn(p)
    assert not p.has_buff("challenge_arena")


def test_rock_armor_accumulates_caps_and_absorbs_half():
    from app.engine.game.rock_armor import absorb_rock_armor, add_rock_armor
    _, p = _player()
    assert add_rock_armor(p, 1, 5) == 5
    assert add_rock_armor(p, 1, 50) == 24
    assert absorb_rock_armor(p, 10) == 5
    assert get_buff(p.buffs, "rock_armor").level == 19


def test_enhanced_rings_raises_buffed_ring_level():
    from app.engine.entities.rings.rings import solo_buffed_bonus
    from app.engine.game.artifact_use import on_artifact_used
    from app.engine.entities.rings import random_ring
    g, p = _player()
    ring = random_ring()
    ring.level = 1
    ring.cursed = False
    assert solo_buffed_bonus(ring, p) == 2
    p.talent_info.talents["enhanced_rings"] = 2
    on_artifact_used(g, p)
    assert get_buff(p.buffs, "enhanced_rings").remaining == 6.0
    assert solo_buffed_bonus(ring, p) == 3


def test_cape_of_thorns_charges_then_deflects():
    from app.engine.entities.items.artifacts import CapeOfThorns
    from app.engine.game.cape_of_thorns import thorns_proc, thorns_turn
    _, p = _player()
    cape = CapeOfThorns(id="cape")
    p.belongings.artifact = cape
    left, back = thorns_proc(p, 100, None)
    assert left == 100 and cape.charge == 50 and cape.cooldown == 0
    left, back = thorns_proc(p, 100, None)
    assert cape.cooldown == 10
    assert left + 0 <= 100
    for _ in range(10):
        thorns_turn(p)
    assert cape.cooldown == 0


def test_talisman_warns_of_hidden_trap_in_view():
    from tests.conftest import make_open_game
    from app.engine.entities.items.artifacts import TalismanOfForesight
    from app.engine.game.buff_icons import collect_effects
    g = make_open_game(12, 12)
    p = g.add_player("p1", "Hero")
    p.pos.x, p.pos.y = 5, 5
    t = TalismanOfForesight(id="tal")
    p.belongings.artifact = t
    floor = g._get_or_create_floor(1)

    class Trap:
        hidden = True
        can_be_searched = True
    floor.traps[(7, 5)] = Trap()
    g._talisman_awareness(p, t)
    assert t.warn
    assert any(e.key == "talisman_foresight" for e in collect_effects(p))


def test_cleansing_removes_debuffs_and_blocks_new_ones():
    from app.engine.game.cleanse import cleanse
    _, p = _player()
    p.add_buff("poison", duration=5.0)
    p.add_buff("haste", duration=5.0)
    cleanse(p)
    assert not has_buff(p.buffs, "poison") and has_buff(p.buffs, "haste")
    assert p.add_buff("weakness", duration=5.0) is None
    assert p.add_buff("bless", duration=5.0) is not None


def test_elixir_of_might_ht_boost_decays_on_level_up():
    _, p = _player()
    base = p.get_total_max_hp()
    p.add_buff("ht_boost", duration=1.0e9, level=5)
    boost = p.ht_boost()
    assert boost == round(4 + (15 + 5 * p.level) / 20)
    assert p.get_total_max_hp() == base + boost
    p.earn_exp(p.max_exp())
    assert get_buff(p.buffs, "ht_boost").level == 4


def test_shard_trackers_count_as_worn_unidentified():
    _, p = _player()
    base = p.count_worn_unidentified()
    p.add_buff("wand_use_tracker", duration=50.0)
    p.add_buff("thrown_use_tracker", duration=50.0)
    assert p.count_worn_unidentified() == base + 2


def test_gravity_chaos_pushes_everyone_and_counts_down():
    from tests.conftest import make_open_game
    from app.engine.game.gravity_chaos import gravity_chaos_turn, start_gravity_chaos
    g = make_open_game(20, 20)
    p = g.add_player("p1", "Hero")
    p.pos.x, p.pos.y = 10, 10
    start_gravity_chaos(p, False)
    left = get_buff(p.buffs, "gravity_chaos").level
    assert 30 <= left <= 70
    gravity_chaos_turn(g, p)
    assert (p.pos.x, p.pos.y) != (10, 10)
    assert get_buff(p.buffs, "gravity_chaos").level == left - 1


def test_prismatic_guard_steps_out_when_enemy_hunts_nearby():
    from tests.conftest import make_open_game
    from app.engine.entities.player import Mob
    from app.engine.entities.base import Position
    from app.engine.game.prismatic_guard import prismatic_guard_turn, read_prismatic_image
    g = make_open_game(15, 15)
    p = g.add_player("p1", "Hero")
    p.pos.x, p.pos.y = 5, 5
    read_prismatic_image(g, p)
    assert p.has_buff("prismatic_guard") and p.prismatic_hp == 12
    floor = g._get_or_create_floor(1)
    prismatic_guard_turn(g, p)
    assert p.has_buff("prismatic_guard")
    rat = Mob(id="rat", type="mob", name="Rat", pos=Position(x=8, y=5), hp=5, max_hp=5, faction="dungeon")
    rat.ai_state = "hunting"
    floor.mobs[rat.id] = rat
    g._invalidate_fov_cache()
    prismatic_guard_turn(g, p)
    assert not p.has_buff("prismatic_guard")
    assert any(getattr(m, "mob_type", None) == "prismatic_image" for m in floor.mobs.values())


def test_natures_power_ability_buffs_huntress_speed():
    from app.engine.game.huntress_armor_abilities import NaturesPowerArmorAbility
    g = GameInstance("np")
    p = g.add_player("h1", "Hunt", class_type="huntress")
    p.armor_charge = 100
    base = p.get_movement_speed()
    assert NaturesPowerArmorAbility().use(g, p, None, None)
    assert get_buff(p.buffs, "natures_power").remaining == 8.0
    assert p.get_movement_speed() == pytest.approx(base * 2.0)
    assert p.armor_charge == 65


def test_spirit_form_borrows_trinity_ring_bonus():
    from app.engine.entities.rings.rings import ring_bonus
    _, p = _player()
    p.talent_info.talents["spirit_form"] = 2
    assert ring_bonus(p, "accuracy") == 0
    p.add_buff("spirit_form", duration=20.0, source_id="ring_accuracy")
    assert ring_bonus(p, "accuracy") == 3
    assert ring_bonus(p, "evasion") == 0


def test_physical_empower_keeps_stronger_total():
    from app.engine.game.physical_empower import set_physical_empower, use_physical_empower
    _, p = _player()
    set_physical_empower(p, 3, 2)
    set_physical_empower(p, 4, 1)
    assert get_buff(p.buffs, "physical_empower").state.dmg == 3 and get_buff(p.buffs, "physical_empower").level == 2
    assert use_physical_empower(p) == 3
    assert use_physical_empower(p) == 3
    assert not has_buff(p.buffs, "physical_empower")


def test_shuriken_stats_and_pin_cushion_drop():
    from app.engine.entities.items.equip import Shuriken
    from app.engine.game.pin_cushion import drop_stuck_items, stick
    g, p = _player()
    s = Shuriken(id="s1", quantity=1)
    assert (s.dmg_min(0), s.dmg_max(0), s.dmg_max(1)) == (4, 8, 10)
    floor = g._get_or_create_floor(p.floor_id)
    stick(p, s)
    stick(p, Shuriken(id="s2", quantity=1))
    assert len(p.pin_cushion) == 1 and p.pin_cushion[0].quantity == 2
    assert has_buff(p.buffs, "pin_cushion")
    drop_stuck_items(p, floor)
    assert "s1" in floor.items and not has_buff(p.buffs, "pin_cushion")
