# Copyright (C) 2026 ArtemNikov
"""The Huntress's armor abilities against SPD (Nature's Power, Spectral Blades,
Spirit Hawk) with their T4 talents, in real-time and turn rooms.

Java references: actors/hero/abilities/huntress/{NaturesPower,SpectralBlades,
SpiritHawk}.java, actors/hero/abilities/ArmorAbility.java,
actors/mobs/npcs/DirectableAlly.java, levels/Level.java (updateFieldOfView),
actors/hero/Talent.java, items/weapon/Weapon.java."""

import random
import time

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import get_buff
from app.engine.entities.items.equip import SpiritBow
from app.engine.entities.mobs import HawkAlly, Rat
from app.engine.entities.talent_enum import ArmorAbilityType, Talent
from app.engine.entities.weapons import weapon_enchants
from app.engine.game import spectral_blades, spirit_hawk
from app.engine.game.ai_spirit_hawk import update_spirit_hawk
from app.engine.game.constants import TICK_DURATION, TURN_MOVE_TIME_SCALE
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance

SIZE = 24
BLADES = ArmorAbilityType.SPECTRAL_BLADES
HAWK = ArmorAbilityType.SPIRIT_HAWK
POWER = ArmorAbilityType.NATURES_POWER


def _room(cls=GameInstance):
    g = cls("huntress-abilities")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _huntress(g, x=5, y=5):
    p = g.add_player("h", "Huntress", "huntress")
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.last_attack_time = 0.0
    p.attack_skill = 10_000
    p.armor_charge = 100
    return p


def _mob(g, floor, x, y=5, mid="m1", hp=500, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON, ai_state="hunting", **kw)
    mob.enemy_seen["h"] = True
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _pts(p, **talents):
    for name, n in talents.items():
        p.talent_info.talents[name] = n


def _fixed_damage(p, monkeypatch, amount=10):
    monkeypatch.setattr(type(p), "get_damage_min", lambda self: amount)
    monkeypatch.setattr(type(p), "get_damage_max", lambda self: amount)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def either(request):
    g, floor = _room(request.param)
    p = _huntress(g)
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(TICK_DURATION)
    return g, floor, p


def _cast(g, p, ability, x=None, y=None):
    p.last_attack_time = 0.0
    return g.use_armor_ability(p.id, ability, x, y)


# --- the King's Crown offers the full Huntress list -----------------------------

def test_the_crown_offers_all_three_huntress_abilities(either):
    g, floor, p = either
    assert g.armor_ability_options(p) == [BLADES, POWER, HAWK]


# --- Nature's Power (audit) --------------------------------------------------------

def test_natures_power_costs_a_fractional_35_less_heroic_energy(either):
    g, floor, p = either
    _pts(p, **{Talent.HEROIC_ENERGY: 1})
    assert _cast(g, p, POWER) is True
    assert p.armor_charge == pytest.approx(100 - 35 * 0.88)
    assert get_buff(p.buffs, "natures_power").remaining == 8.0
    assert get_buff(p.buffs, "natures_power").state.extensions == 2


def test_natures_power_needs_the_fractional_charge(either):
    g, floor, p = either
    _pts(p, **{Talent.HEROIC_ENERGY: 1})
    p.armor_charge = 30.9
    assert _cast(g, p, POWER) is True
    p.armor_charge = 30.7
    p.remove_buff("natures_power")
    assert _cast(g, p, POWER) is False
    assert p.armor_charge == 30.7 and p.get_buff("natures_power") is None


# --- Spectral Blades -----------------------------------------------------------------

def test_spectral_blades_cost_25_and_strike_with_the_melee_weapon(either, monkeypatch):
    g, floor, p = either
    _fixed_damage(p, monkeypatch, 10)
    mob = _mob(g, floor, x=11)
    assert _cast(g, p, BLADES, 11, 5) is True
    assert p.armor_charge == 75
    assert mob.hp == 490


def test_spectral_blades_hit_the_first_enemy_on_the_line(either, monkeypatch):
    g, floor, p = either
    _fixed_damage(p, monkeypatch, 10)
    near = _mob(g, floor, x=8, mid="near")
    far = _mob(g, floor, x=14, mid="far")
    _cast(g, p, BLADES, 14, 5)
    assert near.hp < near.max_hp and far.hp == far.max_hp


def test_spectral_blades_refuse_without_a_visible_enemy_at_no_cost(either):
    g, floor, p = either
    refused = []
    g.refund_hero_turn = lambda player: refused.append(player.id)
    assert _cast(g, p, BLADES, 11, 5) is False
    assert p.armor_charge == 100 and refused == ["h"]


def test_spectral_blades_refuse_the_hero_own_cell(either):
    g, floor, p = either
    _mob(g, floor, x=8)
    assert _cast(g, p, BLADES, 5, 5) is False
    assert p.armor_charge == 100


def test_spectral_blades_cannot_see_through_a_wall_without_projecting_blades(either):
    g, floor, p = either
    floor.grid[5][8] = TileType.WALL
    floor.rebuild_flags()
    mob = _mob(g, floor, x=10)
    assert _cast(g, p, BLADES, 10, 5) is False
    assert mob.hp == mob.max_hp


def test_projecting_blades_pass_walls_and_sharpen_accuracy(either, monkeypatch):
    g, floor, p = either
    _fixed_damage(p, monkeypatch, 10)
    floor.grid[5][8] = TileType.WALL
    floor.rebuild_flags()
    mob = _mob(g, floor, x=10)
    _pts(p, **{Talent.PROJECTING_BLADES: 1})
    seen = []
    real = spectral_blades.resolve_melee_attack
    monkeypatch.setattr(spectral_blades, "resolve_melee_attack",
                        lambda *a, **kw: seen.append(kw["acc_multi"]) or real(*a, **kw))
    monkeypatch.setattr(g, "_is_in_los", lambda *a, **kw: True)
    monkeypatch.setattr(spectral_blades, "player_fov", lambda game, player: {(10, 5)})
    assert _cast(g, p, BLADES, 10, 5) is True
    assert seen == [1.25] and mob.hp < mob.max_hp


def test_projecting_blades_wall_penetration_is_two_tiles_per_point(either, monkeypatch):
    g, floor, p = either
    for x in (7, 8, 9):
        floor.grid[5][x] = TileType.WALL
    floor.rebuild_flags()
    mob = _mob(g, floor, x=11)
    _pts(p, **{Talent.PROJECTING_BLADES: 1})
    monkeypatch.setattr(spectral_blades, "player_fov", lambda game, player: {(11, 5)})
    assert _cast(g, p, BLADES, 11, 5) is False
    _pts(p, **{Talent.PROJECTING_BLADES: 2})
    assert _cast(g, p, BLADES, 11, 5) is True and mob.hp < mob.max_hp


def _fan(g, floor, p, monkeypatch, n_targets=3):
    monkeypatch.setattr(type(p), "get_damage_min", lambda self: 10)
    monkeypatch.setattr(type(p), "get_damage_max", lambda self: 10)
    mobs = [_mob(g, floor, x=11, y=5, mid="main")]
    mobs.append(_mob(g, floor, x=11, y=6, mid="side1"))
    mobs.append(_mob(g, floor, x=11, y=4, mid="side2"))
    mobs.append(_mob(g, floor, x=11, y=7, mid="side3"))
    return mobs[:n_targets + 1]


def test_without_fan_of_blades_only_the_target_is_hit(either, monkeypatch):
    g, floor, p = either
    main, s1, s2, _ = _fan(g, floor, p, monkeypatch)
    _cast(g, p, BLADES, 11, 5)
    assert main.hp == 490 and s1.hp == s1.max_hp and s2.hp == s2.max_hp


def test_fan_of_blades_hits_extra_targets_for_half_damage(either, monkeypatch):
    g, floor, p = either
    main, s1, s2, s3 = _fan(g, floor, p, monkeypatch)
    _pts(p, **{Talent.FAN_OF_BLADES: 1})
    _cast(g, p, BLADES, 11, 5)
    assert main.hp == 490
    hurt = [m for m in (s1, s2, s3) if m.hp < m.max_hp]
    assert len(hurt) == 1 and hurt[0].hp == 495


def test_fan_of_blades_keeps_the_nearest_to_the_primary_target(either, monkeypatch):
    g, floor, p = either
    main, s1, s2, s3 = _fan(g, floor, p, monkeypatch)
    _pts(p, **{Talent.FAN_OF_BLADES: 2})
    _cast(g, p, BLADES, 11, 5)
    assert main.hp < main.max_hp and s1.hp < s1.max_hp and s2.hp < s2.max_hp
    assert s3.hp == s3.max_hp


def test_fan_of_blades_cone_widens_with_points(either, monkeypatch):
    g, floor, p = either
    _mob(g, floor, x=11, y=5, mid="main")
    wide = _mob(g, floor, x=11, y=9, mid="wide")
    _pts(p, **{Talent.FAN_OF_BLADES: 1})
    _cast(g, p, BLADES, 11, 5)
    assert wide.hp == wide.max_hp
    p.armor_charge = 100
    _pts(p, **{Talent.FAN_OF_BLADES: 4})
    _cast(g, p, BLADES, 11, 5)
    assert wide.hp < wide.max_hp


def test_blades_proc_the_melee_weapons_enchantment(either, monkeypatch):
    g, floor, p = either
    calls = []
    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "blazing", lambda weapon, att, d, damage, ctx: (calls.append(weapon), damage)[1])
    p.belongings.weapon.enchantment = "blazing"
    mob = _mob(g, floor, x=9)
    _cast(g, p, BLADES, 9, 5)
    assert calls == [p.belongings.weapon] and mob.hp < mob.max_hp


def _bow(p):
    return next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))


def _spy_bow_procs(monkeypatch):
    calls = []

    def spy(weapon, attacker, defender, damage, ctx):
        calls.append((weapon, weapon_enchants.generic_proc_chance_multiplier(attacker)))
        return damage

    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "chilling", spy)
    return calls


def test_spirit_blades_proc_the_bows_enchantment_by_chance(either, monkeypatch):
    g, floor, p = either
    _bow(p).enchantment = "chilling"
    calls = _spy_bow_procs(monkeypatch)
    _mob(g, floor, x=9)
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    _cast(g, p, BLADES, 9, 5)
    assert calls == []
    _pts(p, **{Talent.SPIRIT_BLADES: 1})
    p.armor_charge = 100
    _cast(g, p, BLADES, 9, 5)
    assert [c[0] for c in calls] == [_bow(p)]


def test_the_bows_proc_changes_the_blade_strike_and_runs_before_the_weapons_own(either, monkeypatch):
    g, floor, p = either
    _fixed_damage(p, monkeypatch, 10)
    _bow(p).enchantment = "chilling"
    p.belongings.weapon.enchantment = "blazing"
    order = []
    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "chilling",
                        lambda weapon, att, d, damage, ctx: (order.append("bow"), damage + 7)[1])
    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "blazing",
                        lambda weapon, att, d, damage, ctx: (order.append(("weapon", damage)), damage)[1])
    mob = _mob(g, floor, x=9)
    _pts(p, **{Talent.SPIRIT_BLADES: 1})
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    _cast(g, p, BLADES, 9, 5)
    assert order == ["bow", ("weapon", 17)]
    assert mob.max_hp - mob.hp == 17


def test_spirit_blades_chance_is_thirty_percent_per_point(either, monkeypatch):
    g, floor, p = either
    _bow(p).enchantment = "chilling"
    calls = _spy_bow_procs(monkeypatch)
    _mob(g, floor, x=9)
    _pts(p, **{Talent.SPIRIT_BLADES: 2})
    monkeypatch.setattr(random, "randrange", lambda n: 5)
    _cast(g, p, BLADES, 9, 5)
    assert len(calls) == 1
    p.armor_charge = 100
    monkeypatch.setattr(random, "randrange", lambda n: 6)
    _cast(g, p, BLADES, 9, 5)
    assert len(calls) == 1


def test_spirit_blades_at_four_points_add_ten_percent_enchant_power(either, monkeypatch):
    g, floor, p = either
    _bow(p).enchantment = "chilling"
    calls = _spy_bow_procs(monkeypatch)
    _mob(g, floor, x=9)
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    _pts(p, **{Talent.SPIRIT_BLADES: 3})
    _cast(g, p, BLADES, 9, 5)
    p.armor_charge = 100
    _pts(p, **{Talent.SPIRIT_BLADES: 4})
    _cast(g, p, BLADES, 9, 5)
    assert calls[0][1] == pytest.approx(1.0) and calls[1][1] == pytest.approx(1.1)
    assert p.get_buff(spectral_blades.SPIRIT_BLADES_TRACKER) is None


def test_spectral_blades_take_the_heros_attack_delay(either):
    g, floor, p = either
    _mob(g, floor, x=9)
    spent = []
    g.spend_hero = lambda player, turns: spent.append(turns)
    _cast(g, p, BLADES, 9, 5)
    assert spent == [p.get_attack_delay()]


def test_a_killed_target_drops_its_loot_and_dies(either, monkeypatch):
    g, floor, p = either
    _fixed_damage(p, monkeypatch, 50)
    mob = _mob(g, floor, x=9, hp=5)
    _cast(g, p, BLADES, 9, 5)
    assert not mob.is_alive


# --- Spirit Hawk ------------------------------------------------------------------------

def _hawk(floor, p):
    return spirit_hawk.living_hawk(floor, p)


def test_spirit_hawk_costs_35_and_appears_beside_the_hero(either):
    g, floor, p = either
    assert _cast(g, p, HAWK) is True
    hawk = _hawk(floor, p)
    assert p.armor_charge == 65
    assert hawk.owner_id == p.id and max(abs(hawk.pos.x - 5), abs(hawk.pos.y - 5)) == 1
    assert (hawk.hp, hawk.defense_skill, hawk.attack_skill, hawk.flying) == (10, 60, 60, True)
    assert hawk.time_remaining == 100.0 and hawk.speed == 2.0 and hawk.view_distance == 6


def test_a_hero_has_one_hawk_and_recasting_is_free(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    assert _cast(g, p, HAWK, 9, 5) is True
    assert p.armor_charge == 65
    assert len([m for m in floor.mobs.values() if isinstance(m, HawkAlly)]) == 1


def test_recasting_directs_the_hawk_to_defend_a_cell(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    _cast(g, p, HAWK, 12, 8)
    assert hawk.defend_pos == (12, 8) and hawk.moving_to_defend is True


def test_recasting_on_an_enemy_attacks_and_on_the_hero_follows(either):
    g, floor, p = either
    mob = _mob(g, floor, x=9)
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    _cast(g, p, HAWK, 9, 5)
    assert hawk.directed_target_id == mob.id and hawk.hunting is True
    _cast(g, p, HAWK, p.pos.x, p.pos.y)
    assert hawk.directed_target_id is None and hawk.hunting is False and hawk.defend_pos is None


def test_the_hawk_refuses_to_appear_with_no_room(either):
    g, floor, p = either
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if (dx, dy) != (0, 0):
                floor.grid[5 + dy][5 + dx] = TileType.WALL
    floor.rebuild_flags()
    assert _cast(g, p, HAWK) is False
    assert p.armor_charge == 100 and _hawk(floor, p) is None


def _tick(g, hawk, floor, n=1):
    for _ in range(n):
        getattr(g, "_ally_move_times", {}).pop(hawk.id, None)
        update_spirit_hawk(g, hawk, floor, 1)


def test_an_undirected_hawk_follows_but_never_attacks(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    mob = _mob(g, floor, x=hawk.pos.x + 1, y=hawk.pos.y)
    p.pos = Position(x=15, y=15)
    for _ in range(12):
        _tick(g, hawk, floor)
    assert mob.hp == mob.max_hp
    assert max(abs(hawk.pos.x - 15), abs(hawk.pos.y - 15)) <= 1


def test_a_directed_hawk_hunts_and_strikes_for_5_to_10(either):
    g, floor, p = either
    mob = _mob(g, floor, x=12, hp=500)
    _pts(p, **{Talent.GO_FOR_THE_EYES: 1})
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    _cast(g, p, HAWK, 12, 5)
    for _ in range(30):
        _tick(g, hawk, floor)
        hawk.last_attack_time = 0.0
    assert 500 - mob.hp >= 5
    assert get_buff(mob.buffs, "blindness") is not None


def test_the_hawk_goes_to_the_cell_it_was_told_to_defend(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    _cast(g, p, HAWK, 9, 8)
    _tick(g, hawk, floor, 12)
    assert (hawk.pos.x, hawk.pos.y) == (9, 8) and hawk.moving_to_defend is False


def test_the_hawk_lasts_100_turns_then_dies(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    if isinstance(g, TurnBasedGameInstance):
        hawk.time_remaining = 0.0
    else:
        hawk.time_remaining = 0.5
        hawk.last_tick = time.time() - 1.0
    _tick(g, hawk, floor)
    assert hawk.is_alive is False


def test_the_hawk_time_counts_down_by_spd_time_in_a_turn_room():
    g, floor = _room(TurnBasedGameInstance)
    p = _huntress(g)
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    _cast(g, p, HAWK, 15, 5)
    hawk.defend_pos = (15, 5)
    before = hawk.time_remaining
    _tick(g, hawk, floor)
    assert before - hawk.time_remaining == pytest.approx(0.5 * TURN_MOVE_TIME_SCALE)


def test_the_owner_sees_through_the_hawk(either):
    g, floor, p = either
    for y in range(SIZE):
        floor.grid[y][8] = TileType.WALL
    floor.rebuild_flags()
    mob = _mob(g, floor, x=12)
    ids = lambda: {m["id"] for m in g.get_state(p.id)["mobs"]}
    assert mob.id not in ids()
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    hawk.pos = Position(x=11, y=6)
    g._invalidate_fov_cache()
    assert mob.id in ids()
    assert [12, 5] in g.get_state(p.id)["visible_tiles"] or (12, 5) in g.get_state(p.id)["visible_tiles"]


def test_eagle_eye_widens_the_hawks_sight_and_senses_foes_from_plus_three(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    assert spirit_hawk.view_distance(p) == 6
    for points, expected in ((1, 7), (2, 8), (3, 9), (4, 10)):
        _pts(p, **{Talent.EAGLE_EYE: points})
        update_spirit_hawk(g, hawk, floor, 1)
        assert hawk.view_distance == expected
    hawk.pos = Position(x=6, y=5)
    for y in range(SIZE):
        floor.grid[y][8] = TileType.WALL
    floor.rebuild_flags()
    _mob(g, floor, x=9, y=5)
    sensed = {}
    for points in (2, 3, 4):
        _pts(p, **{Talent.EAGLE_EYE: points})
        g._invalidate_fov_cache()
        sensed[points] = (9, 5) in spirit_hawk.hawk_sight(g, p)
    assert sensed == {2: False, 3: False, 4: True}


def test_go_for_the_eyes_blinds_and_cripples(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    table = {1: (2.0, None), 2: (5.0, None), 3: (5.0, 2.0), 4: (5.0, 5.0)}
    for points, (blind, cripple) in table.items():
        mob = _mob(g, floor, x=14, mid=f"t{points}")
        _pts(p, **{Talent.GO_FOR_THE_EYES: points})
        spirit_hawk.go_for_the_eyes(hawk, mob)
        assert get_buff(mob.buffs, "blindness").remaining == blind
        assert (get_buff(mob.buffs, "cripple").remaining if cripple else None) == cripple


def test_go_for_the_eyes_does_nothing_without_the_talent(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    mob = _mob(g, floor, x=14)
    spirit_hawk.go_for_the_eyes(_hawk(floor, p), mob)
    assert get_buff(mob.buffs, "blindness") is None


def test_swift_spirit_speeds_the_hawk_and_gives_guaranteed_dodges(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    _pts(p, **{Talent.SWIFT_SPIRIT: 2})
    update_spirit_hawk(g, hawk, floor, 1)
    assert hawk.speed == 3.0
    dodges = [hawk.get_effective_defense_skill() >= 10 ** 9 for _ in range(6)]
    assert dodges == [True, True, True, True, False, False]
    assert hawk.get_effective_defense_skill() == 60


def test_a_hawk_hit_by_an_attacker_can_die(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    hawk.take_damage(100)
    assert not hawk.is_alive
    assert _hawk(floor, p) is None
    assert _cast(g, p, HAWK) is True


def test_the_hawk_is_immune_to_area_effects(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    for effect in ("toxic_gas", "fire", "ally_buff"):
        assert effect in hawk.immunities


def test_the_hawk_does_not_follow_to_a_floor_the_owner_left(either):
    g, floor, p = either
    _cast(g, p, HAWK)
    hawk = _hawk(floor, p)
    p.floor_id = 2
    pos = (hawk.pos.x, hawk.pos.y)
    before = hawk.time_remaining
    _tick(g, hawk, floor)
    assert (hawk.pos.x, hawk.pos.y) == pos and hawk.time_remaining == before


def test_a_heroic_energy_hawk_costs_less(either):
    g, floor, p = either
    _pts(p, **{Talent.HEROIC_ENERGY: 4})
    _cast(g, p, HAWK)
    assert p.armor_charge == pytest.approx(100 - 35 * 0.6)
