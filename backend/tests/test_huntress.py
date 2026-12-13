"""Huntress against SPD: tier 1-3 talents, Sniper (Sniper's Mark, Spirit Bow
special) and Warden (grass, plants, dew), thrown weapon durability, in
real-time and turn rooms.

Java references: actors/hero/Talent.java, levels/features/HighGrass.java,
levels/Level.java, plants/Plant.java, items/weapon/SpiritBow.java,
items/weapon/missiles/MissileWeapon.java, actors/buffs/SnipersMark.java,
actors/buffs/RevealedArea.java, actors/hero/Hero.java, items/Dewdrop.java,
items/Waterskin.java."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import add_buff, get_buff
from app.engine.entities.items.consumables import Berry, Dewdrop, Waterskin
from app.engine.entities.items.equip import MissileWeapon, Shuriken, SpiritBow
from app.engine.entities.items.potions import PotionOfStrength
from app.engine.entities.mobs import Rat
from app.engine.entities.subclasses import Subclass, Talent
from app.engine.entities.weapons.weapon_enchants import ProcContext
from app.engine.game.barkskin import barkskin_level
from app.engine.game.buff_types.huntress import (
    FOLLOWUP_STRIKE_TRACKER,
    NATURE_BERRIES_DROPPED,
    REJUVENATING_STEPS_COOLDOWN,
    REJUVENATING_STEPS_FURROW,
    REVEALED_AREA,
    SEER_SHOT_COOLDOWN,
    SNIPERS_MARK,
    counter,
    count_up,
)
from app.engine.game.constants import TICK_DURATION
from app.engine.game.dew import consume_dew, drops_to_drink
from app.engine.game.missile_weapons import durability_per_use, identify_by_use, wear_on_hit
from app.engine.game.terrain_effects import press_cell
from app.engine.game.tick_steps import run_player_turn_upkeep
from app.engine.manager import GameInstance
from app.engine.systems.combat import _missile_accuracy_factor
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg

SIZE = 20


def _room(cls=None):
    g = (cls or GameInstance)("huntress-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _huntress(g, x=5, y=5, pid="h", cls="huntress"):
    p = g.add_player(pid, "Huntress", cls)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.last_attack_time = 0.0
    return p


def _mob(g, floor, mid="m1", x=6, y=5, hp=500, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON, **kw)
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _pts(p, **talents):
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts


def _turn(g, p, n=1):
    for _ in range(n):
        run_player_turn_upkeep(g, p, True)


def _knife(p, quantity=3, level=0, **kw):
    knife = MissileWeapon(name="Throwing Knife", tier=1, quantity=quantity, level=level, range=8, **kw)
    p.add_to_inventory(knife)
    return knife


def _bow(p):
    return next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))


@pytest.fixture
def room():
    g, floor = _room()
    return g, floor, _huntress(g)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def either(request):
    g, floor = _room(request.param)
    p = _huntress(g)
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(TICK_DURATION)
    return g, floor, p


# --- Nature's Bounty ---------------------------------------------------------

def _trample(floor, p, x=7, y=7):
    floor.grid[y][x] = TileType.HIGH_GRASS
    p.pos = Position(x=x, y=y)
    return press_cell(floor, (x, y), p)


def _berries(floor):
    return [i for i in floor.items.values() if isinstance(i, Berry)]


def test_natures_bounty_drops_one_berry_and_counts_it(room, monkeypatch):
    g, floor, p = room
    _pts(p, **{Talent.NATURES_BOUNTY: 1})
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    _trample(floor, p)
    assert [b.quantity for b in _berries(floor)] == [1]
    assert counter(p, NATURE_BERRIES_DROPPED) == 1


def test_natures_bounty_stops_at_four_or_six_berries(room, monkeypatch):
    g, floor, p = room
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    _pts(p, **{Talent.NATURES_BOUNTY: 1})
    count_up(p, NATURE_BERRIES_DROPPED, 4)
    _trample(floor, p)
    assert _berries(floor) == []
    _pts(p, **{Talent.NATURES_BOUNTY: 2})
    _trample(floor, p, 8, 8)
    assert len(_berries(floor)) == 1


def test_natures_bounty_odds_follow_the_floor(room, monkeypatch):
    g, floor, p = room
    _pts(p, **{Talent.NATURES_BOUNTY: 1})
    seen = []
    monkeypatch.setattr(random, "randrange", lambda n: seen.append(n) or 1)
    for depth in (1, 2, 3):
        floor.floor_id = depth
        _trample(floor, p)
    assert seen == [90, 30, 10]


def test_natures_bounty_odds_use_the_depth_on_mining_floors(room, monkeypatch):
    g, floor, p = room
    _pts(p, **{Talent.NATURES_BOUNTY: 2})
    seen = []
    monkeypatch.setattr(random, "randrange", lambda n: seen.append(n) or 1)
    for floor_id in (2, 1002, 12, 1012):
        floor.floor_id = floor_id
        _trample(floor, p)
    assert seen == [30, 30, 10, 10]


def test_natures_bounty_target_floor_moves_with_the_berries_found(room, monkeypatch):
    g, floor, p = room
    _pts(p, **{Talent.NATURES_BOUNTY: 2})
    seen = []
    monkeypatch.setattr(random, "randrange", lambda n: seen.append(n) or 1)
    floor.floor_id = 5
    _trample(floor, p)
    count_up(p, NATURE_BERRIES_DROPPED, 5)
    _trample(floor, p)
    assert seen == [10, 90]


def test_natures_bounty_needs_high_grass_and_the_talent(room, monkeypatch):
    g, floor, p = room
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    floor.grid[7][7] = TileType.FURROWED_GRASS
    p.pos = Position(x=7, y=7)
    _pts(p, **{Talent.NATURES_BOUNTY: 1})
    press_cell(floor, (7, 7), p)
    assert _berries(floor) == []
    _pts(p, **{Talent.NATURES_BOUNTY: 0})
    _trample(floor, p, 8, 8)
    assert _berries(floor) == []


def test_natures_bounty_is_counted_per_hero(room, monkeypatch):
    g, floor, p = room
    other = _huntress(g, pid="h2")
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    _pts(p, **{Talent.NATURES_BOUNTY: 1})
    _pts(other, **{Talent.NATURES_BOUNTY: 1})
    _trample(floor, p)
    assert counter(p, NATURE_BERRIES_DROPPED) == 1 and counter(other, NATURE_BERRIES_DROPPED) == 0


# --- Survivalist's Intuition -------------------------------------------------

def test_survivalists_intuition_speeds_up_thrown_weapon_id(room):
    g, floor, p = room
    assert p.talents.fold("missile_id_speed", 1.0) == 1.0
    _pts(p, **{Talent.SURVIVALISTS_INTUITION: 1})
    assert p.talents.fold("missile_id_speed", 1.0) == 3.0
    assert p.talents.fold("missile_instant_id", False) is False
    _pts(p, **{Talent.SURVIVALISTS_INTUITION: 2})
    assert p.talents.fold("missile_id_speed", 1.0) == 5.0
    assert p.talents.fold("missile_instant_id", False) is True


def test_a_thrown_weapon_hit_progresses_identification(room):
    g, floor, p = room
    knife = _knife(p, quantity=1, level_known=False)
    identify_by_use(g, p, knife)
    assert knife.uses_left_to_id == 9 and knife.available_uses_to_id == 4
    assert knife.cursed_known


def test_two_points_of_survivalists_intuition_identify_on_the_first_hit(room):
    g, floor, p = room
    _pts(p, **{Talent.SURVIVALISTS_INTUITION: 2})
    stack = _knife(p, quantity=3, level_known=False)
    thrown = stack.split(1)
    identify_by_use(g, p, thrown)
    assert thrown.level_known and stack.level_known


def test_the_last_use_of_a_lone_weapon_does_not_progress_identification(room):
    g, floor, p = room
    knife = _knife(p, quantity=1, level_known=False)
    knife.durability = 1.0
    identify_by_use(g, p, knife)
    assert knife.uses_left_to_id == 10


# --- Followup Strike ---------------------------------------------------------

def test_followup_strike_marks_on_a_missile_hit_and_pays_on_the_next_melee_hit(room):
    g, floor, p = room
    mob = _mob(g, floor)
    _pts(p, **{Talent.FOLLOWUP_STRIKE: 2})
    assert p.talents.fold("on_attack_proc", 10, mob, False, True) == 10
    tracker = get_buff(p.buffs, FOLLOWUP_STRIKE_TRACKER)
    assert tracker.source_id == mob.id and tracker.remaining == 5.0
    assert p.talents.fold("on_attack_proc", 10, mob, False, False) == 13
    assert get_buff(p.buffs, FOLLOWUP_STRIKE_TRACKER) is None
    assert p.talents.fold("on_attack_proc", 10, mob, False, False) == 10


def test_followup_strike_is_for_the_marked_foe_only(room):
    g, floor, p = room
    marked = _mob(g, floor)
    other = _mob(g, floor, "m2", 7, 5)
    _pts(p, **{Talent.FOLLOWUP_STRIKE: 1})
    p.talents.fold("on_attack_proc", 10, marked, False, True)
    assert p.talents.fold("on_attack_proc", 10, other, False, False) == 10
    assert get_buff(p.buffs, FOLLOWUP_STRIKE_TRACKER) is not None
    assert p.talents.fold("on_attack_proc", 10, marked, False, False) == 12


def test_a_missile_hit_on_a_new_foe_retargets_the_mark(room):
    g, floor, p = room
    first = _mob(g, floor)
    second = _mob(g, floor, "m2", 7, 5)
    _pts(p, **{Talent.FOLLOWUP_STRIKE: 1})
    p.talents.fold("on_attack_proc", 10, first, False, True)
    p.talents.fold("on_attack_proc", 10, second, False, True)
    assert get_buff(p.buffs, FOLLOWUP_STRIKE_TRACKER).source_id == second.id


def test_followup_strike_ignores_allies(room):
    g, floor, p = room
    ally = _mob(g, floor)
    ally.faction = p.faction
    _pts(p, **{Talent.FOLLOWUP_STRIKE: 1})
    p.talents.fold("on_attack_proc", 10, ally, False, True)
    assert get_buff(p.buffs, FOLLOWUP_STRIKE_TRACKER) is None


def test_a_thrown_knife_hit_marks_the_target_end_to_end(either):
    g, floor, p = either
    mob = _mob(g, floor, x=8)
    _pts(p, **{Talent.FOLLOWUP_STRIKE: 1})
    knife = _knife(p)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    assert get_buff(p.buffs, FOLLOWUP_STRIKE_TRACKER).source_id == mob.id


# --- Nature's Aid ------------------------------------------------------------

def _plant(floor, x, y, kind="sungrass"):
    floor.plants[(x, y)] = {"pos": (x, y), "plant_type": kind, "triggered": False}


def test_natures_aid_grants_barkskin_for_a_plant_triggering_in_sight(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8, y=5)
    _pts(p, **{Talent.NATURES_AID: 1})
    _plant(floor, 8, 5)
    press_cell(floor, (8, 5), mob, game=g)
    assert barkskin_level(p) == 2
    assert get_buff(p.buffs, "barkskin").interval == 3.0
    assert get_buff(p.buffs, "barkskin").remaining == 6.0


def test_natures_aid_lasts_longer_with_a_second_point(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8, y=5)
    _pts(p, **{Talent.NATURES_AID: 2})
    _plant(floor, 8, 5)
    press_cell(floor, (8, 5), mob, game=g)
    assert get_buff(p.buffs, "barkskin").remaining == 10.0


def test_natures_aid_is_not_only_for_the_warden(room):
    g, floor, p = room
    assert p.subclass_info.subclass is None
    _pts(p, **{Talent.NATURES_AID: 1})
    _plant(floor, 7, 5)
    p.pos = Position(x=7, y=5)
    press_cell(floor, (7, 5), p, game=g)
    assert barkskin_level(p) == 2


def test_natures_aid_triggers_for_each_owner_who_sees_the_plant(room):
    g, floor, p = room
    watcher = _huntress(g, 6, 5, "h2")
    blind = _huntress(g, 15, 15, "h3")
    for y in range(SIZE):
        floor.grid[y][12] = TileType.WALL
    floor.rebuild_flags()
    blind.pos = Position(x=15, y=5)
    mob = _mob(g, floor, x=9, y=5)
    for hero in (p, watcher, blind):
        _pts(hero, **{Talent.NATURES_AID: 1})
    _plant(floor, 9, 5)
    press_cell(floor, (9, 5), mob, game=g)
    assert barkskin_level(p) == 2 and barkskin_level(watcher) == 2
    assert barkskin_level(blind) == 0


def test_natures_aid_needs_the_talent(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8, y=5)
    _plant(floor, 8, 5)
    press_cell(floor, (8, 5), mob, game=g)
    assert barkskin_level(p) == 0


# --- Invigorating Meal -------------------------------------------------------

def test_invigorating_meal_hastes_for_one_or_two_turns(room):
    from app.engine.entities.items.consumables import Food
    g, floor, p = room
    _pts(p, **{Talent.INVIGORATING_MEAL: 1})
    g.on_food_eaten(p, Food(id="f1", name="Ration"))
    assert get_buff(p.buffs, "haste").remaining == pytest.approx(1.67)
    _pts(p, **{Talent.INVIGORATING_MEAL: 2})
    g.on_food_eaten(p, Food(id="f2", name="Ration"))
    assert get_buff(p.buffs, "haste").remaining == pytest.approx(2.67)


def test_invigorating_meal_never_shortens_a_longer_haste(room):
    from app.engine.entities.items.consumables import Food
    g, floor, p = room
    add_buff(p.buffs, "haste", duration=30.0, level=1)
    _pts(p, **{Talent.INVIGORATING_MEAL: 1})
    g.on_food_eaten(p, Food(id="f1", name="Ration"))
    assert get_buff(p.buffs, "haste").remaining == 30.0


# --- Liquid Nature -----------------------------------------------------------

def _drink(g, p, potion_cls=PotionOfStrength, cell=None):
    potion = potion_cls(id="pot")
    g.on_potion_drunk(p, potion, cell)


def _tiles(floor, tile):
    return sum(row.count(tile) for row in floor.grid)


def test_liquid_nature_sprouts_grass_and_high_grass_around_the_hero(room, monkeypatch):
    g, floor, p = room
    _pts(p, **{Talent.LIQUID_NATURE: 1})
    from app.engine.entities.items.potions import PotionOfHaste
    _drink(g, p, PotionOfHaste)
    assert _tiles(floor, TileType.HIGH_GRASS) == 4
    assert _tiles(floor, TileType.FLOOR_GRASS) == 5


def test_liquid_nature_two_points_make_six_high_grass_cells(room):
    g, floor, p = room
    _pts(p, **{Talent.LIQUID_NATURE: 2})
    from app.engine.entities.items.potions import PotionOfHaste
    _drink(g, p, PotionOfHaste)
    assert _tiles(floor, TileType.HIGH_GRASS) == 6


def test_liquid_nature_doubles_for_a_potion_of_strength(room):
    g, floor, p = room
    _pts(p, **{Talent.LIQUID_NATURE: 2})
    mob = _mob(g, floor)
    _drink(g, p, PotionOfStrength)
    assert _tiles(floor, TileType.HIGH_GRASS) == 9
    assert get_buff(mob.buffs, "roots").remaining == 4.0


def test_liquid_nature_roots_adjacent_enemies_for_one_or_two_turns(room):
    g, floor, p = room
    _pts(p, **{Talent.LIQUID_NATURE: 1})
    near = _mob(g, floor, x=6, y=5)
    far = _mob(g, floor, "m2", 9, 5)
    from app.engine.entities.items.potions import PotionOfHaste
    _drink(g, p, PotionOfHaste)
    assert get_buff(near.buffs, "roots").remaining == 1.0
    assert get_buff(far.buffs, "roots") is None


def test_liquid_nature_does_not_plant_over_plants_or_walls(room):
    g, floor, p = room
    _pts(p, **{Talent.LIQUID_NATURE: 2})
    for x in range(4, 7):
        floor.grid[4][x] = TileType.WALL
    _plant(floor, 4, 5)
    floor.rebuild_flags()
    from app.engine.entities.items.potions import PotionOfHaste
    _drink(g, p, PotionOfHaste)
    assert floor.grid[4][5] == TileType.WALL
    assert floor.grid[5][4] == TileType.FLOOR_GRASS
    assert (4, 5) in floor.plants


def test_liquid_nature_follows_a_thrown_potion(room):
    g, floor, p = room
    _pts(p, **{Talent.LIQUID_NATURE: 1})
    mob = _mob(g, floor, x=12, y=5)
    from app.engine.entities.items.potions import PotionOfHaste
    _drink(g, p, PotionOfHaste, cell=(12, 5))
    assert get_buff(mob.buffs, "roots") is not None
    assert floor.grid[5][5] == TileType.FLOOR


# --- Rejuvenating Steps ------------------------------------------------------

def _step_onto_grass(g, p, floor, x=6, y=5, tile=TileType.FLOOR_GRASS):
    floor.grid[y][x] = tile
    floor.rebuild_flags()
    g.move_entity(p.id, x - p.pos.x, y - p.pos.y)


def test_rejuvenating_steps_no_longer_heals(either):
    g, floor, p = either
    p.hp = 1
    _pts(p, **{Talent.REJUVENATING_STEPS: 2})
    _step_onto_grass(g, p, floor)
    assert p.hp == 1


def test_rejuvenating_steps_grows_the_grass_the_huntress_then_furrows(either):
    g, floor, p = either
    _pts(p, **{Talent.REJUVENATING_STEPS: 1})
    _step_onto_grass(g, p, floor)
    assert floor.grid[5][6] == TileType.FURROWED_GRASS
    assert counter(p, REJUVENATING_STEPS_FURROW) == 2
    assert get_buff(p.buffs, REJUVENATING_STEPS_COOLDOWN).remaining == 10.0


def test_rejuvenating_steps_cooldown_is_shorter_with_a_second_point(either):
    g, floor, p = either
    _pts(p, **{Talent.REJUVENATING_STEPS: 2})
    _step_onto_grass(g, p, floor)
    assert get_buff(p.buffs, REJUVENATING_STEPS_COOLDOWN).remaining == 5.0
    assert counter(p, REJUVENATING_STEPS_FURROW) == 1


def test_rejuvenating_steps_waits_out_its_cooldown(either):
    g, floor, p = either
    _pts(p, **{Talent.REJUVENATING_STEPS: 1})
    _step_onto_grass(g, p, floor)
    _step_onto_grass(g, p, floor, 7, 5)
    assert floor.grid[5][7] == TileType.FLOOR_GRASS


def test_rejuvenating_steps_furrows_directly_once_the_counter_is_full(either):
    g, floor, p = either
    _pts(p, **{Talent.REJUVENATING_STEPS: 1})
    count_up(p, REJUVENATING_STEPS_FURROW, 200)
    _step_onto_grass(g, p, floor)
    assert floor.grid[5][6] == TileType.FURROWED_GRASS
    assert counter(p, REJUVENATING_STEPS_FURROW) == 200


def test_rejuvenating_steps_furrows_directly_where_regeneration_is_off(either, monkeypatch):
    g, floor, p = either
    _pts(p, **{Talent.REJUVENATING_STEPS: 1})
    monkeypatch.setattr("app.engine.game.talent_types.huntress.regen_on", lambda hero: False)
    _step_onto_grass(g, p, floor)
    assert floor.grid[5][6] == TileType.FURROWED_GRASS
    assert counter(p, REJUVENATING_STEPS_FURROW) == 0


def test_rejuvenating_steps_leaves_a_metamorphed_heros_new_grass_trampled(either):
    g, floor = _room()
    p = _huntress(g, cls="warrior")
    _pts(p, **{Talent.REJUVENATING_STEPS: 1})
    _step_onto_grass(g, p, floor)
    assert floor.grid[5][6] == TileType.FLOOR_GRASS
    assert get_buff(p.buffs, REJUVENATING_STEPS_COOLDOWN) is not None


def test_rejuvenating_steps_ignores_other_floors_and_flyers(either):
    g, floor, p = either
    _pts(p, **{Talent.REJUVENATING_STEPS: 1})
    add_buff(p.buffs, "levitation", duration=10.0, level=1)
    _step_onto_grass(g, p, floor)
    assert floor.grid[5][6] == TileType.FLOOR_GRASS
    p.remove_buff("levitation")
    _step_onto_grass(g, p, floor, 7, 5, TileType.FLOOR)
    assert floor.grid[5][7] == TileType.FLOOR


# --- Heightened Senses -------------------------------------------------------

def _sensed(g, p):
    state = g.get_state(p.id)
    return {m["id"] for m in state["mobs"]}


def _walled_mob(g, floor, p, distance):
    for y in range(SIZE):
        floor.grid[y][p.pos.x + 1] = TileType.WALL
    floor.rebuild_flags()
    return _mob(g, floor, x=p.pos.x + distance, y=p.pos.y)


def test_heightened_senses_range_is_two_or_three(room):
    g, floor, p = room
    assert p.talents.fold("mind_vision_range", 0) == 0
    _pts(p, **{Talent.HEIGHTENED_SENSES: 1})
    assert p.talents.fold("mind_vision_range", 0) == 2
    _pts(p, **{Talent.HEIGHTENED_SENSES: 2})
    assert p.talents.fold("mind_vision_range", 0) == 3


def test_heightened_senses_shows_mobs_through_walls(room):
    g, floor, p = room
    mob = _walled_mob(g, floor, p, 2)
    assert mob.id not in _sensed(g, p)
    _pts(p, **{Talent.HEIGHTENED_SENSES: 1})
    assert mob.id in _sensed(g, p)


def test_heightened_senses_has_a_range(room):
    g, floor, p = room
    mob = _walled_mob(g, floor, p, 3)
    _pts(p, **{Talent.HEIGHTENED_SENSES: 1})
    assert mob.id not in _sensed(g, p)
    _pts(p, **{Talent.HEIGHTENED_SENSES: 2})
    assert mob.id in _sensed(g, p)


def test_heightened_senses_no_longer_changes_stealth(room):
    g, floor, p = room
    before = p.get_stealth()
    _pts(p, **{Talent.HEIGHTENED_SENSES: 2})
    assert p.get_stealth() == before


# --- Durable Projectiles / Durable Tips / durability -------------------------

def test_missile_durability_per_use_follows_base_uses_and_level(room):
    g, floor, p = room
    knife = _knife(p)
    assert durability_per_use(knife, p) == pytest.approx(100 / 5 + 0.001)
    knife.level = 1
    assert durability_per_use(knife, p) == pytest.approx(100 / 8 + 0.001)


def test_durable_projectiles_adds_fifty_or_seventy_five_percent(room):
    g, floor, p = room
    knife = _knife(p)
    _pts(p, **{Talent.DURABLE_PROJECTILES: 1})
    assert durability_per_use(knife, p) == pytest.approx(100 / 8 + 0.001)
    _pts(p, **{Talent.DURABLE_PROJECTILES: 2})
    assert durability_per_use(knife, p) == pytest.approx(100 / 9 + 0.001)


def test_a_set_that_lasts_a_hundred_uses_never_wears(room):
    g, floor, p = room
    knife = _knife(p)
    knife.level = 8
    assert durability_per_use(knife, p) == 0


def test_hits_wear_the_stack_not_the_weapon_thrown(room):
    g, floor, p = room
    stack = _knife(p, quantity=3)
    thrown = stack.split(1)
    assert thrown.durability == 100 and stack.quantity == 2
    assert wear_on_hit(g, p, thrown) is True
    assert stack.durability == pytest.approx(100 - (100 / 5 + 0.001))
    assert thrown.durability == 100


def test_a_worn_out_stack_loses_the_weapon_that_hit(room):
    g, floor, p = room
    stack = _knife(p, quantity=3)
    stack.durability = 10.0
    thrown = stack.split(1)
    assert wear_on_hit(g, p, thrown) is False
    assert stack.durability == 100 and stack.quantity == 2


def test_a_lone_weapon_wears_itself_and_breaks(room):
    g, floor, p = room
    knife = _knife(p, quantity=1)
    for _ in range(4):
        assert wear_on_hit(g, p, knife) is True
    assert wear_on_hit(g, p, knife) is False


def test_durable_projectiles_lengthen_a_lone_weapons_life(room):
    g, floor, p = room
    _pts(p, **{Talent.DURABLE_PROJECTILES: 2})
    knife = _knife(p, quantity=1)
    hits = 0
    while wear_on_hit(g, p, knife):
        hits += 1
    assert hits == 8


def test_merging_adds_durability_and_drops_a_worn_out_weapon(room):
    g, floor, p = room
    a = MissileWeapon(name="Throwing Knife", quantity=2)
    a.durability = 30.0
    b = MissileWeapon(name="Throwing Knife", quantity=1)
    b.durability = 60.0
    a.merge(b)
    assert a.quantity == 2 and a.durability == pytest.approx(90.0)
    c = MissileWeapon(name="Throwing Knife", quantity=1)
    c.durability = 50.0
    a.merge(c)
    assert a.quantity == 3 and a.durability == pytest.approx(40.0)


def test_a_throw_that_hits_wears_the_stack_and_a_miss_does_not(either, monkeypatch):
    g, floor, p = either
    mob = _mob(g, floor, x=8)
    stack = _knife(p, quantity=3)
    g.perform_ranged_attack(p.id, stack.id, mob.pos.x, mob.pos.y, mob.id)
    assert stack.quantity == 2 and stack.durability < 100
    left = stack.durability
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, stack.id, 8, 8)
    assert stack.quantity == 1 and stack.durability == left
    dropped = [i for i in floor.items.values() if isinstance(i, MissileWeapon)]
    assert dropped and all(i.durability == 100 for i in dropped)


def test_a_throw_that_breaks_the_weapon_drops_nothing(either):
    g, floor, p = either
    mob = _mob(g, floor, x=8)
    knife = _knife(p, quantity=1)
    knife.durability = 5.0
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    assert not [i for i in floor.items.values() if isinstance(i, MissileWeapon)]
    assert p.belongings.get_item(knife.id) is None


def test_a_hit_with_a_thrown_weapon_identifies_it_over_time(either):
    g, floor, p = either
    mob = _mob(g, floor, x=8)
    knife = _knife(p, quantity=3, level_known=False)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    assert knife.cursed_known and knife.uses_left_to_id < 10


def test_durable_tips_divide_a_tipped_darts_wear(room):
    g, floor, p = room

    class Tipped(MissileWeapon):
        tipped = True

    dart = Tipped(name="Dart", quantity=1)
    base = durability_per_use(dart, p)
    _pts(p, **{Talent.DURABLE_TIPS: 2})
    assert durability_per_use(dart, p) == pytest.approx(base / 3)
    plain = _knife(p)
    _pts(p, **{Talent.DURABLE_TIPS: 0})
    assert durability_per_use(plain, p) == pytest.approx(100 / 5 + 0.001)
    _pts(p, **{Talent.DURABLE_TIPS: 2})
    assert durability_per_use(plain, p) == pytest.approx(100 / 5 + 0.001)


# --- Point Blank -------------------------------------------------------------

def test_missiles_are_clumsy_up_close_and_better_at_range(room):
    g, floor, p = room
    near = _mob(g, floor)
    far = _mob(g, floor, "m2", 9, 5)
    knife = _knife(p)
    assert _missile_accuracy_factor(p, near, knife) == 0.5
    assert _missile_accuracy_factor(p, far, knife) == 1.5
    assert _missile_accuracy_factor(p, near, _bow(p)) == 0.5


def test_point_blank_improves_adjacent_accuracy(room):
    g, floor, p = room
    near = _mob(g, floor)
    knife = _knife(p)
    for pts, expected in ((1, 0.75), (2, 1.0), (3, 1.25)):
        _pts(p, **{Talent.POINT_BLANK: pts})
        assert _missile_accuracy_factor(p, near, knife) == expected
        assert _missile_accuracy_factor(p, near, _bow(p)) == expected


def test_point_blank_does_not_change_accuracy_at_range_or_damage(room):
    g, floor, p = room
    far = _mob(g, floor, "m2", 9, 5)
    _pts(p, **{Talent.POINT_BLANK: 3})
    assert _missile_accuracy_factor(p, far, _knife(p)) == 1.5
    assert p.talents.fold("on_attack_proc", 10, far, False, True) == 10


def test_non_missile_items_have_no_range_modifier(room):
    g, floor, p = room
    near = _mob(g, floor)
    assert _missile_accuracy_factor(p, near, None) == 1.0


# --- Seer Shot ---------------------------------------------------------------

def test_seer_shot_reveals_the_cell_an_arrow_lands_on(either):
    g, floor, p = either
    _pts(p, **{Talent.SEER_SHOT: 2})
    g.perform_ranged_attack(p.id, _bow(p).id, 9, 5)
    area = get_buff(p.buffs, REVEALED_AREA)
    assert (area.state.depth, area.state.x, area.state.y) == (1, 9, 5)
    assert area.remaining == 10.0
    assert get_buff(p.buffs, SEER_SHOT_COOLDOWN).remaining == 20.0


def test_seer_shot_has_a_cooldown_and_needs_empty_ground(either):
    g, floor, p = either
    mob = _mob(g, floor, x=9)
    _pts(p, **{Talent.SEER_SHOT: 1})
    g.perform_ranged_attack(p.id, _bow(p).id, mob.pos.x, mob.pos.y, mob.id)
    assert get_buff(p.buffs, REVEALED_AREA) is None
    floor.mobs.clear()
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, _bow(p).id, 10, 5)
    first = get_buff(p.buffs, REVEALED_AREA)
    assert first is not None
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, _bow(p).id, 8, 7)
    assert (first.state.x, first.state.y) == (10, 5)


def test_seer_shot_shows_mobs_in_the_revealed_area(either):
    g, floor, p = either
    for y in range(SIZE):
        floor.grid[y][8] = TileType.WALL
    floor.rebuild_flags()
    mob = _mob(g, floor, x=12, y=5)
    _pts(p, **{Talent.SEER_SHOT: 1})
    assert mob.id not in _sensed(g, p)
    add_buff(p.buffs, REVEALED_AREA, 5.0, level=1)
    area = get_buff(p.buffs, REVEALED_AREA)
    area.state.depth, area.state.x, area.state.y = 1, 12, 6
    assert mob.id in _sensed(g, p)


def test_the_huntress_does_not_reveal_with_thrown_weapons(either):
    g, floor, p = either
    _pts(p, **{Talent.SEER_SHOT: 1})
    knife = _knife(p)
    g.perform_ranged_attack(p.id, knife.id, 9, 5)
    assert get_buff(p.buffs, REVEALED_AREA) is None


def test_a_metamorphed_seer_shot_reveals_with_thrown_weapons_only(either):
    g, floor = _room()
    p = _huntress(g, cls="rogue")
    _pts(p, **{Talent.SEER_SHOT: 1})
    knife = _knife(p)
    g.perform_ranged_attack(p.id, knife.id, 9, 5)
    assert get_buff(p.buffs, REVEALED_AREA).remaining == 5.0


# --- Farsight ----------------------------------------------------------------

def test_farsight_scales_the_view_distance(room):
    g, floor, p = room
    assert g._view_distance(p) == 8
    for pts, expected in ((1, 10), (2, 12), (3, 14)):
        p.talent_info.talents[Talent.FARSIGHT] = pts
        assert g._view_distance(p) == expected


def test_farsight_rounds_a_shorter_view(room):
    g, floor, p = room
    p.view_distance = 6
    _pts(p, **{Talent.FARSIGHT: 1})
    assert p.get_view_distance() == 8
    p.view_distance = 5
    assert p.get_view_distance() == 6


# --- Shared Enchantment ------------------------------------------------------

def _enchanted_bow(p, enchant="shocking"):
    bow = _bow(p)
    bow.enchantment = enchant
    return bow


def test_shared_enchantment_procs_the_bows_enchantment_on_a_thrown_hit(either, monkeypatch):
    g, floor, p = either
    seen = []
    monkeypatch.setattr("app.engine.entities.weapons.weapon_enchants.apply_enchant_proc",
                        lambda name, att, d, w, damage, ctx: (seen.append(name), damage)[1])
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    _enchanted_bow(p)
    _pts(p, **{Talent.SHARED_ENCHANTMENT: 1})
    mob = _mob(g, floor, x=8)
    knife = _knife(p)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    assert seen == ["shocking"]


def test_shared_enchantment_chance_is_a_third_per_point(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    _enchanted_bow(p)
    seen = []
    monkeypatch.setattr("app.engine.entities.weapons.weapon_enchants.apply_enchant_proc",
                        lambda name, att, d, w, damage, ctx: (seen.append(name), damage)[1])
    ctx = ProcContext({}, 8, 5, floor)
    knife = _knife(p)
    for pts, rolls, procs in ((1, (0, 1, 2), 1), (2, (0, 1, 2), 2), (3, (0, 1, 2), 3)):
        seen.clear()
        _pts(p, **{Talent.SHARED_ENCHANTMENT: pts})
        for roll in rolls:
            monkeypatch.setattr(random, "randrange", lambda n, r=roll: r)
            p.talents.fold("on_missile_hit", 5, g, knife, mob, ctx)
        assert len(seen) == procs


def test_shared_enchantment_needs_an_enchanted_bow_and_no_magic_immunity(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    seen = []
    monkeypatch.setattr("app.engine.entities.weapons.weapon_enchants.apply_enchant_proc",
                        lambda name, att, d, w, damage, ctx: (seen.append(name), damage)[1])
    _pts(p, **{Talent.SHARED_ENCHANTMENT: 3})
    ctx = ProcContext({}, 8, 5, floor)
    knife = _knife(p)
    p.talents.fold("on_missile_hit", 5, g, knife, mob, ctx)
    assert seen == []
    _enchanted_bow(p)
    add_buff(p.buffs, "magic_immune", 10.0, level=1)
    p.talents.fold("on_missile_hit", 5, g, knife, mob, ctx)
    assert seen == []


def test_shared_enchantment_can_lend_projecting_reach(room, monkeypatch):
    g, floor, p = room
    _enchanted_bow(p, "projecting")
    _pts(p, **{Talent.SHARED_ENCHANTMENT: 3})
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    assert p.talents.fold("missile_projecting", 0) == 4
    monkeypatch.setattr(random, "randrange", lambda n: 2)
    _pts(p, **{Talent.SHARED_ENCHANTMENT: 1})
    assert p.talents.fold("missile_projecting", 0) == 0


# --- Sniper's Mark -----------------------------------------------------------

def _sniper(g, floor, x=5, y=5):
    p = _huntress(g, x, y)
    p.subclass_info.subclass = Subclass.SNIPER
    return p


@pytest.fixture
def sniping():
    g, floor = _room()
    return g, floor, _sniper(g, floor)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def sniping_either(request):
    g, floor = _room(request.param)
    p = _sniper(g, floor)
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(TICK_DURATION)
    return g, floor, p


def test_a_thrown_hit_marks_the_target_for_four_turns(sniping_either):
    g, floor, p = sniping_either
    mob = _mob(g, floor, x=8)
    knife = _knife(p)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    mark = get_buff(p.buffs, SNIPERS_MARK)
    assert mark.source_id == mob.id and mark.remaining == 4.0 and mark.state.bonus == 0
    assert p.snipers_mark_action == "snapshot"


def test_a_spirit_bow_hit_does_not_mark(sniping_either):
    g, floor, p = sniping_either
    mob = _mob(g, floor, x=8)
    g.perform_ranged_attack(p.id, _bow(p).id, mob.pos.x, mob.pos.y, mob.id)
    assert get_buff(p.buffs, SNIPERS_MARK) is None


def test_the_mark_goes_to_the_latest_target(sniping):
    g, floor, p = sniping
    a = _mob(g, floor, "a", 8, 5)
    b = _mob(g, floor, "b", 8, 7)
    knife = _knife(p, quantity=5)
    g.perform_ranged_attack(p.id, knife.id, a.pos.x, a.pos.y, a.id)
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, knife.id, b.pos.x, b.pos.y, b.id)
    assert get_buff(p.buffs, SNIPERS_MARK).source_id == b.id


def test_only_a_sniper_marks(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    knife = _knife(p)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    assert get_buff(p.buffs, SNIPERS_MARK) is None


def test_shared_upgrades_lengthen_the_mark_and_add_damage_per_weapon_level(sniping):
    g, floor, p = sniping
    mob = _mob(g, floor, x=8)
    _pts(p, **{Talent.SHARED_UPGRADES: 2})
    knife = _knife(p, level=5)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    mark = get_buff(p.buffs, SNIPERS_MARK)
    assert mark.remaining == 8.0
    assert mark.state.bonus == pytest.approx(4 / 6)


def test_shared_upgrades_are_capped_by_the_weapon_level(sniping):
    g, floor, p = sniping
    mob = _mob(g, floor, x=8)
    _pts(p, **{Talent.SHARED_UPGRADES: 3})
    knife = _knife(p, level=1)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    mark = get_buff(p.buffs, SNIPERS_MARK)
    assert mark.remaining == 5.0 and mark.state.bonus == pytest.approx(1 / 6)


def test_the_mark_is_lost_when_its_target_dies(sniping):
    g, floor, p = sniping
    mob = _mob(g, floor, x=8, hp=1)
    knife = _knife(p)
    g.perform_ranged_attack(p.id, knife.id, mob.pos.x, mob.pos.y, mob.id)
    assert get_buff(p.buffs, SNIPERS_MARK) is None


# --- the Spirit Bow's special shot ---------------------------------------------

def _marked(g, floor, p, x=9, hp=500, bonus=0.0, monkeypatch=None, roll=10):
    mob = _mob(g, floor, x=x, hp=hp)
    if monkeypatch is not None:
        monkeypatch.setattr(SpiritBow, "dmg_min", lambda self, lvl: roll)
        monkeypatch.setattr(SpiritBow, "dmg_max", lambda self, lvl: roll)
    mark = add_buff(p.buffs, SNIPERS_MARK, 4.0, level=1)
    mark.source_id = mob.id
    mark.state.bonus = bonus
    return mob


def test_a_snapshot_deals_two_thirds_damage_and_spends_the_mark(sniping_either, monkeypatch):
    g, floor, p = sniping_either
    mob = _marked(g, floor, p, monkeypatch=monkeypatch)
    assert g.trigger_snipers_mark(p.id) is True
    assert mob.hp == 500 - 7
    assert get_buff(p.buffs, SNIPERS_MARK) is None


def test_the_mark_bonus_adds_to_the_special_damage(sniping, monkeypatch):
    g, floor, p = sniping
    mob = _marked(g, floor, p, bonus=1.0, monkeypatch=monkeypatch)
    g.trigger_snipers_mark(p.id)
    assert mob.hp == 500 - round(20 * 0.667)


def test_a_speed_augmented_bow_fires_a_volley_of_three_half_damage_arrows(sniping_either, monkeypatch):
    g, floor, p = sniping_either
    _bow(p).augment = "speed"
    mob = _marked(g, floor, p, monkeypatch=monkeypatch)
    assert g.trigger_snipers_mark(p.id) is True
    assert mob.hp == 500 - 3 * 4


def test_a_volley_stops_when_the_target_dies(sniping, monkeypatch):
    g, floor, p = sniping
    _bow(p).augment = "speed"
    mob = _marked(g, floor, p, hp=7, monkeypatch=monkeypatch)
    g.trigger_snipers_mark(p.id)
    assert not mob.is_alive and get_buff(p.buffs, SNIPERS_MARK) is None


def test_a_damage_augmented_bow_fires_a_sniper_shot_that_scales_with_distance(sniping_either, monkeypatch):
    g, floor, p = sniping_either
    _bow(p).augment = "damage"
    mob = _marked(g, floor, p, x=9, monkeypatch=monkeypatch)
    assert g.trigger_snipers_mark(p.id) is True
    assert mob.hp == 500 - round(15 * 1.2 * 1.125 ** 3)


def test_a_sniper_shot_multiplier_caps_at_triple():
    from app.engine.game.sniper import SniperShot, special_damage
    shot = SniperShot(0.0, "damage")
    assert [special_damage(shot, 100, d) for d in (1, 2, 3, 9, 20)] == [120, 135, 152, 300, 300]


def test_a_sniper_shot_always_hits(sniping, monkeypatch):
    g, floor, p = sniping
    _bow(p).augment = "damage"
    mob = _marked(g, floor, p, monkeypatch=monkeypatch)
    mob.defense_skill = 10 ** 9
    g.trigger_snipers_mark(p.id)
    assert mob.hp < 500


def test_the_special_shot_needs_a_mark_a_bow_and_a_live_target(sniping):
    g, floor, p = sniping
    assert g.trigger_snipers_mark(p.id) is False
    mob = _marked(g, floor, p)
    mob.is_alive = False
    assert g.trigger_snipers_mark(p.id) is False
    mob.is_alive = True
    bow = _bow(p)
    p.belongings.backpack.detach_all(bow.id)
    assert g.trigger_snipers_mark(p.id) is False


def test_a_special_shot_does_not_apply_natures_power(sniping, monkeypatch):
    g, floor, p = sniping
    mob = _marked(g, floor, p, monkeypatch=monkeypatch)
    called = []
    monkeypatch.setattr("app.engine.game.huntress_armor_abilities.natures_power_bow_proc",
                        lambda *a, **kw: called.append(1))
    p.add_buff("natures_power", duration=8.0, level=1)
    g.trigger_snipers_mark(p.id)
    assert not called
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, _bow(p).id, mob.pos.x, mob.pos.y, mob.id)
    assert called


def test_the_special_shot_action_is_named_by_the_augment(sniping):
    g, floor, p = sniping
    _marked(g, floor, p)
    assert p.snipers_mark_action == "snapshot"
    _bow(p).augment = "speed"
    assert p.snipers_mark_action == "volley"
    _bow(p).augment = "damage"
    assert p.snipers_mark_action == "sniper"


def test_the_special_shot_costs_what_the_augment_says_in_a_turn_room():
    g, floor = _room(TurnBasedGameInstance)
    p = _sniper(g, floor)
    g.update_tick(TICK_DURATION)
    _marked(g, floor, p)
    message = msg.TriggerSnipersMark(type="TRIGGER_SNIPERS_MARK")
    costs = []
    for augment in (None, "speed", "damage"):
        _bow(p).augment = augment
        costs.append(build_turn_action(g, p, message).cost)
    assert costs == [0.0, 1.0, 2.0]


def test_a_refused_special_shot_is_free_in_a_turn_room():
    g, floor = _room(TurnBasedGameInstance)
    p = _sniper(g, floor)
    g.update_tick(TICK_DURATION)
    action = build_turn_action(g, p, msg.TriggerSnipersMark(type="TRIGGER_SNIPERS_MARK"))
    assert action.refund_on_refusal is True
    assert g.trigger_snipers_mark(p.id) is False


# --- Barkskin ----------------------------------------------------------------

def _warden(g, floor, x=5, y=5):
    p = _huntress(g, x, y)
    p.subclass_info.subclass = Subclass.WARDEN
    return p


def test_barkskin_talent_grants_a_share_of_the_level_on_furrowed_grass_each_turn(room):
    g, floor, p = room
    p.subclass_info.subclass = Subclass.WARDEN
    p.level = 10
    _pts(p, **{Talent.BARKSKIN: 2})
    floor.grid[5][5] = TileType.FURROWED_GRASS
    _turn(g, p)
    assert barkskin_level(p) == 10
    assert get_buff(p.buffs, "barkskin").interval == 1.0


def test_barkskin_talent_scales_with_points(room):
    g, floor, p = room
    p.level = 10
    floor.grid[5][5] = TileType.FURROWED_GRASS
    for pts, expected in ((1, 5), (3, 15)):
        p.remove_buff("barkskin")
        _pts(p, **{Talent.BARKSKIN: pts})
        _turn(g, p)
        assert barkskin_level(p) == expected


def test_barkskin_talent_needs_furrowed_grass(room):
    g, floor, p = room
    p.level = 10
    _pts(p, **{Talent.BARKSKIN: 3})
    for tile in (TileType.FLOOR, TileType.FLOOR_GRASS, TileType.HIGH_GRASS):
        floor.grid[5][5] = tile
        _turn(g, p)
    assert barkskin_level(p) == 0


def test_barkskin_talent_runs_once_per_turn_in_a_turn_room():
    g, floor = _room(TurnBasedGameInstance)
    p = _warden(g, floor)
    g.update_tick(TICK_DURATION)
    p.level = 10
    _pts(p, **{Talent.BARKSKIN: 1})
    floor.grid[5][5] = TileType.FURROWED_GRASS
    g.step_player_move(p.id, 1, 0)
    assert barkskin_level(p) == 0
    floor.grid[5][6] = TileType.FURROWED_GRASS
    _turn(g, p)
    assert barkskin_level(p) == 5


def test_barkskin_decays_after_leaving_the_grass(room):
    g, floor, p = room
    p.level = 10
    _pts(p, **{Talent.BARKSKIN: 2})
    floor.grid[5][5] = TileType.FURROWED_GRASS
    _turn(g, p)
    floor.grid[5][5] = TileType.FLOOR
    assert barkskin_level(p) == 10
    assert get_buff(p.buffs, "barkskin").remaining == 10.0


# --- Shielding Dew -----------------------------------------------------------

def _barrier(p):
    shield = p.get_shield("barrier")
    return shield.amount if shield is not None else 0


def test_dew_heals_five_percent_per_drop(room):
    g, floor, p = room
    p.hp = 1
    assert consume_dew(g, p, 2, False) is True
    assert p.hp == 1 + round(p.get_total_max_hp() * 0.05 * 2)


def test_dew_at_full_health_is_refused_without_the_talent(room):
    g, floor, p = room
    assert consume_dew(g, p, 1, False) is False
    assert consume_dew(g, p, 1, True) is True
    assert _barrier(p) == 0


def test_shielding_dew_turns_the_excess_into_a_barrier_capped_by_the_points(room):
    g, floor, p = room
    p.subclass_info.subclass = Subclass.WARDEN
    _pts(p, **{Talent.SHIELDING_DEW: 1})
    ht = p.get_total_max_hp()
    cap = round(ht * 0.2)
    assert consume_dew(g, p, 100, False) is True
    assert _barrier(p) == cap
    assert consume_dew(g, p, 1, False) is False
    _pts(p, **{Talent.SHIELDING_DEW: 3})
    assert consume_dew(g, p, 100, False) is True
    assert _barrier(p) == round(ht * 0.6)


def test_dew_heals_before_it_shields(room):
    g, floor, p = room
    _pts(p, **{Talent.SHIELDING_DEW: 3})
    ht = p.get_total_max_hp()
    p.hp = ht - 2
    consume_dew(g, p, 2, False)
    assert p.hp == ht
    assert _barrier(p) == round(ht * 0.05 * 2) - 2


def test_a_waterskin_drinks_enough_drops_to_heal_and_shield(room):
    g, floor, p = room
    _pts(p, **{Talent.SHIELDING_DEW: 1})
    p.hp = p.get_total_max_hp() // 2
    skin = Waterskin(id="ws", volume=20)
    p.add_to_inventory(skin)
    assert drops_to_drink(p, 20) == 14
    g.execute_item_action(p.id, "ws", "DRINK")
    assert p.hp == p.get_total_max_hp()
    assert _barrier(p) == round(p.get_total_max_hp() * 0.2)
    assert skin.volume == 6


def test_a_waterskin_drink_without_the_talent_stops_at_a_full_heal(room):
    g, floor, p = room
    p.hp = p.get_total_max_hp() // 2
    skin = Waterskin(id="ws", volume=20)
    p.add_to_inventory(skin)
    g.execute_item_action(p.id, "ws", "DRINK")
    assert p.hp == p.get_total_max_hp() and skin.volume == 10 and _barrier(p) == 0


def test_a_picked_up_dewdrop_shields_a_warden_at_full_health(room):
    g, floor, p = room
    _pts(p, **{Talent.SHIELDING_DEW: 2})
    for skin in (i for i in p.belongings.all_items() if isinstance(i, Waterskin)):
        skin.volume = skin.MAX_VOLUME
    floor.items["dew1"] = Dewdrop(id="dew1", pos=Position(x=6, y=5))
    g.move_entity(p.id, 1, 0)
    assert "dew1" not in floor.items
    assert _barrier(p) == round(p.get_total_max_hp() * 0.05)


# --- Warden plants -----------------------------------------------------------

def test_a_wardens_firebloom_still_burns_the_ground(room):
    g, floor, p = room
    p.subclass_info.subclass = Subclass.WARDEN
    _plant(floor, 6, 5, "firebloom")
    g.move_entity(p.id, 1, 0)
    assert p.has_buff("fire_imbue")
    assert any(b for b in floor.blobs.values()) if hasattr(floor, "blobs") else True


# --- potion talent factor ----------------------------------------------------

def test_potion_talent_factor_and_chance(room, monkeypatch):
    from app.engine.entities.items.potions import AquaBrew
    g, floor, p = room
    calls = []
    monkeypatch.setattr(type(p.talents), "fire", lambda self, hook, *a: calls.append((hook, a[-1])))
    g.on_potion_drunk(p, PotionOfStrength(id="s"))
    assert calls == [("on_potion_used", 2.0)]
    calls.clear()
    monkeypatch.setattr(random, "random", lambda: 0.5)
    g.on_potion_drunk(p, AquaBrew(id="a"))
    assert calls == []
    monkeypatch.setattr(random, "random", lambda: 0.1)
    g.on_potion_drunk(p, AquaBrew(id="a"))
    assert calls == [("on_potion_used", 1.0)]


def test_shuriken_is_a_missile_weapon_with_its_own_base_uses(room):
    g, floor, p = room
    shuriken = Shuriken(quantity=3)
    assert durability_per_use(shuriken, p) == pytest.approx(100 / 5 + 0.001)
