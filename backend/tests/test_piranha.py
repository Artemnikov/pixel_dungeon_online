# Copyright (C) 2026 ArtemNikov
#
"""Piranha / PhantomPiranha: confined to water, die on land, depth-scaled stats,
and the Phantom's blinking (SPD Piranha.java, PhantomPiranha.java)."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen.mob_spawner import GenMob
from app.engine.entities.base import Position, is_immune
from app.engine.entities.mobs import PhantomPiranha, Piranha
from app.engine.entities.mobs.sewers import Rat
from app.engine.entities.player import Mob as MobEntity
from app.engine.entities.wands import WandOfCorruption
from app.engine.entities.wands.base import ZapContext
from app.engine.game.ai_piranha import water_connects
from app.engine.game.spd_adapter import _spawn_mob
from app.engine.game.throw_char import throw_char, throw_trajectory
from app.engine.game.world import _spawn_mob_at, _teleport_char_generic
from app.engine.systems.combat import _is_surprise_attack, deal_attack_damage
from tests.conftest import make_open_game

DEPTH = 3
SIZE = 20
WATER = [(x, y) for x in range(3, 10) for y in range(3, 10)]


def _room(water=WATER):
    g = make_open_game(SIZE, SIZE, DEPTH)
    floor = g._get_or_create_floor(DEPTH)
    for x, y in water:
        floor.grid[y][x] = TileType.FLOOR_WATER
    floor.rebuild_flags()
    return g, floor


def _hero(g, x, y):
    p = g.add_player("p1", "Hero")
    p.floor_id = DEPTH
    p.pos = Position(x=x, y=y)
    return p


def _fish(g, floor, x, y, cls=Piranha, state="hunting"):
    mob = g._spawn_mob_at(cls, x, y, DEPTH)
    mob.apply_depth(DEPTH)
    mob.ai_state = state
    floor.mobs[mob.id] = mob
    return mob


def _tick(g, floor, mob):
    g._mob_move_times = {}
    g._mob_wander_pause_until = {}
    g._tick_mob(mob, floor, DEPTH)


def _in_water(floor, mob):
    return floor.grid[mob.pos.y][mob.pos.x] == TileType.FLOOR_WATER


def test_chase_stays_in_water_when_the_target_is_on_the_shore():
    g, floor = _room()
    p = _hero(g, 10, 6)
    mob = _fish(g, floor, 4, 6)
    for _ in range(15):
        _tick(g, floor, mob)
        assert _in_water(floor, mob)
    assert mob.pos.x == 9
    assert p.pos.x == 10


def test_fish_hunting_toward_an_adjacent_land_search_pos_stays_in_water():
    g, floor = _room()
    mob = _fish(g, floor, 9, 6)
    mob.last_known_target_pos = Position(x=10, y=6)
    for _ in range(10):
        _tick(g, floor, mob)
        assert mob.is_alive
        assert _in_water(floor, mob)


def test_fish_in_water_bites_a_player_on_the_shore():
    g, floor = _room()
    p = _hero(g, 10, 6)
    start = p.hp
    mob = _fish(g, floor, 9, 6)
    mob.last_attack_time = 0.0
    mob.engaged = True
    for _ in range(5):
        _tick(g, floor, mob)
    assert mob.is_alive
    assert (mob.pos.x, mob.pos.y) == (9, 6)
    assert p.hp < start


def test_hunting_fish_with_no_water_path_to_the_target_stays_in_water():
    g, floor = _room()
    _hero(g, 13, 13)
    mob = _fish(g, floor, 5, 6)
    for _ in range(30):
        _tick(g, floor, mob)
        assert _in_water(floor, mob)


def test_wander_stays_in_water():
    g, floor = _room()
    mob = _fish(g, floor, 6, 6, state="wandering")
    seen = set()
    for _ in range(120):
        _tick(g, floor, mob)
        assert _in_water(floor, mob)
        seen.add((mob.pos.x, mob.pos.y))
    assert len(seen) > 1


def test_sleeping_fish_ignores_a_target_without_a_water_path():
    g, floor = _room()
    _hero(g, 13, 6)
    mob = _fish(g, floor, 9, 6, state="idle")
    for _ in range(60):
        _tick(g, floor, mob)
    assert mob.ai_state == "idle"


def test_fish_start_asleep():
    assert Piranha().ai_state == "idle"


def test_water_connects_requires_a_swim_within_view_range():
    g, floor = _room()
    assert water_connects(floor, Position(x=10, y=6), Position(x=5, y=6), 8)
    assert not water_connects(floor, Position(x=12, y=6), Position(x=5, y=6), 8)
    assert not water_connects(floor, Position(x=10, y=6), Position(x=3, y=6), 3)


def test_piranha_on_land_dies_on_its_first_act():
    g, floor = _room()
    mob = _fish(g, floor, 15, 15)
    _tick(g, floor, mob)
    assert not mob.is_alive
    assert any(i.type == "mystery_meat" or getattr(i, "kind", "") == "mystery_meat" for i in floor.items.values())
    assert any(e["type"] == "DEATH" and e["data"]["target"] == mob.id for e in g.events)


def test_levitating_piranha_dies():
    g, floor = _room()
    mob = _fish(g, floor, 5, 5)
    mob.flying = True
    _tick(g, floor, mob)
    assert not mob.is_alive


def test_piranha_thrown_onto_land_dies_at_once():
    g, floor = _room()
    mob = _fish(g, floor, 8, 6)
    trajectory = throw_trajectory(g, floor, DEPTH, mob, (14, 6))
    assert throw_char(g, floor, DEPTH, mob, trajectory, 5, False, False, g.add_event)
    assert not _in_water(floor, mob)
    assert not mob.is_alive


def test_piranha_teleported_onto_land_dies(monkeypatch):
    g, floor = _room()
    mob = _fish(g, floor, 5, 5)
    monkeypatch.setattr("app.engine.game.world.random.choice", lambda seq: seq[-1])
    assert _teleport_char_generic(g, floor, DEPTH, mob)
    assert not mob.is_alive


def test_phantom_on_land_teleports_to_water():
    g, floor = _room()
    _hero(g, 10, 6)
    mob = _fish(g, floor, 15, 15, cls=PhantomPiranha)
    _tick(g, floor, mob)
    assert mob.is_alive
    assert _in_water(floor, mob)
    assert any(e["type"] == "TELEPORT" and e["data"]["player"] == mob.id for e in g.events)


def test_phantom_teleport_prefers_water_out_of_every_heros_sight():
    g, floor = _room(water=[(8, 5), (8, 6), (8, 7), (17, 5)])
    for y in range(SIZE):
        floor.grid[y][15] = TileType.WALL
    floor.rebuild_flags()
    _hero(g, 10, 6)
    mob = _fish(g, floor, 12, 12, cls=PhantomPiranha)
    for _ in range(5):
        mob.pos = Position(x=12, y=12)
        _tick(g, floor, mob)
        assert (mob.pos.x, mob.pos.y) == (17, 5)


def test_phantom_dies_on_land_when_there_is_no_free_water():
    g, floor = _room(water=[])
    mob = _fish(g, floor, 5, 5, cls=PhantomPiranha)
    _tick(g, floor, mob)
    assert not mob.is_alive


def test_stats_scale_with_depth():
    g, floor = _room()
    mob = _spawn_mob_at(g, floor, DEPTH, Piranha, 5, 5)
    assert (mob.max_hp, mob.hp) == (10 + DEPTH * 5, 10 + DEPTH * 5)
    assert mob.defense_skill == 10 + DEPTH * 2
    assert mob.attack_skill == 20 + DEPTH * 2
    assert (mob.damage_min, mob.damage_max) == (DEPTH, 4 + DEPTH * 2)
    assert (mob.dr_min, mob.dr_max) == (0, DEPTH)


def test_level_generated_fish_scale_with_depth():
    mob = _spawn_mob(GenMob(cls_name="PhantomPiranha", pos=5 * SIZE + 5, depth=7), SIZE)
    assert isinstance(mob, PhantomPiranha)
    assert mob.max_hp == 45
    assert mob.defense_skill == 24
    assert mob.dr_max == 7


def test_phantom_halves_ranged_damage_and_surfaces_beside_the_attacker():
    g, floor = _room()
    p = _hero(g, 10, 6)
    mob = _fish(g, floor, 4, 6, cls=PhantomPiranha, state="idle")
    before = mob.hp
    assert deal_attack_damage(mob, 10, p) == 5
    assert mob.hp == before - 5
    _tick(g, floor, mob)
    assert max(abs(mob.pos.x - p.pos.x), abs(mob.pos.y - p.pos.y)) == 1
    assert _in_water(floor, mob)
    assert mob.ai_state == "hunting"


def test_phantom_takes_full_damage_from_an_adjacent_attacker_and_stays_put():
    g, floor = _room()
    p = _hero(g, 10, 6)
    mob = _fish(g, floor, 9, 6, cls=PhantomPiranha)
    before = mob.hp
    assert deal_attack_damage(mob, 10, p) == 10
    assert mob.hp == before - 10
    _tick(g, floor, mob)
    assert (mob.pos.x, mob.pos.y) == (9, 6)


def test_phantom_hurt_with_no_source_halves_damage_and_teleports_away():
    g, floor = _room()
    _hero(g, 10, 6)
    mob = _fish(g, floor, 4, 6, cls=PhantomPiranha)
    before = mob.hp
    mob.take_damage(10)
    assert mob.hp == before - 5
    _tick(g, floor, mob)
    assert mob.is_alive
    assert _in_water(floor, mob)
    assert any(e["type"] == "TELEPORT" and e["data"]["player"] == mob.id for e in g.events)


def test_plain_piranha_takes_damage_unmodified():
    g, floor = _room()
    p = _hero(g, 10, 6)
    mob = _fish(g, floor, 4, 6)
    before = mob.hp
    assert deal_attack_damage(mob, 10, p) == 10
    assert mob.hp == before - 10


@pytest.mark.parametrize("effect,immune", [
    ("toxic_gas", True), ("corrosive_gas", True), ("paralytic_gas", True), ("fire", True),
    ("burning", True), ("electricity", False), ("freezing", False), ("poison", False),
])
def test_immunities(effect, immune):
    assert is_immune(Piranha(), effect) is immune


def test_surprise_needs_sleep_invisibility_or_being_out_of_its_sight():
    g, floor = _room()
    p = _hero(g, 10, 6)
    mob = _fish(g, floor, 6, 6)
    mob.enemy_seen[p.id] = False
    mob.surprise_windows[p.id] = 10 ** 12
    assert not _is_surprise_attack(p, mob, lambda a, b: True)
    assert _is_surprise_attack(p, mob, lambda a, b: False)
    p.invisible = 1
    assert _is_surprise_attack(p, mob, lambda a, b: True)
    p.invisible = 0
    mob.ai_state = "idle"
    assert _is_surprise_attack(p, mob, lambda a, b: True)


def test_corruption_resist_is_one_plus_half_the_depth(monkeypatch):
    monkeypatch.setattr(MobEntity, "get_total_max_hp", lambda self: self.max_hp, raising=False)
    g, floor = _room()
    p = _hero(g, 10, 6)
    wand = WandOfCorruption(id="w")
    fish = _fish(g, floor, 5, 5)
    fish.hp = 1
    other = g._spawn_mob_at(Rat, 6, 6, DEPTH)
    other.max_hp = other.hp = 25
    other.hp = 1
    floor.mobs[other.id] = other

    def zap(target):
        ctx = ZapContext(p, target.pos.x, target.pos.y, target, 0, True, False, False, floor, DEPTH,
                          floor.mobs, {}, g.add_event, g, lambda ch: None)
        wand.handle_zap(ctx)

    zap(fish)
    assert fish.has_buff("corruption")
    zap(other)
    assert not other.has_buff("corruption")
