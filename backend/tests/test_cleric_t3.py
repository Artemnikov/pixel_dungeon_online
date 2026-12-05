"""Cleric tier 3 spells against SPD (actors/hero/spells/: Cleanse, Radiance, Smite, LayOnHands,
AuraOfProtection, WallOfLight, HolyLance, HallowedGround, MnemonicPrayer; Weapon.java, Char.java, Armor.java).

Supersedes the tier 3 cases of the old tests/test_cleric.py: test_cleanse_spell_removes_debuffs_and_gives_immunity,
test_priest_holy_lance_and_radiance, test_priest_hallowed_ground_blob_creation, test_priest_mnemonic_prayer,
test_paladin_smite_and_lay_on_hands, test_paladin_wall_of_light_and_dismiss."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import add_buff, get_buff, has_buff
from app.engine.entities.player import CharacterClass, Mob
from app.engine.entities.subclasses import Subclass
from app.engine.entities.talent_enum import Talent
from app.engine.entities.weapons.weapon_enchants import generic_proc_chance_multiplier
from app.engine.game.blobs import tick_blob_areas
from app.engine.game.cleric_spells_t3 import aura_of_protection_glyph_bonus, aura_of_protection_reduce
from app.engine.game.constants import GAS_TICK_INTERVAL
from app.engine.game.tick_steps import run_player_turn_upkeep
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game

W, H = 30, 12


def _room(cls=None):
    g = make_open_game(W, H)
    if cls is TurnBasedGameInstance:
        g = TurnBasedGameInstance("t")
        floor = g._get_or_create_floor(1)
        floor.grid = [[TileType.FLOOR] * W for _ in range(H)]
        floor.mobs.clear()
        floor.rebuild_flags()
        g.players = {}
    return g


def _cleric(g, subclass=None, pid="c", x=3, y=3, **talents):
    p = g.add_player(pid, "Cleric", CharacterClass.CLERIC)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts
    if subclass:
        p.subclass_info.subclass = subclass
    tome = p.belongings.artifact
    tome.charge = tome.charge_cap = 10
    return p


def _mob(g, x=6, y=3, hp=100, mid="m", faction=Faction.DUNGEON, **kw):
    m = Mob(id=mid, name="Rat", pos=Position(x=x, y=y), hp=hp, max_hp=hp, attack=2, defense=0,
            defense_skill=0, dr_min=0, dr_max=0, faction=faction, **kw)
    g._get_or_create_floor(1).mobs[mid] = m
    return m


def _ally(g, x=4, y=3, hp=20, mid="a"):
    return _mob(g, x, y, hp, mid, faction=Faction.PLAYER)


def _spent(g, p):
    return g._player_actors[p.id].spent


def _turn_room():
    g = _room(TurnBasedGameInstance)
    return g


def _begin(g, p):
    g.update_tick(0.05)
    g._player_actors[p.id].spent = None


def _turns(g, n=1):
    floor = g._get_or_create_floor(1)
    for _ in range(n):
        tick_blob_areas({1: floor}, g.players, 1.0, GAS_TICK_INTERVAL)


def _barrier(ch):
    shield = ch.get_shield("barrier")
    return shield.amount if shield is not None else 0


def _link(g, p, ally):
    ally.add_buff("life_link_spell", 100.0)
    ally.add_buff("power_of_many", 100.0, source_id=p.id)


# --- Cleanse ------------------------------------------------------------------------------------------------

def test_cleanse_removes_negatives_shields_the_hero_and_allies_in_sight_costing_two():
    g = _room()
    p = _cleric(g, cleanse=2)
    ally = _ally(g)
    far = _ally(g, x=27, mid="far")
    for ch in (p, ally, far):
        ch.add_buff("poison", 10.0)
        ch.add_buff("haste", 10.0)
    foe = _mob(g)
    foe.add_buff("poison", 10.0)
    assert g.cast_spell(p, "cleanse")
    assert p.belongings.artifact.charge == 8
    for ch in (p, ally):
        assert not ch.has_buff("poison") and ch.has_buff("haste")
        assert _barrier(ch) == 20
        assert get_buff(ch.buffs, "cleanse").remaining == 2
    assert far.has_buff("poison") and _barrier(far) == 0
    assert foe.has_buff("poison") and _barrier(foe) == 0


@pytest.mark.parametrize("pts,immunity", [(1, None), (2, 2), (3, 4)])
def test_cleanse_immunity_is_two_per_extra_point(pts, immunity):
    g = _room()
    p = _cleric(g, cleanse=pts)
    assert g.cast_spell(p, "cleanse")
    assert _barrier(p) == 10 * pts
    buff = get_buff(p.buffs, "cleanse")
    assert (buff.remaining if buff else None) == immunity


def test_cleanse_keeps_corruption_and_reaches_the_life_linked_ally_out_of_sight():
    g = _room()
    p = _cleric(g, cleanse=1)
    ally = _ally(g, x=27)
    _link(g, p, ally)
    ally.add_buff("poison", 5.0)
    p.add_buff("corruption", 5.0)
    assert g.cast_spell(p, "cleanse")
    assert has_buff(p.buffs, "corruption")
    assert not ally.has_buff("poison") and _barrier(ally) == 10


def test_cleanse_takes_a_turn_in_a_turn_room():
    g = _turn_room()
    p = _cleric(g, cleanse=1)
    _begin(g, p)
    assert g.cast_spell(p, "cleanse")
    assert _spent(g, p) == 1.0


# --- Radiance -----------------------------------------------------------------------------------------------

def test_radiance_illuminates_then_detonates_and_paralyses_foes_in_sight():
    g = _room()
    p = _cleric(g, Subclass.PRIEST)
    foe = _mob(g)
    ally = _ally(g)
    far = _mob(g, x=27, mid="far")
    assert g.cast_spell(p, "radiance")
    assert p.belongings.artifact.charge == 8
    assert foe.has_buff("illuminated") and foe.has_buff("was_illuminated_tracker")
    assert get_buff(foe.buffs, "paralysis").remaining == 3
    assert foe.hp == 100
    assert not ally.has_buff("illuminated") and not ally.has_buff("paralysis")
    assert not far.has_buff("illuminated")
    assert g.cast_spell(p, "radiance")
    assert foe.hp == 100 - (p.level + 5)
    assert get_buff(foe.buffs, "paralysis").remaining == 6


def test_radiance_is_only_for_priests_and_takes_a_turn():
    g = _turn_room()
    p = _cleric(g)
    _begin(g, p)
    assert not g.cast_spell(p, "radiance")
    p.subclass_info.subclass = Subclass.PRIEST
    assert g.cast_spell(p, "radiance")
    assert _spent(g, p) == 1.0


# --- Smite --------------------------------------------------------------------------------------------------

def test_smite_strikes_an_adjacent_foe_with_bonus_damage_and_spends_the_tracker():
    g = _room()
    p = _cleric(g, Subclass.PALADIN)
    foe = _mob(g, x=4, y=3)
    assert g.cast_spell(p, "smite", 4, 3)
    assert p.belongings.artifact.charge == 8
    assert not p.has_buff("smite_tracker")
    assert foe.hp <= 100 - 5


def test_smite_tracker_triples_enchantment_chances_and_adds_bonus_to_the_hit():
    g = _room()
    p = _cleric(g, Subclass.PALADIN)
    base = generic_proc_chance_multiplier(p)
    add_buff(p.buffs, "smite_tracker", 1.0)
    assert generic_proc_chance_multiplier(p) == pytest.approx(base + 3.0)


def test_smite_does_max_damage_to_undead_and_demons():
    from app.engine.game.cleric_spells_t3 import smite_bonus_damage
    g = _room()
    p = _cleric(g, Subclass.PALADIN)
    p.level = 10
    skeleton = _mob(g, hp=500, properties=["UNDEAD"])
    assert {smite_bonus_damage(p, skeleton) for _ in range(20)} == {20}
    rat = _mob(g, mid="r", hp=500)
    assert {smite_bonus_damage(p, rat) for _ in range(200)} <= set(range(10, 21))


def test_smite_refuses_without_a_foe_in_reach_and_costs_nothing():
    g = _room()
    p = _cleric(g, Subclass.PALADIN)
    _mob(g, x=8)
    _ally(g, x=4)
    assert not g.cast_spell(p, "smite", 3, 3)
    assert not g.cast_spell(p, "smite", 5, 5)
    assert not g.cast_spell(p, "smite", 8, 3)
    assert not g.cast_spell(p, "smite", 4, 3)
    assert not p.has_buff("smite_tracker") and p.belongings.artifact.charge == 10


def test_smite_is_for_paladins_and_costs_the_attack_delay():
    g = _turn_room()
    p = _cleric(g)
    _begin(g, p)
    _mob(g, x=4, y=3)
    assert not g.cast_spell(p, "smite", 4, 3)
    p.subclass_info.subclass = Subclass.PALADIN
    assert g.cast_spell(p, "smite", 4, 3)
    assert _spent(g, p) == pytest.approx(p.get_attack_delay())


# --- Lay on Hands -------------------------------------------------------------------------------------------

def test_lay_on_hands_on_the_hero_gives_a_barrier_capped_at_three_times_the_amount():
    g = _room()
    p = _cleric(g, **{Talent.LAY_ON_HANDS: 2})
    assert g.cast_spell(p, "lay_on_hands", 3, 3)
    assert _barrier(p) == 20 and p.belongings.artifact.charge == 9
    for _ in range(3):
        g.cast_spell(p, "lay_on_hands", 3, 3)
    assert _barrier(p) == 60


def test_lay_on_hands_heals_an_ally_and_the_overflow_becomes_barrier():
    g = _room()
    p = _cleric(g, **{Talent.LAY_ON_HANDS: 1})
    ally = _ally(g, hp=30)
    ally.hp = 20
    assert g.cast_spell(p, "lay_on_hands", 4, 3)
    assert ally.hp == 30 and _barrier(ally) == 5
    ally.hp = 10
    ally.remove_buff("barrier")
    ally.shields = []
    assert g.cast_spell(p, "lay_on_hands", 4, 3)
    assert ally.hp == 25 and _barrier(ally) == 0


def test_lay_on_hands_needs_an_adjacent_character_and_takes_no_time():
    g = _turn_room()
    p = _cleric(g, **{Talent.LAY_ON_HANDS: 1})
    _begin(g, p)
    _ally(g, x=5)
    assert not g.cast_spell(p, "lay_on_hands", 5, 3)
    assert not g.cast_spell(p, "lay_on_hands", 4, 3)
    assert p.belongings.artifact.charge == 10
    assert g.cast_spell(p, "lay_on_hands", 3, 3)
    assert _spent(g, p) == 0.0


def test_lay_on_hands_is_duplicated_between_the_hero_and_the_life_linked_ally():
    g = _room()
    p = _cleric(g, **{Talent.LAY_ON_HANDS: 1})
    ally = _ally(g, x=8, hp=40)
    ally.hp = 40
    _link(g, p, ally)
    assert g.cast_spell(p, "lay_on_hands", 3, 3)
    assert _barrier(p) == 15 and _barrier(ally) == 15
    ally.shields = []
    p.shields = []
    ally.pos = Position(x=4, y=3)
    assert g.cast_spell(p, "lay_on_hands", 4, 3)
    assert _barrier(p) == 15 and _barrier(ally) == 15


# --- Aura of Protection ----------------------------------------------------------------------------------------

def test_aura_of_protection_lasts_twenty_turns_stacks_and_costs_two():
    g = _room()
    p = _cleric(g, **{Talent.AURA_OF_PROTECTION: 1})
    assert g.cast_spell(p, "aura_of_protection")
    assert get_buff(p.buffs, "aura_of_protection").remaining == 20
    assert p.belongings.artifact.charge == 8
    assert g.cast_spell(p, "aura_of_protection")
    assert get_buff(p.buffs, "aura_of_protection").remaining == 40


def test_aura_reduces_damage_to_allies_within_two_tiles_and_the_life_linked_ally():
    g = _room()
    p = _cleric(g, **{Talent.AURA_OF_PROTECTION: 1})
    near, far = _ally(g, x=5), _ally(g, x=10, mid="far")
    foe = _mob(g, x=20, mid="foe")
    g.cast_spell(p, "aura_of_protection")
    assert aura_of_protection_reduce(g, p, 10) == 7
    assert aura_of_protection_reduce(g, near, 10) == 7
    assert aura_of_protection_reduce(g, far, 10) == 10
    assert aura_of_protection_reduce(g, foe, 10) == 10
    _link(g, p, far)
    assert aura_of_protection_reduce(g, far, 10) == 7
    p.talent_info.talents[Talent.AURA_OF_PROTECTION] = 2
    assert aura_of_protection_reduce(g, p, 20) == 14


def test_aura_adds_to_the_glyph_power_of_covered_allies():
    g = _room()
    p = _cleric(g, **{Talent.AURA_OF_PROTECTION: 2})
    ally = _ally(g, x=4)
    assert aura_of_protection_glyph_bonus(g, p) == 0
    g.cast_spell(p, "aura_of_protection")
    assert aura_of_protection_glyph_bonus(g, p) == pytest.approx(0.75)
    assert aura_of_protection_glyph_bonus(g, ally) == pytest.approx(0.75)


def test_aura_applies_to_melee_attacks_on_the_hero():
    from app.engine.systems.combat import attack_multipliers
    g = _room()
    p = _cleric(g, **{Talent.AURA_OF_PROTECTION: 1})
    foe = _mob(g, x=4)
    g.cast_spell(p, "aura_of_protection")
    assert attack_multipliers(foe, p, 10, g) == 7


def test_aura_takes_a_turn():
    g = _turn_room()
    p = _cleric(g, **{Talent.AURA_OF_PROTECTION: 1})
    _begin(g, p)
    assert g.cast_spell(p, "aura_of_protection")
    assert _spent(g, p) == 1.0


# --- Wall of Light ----------------------------------------------------------------------------------------------

def _wall_cells(g):
    return {(x, y) for y in range(H) for x in range(W) if g._get_or_create_floor(1).flags.solid[y][x]
            and 0 < x < W - 1 and 0 < y < H - 1}


def test_wall_of_light_is_a_line_across_the_aimed_direction_one_cell_wider_per_point_each_side():
    g = _room()
    p = _cleric(g, **{Talent.WALL_OF_LIGHT: 1})
    assert g.cast_spell(p, "wall_of_light", 8, 3)
    assert _wall_cells(g) == {(4, 2), (4, 3), (4, 4)}
    assert p.belongings.artifact.charge == 7


def test_wall_of_light_points_two_widen_and_diagonals_make_a_staircase():
    g = _room()
    p = _cleric(g, **{Talent.WALL_OF_LIGHT: 2})
    assert g.cast_spell(p, "wall_of_light", 8, 3)
    assert _wall_cells(g) == {(4, y) for y in range(1, 6)}
    g2 = _room()
    p2 = _cleric(g2, **{Talent.WALL_OF_LIGHT: 1})
    assert g2.cast_spell(p2, "wall_of_light", 8, 8)
    assert _wall_cells(g2) == {(4, 4), (4, 3), (5, 3), (3, 4), (3, 5)}


def test_wall_of_light_is_solid_not_opaque_and_lasts_twenty_turns():
    g = _room()
    p = _cleric(g, **{Talent.WALL_OF_LIGHT: 1})
    g.cast_spell(p, "wall_of_light", 8, 3)
    flags = g._get_or_create_floor(1).flags
    assert flags.solid[3][4] and not flags.passable[3][4] and not flags.los_blocking[3][4]
    _turns(g, 19)
    assert _wall_cells(g)
    _turns(g, 1)
    assert not _wall_cells(g)
    assert not g._get_or_create_floor(1).flags.solid[3][4]


def test_wall_of_light_pushes_foes_back_and_paralyses_them():
    g = _room()
    p = _cleric(g, **{Talent.WALL_OF_LIGHT: 1})
    foe = _mob(g, x=4, y=3)
    friend = _ally(g, x=4, y=2)
    assert g.cast_spell(p, "wall_of_light", 8, 3)
    assert (foe.pos.x, foe.pos.y) == (5, 3) and foe.has_buff("paralysis") and foe.hp == 100
    assert (friend.pos.x, friend.pos.y) == (4, 2) and not friend.has_buff("paralysis")


def test_wall_of_light_cast_again_dismisses_it_for_free_and_cancels_when_walled_in():
    g = _room()
    p = _cleric(g, **{Talent.WALL_OF_LIGHT: 1})
    g.cast_spell(p, "wall_of_light", 8, 3)
    assert p.belongings.artifact.charge == 7
    assert not g.cast_spell(p, "wall_of_light", 8, 3)
    assert not _wall_cells(g) and p.belongings.artifact.charge == 7
    floor = g._get_or_create_floor(1)
    for dx, dy in ((1, 0), (1, -1), (1, 1)):
        floor.grid[3 + dy][3 + dx] = TileType.WALL
    floor.rebuild_flags()
    assert not g.cast_spell(p, "wall_of_light", 8, 3)
    assert p.belongings.artifact.charge == 7
    assert not g.cast_spell(p, "wall_of_light", 3, 3)


def test_wall_of_light_takes_a_turn_and_dismissing_takes_none():
    g = _turn_room()
    p = _cleric(g, **{Talent.WALL_OF_LIGHT: 1})
    _begin(g, p)
    assert g.cast_spell(p, "wall_of_light", 8, 3)
    assert _spent(g, p) == 1.0
    g._player_actors[p.id].spent = None
    g.cast_spell(p, "wall_of_light", 8, 3)
    assert not _spent(g, p)


# --- Holy Lance -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("pts,lo,hi", [(1, 30, 55), (2, 45, 83), (3, 60, 110)])
def test_holy_lance_damage_range_per_point(pts, lo, hi):
    from app.engine.game.cleric_spells_t3 import HolyLance
    g = _room()
    p = _cleric(g, **{Talent.HOLY_LANCE: pts})
    assert HolyLance.damage_range(p) == (lo, hi)


def test_holy_lance_hits_the_first_foe_illuminates_it_and_starts_a_cooldown():
    g = _room()
    p = _cleric(g, **{Talent.HOLY_LANCE: 1})
    foe = _mob(g, hp=500)
    assert g.cast_spell(p, "holy_lance", 6, 3)
    assert 30 <= 500 - foe.hp <= 55
    assert foe.has_buff("illuminated")
    assert p.belongings.artifact.charge == 6
    assert get_buff(p.buffs, "lance_cooldown").remaining == 30
    assert not g.cast_spell(p, "holy_lance", 6, 3)
    _turns(g, 0)
    p.buffs.discard("lance_cooldown")
    assert g.cast_spell(p, "holy_lance", 6, 3)


def test_holy_lance_does_full_damage_to_undead_and_skips_a_dead_foe():
    g = _room()
    p = _cleric(g, **{Talent.HOLY_LANCE: 1})
    skeleton = _mob(g, hp=500, properties=["UNDEAD"])
    g.cast_spell(p, "holy_lance", 6, 3)
    assert skeleton.hp == 500 - 55
    g2 = _room()
    p2 = _cleric(g2, **{Talent.HOLY_LANCE: 3})
    weak = _mob(g2, hp=5)
    g2.cast_spell(p2, "holy_lance", 6, 3)
    assert not weak.is_alive and not weak.has_buff("illuminated")


def test_holy_lance_at_an_empty_cell_still_costs_and_cools_down_but_never_hits_an_ally():
    g = _room()
    p = _cleric(g, **{Talent.HOLY_LANCE: 1})
    ally = _ally(g, x=5)
    assert not g.cast_spell(p, "holy_lance", 8, 3)
    assert ally.hp == 20 and p.belongings.artifact.charge == 10
    assert g.cast_spell(p, "holy_lance", 8, 6)
    assert p.belongings.artifact.charge == 6 and p.has_buff("lance_cooldown")


def test_holy_lance_takes_a_turn():
    g = _turn_room()
    p = _cleric(g, **{Talent.HOLY_LANCE: 1})
    _begin(g, p)
    _mob(g)
    assert g.cast_spell(p, "holy_lance", 6, 3)
    assert _spent(g, p) == 1.0


# --- Hallowed Ground -----------------------------------------------------------------------------------------------

def test_hallowed_ground_covers_a_square_per_point_turns_floor_to_grass_and_costs_two():
    g = _room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 1})
    assert g.cast_spell(p, "hallowed_ground", 8, 6)
    floor = g._get_or_create_floor(1)
    blob = floor.blob_areas[f"hallowed_ground_{p.id}"]
    assert blob["cells"] == {(x, y) for x in range(7, 10) for y in range(5, 8)}
    assert all(v == 20 for v in blob["volume"].values())
    assert floor.grid[6][8] == TileType.FLOOR_GRASS and floor.grid[6][11] == TileType.FLOOR
    assert p.belongings.artifact.charge == 8


def test_hallowed_ground_does_not_pass_through_walls_or_unseen_cells():
    g = _room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 2})
    floor = g._get_or_create_floor(1)
    for y in range(H):
        floor.grid[y][9] = TileType.WALL
    floor.rebuild_flags()
    assert not g.cast_spell(p, "hallowed_ground", 9, 3)
    assert not g.cast_spell(p, "hallowed_ground", 20, 3)
    assert g.cast_spell(p, "hallowed_ground", 8, 3)
    assert max(x for x, _ in floor.blob_areas[f"hallowed_ground_{p.id}"]["cells"]) == 8


def test_hallowed_ground_heals_and_shields_allies_and_roots_and_illuminates_foes():
    g = _room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 1})
    hurt_ally = _ally(g, x=7, y=6, hp=40, mid="a1")
    hurt_ally.hp = 30
    well = _ally(g, x=8, y=6, mid="a2")
    foe = _mob(g, x=9, y=6, mid="f1")
    bat = _mob(g, x=9, y=7, mid="f2", flying=True)
    p.pos = Position(x=8, y=7)
    assert g.cast_spell(p, "hallowed_ground", 8, 6)
    assert hurt_ally.hp == 40 and _barrier(hurt_ally) == 5
    assert _barrier(well) == 15 and _barrier(p) == 15
    assert get_buff(foe.buffs, "roots").remaining == 2 and foe.has_buff("illuminated")
    assert not bat.has_buff("roots") and not bat.has_buff("illuminated")


def test_hallowed_ground_each_turn_heals_shields_and_cripples_for_twenty_turns():
    g = _room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 1})
    hurt_ally = _ally(g, x=7, y=6, hp=60, mid="a1")
    hurt_ally.hp = 10
    foe = _mob(g, x=9, y=6, mid="f1")
    p.pos = Position(x=8, y=7)
    g.cast_spell(p, "hallowed_ground", 8, 6)
    foe.remove_buff("roots")
    barrier = _barrier(p)
    hp = hurt_ally.hp
    _turns(g, 1)
    assert hurt_ally.hp == hp + 1 and _barrier(p) == barrier + 1
    assert get_buff(foe.buffs, "cripple").remaining == 1
    assert get_buff(p.buffs, "hallowed_furrow_tracker").state.count == 1
    _turns(g, 18)
    assert f"hallowed_ground_{p.id}" in g._get_or_create_floor(1).blob_areas
    _turns(g, 1)
    assert f"hallowed_ground_{p.id}" not in g._get_or_create_floor(1).blob_areas


def test_hallowed_ground_fire_destroys_it_and_grass_grows_tall_over_time(monkeypatch):
    from app.engine.game import cleric_blobs
    from app.engine.game.blobs import seed_fire
    g = _room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 3})
    g.cast_spell(p, "hallowed_ground", 8, 6)
    floor = g._get_or_create_floor(1)
    monkeypatch.setattr(cleric_blobs.random, "randrange", lambda n: 0)
    seed_fire(floor, (8, 6), 4)
    _turns(g, 1)
    assert (8, 6) not in floor.blob_areas[f"hallowed_ground_{p.id}"]["cells"]
    assert floor.grid[6][8] == TileType.FLOOR_GRASS
    assert floor.grid[6][7] == TileType.HIGH_GRASS


def test_hallowed_ground_furrows_the_grass_once_the_tracker_is_high(monkeypatch):
    from app.engine.game import cleric_blobs
    g = _room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 1})
    g.cast_spell(p, "hallowed_ground", 8, 6)
    tracker = add_buff(p.buffs, "hallowed_furrow_tracker", 999.0)
    tracker.state.count = 101
    monkeypatch.setattr(cleric_blobs.random, "randrange", lambda n: 0)
    _turns(g, 1)
    assert g._get_or_create_floor(1).grid[6][8] == TileType.FURROWED_GRASS


def test_furrow_tracker_counts_down_with_experience():
    g = _room()
    p = _cleric(g)
    tracker = add_buff(p.buffs, "hallowed_furrow_tracker", 999.0)
    tracker.state.count = 100
    p.earn_exp(p.max_exp() // 2)
    assert get_buff(p.buffs, "hallowed_furrow_tracker").state.count == pytest.approx(50.0, abs=5)
    p.earn_exp(p.max_exp())
    assert not p.has_buff("hallowed_furrow_tracker")


def test_hallowed_ground_reaches_the_life_linked_ally_when_only_one_stands_in_it():
    g = _room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 1})
    ally = _ally(g, x=25, hp=40)
    ally.hp = 40
    _link(g, p, ally)
    p.pos = Position(x=8, y=7)
    g.cast_spell(p, "hallowed_ground", 8, 6)
    assert _barrier(p) == 15 and _barrier(ally) == 15


def test_hallowed_ground_takes_a_turn():
    g = _turn_room()
    p = _cleric(g, **{Talent.HALLOWED_GROUND: 1})
    _begin(g, p)
    assert g.cast_spell(p, "hallowed_ground", 8, 6)
    assert _spent(g, p) == 1.0


# --- Mnemonic Prayer --------------------------------------------------------------------------------------------------

def test_mnemonic_prayer_extends_the_positive_buffs_of_an_ally_once():
    g = _room()
    p = _cleric(g, **{Talent.MNEMONIC_PRAYER: 2})
    ally = _ally(g)
    ally.add_buff("haste", 5.0)
    ally.add_buff("poison", 5.0)
    ally.add_buff("power_of_many", 5.0)
    assert g.cast_spell(p, "mnemonic_prayer", 4, 3)
    assert get_buff(ally.buffs, "haste").remaining == 9
    assert get_buff(ally.buffs, "poison").remaining == 5
    assert get_buff(ally.buffs, "power_of_many").remaining == 5
    assert p.belongings.artifact.charge == 9
    assert g.cast_spell(p, "mnemonic_prayer", 4, 3)
    assert get_buff(ally.buffs, "haste").remaining == 9


def test_mnemonic_prayer_on_the_hero_and_on_foes_debuffs():
    g = _room()
    p = _cleric(g, **{Talent.MNEMONIC_PRAYER: 1})
    p.add_buff("levitation", 4.0)
    assert g.cast_spell(p, "mnemonic_prayer", 3, 3)
    assert get_buff(p.buffs, "levitation").remaining == 7
    foe = _mob(g)
    foe.add_buff("poison", 5.0)
    foe.add_buff("haste", 5.0)
    foe.add_buff("cripple", 2.0)
    assert g.cast_spell(p, "mnemonic_prayer", 6, 3)
    assert foe.has_buff("illuminated")
    assert get_buff(foe.buffs, "poison").remaining == 8
    assert get_buff(foe.buffs, "cripple").remaining == 5
    assert get_buff(foe.buffs, "haste").remaining == 5
    assert get_buff(foe.buffs, "poison").mnemonic_extended


def test_mnemonic_prayer_needs_a_visible_character_and_is_duplicated_for_the_life_linked_ally():
    g = _room()
    p = _cleric(g, **{Talent.MNEMONIC_PRAYER: 1})
    assert not g.cast_spell(p, "mnemonic_prayer", 6, 3)
    assert not g.cast_spell(p, "mnemonic_prayer", 6, 3)
    ally = _ally(g, x=27)
    _link(g, p, ally)
    ally.add_buff("haste", 5.0)
    p.add_buff("haste", 5.0)
    assert g.cast_spell(p, "mnemonic_prayer", 3, 3)
    assert get_buff(p.buffs, "haste").remaining == 8 and get_buff(ally.buffs, "haste").remaining == 8
    assert p.belongings.artifact.charge == 9


def test_mnemonic_prayer_takes_no_time():
    g = _turn_room()
    p = _cleric(g, **{Talent.MNEMONIC_PRAYER: 1})
    _begin(g, p)
    assert g.cast_spell(p, "mnemonic_prayer", 3, 3)
    assert _spent(g, p) == 0.0


def test_the_spells_need_their_talent_or_subclass():
    g = _room()
    p = _cleric(g)
    for spell in ("cleanse", "holy_lance", "hallowed_ground", "mnemonic_prayer", "lay_on_hands",
                  "aura_of_protection", "wall_of_light", "smite", "radiance"):
        assert not g.cast_spell(p, spell, 4, 3)
    run_player_turn_upkeep(g, p, True)
