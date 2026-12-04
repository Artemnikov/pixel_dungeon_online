"""Mage armor abilities against SPD: Elemental Blast, Wild Magic, Warp Beacon and
their tier 4 talents, in real-time and turn rooms.

Java references: actors/hero/abilities/mage/ElementalBlast.java, WildMagic.java,
WarpBeacon.java, items/wands/Wand.java, mechanics/ConeAOE.java."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.mobs import Rat
from app.engine.entities.player import CharacterClass
from app.engine.entities.talent_enum import ArmorAbilityType as A, Talent
from app.engine.entities.wands import (
    WandOfBlastWave, WandOfCorrosion, WandOfCorruption, WandOfFireblast, WandOfFrost,
    WandOfLightning, WandOfMagicMissile, WandOfPrismaticLight, WandOfRegrowth,
    WandOfTransfusion,
)
from app.engine.game import wild_magic
from app.engine.game.constants import TICK_DURATION
from app.engine.manager import GameInstance
from app.engine.mechanics.cone_aoe import ConeAOE
from app.engine.systems.spd_ballistica import STOP_SOLID, STOP_TARGET, WONT_STOP, Ballistica
from app.engine.turn.instance import TurnBasedGameInstance

SIZE = 24
ROOMS = [GameInstance, TurnBasedGameInstance]


def _room(cls=GameInstance):
    g = cls("mage-abilities")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _mage(g, ability, x=8, y=8, pid="mage", **points):
    p = g.add_player(pid, "Mage", CharacterClass.MAGE)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.armor_ability = ability
    p.armor_charge = 100.0
    for talent, n in points.items():
        p.talent_info.talents[talent] = n
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(TICK_DURATION)
    return p


def _mob(g, floor, mid, x, y, hp=1000):
    m = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0)
    floor.mobs[mid] = m
    g.mobs[mid] = m
    m.floor_id = 1
    return m


def _staff_wand(p, wand):
    wand.level = 0
    wand.charges = wand.max_charges = 5
    p.belongings.weapon.imbued_wand = wand


def _spent(g, p):
    actor = getattr(g, "_player_actors", {}).get(p.id)
    return None if actor is None else actor.spent


def _use(g, p, ability, tx=None, ty=None):
    actor = getattr(g, "_player_actors", {}).get(p.id)
    if actor is not None:
        actor.spent = None
    g.use_armor_ability(p.id, ability, tx, ty)
    return _spent(g, p)


def _give(p, wand, charges=5):
    wand.charges = wand.max_charges = charges
    p.add_to_inventory(wand)
    return wand


# --- registration -------------------------------------------------------------------------------

def test_the_crown_offers_the_three_mage_abilities():
    g, _ = _room()
    p = _mage(g, "")
    assert set(g.armor_ability_options(p)) == {A.ELEMENTAL_BLAST, A.WILD_MAGIC, A.WARP_BEACON}


# --- ConeAOE ------------------------------------------------------------------------------------

def test_a_full_circle_cone_covers_radius_and_stops_at_walls():
    g, floor = _room()
    floor.grid[8][11] = TileType.WALL
    floor.rebuild_flags()
    core = Ballistica((8, 8), (9, 8), WONT_STOP, floor)
    cone = ConeAOE(core, floor, 4, 360, STOP_SOLID | STOP_TARGET)
    assert (12, 8) not in cone.cells and (11, 8) not in cone.cells
    assert (8, 4) in cone.cells and (4, 8) in cone.cells and (8, 8) not in cone.cells
    assert (8, 13) not in cone.cells
    assert cone.outer_rays


# --- Elemental Blast ------------------------------------------------------------------------------

@pytest.mark.parametrize("cls", ROOMS)
def test_blast_without_a_staff_wand_is_refused_for_free(cls):
    g, floor = _room(cls)
    p = _mage(g, A.ELEMENTAL_BLAST)
    p.belongings.weapon.imbued_wand = None
    assert _use(g, p, A.ELEMENTAL_BLAST) in (None, 0.0)
    assert p.armor_charge == 100.0


@pytest.mark.parametrize("cls", ROOMS)
def test_blast_damages_within_the_radius_for_35_charge_and_one_turn(cls):
    g, floor = _room(cls)
    p = _mage(g, A.ELEMENTAL_BLAST)
    _staff_wand(p, WandOfLightning(id="wl"))
    near = _mob(g, floor, "near", 11, 8)
    far = _mob(g, floor, "far", 14, 8)
    spent = _use(g, p, A.ELEMENTAL_BLAST)
    assert near.hp < 1000 and far.hp == 1000
    assert p.armor_charge == 65.0
    assert spent is None
    assert near.has_buff("paralysis")


def test_blast_radius_adds_a_tile_per_point():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST, **{Talent.BLAST_RADIUS: 2})
    _staff_wand(p, WandOfLightning(id="wl"))
    edge = _mob(g, floor, "edge", 14, 8)
    out = _mob(g, floor, "out", 16, 8)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert edge.hp < 1000 and out.hp == 1000


def test_elemental_power_scales_the_blast_effect():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST, **{Talent.ELEMENTAL_POWER_TALENT: 4})
    _staff_wand(p, WandOfLightning(id="wl"))
    mob = _mob(g, floor, "m", 10, 8)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert mob.get_buff("paralysis").remaining == pytest.approx(10.0)


def test_damage_roll_is_15_to_25_times_the_wand_factor():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST)
    _staff_wand(p, WandOfMagicMissile(id="wm"))
    mob = _mob(g, floor, "m", 10, 8)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert 8 <= 1000 - mob.hp <= 13
    assert p.has_buff("recharging")


def test_reactive_barrier_shields_per_enemy_hit():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST, **{Talent.REACTIVE_BARRIER: 2})
    _staff_wand(p, WandOfFrost(id="wf"))
    for i in range(3):
        _mob(g, floor, f"m{i}", 10 + i, 8 + i - 1)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert p.get_shield("barrier").amount == round(3 * 2.5 * 2)


def test_reactive_barrier_counts_at_most_four_plus_points_enemies():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST, **{Talent.REACTIVE_BARRIER: 1})
    _staff_wand(p, WandOfFrost(id="wf"))
    for i in range(7):
        _mob(g, floor, f"m{i}", 10, 6 + i)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert p.get_shield("barrier").amount == 13


def test_the_blast_spares_allies_and_the_caster():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST)
    _staff_wand(p, WandOfLightning(id="wl"))
    ally = _mage(g, "", x=10, y=8, pid="ally")
    hp, ally_hp = p.hp, ally.hp
    _use(g, p, A.ELEMENTAL_BLAST)
    assert p.hp == hp and ally.hp == ally_hp and not ally.has_buff("paralysis")


@pytest.mark.parametrize("wand,buff", [
    (WandOfFireblast, "burning"), (WandOfFrost, "frost"), (WandOfPrismaticLight, "blindness"),
    (WandOfCorruption, "amok"), (WandOfRegrowth, "roots"), (WandOfCorrosion, "corrosion"),
    (WandOfTransfusion, "charm"),
])
def test_each_wand_applies_its_own_status(wand, buff):
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST)
    _staff_wand(p, wand(id="w"))
    mob = _mob(g, floor, "m", 10, 8)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert mob.has_buff(buff)


def test_a_zero_factor_wand_deals_no_damage():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST)
    _staff_wand(p, WandOfCorrosion(id="w"))
    mob = _mob(g, floor, "m", 10, 8)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert mob.hp == 1000


def test_blast_wave_knocks_enemies_away_and_prismatic_lights_the_caster():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST)
    _staff_wand(p, WandOfBlastWave(id="w"))
    mob = _mob(g, floor, "m", 10, 8)
    _use(g, p, A.ELEMENTAL_BLAST)
    assert mob.pos.x > 10
    _staff_wand(p, WandOfPrismaticLight(id="w2"))
    p.armor_charge = 100.0
    _use(g, p, A.ELEMENTAL_BLAST)
    assert p.get_buff("light").remaining == pytest.approx(50.0)


def test_lightning_electrifies_water_and_fireblast_ignites_grass():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST)
    floor.grid[8][10] = TileType.FLOOR_WATER
    floor.grid[10][8] = TileType.FLOOR_GRASS
    floor.rebuild_flags()
    _staff_wand(p, WandOfLightning(id="wl"))
    _use(g, p, A.ELEMENTAL_BLAST)
    assert any(b["type"] == "electricity" and (10, 8) in b["cells"] for b in floor.blob_areas.values())
    _staff_wand(p, WandOfFireblast(id="wf"))
    p.armor_charge = 100.0
    _use(g, p, A.ELEMENTAL_BLAST)
    assert any(b["type"] == "fire" and (8, 10) in b["cells"] for b in floor.blob_areas.values())


def test_heroic_energy_reduces_the_blast_cost():
    g, floor = _room()
    p = _mage(g, A.ELEMENTAL_BLAST, **{Talent.HEROIC_ENERGY: 4})
    _staff_wand(p, WandOfLightning(id="wl"))
    _use(g, p, A.ELEMENTAL_BLAST)
    assert p.armor_charge == pytest.approx(100 - 35 * 0.6)


# --- Wild Magic -----------------------------------------------------------------------------------

@pytest.mark.parametrize("cls", ROOMS)
def test_wild_magic_without_wands_or_on_self_costs_nothing(cls):
    g, floor = _room(cls)
    p = _mage(g, A.WILD_MAGIC)
    assert _use(g, p, A.WILD_MAGIC, 12, 8) in (None, 0.0)
    assert p.armor_charge == 100.0
    _give(p, WandOfMagicMissile(id="w"))
    assert _use(g, p, A.WILD_MAGIC, 8, 8) in (None, 0.0)
    assert p.armor_charge == 100.0


def test_wild_magic_ignores_the_staff_wand_and_empty_wands():
    g, floor = _room()
    p = _mage(g, A.WILD_MAGIC)
    mob = _mob(g, floor, "m", 12, 8)
    p.belongings.weapon.imbued_wand.charges = 5
    _give(p, WandOfMagicMissile(id="w"), charges=0)
    _use(g, p, A.WILD_MAGIC, 12, 8)
    assert mob.hp == 1000 and p.armor_charge == 100.0


def test_wild_magic_fires_up_to_four_shots_at_half_a_charge_each(monkeypatch):
    g, floor = _room()
    p = _mage(g, A.WILD_MAGIC)
    mob = _mob(g, floor, "m", 12, 8)
    wands = [_give(p, WandOfMagicMissile(id=f"w{i}"), charges=5) for i in range(2)]
    _use(g, p, A.WILD_MAGIC, 12, 8)
    assert p.armor_charge == 75.0
    assert sum(w.charges + w.partial_charge for w in wands) == pytest.approx(10 - 4 * 0.5)
    assert mob.hp < 1000


def test_wild_magic_fire_everything_adds_third_shots(monkeypatch):
    g, floor = _room()
    p = _mage(g, A.WILD_MAGIC, **{Talent.FIRE_EVERYTHING: 3})
    _mob(g, floor, "m", 12, 8)
    wands = [_give(p, WandOfMagicMissile(id=f"w{i}"), charges=5) for i in range(2)]
    monkeypatch.setattr(wild_magic.random, "randrange", lambda n: 0)
    assert len(wild_magic.pick_wands(p)) == 7 - 1


def test_wild_magic_without_fire_everything_stops_at_four():
    g, floor = _room()
    p = _mage(g, A.WILD_MAGIC)
    for i in range(2):
        _give(p, WandOfMagicMissile(id=f"w{i}"), charges=5)
    assert len(wild_magic.pick_wands(p)) == 4


def test_conserved_magic_cheapens_each_shot():
    g, floor = _room()
    p = _mage(g, A.WILD_MAGIC, **{Talent.CONSERVED_MAGIC: 2})
    _mob(g, floor, "m", 12, 8)
    wand = _give(p, WandOfMagicMissile(id="w"), charges=5)
    _use(g, p, A.WILD_MAGIC, 12, 8)
    assert wand.charges + wand.partial_charge == pytest.approx(5 - 2 * 0.5 * 0.67 ** 2)


def test_wild_power_raises_a_wands_level_up_to_a_cap():
    random.seed(1)
    p = _mage(_room()[0], A.WILD_MAGIC)
    assert {wild_magic.wild_power_level(p, 0) for _ in range(20)} == {2}
    assert wild_magic.wild_power_level(p, 3) == 3
    p.talent_info.talents[Talent.WILD_POWER] = 4
    assert {wild_magic.wild_power_level(p, 0) for _ in range(40)} == {4}
    assert wild_magic.wild_power_level(p, 7) == 7


@pytest.mark.parametrize("cls", ROOMS)
def test_wild_magic_takes_a_turn_unless_conserved_magic_saves_it(cls):
    g, floor = _room(cls)
    p = _mage(g, A.WILD_MAGIC)
    _mob(g, floor, "m", 12, 8)
    _give(p, WandOfMagicMissile(id="w"))
    spent = _use(g, p, A.WILD_MAGIC, 12, 8)
    if cls is TurnBasedGameInstance:
        assert spent == 1.0
    p.talent_info.talents[Talent.CONSERVED_MAGIC] = 4
    p.armor_charge = 100.0
    spent = _use(g, p, A.WILD_MAGIC, 12, 8)
    if cls is TurnBasedGameInstance:
        assert spent == 0.0


def test_wild_magic_cursed_wand_fires_its_curse(monkeypatch):
    g, floor = _room()
    p = _mage(g, A.WILD_MAGIC)
    _mob(g, floor, "m", 12, 8)
    wand = _give(p, WandOfMagicMissile(id="w"))
    wand.cursed = True
    calls = []
    import app.engine.game.movement.ranged as ranged
    monkeypatch.setattr(ranged, "fire_cursed_wand", lambda *a, **k: calls.append(a))
    _use(g, p, A.WILD_MAGIC, 12, 8)
    assert calls and p.armor_charge == 75.0


def test_wild_magic_fireblast_uses_one_charge_per_shot():
    g, floor = _room()
    p = _mage(g, A.WILD_MAGIC)
    wand = _give(p, WandOfFireblast(id="w"), charges=10)
    assert wand.charges_per_cast() == 3
    wand._wild_magic = True
    assert wand.charges_per_cast() == 1


# --- Warp Beacon ------------------------------------------------------------------------------------

@pytest.mark.parametrize("cls", ROOMS)
def test_placing_a_beacon_takes_one_turn_and_35_charge(cls):
    g, floor = _room(cls)
    p = _mage(g, A.WARP_BEACON)
    spent = _use(g, p, A.WARP_BEACON)
    assert (p.warp_beacon.x, p.warp_beacon.y, p.warp_beacon.floor_id) == (8, 8, 1)
    assert p.armor_charge == 65.0
    if cls is TurnBasedGameInstance:
        assert spent == 1.0


def test_remote_beacon_places_within_four_tiles_per_point():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON, **{Talent.REMOTE_BEACON: 1})
    _use(g, p, A.WARP_BEACON, 13, 8)
    assert p.warp_beacon is None and p.armor_charge == 100.0
    _use(g, p, A.WARP_BEACON, 12, 8)
    assert (p.warp_beacon.x, p.warp_beacon.y) == (12, 8)


def test_without_remote_beacon_the_beacon_goes_under_the_mage():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON)
    _use(g, p, A.WARP_BEACON, 10, 8)
    assert p.warp_beacon is None
    _use(g, p, A.WARP_BEACON)
    assert (p.warp_beacon.x, p.warp_beacon.y) == (8, 8)


def test_a_beacon_cannot_be_placed_in_a_wall_or_unreachable_cell():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON, **{Talent.REMOTE_BEACON: 2})
    floor.grid[8][11] = TileType.WALL
    for dx, dy in [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]:
        floor.grid[8 + dy][14 + dx] = TileType.WALL
    floor.rebuild_flags()
    _use(g, p, A.WARP_BEACON, 11, 8)
    assert p.warp_beacon is None
    _use(g, p, A.WARP_BEACON, 14, 8)
    assert p.warp_beacon is None and p.armor_charge == 100.0


@pytest.mark.parametrize("cls", ROOMS)
def test_teleporting_to_the_beacon_is_free_in_time(cls):
    g, floor = _room(cls)
    p = _mage(g, A.WARP_BEACON)
    _use(g, p, A.WARP_BEACON)
    p.pos = Position(x=15, y=15)
    p.armor_charge = 100.0
    actor = getattr(g, "_player_actors", {}).get(p.id)
    if actor is not None:
        actor.spent = None
    g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "teleport")
    assert (p.pos.x, p.pos.y) == (8, 8) and p.armor_charge == 65.0
    if actor is not None:
        assert actor.spent == 0.0
    assert p.warp_beacon is not None


def test_clearing_the_beacon_is_free():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON)
    _use(g, p, A.WARP_BEACON)
    charge = p.armor_charge
    g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "clear")
    assert p.warp_beacon is None and p.armor_charge == charge


def test_using_the_ability_with_a_beacon_but_no_choice_does_nothing():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON)
    _use(g, p, A.WARP_BEACON)
    p.pos = Position(x=15, y=15)
    _use(g, p, A.WARP_BEACON)
    assert (p.pos.x, p.pos.y) == (15, 15) and p.warp_beacon.x == 8


def test_each_mage_owns_its_own_beacon():
    g, floor = _room()
    a = _mage(g, A.WARP_BEACON, x=4, y=4, pid="a")
    b = _mage(g, A.WARP_BEACON, x=9, y=9, pid="b")
    _use(g, a, A.WARP_BEACON)
    assert b.warp_beacon is None
    _use(g, b, A.WARP_BEACON)
    a.pos = Position(x=15, y=15)
    b.pos = Position(x=16, y=16)
    g.use_armor_ability(a.id, A.WARP_BEACON, None, None, "teleport")
    assert (a.pos.x, a.pos.y) == (4, 4) and (b.pos.x, b.pos.y) == (16, 16)


def test_telefrag_hurts_both_and_an_unharmed_occupant_is_pushed_aside():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON, **{Talent.TELEFRAG: 2})
    _use(g, p, A.WARP_BEACON)
    p.pos = Position(x=15, y=15)
    mob = _mob(g, floor, "m", 8, 8, hp=500)
    p.armor_charge = 100.0
    hp = p.hp
    g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "teleport")
    assert (p.pos.x, p.pos.y) == (8, 8)
    assert 20 <= 500 - mob.hp <= 30
    assert p.hp == hp - 10
    assert (mob.pos.x, mob.pos.y) != (8, 8) and max(abs(mob.pos.x - 8), abs(mob.pos.y - 8)) == 1


def test_without_telefrag_the_occupant_is_pushed_unharmed():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON)
    _use(g, p, A.WARP_BEACON)
    p.pos = Position(x=15, y=15)
    mob = _mob(g, floor, "m", 8, 8, hp=500)
    p.armor_charge = 100.0
    g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "teleport")
    assert mob.hp == 500 and (mob.pos.x, mob.pos.y) != (8, 8)


def test_telefrag_never_kills_the_mage():
    g, floor = _room()
    p = _mage(g, A.WARP_BEACON, **{Talent.TELEFRAG: 4})
    _use(g, p, A.WARP_BEACON)
    p.pos = Position(x=15, y=15)
    _mob(g, floor, "m", 8, 8, hp=500)
    p.hp = 5
    p.armor_charge = 100.0
    g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "teleport")
    assert p.hp == 1 and p.is_alive


def _two_floors():
    g, floor = _room()
    other = g._get_or_create_floor(2)
    other.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    other.mobs.clear()
    other.rebuild_flags()
    return g, floor, other


def test_warping_between_floors_needs_longrange_warp():
    g, floor, other = _two_floors()
    p = _mage(g, A.WARP_BEACON)
    _use(g, p, A.WARP_BEACON)
    p.floor_id = 2
    p.pos = Position(x=3, y=3)
    p.armor_charge = 100.0
    g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "teleport")
    assert p.floor_id == 2 and p.armor_charge == 100.0


def test_longrange_warp_crosses_floors_at_a_cost_that_shrinks_with_points():
    for points, factor in [(1, 1.5), (4, 0.5)]:
        g, floor, other = _two_floors()
        p = _mage(g, A.WARP_BEACON, **{Talent.LONGRANGE_WARP: points})
        _use(g, p, A.WARP_BEACON)
        p.floor_id = 2
        p.pos = Position(x=3, y=3)
        p.armor_charge = 100.0
        g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "teleport")
        assert p.floor_id == 1 and (p.pos.x, p.pos.y) == (8, 8)
        assert p.armor_charge == pytest.approx(100 - 35 * (1.833 - 0.333 * points))


def test_a_beacon_on_another_floor_is_not_usable_without_charge():
    g, floor, other = _two_floors()
    p = _mage(g, A.WARP_BEACON, **{Talent.LONGRANGE_WARP: 1})
    _use(g, p, A.WARP_BEACON)
    p.floor_id = 2
    p.armor_charge = 40.0
    g.use_armor_ability(p.id, A.WARP_BEACON, None, None, "teleport")
    assert p.floor_id == 2


def test_other_classes_cannot_use_mage_abilities():
    g, floor = _room()
    w = g.add_player("w", "W", CharacterClass.WARRIOR)
    w.armor_charge = 100.0
    g.use_armor_ability(w.id, A.WARP_BEACON)
    assert w.warp_beacon is None and w.armor_charge == 100.0
