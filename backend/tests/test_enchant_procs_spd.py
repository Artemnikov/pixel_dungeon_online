"""Weapon enchantments and curses proc as SPD's `Weapon.Enchantment.proc` does: chance formulas with
`procChanceMultiplier`, effects, targets, and the point in `Char.attack` where they act, in real-time and turn rooms.

Java references: items/weapon/Weapon.java (Enchantment, proc, genericProcChanceMultiplier),
items/weapon/enchantments/*.java, items/weapon/curses/*.java, actors/Char.java (attack, damage:
GrimTracker, KineticTracker), actors/buffs/Charm.java."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.equip import ThrowingKnife
from app.engine.entities.mobs import Rat
from app.engine.entities.rings import RingOfArcana
from app.engine.entities.weapons import weapon_enchants
from app.engine.entities.weapons.weapon_enchants import ProcContext, apply_enchant_proc
from app.engine.manager import GameInstance
from app.engine.systems.combat import resolve_melee_attack
from app.engine.turn.instance import TurnBasedGameInstance


def _procs(monkeypatch, value=0.0):
    monkeypatch.setattr(random, "random", lambda: value)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g = request.param("enchants")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 16 for _ in range(16)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", "warrior")
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    p.hp = p.max_hp = 100
    p.attack_skill = 10000
    g.flush_events()
    return g, floor, p


def _mob(g, floor, x=6, y=5, mid="m", hp=100, faction=Faction.DUNGEON, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=faction, ai_state="hunting", **kw)
    mob.floor_id = 1
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _proc(g, floor, name, p, mob, damage=10, weapon=None):
    ctx = ProcContext(floor.mobs, mob.pos.x, mob.pos.y, floor, g.add_event, g)
    out = apply_enchant_proc(name, p, mob, weapon or p.belongings.weapon, damage, ctx)
    return out, ctx


def test_blazing_ignites_but_burns_only_what_is_already_alight(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch)
    out, _ = _proc(g, floor, "blazing", p, mob)
    assert out == 10 and mob.has_buff("burning") and mob.hp == 100
    _proc(g, floor, "blazing", p, mob)
    assert 98 <= mob.hp <= 99


def test_blazing_chance_is_a_third_at_level_zero_and_arcana_scales_it(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.34)
    _proc(g, floor, "blazing", p, mob)
    assert not mob.has_buff("burning")
    p.belongings.ring = RingOfArcana(level=3)
    _proc(g, floor, "blazing", p, mob)
    assert mob.has_buff("burning")


def test_blazing_does_not_hurt_a_fiery_defender(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, properties=["FIERY"])
    mob.add_buff("burning", duration=5.0, level=1)
    _procs(monkeypatch)
    _proc(g, floor, "blazing", p, mob)
    assert mob.hp == 100


def test_chilling_adds_three_turns_up_to_a_cap_of_six(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.24)
    _proc(g, floor, "chilling", p, mob)
    assert mob.get_buff("chill").remaining == pytest.approx(3.0)
    _proc(g, floor, "chilling", p, mob)
    assert mob.get_buff("chill").remaining == pytest.approx(6.0)
    _proc(g, floor, "chilling", p, mob)
    assert mob.get_buff("chill").remaining == pytest.approx(6.0)
    _procs(monkeypatch, 0.26)
    mob.remove_buff("chill")
    _proc(g, floor, "chilling", p, mob)
    assert not mob.has_buff("chill")


def test_blooming_plants_high_grass_under_the_defender_first(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch)
    _proc(g, floor, "blooming", p, mob)
    assert floor.grid[5][6] == TileType.HIGH_GRASS
    assert sum(row.count(TileType.HIGH_GRASS) for row in floor.grid) == 1
    assert any(e["type"] == "MAP_PATCH" for e in g.flush_events())


def test_blooming_spreads_to_neighbours_but_not_over_plants_or_walls(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    p.belongings.weapon.level = 10
    floor.grid[5][6] = TileType.WALL
    floor.plants[(7, 5)] = {"pos": (7, 5), "plant_type": "sungrass", "triggered": False}
    floor.rebuild_flags()
    _procs(monkeypatch)
    _proc(g, floor, "blooming", p, mob)
    grass = {(x, y) for y in range(16) for x in range(16) if floor.grid[y][x] == TileType.HIGH_GRASS}
    assert len(grass) == 2
    assert not grass & {(6, 5), (7, 5), (5, 5)}


def test_corrupting_turns_a_foe_the_blow_would_kill_into_an_ally_and_cancels_the_blow(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, hp=100)
    mob.hp = 5
    mob.add_buff("poison", duration=10.0, level=1)
    _procs(monkeypatch)
    out, _ = _proc(g, floor, "corrupting", p, mob, damage=9)
    assert out == 0 and mob.is_alive and mob.hp == 100
    assert mob.faction == p.faction and mob.has_buff("corruption") and not mob.has_buff("poison")


def test_corrupting_needs_a_killing_blow_and_a_mob_that_is_not_a_boss(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, hp=100)
    _procs(monkeypatch)
    out, _ = _proc(g, floor, "corrupting", p, mob, damage=99)
    assert out == 99 and mob.faction == Faction.DUNGEON
    boss = _mob(g, floor, mid="boss", x=7, hp=10, properties=["BOSS"])
    out, _ = _proc(g, floor, "corrupting", p, boss, damage=10)
    assert out == 10 and boss.faction == Faction.DUNGEON


def test_lucky_marks_the_defender_and_a_failed_roll_unmarks_it(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch)
    _proc(g, floor, "lucky", p, mob)
    assert mob.get_buff("luck_proc").level == -5
    _procs(monkeypatch, 0.99)
    _proc(g, floor, "lucky", p, mob)
    assert not mob.has_buff("luck_proc")


def test_a_lucky_marked_enemy_drops_a_consumable_when_it_dies(room, monkeypatch):
    from app.engine.systems.loot import roll_drops
    g, floor, p = room
    mob = _mob(g, floor)
    mob.loot_table = []
    mob.weighted_drops = []
    assert roll_drops(mob, {}, 6, 5, players=[p]) == []
    mob.add_buff("luck_proc", duration=2.0, level=-5)
    assert len(roll_drops(mob, {}, 6, 5, players=[p])) == 1


def test_vampiric_heals_half_the_damage_it_is_given_up_to_the_missing_hp(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    p.hp = 50
    _procs(monkeypatch)
    _proc(g, floor, "vampiric", p, mob, damage=20)
    assert p.hp == 60
    p.hp = 95
    _proc(g, floor, "vampiric", p, mob, damage=40)
    assert p.hp == 100


def test_vampiric_does_not_feed_on_an_ally(room, monkeypatch):
    g, floor, p = room
    ally = _mob(g, floor, faction=Faction.PLAYER)
    p.hp = 50
    _procs(monkeypatch)
    _proc(g, floor, "vampiric", p, ally, damage=20)
    assert p.hp == 50


def test_blocking_shields_two_plus_level_and_never_shrinks_a_larger_shield(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch)
    _proc(g, floor, "blocking", p, mob)
    assert p.get_shield("block").amount == 2
    p.get_shield("block").amount = 9
    _proc(g, floor, "blocking", p, mob)
    assert p.get_shield("block").amount == 9


def test_elastic_knocks_the_defender_back_two_cells(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch)
    _proc(g, floor, "elastic", p, mob)
    assert (mob.pos.x, mob.pos.y) == (8, 5)


def test_elastic_slams_a_wall_for_collision_damage_and_spares_the_immovable(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, x=6)
    floor.grid[5][8] = TileType.WALL
    floor.rebuild_flags()
    _procs(monkeypatch)
    _proc(g, floor, "elastic", p, mob)
    assert (mob.pos.x, mob.pos.y) == (7, 5) and mob.hp < 100
    fixed = _mob(g, floor, mid="fixed", x=6, y=7, properties=["IMMOVABLE"])
    p.pos = Position(x=5, y=7)
    _proc(g, floor, "elastic", p, fixed)
    assert (fixed.pos.x, fixed.pos.y) == (6, 7)


def test_shocking_arcs_to_hostiles_within_two_cells_and_through_them(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    near = _mob(g, floor, mid="near", x=8, y=5)
    far = _mob(g, floor, mid="far", x=9, y=5)
    out_of_reach = _mob(g, floor, mid="out", x=14, y=14)
    ally = _mob(g, floor, mid="ally", x=7, y=4, faction=Faction.PLAYER)
    _procs(monkeypatch)
    out, _ = _proc(g, floor, "shocking", p, mob, damage=20)
    assert out == 20 and mob.hp == 100
    assert near.hp == 90 and far.hp == 90 and ally.hp == 100 and out_of_reach.hp == 100


def test_shocking_at_a_third_chance_and_an_electric_foe_takes_half(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    other = _mob(g, floor, mid="o", x=7, properties=["ELECTRIC"])
    _procs(monkeypatch, 0.34)
    _proc(g, floor, "shocking", p, mob, damage=20)
    assert other.hp == 100
    _procs(monkeypatch, 0.33)
    _proc(g, floor, "shocking", p, mob, damage=20)
    assert other.hp == 95


def test_kinetic_adds_the_conserved_damage_to_the_blow_and_spends_it(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    p.conserved_damage = 7.2
    out, ctx = _proc(g, floor, "kinetic", p, mob, damage=10)
    assert out == 18 and p.conserved_damage == 0 and ctx.kinetic_used == 8


def test_a_kinetic_killing_blow_conserves_its_overkill_for_the_next(room, monkeypatch):
    g, floor, p = room
    p.belongings.weapon.enchantment = "kinetic"
    mob = _mob(g, floor, hp=1)
    mob.hp = 1
    monkeypatch.setattr(random, "randint", lambda a, b: b)
    resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert not mob.is_alive and p.conserved_damage > 0
    conserved = p.conserved_damage
    nxt = _mob(g, floor, mid="n", x=6, y=6, hp=1000)
    p.belongings.weapon.enchantment = None
    resolve_melee_attack(p, nxt, floor.mobs, 6, 6, floor=floor, game=g)
    assert p.conserved_damage == conserved


def test_conserved_damage_fades_two_and_a_half_percent_a_turn(room):
    from app.engine.game.constants import TICKS_PER_TURN
    from app.engine.game.conserved_damage import tick_conserved_damage
    g, floor, p = room
    clock = type("Clock", (), {"sim_ticks": TICKS_PER_TURN})()
    p.conserved_damage = 100.0
    tick_conserved_damage(clock, p)
    assert p.conserved_damage == pytest.approx(97.5)
    p.conserved_damage = 2.0
    tick_conserved_damage(clock, p)
    assert p.conserved_damage == pytest.approx(1.9)
    p.conserved_damage = 0.05
    tick_conserved_damage(clock, p)
    assert p.conserved_damage == 0.0


def test_grim_finishes_a_wounded_foe_after_the_blow_and_a_boss_only_loses_half(room, monkeypatch):
    from app.engine.systems.combat import deal_attack_damage
    g, floor, p = room
    mob = _mob(g, floor)
    mob.hp = 50
    _procs(monkeypatch)
    _proc(g, floor, "grim", p, mob)
    assert mob.grim_max_chance == pytest.approx(0.5)
    result = {}
    deal_attack_damage(mob, 10, p, None, result)
    assert not mob.is_alive and result["grim_proc"] and mob.grim_max_chance == 0.0
    boss = _mob(g, floor, mid="boss", x=7, hp=100, properties=["BOSS"])
    boss.hp = 50
    _proc(g, floor, "grim", p, boss)
    deal_attack_damage(boss, 0, p, None, {})
    assert boss.hp == 25


def test_grim_chance_grows_with_the_foes_missing_hp(room, monkeypatch):
    from app.engine.systems.combat import deal_attack_damage
    g, floor, p = room
    healthy = _mob(g, floor)
    _proc(g, floor, "grim", p, healthy)
    monkeypatch.setattr(random, "random", lambda: 0.1)
    deal_attack_damage(healthy, 1, p, None, {})
    assert healthy.is_alive
    wounded = _mob(g, floor, mid="w", x=7)
    wounded.hp = 20
    _proc(g, floor, "grim", p, wounded)
    deal_attack_damage(wounded, 1, p, None, {})
    assert not wounded.is_alive


def test_unstable_draws_from_the_spd_pool_and_spends_conserved_damage():
    assert "kinetic" in weapon_enchants._UNSTABLE_POOL and "grim" in weapon_enchants._UNSTABLE_POOL
    assert "projecting" not in weapon_enchants._UNSTABLE_POOL
    assert not set(weapon_enchants._UNSTABLE_POOL) & set(weapon_enchants.CURSES)


def test_unstable_adds_conserved_damage_to_the_blow(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    p.conserved_damage = 4.0
    monkeypatch.setattr(random, "choice", lambda pool: "lucky")
    _procs(monkeypatch, 0.99)
    out, _ = _proc(g, floor, "unstable", p, mob, damage=10)
    assert out == 14 and p.conserved_damage == 0


def test_polarized_triples_or_nulls_without_needing_a_known_curse(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.49)
    assert _proc(g, floor, "polarized", p, mob, damage=11)[0] == 17
    _procs(monkeypatch, 0.5)
    assert _proc(g, floor, "polarized", p, mob, damage=11)[0] == 0


def test_a_polarized_miss_is_applied_to_the_whole_hit(room, monkeypatch):
    g, floor, p = room
    p.belongings.weapon.enchantment = "polarized"
    mob = _mob(g, floor)
    calls = iter([0.0, 0.0])
    monkeypatch.setattr(random, "random", lambda: next(calls, 0.99))
    result = resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert result["damage"] == 0 and mob.hp == 100


def test_sacrificial_bleeds_the_attacker_in_proportion_to_their_remaining_hp(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.0)
    _proc(g, floor, "sacrificial", p, mob)
    assert p.has_buff("bleeding")
    p.remove_buff("bleeding")
    p.hp = 10
    _procs(monkeypatch, 0.09)
    monkeypatch.setattr(weapon_enchants.random, "random", iter([0.09, 0.5]).__next__)
    _proc(g, floor, "sacrificial", p, mob)
    assert not p.has_buff("bleeding")


def test_displacing_teleports_the_defender_and_calms_a_hunter(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.0)
    _proc(g, floor, "displacing", p, mob)
    assert (mob.pos.x, mob.pos.y) != (6, 5) and mob.ai_state == "wandering"
    fixed = _mob(g, floor, mid="f", x=7, properties=["IMMOVABLE"])
    _proc(g, floor, "displacing", p, fixed)
    assert (fixed.pos.x, fixed.pos.y) == (7, 5)


def test_dazzling_blinds_everyone_who_sees_the_defender_less_than_the_attacker(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    watcher = _mob(g, floor, mid="w", x=9, y=5)
    watcher.view_distance = 8
    hidden = _mob(g, floor, mid="hidden", x=14, y=14)
    hidden.view_distance = 2
    _procs(monkeypatch, 0.0)
    _proc(g, floor, "dazzling", p, mob)
    assert p.get_buff("blindness").remaining == pytest.approx(10.0)
    assert watcher.get_buff("blindness").remaining == pytest.approx(5.0)
    assert mob.has_buff("blindness") and not hidden.has_buff("blindness")


def test_wayward_ends_on_the_next_hit_whatever_the_roll_and_starts_by_chance(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.0)
    _proc(g, floor, "wayward", p, mob)
    assert p.has_buff("wayward_buff")
    _procs(monkeypatch, 0.99)
    _proc(g, floor, "wayward", p, mob)
    assert not p.has_buff("wayward_buff")
    _proc(g, floor, "wayward", p, mob)
    assert not p.has_buff("wayward_buff")


def test_friendly_charms_both_and_zeroes_a_blow_against_the_one_who_charmed_the_attacker(room, monkeypatch):
    from app.engine.game.charm import is_charmed_by
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.0)
    out, _ = _proc(g, floor, "friendly", p, mob, damage=10)
    assert out == 10 and is_charmed_by(p, mob) and is_charmed_by(mob, p)
    assert p.get_buff("charm").remaining == pytest.approx(10.0)
    assert mob.get_buff("charm").remaining == pytest.approx(5.0) and mob.get_buff("charm").state.ignore_next_hit
    _procs(monkeypatch, 0.99)
    out, _ = _proc(g, floor, "friendly", p, mob, damage=10)
    assert out == 0


def test_explosive_wears_down_and_blows_up_beside_the_defender(room, monkeypatch):
    g, floor, p = room
    weapon = p.belongings.weapon
    mob = _mob(g, floor)
    monkeypatch.setattr(random, "randint", lambda a, b: 10)
    for _ in range(9):
        _proc(g, floor, "explosive", p, mob)
    assert weapon._explosive_durability == 10
    g.flush_events()
    _proc(g, floor, "explosive", p, mob)
    assert weapon._explosive_durability == 100
    assert [e for e in g.flush_events() if e["type"] == "BOMB_BLAST"]


def test_explosive_durability_is_shared_by_a_stack_of_thrown_weapons(room, monkeypatch):
    g, floor, p = room
    stack = ThrowingKnife(quantity=3, enchantment="explosive")
    thrown = stack.split(1)
    mob = _mob(g, floor)
    monkeypatch.setattr(random, "randint", lambda a, b: 10)
    _proc(g, floor, "explosive", p, mob, weapon=thrown)
    assert stack._explosive_durability == 90 and thrown._explosive_durability == 100


def test_a_magic_immune_attacker_gets_no_enchantment(room, monkeypatch):
    from app.engine.systems.combat import proc_weapon_enchantment
    g, floor, p = room
    mob = _mob(g, floor)
    p.belongings.weapon.enchantment = "polarized"
    _procs(monkeypatch, 0.9)
    ctx = ProcContext(floor.mobs, 6, 5, floor, g.add_event, g)
    assert proc_weapon_enchantment(p.belongings.weapon, p, mob, 10, ctx) == 0
    p.add_buff("magic_immune", duration=10.0, level=1)
    assert proc_weapon_enchantment(p.belongings.weapon, p, mob, 10, ctx) == 10


def test_an_enchantment_that_kills_the_foe_spares_it_the_blow(room, monkeypatch):
    g, floor, p = room
    p.belongings.weapon.enchantment = "blazing"
    mob = _mob(g, floor, hp=40)

    def killer(weapon, attacker, defender, damage, ctx):
        defender.take_damage(defender.hp)
        return damage

    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "blazing", killer)
    result = resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert not mob.is_alive and result["hit"] and result["damage"] == 0


def test_the_enchantment_acts_on_a_blow_the_armor_swallowed(room, monkeypatch):
    g, floor, p = room
    p.belongings.weapon.enchantment = "blazing"
    mob = _mob(g, floor)
    mob.dr_min = mob.dr_max = 1000
    seen = []
    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "blazing",
                        lambda weapon, attacker, defender, damage, ctx: (seen.append(damage), damage)[1])
    result = resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert result["hit"] and result["damage"] == 0 and seen == [0]


def test_wondrous_resin_does_not_rewrite_weapon_curses(room, monkeypatch):
    from app.engine.entities.trinkets import WondrousResin
    g, floor, p = room
    p.add_to_inventory(WondrousResin())
    mob = _mob(g, floor)
    _procs(monkeypatch, 0.0)
    out, _ = _proc(g, floor, "polarized", p, mob, damage=10)
    assert out == 15


def test_elastic_knocks_back_along_the_ballistica_through_the_defender_not_a_sign_vector(room, monkeypatch):
    from app.engine.systems.spd_ballistica import PROJECTILE, STOP_TARGET, Ballistica
    g, floor, p = room
    mob = _mob(g, floor, x=7, y=6)
    to_target = Ballistica((5, 5), (7, 6), STOP_TARGET, floor)
    beyond = Ballistica(to_target.collision_pos, to_target.path[-1], PROJECTILE, floor)
    expected = beyond.path[2]
    assert expected != (9, 8)
    _procs(monkeypatch)
    _proc(g, floor, "elastic", p, mob)
    assert (mob.pos.x, mob.pos.y) == expected


def test_elastic_stops_short_of_a_character_in_the_way_and_hurts_it(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, x=6)
    _mob(g, floor, mid="behind", x=8)
    _procs(monkeypatch)
    _proc(g, floor, "elastic", p, mob)
    assert (mob.pos.x, mob.pos.y) == (7, 5)
    assert mob.hp < 100 and mob.has_buff("paralysis")


def test_elastic_closes_the_door_a_knocked_back_melee_target_leaves_but_a_missile_does_not(room, monkeypatch):
    g, floor, p = room
    floor.grid[5][6] = TileType.OPEN_DOOR
    floor.rebuild_flags()
    mob = _mob(g, floor, x=6)
    _procs(monkeypatch)
    _proc(g, floor, "elastic", p, mob)
    assert floor.grid[5][6] == TileType.DOOR
    floor.grid[5][8] = TileType.OPEN_DOOR
    floor.rebuild_flags()
    p.pos = Position(x=7, y=5)
    thrown = _mob(g, floor, mid="t", x=8)
    _proc(g, floor, "elastic", p, thrown, weapon=ThrowingKnife())
    assert floor.grid[5][8] == TileType.OPEN_DOOR


def test_blooming_plants_the_attackers_own_cell_only_after_every_other_neighbour(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    p.belongings.weapon.level = 70
    _procs(monkeypatch)
    _proc(g, floor, "blooming", p, mob)
    grass = {(x, y) for y in range(16) for x in range(16) if floor.grid[y][x] == TileType.HIGH_GRASS}
    assert len(grass) == 8 and (5, 5) not in grass and (6, 5) in grass
    floor.grid = [[TileType.FLOOR] * 16 for _ in range(16)]
    floor.rebuild_flags()
    p.belongings.weapon.level = 80
    _proc(g, floor, "blooming", p, mob)
    grass = {(x, y) for y in range(16) for x in range(16) if floor.grid[y][x] == TileType.HIGH_GRASS}
    assert len(grass) == 9 and (5, 5) in grass


def test_blooming_never_plants_the_attackers_cell_when_the_blow_came_from_afar(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, x=9)
    p.belongings.weapon.level = 80
    _procs(monkeypatch)
    _proc(g, floor, "blooming", p, mob)
    grass = {(x, y) for y in range(16) for x in range(16) if floor.grid[y][x] == TileType.HIGH_GRASS}
    assert len(grass) == 9 and (5, 5) not in grass


def test_explosive_says_warm_then_hot_on_the_sprite_and_in_the_log(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    monkeypatch.setattr(random, "randint", lambda a, b: 10)
    for _ in range(4):
        _proc(g, floor, "explosive", p, mob)
    g.flush_events()
    _proc(g, floor, "explosive", p, mob)
    events = g.flush_events()
    status = [e for e in events if e["type"] == "STATUS_TEXT"]
    assert [e["data"]["key"] for e in status] == ["statusText.explosive_warm"]
    assert status[0]["data"]["kind"] == "warning" and status[0]["data"]["target"] == p.id
    messages = [e for e in events if e["type"] == "MESSAGE"]
    assert [m["data"]["key"] for m in messages] == ["log.explosive_desc_warm"]
    for _ in range(3):
        _proc(g, floor, "explosive", p, mob)
    g.flush_events()
    _proc(g, floor, "explosive", p, mob)
    events = g.flush_events()
    assert [e["data"]["key"] for e in events if e["type"] == "STATUS_TEXT"] == ["statusText.explosive_hot"]
    hot = [e for e in events if e["type"] == "MESSAGE"]
    assert hot[0]["data"]["key"] == "log.explosive_desc_hot" and hot[0]["data"]["color"] == "negative"


def test_every_blocking_proc_restarts_the_five_turn_shield_clock(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    _procs(monkeypatch)
    _proc(g, floor, "blocking", p, mob)
    shield = p.get_shield("block")
    assert shield.left == 5.0 and shield.decay == 0
    shield.left = 1.0
    shield.amount = 9
    _proc(g, floor, "blocking", p, mob)
    assert shield.left == 5.0 and shield.amount == 9
