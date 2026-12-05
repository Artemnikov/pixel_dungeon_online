# Copyright (C) 2026 ArtemNikov
"""Thrown weapons and bows against SPD, in real-time and turn rooms.

Java references: items/Item.java (throwPos), items/weapon/missiles/MissileWeapon.java,
items/weapon/missiles/ThrowingKnife.java, items/weapon/SpiritBow.java,
items/weapon/Weapon.java (proc), items/weapon/enchantments/Projecting.java,
actors/hero/HeroClass.java (initRogue)."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import get_buff
from app.engine.entities.items.consumables import Stone
from app.engine.entities.items.equip import MissileWeapon, SpiritBow, ThrowingKnife
from app.engine.entities.mobs import Rat
from app.engine.entities.subclasses import Subclass
from app.engine.entities.weapons import weapon_enchants
from app.engine.game.buff_types.huntress import SNIPERS_MARK
from app.engine.manager import GameInstance
from app.engine.systems.combat import _roll_damage
from app.engine.turn.instance import TurnBasedGameInstance

SIZE = 24


def _room(cls=GameInstance):
    g = cls("thrown-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _hero(g, cls="warrior", x=2, y=5):
    p = g.add_player("h", "Hero", cls)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.attack_skill = 1000
    return p


def _mob(g, floor, x, y=5, mid="m1", hp=500):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON, ai_state="hunting")
    mob.enemy_seen["h"] = True
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _throw(g, p, item, x, y=5):
    p.last_attack_time = 0.0
    return g.perform_ranged_attack(p.id, item.id, x, y)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def either(request):
    g, floor = _room(request.param)
    return g, floor, _hero(g)


def _wall_between(floor, x, y=5):
    floor.grid[y][x] = TileType.WALL
    floor.rebuild_flags()


# --- throwing range ----------------------------------------------------------

def test_a_thrown_weapon_flies_to_any_distance(either):
    g, floor, p = either
    spikes = MissileWeapon(name="Throwing Spikes", tier=1, quantity=2)
    p.add_to_inventory(spikes)
    mob = _mob(g, floor, x=18)
    hp = mob.hp
    assert _throw(g, p, spikes, 18) is not None
    assert mob.hp < hp


def test_a_thrown_stone_is_not_limited_to_five_cells(either):
    g, floor, p = either
    stone = Stone(id="stone", quantity=2)
    p.belongings.backpack.items[:] = [i for i in p.belongings.backpack.items if not isinstance(i, Stone)]
    p.add_to_inventory(stone)
    mob = _mob(g, floor, x=17)
    hp = mob.hp
    assert _throw(g, p, stone, 17) is not None
    assert mob.hp < hp


def test_a_thrown_weapon_hits_the_first_character_on_its_line(either):
    g, floor, p = either
    spikes = MissileWeapon(name="Throwing Spikes", tier=1, quantity=2)
    p.add_to_inventory(spikes)
    near = _mob(g, floor, x=6, mid="near")
    far = _mob(g, floor, x=12, mid="far")
    _throw(g, p, spikes, 12)
    assert near.hp < near.max_hp
    assert far.hp == far.max_hp


def test_a_thrown_weapon_stops_at_a_wall(either):
    g, floor, p = either
    spikes = MissileWeapon(name="Throwing Spikes", tier=1, quantity=2)
    p.add_to_inventory(spikes)
    _wall_between(floor, 6)
    mob = _mob(g, floor, x=9)
    _throw(g, p, spikes, 9)
    assert mob.hp == mob.max_hp
    landed = [i for i in floor.items.values() if isinstance(i, MissileWeapon)]
    assert landed and landed[0].pos.x == 5


# --- Throwing Knife ----------------------------------------------------------

def test_the_rogue_starts_with_three_identified_throwing_knives(either):
    g, floor, _ = either
    p = _hero(g, "rogue")
    knives = [i for i in p.belongings.backpack.items if isinstance(i, ThrowingKnife)]
    assert len(knives) == 1
    knife = knives[0]
    assert isinstance(knife, MissileWeapon)
    assert (knife.quantity, knife.tier, knife.level_known, knife.cursed_known) == (3, 1, True, True)
    assert knife.base_uses() == 5.0


def test_throwing_knife_damage_range_follows_spd():
    knife = ThrowingKnife()
    assert (knife.dmg_min(0), knife.dmg_max(0)) == (2, 6)
    assert (knife.dmg_min(2), knife.dmg_max(2)) == (4, 10)
    assert knife.str_req() == 9


def test_a_thrown_knife_rolls_its_own_damage_not_the_wielded_weapons(either):
    g, floor, p = either
    knife = ThrowingKnife(quantity=40)
    p.add_to_inventory(knife)
    p.strength = 9
    seen = set()
    for i in range(40):
        floor.mobs.clear()
        mob = _mob(g, floor, x=8, mid=f"m{i}")
        _throw(g, p, knife, 8)
        seen.add(mob.max_hp - mob.hp)
    assert seen <= set(range(2, 7)) and len(seen) > 2


def test_a_surprised_target_takes_the_top_quarter_of_the_knife_range(either):
    g, floor, p = either
    knife = ThrowingKnife()
    rolls = {_roll_damage(p, {"surprise": True}, item=knife) for _ in range(60)}
    assert min(rolls) >= 5


def test_throwing_knives_wear_out_by_hits_and_mark_for_the_sniper(either):
    g, floor, _ = either
    p = _hero(g, "rogue")
    p.subclass_info.subclass = Subclass.SNIPER
    knife = next(i for i in p.belongings.backpack.items if isinstance(i, ThrowingKnife))
    _mob(g, floor, x=8)
    _throw(g, p, knife, 8)
    assert get_buff(p.buffs, SNIPERS_MARK) is not None
    assert knife.quantity == 2


def test_a_thrown_knife_counts_toward_identifying_itself(either):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3, level=1)
    p.add_to_inventory(knife)
    _mob(g, floor, x=8)
    _throw(g, p, knife, 8)
    assert knife.cursed_known


# --- own enchantment procs ---------------------------------------------------

@pytest.fixture
def proc_spy(monkeypatch):
    calls = []

    def spy(attacker, defender, weapon, *args, **kwargs):
        calls.append(weapon)

    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "blazing", spy)
    return calls


def test_an_enchanted_thrown_weapon_procs_its_own_enchantment(either, proc_spy):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3, enchantment="blazing")
    p.add_to_inventory(knife)
    _mob(g, floor, x=8)
    _throw(g, p, knife, 8)
    assert len(proc_spy) == 1 and isinstance(proc_spy[0], ThrowingKnife)


def test_an_unenchanted_thrown_weapon_procs_nothing(either, proc_spy):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3)
    p.add_to_inventory(knife)
    _mob(g, floor, x=8)
    _throw(g, p, knife, 8)
    assert proc_spy == []


def test_the_spirit_bow_procs_its_own_enchantment(either, proc_spy):
    g, floor, _ = either
    g.players.pop("h")
    p = _hero(g, "huntress")
    bow = next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))
    bow.enchantment = "blazing"
    _mob(g, floor, x=8)
    _throw(g, p, bow, 8)
    assert proc_spy == [bow]


def test_a_missed_throw_procs_nothing(either, proc_spy):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3, enchantment="blazing")
    p.add_to_inventory(knife)
    p.attack_skill = 0
    mob = _mob(g, floor, x=8)
    mob.defense_skill = 10 ** 6
    _throw(g, p, knife, 8)
    assert proc_spy == []


def test_a_kinetic_throw_conserves_the_overkill(either):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3, enchantment="kinetic")
    p.add_to_inventory(knife)
    _mob(g, floor, x=8, hp=1)
    _throw(g, p, knife, 8)
    assert p.conserved_damage > 0


def test_a_plain_throw_conserves_no_overkill(either):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3)
    p.add_to_inventory(knife)
    _mob(g, floor, x=8, hp=1)
    _throw(g, p, knife, 8)
    assert p.conserved_damage == 0


# --- Projecting --------------------------------------------------------------

def test_projecting_throws_past_a_wall_up_to_four_cells(either):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3, enchantment="projecting")
    p.add_to_inventory(knife)
    _wall_between(floor, 4)
    mob = _mob(g, floor, x=6)
    _throw(g, p, knife, 6)
    assert mob.hp < mob.max_hp


def test_projecting_does_not_reach_past_four_cells(either):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3, enchantment="projecting")
    p.add_to_inventory(knife)
    _wall_between(floor, 4)
    mob = _mob(g, floor, x=8)
    _throw(g, p, knife, 8)
    assert mob.hp == mob.max_hp


def test_a_plain_knife_cannot_throw_past_a_wall(either):
    g, floor, p = either
    knife = ThrowingKnife(quantity=3)
    p.add_to_inventory(knife)
    _wall_between(floor, 4)
    mob = _mob(g, floor, x=6)
    _throw(g, p, knife, 6)
    assert mob.hp == mob.max_hp


def test_the_spirit_bow_with_projecting_shoots_past_a_wall(either):
    g, floor, _ = either
    g.players.pop("h")
    p = _hero(g, "huntress")
    bow = next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))
    bow.enchantment = "projecting"
    assert bow.get_reach() == bow.range
    _wall_between(floor, 4)
    mob = _mob(g, floor, x=6)
    _throw(g, p, bow, 6)
    assert mob.hp < mob.max_hp


def test_shared_enchantment_lends_the_bows_projecting_to_a_throw(either, monkeypatch):
    g, floor, _ = either
    g.players.pop("h")
    p = _hero(g, "huntress")
    bow = next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))
    bow.enchantment = "projecting"
    p.talent_info.talents["shared_enchantment"] = 3
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    knife = ThrowingKnife(quantity=3)
    p.add_to_inventory(knife)
    _wall_between(floor, 4)
    mob = _mob(g, floor, x=6)
    _throw(g, p, knife, 6)
    assert mob.hp < mob.max_hp


def test_a_spirit_bow_shot_rolls_the_bows_range_not_the_wielded_gloves(either):
    g, floor, _ = either
    g.players.pop("h")
    p = _hero(g, "huntress")
    bow = next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))
    rolls = {_roll_damage(p, {}, item=bow) for _ in range(120)}
    assert (bow.dmg_min(p.level), bow.dmg_max(p.level)) == (1, 6)
    assert rolls == set(range(1, 7))
