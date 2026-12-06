"""RockArmor (Hero.defenseProc), Earthroot.Armor.absorb and the Chalice of Blood prick roll."""

import pytest

from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import add_buff, get_buff
from app.engine.entities.items.artifacts import ChaliceOfBlood
from app.engine.entities.mobs import Rat
from app.engine.game.rock_armor import add_rock_armor
from app.engine.manager import GameInstance
from app.engine.systems.combat import _apply_earthroot_armor, defense_proc_stage
from app.engine.turn.instance import TurnBasedGameInstance
import app.engine.entities.artifact_actions as aa


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def duel(request):
    g = request.param("rock")
    hero = g.add_player("h", "Hero", "warrior")
    hero.max_hp = hero.hp = 100
    floor = g._get_or_create_floor(hero.floor_id)
    rat = Rat(id="rat", pos=Position(x=hero.pos.x + 1, y=hero.pos.y), faction=Faction.DUNGEON)
    floor.mobs[rat.id] = rat
    return g, floor, hero, rat


def _attack(g, floor, hero, rat, dmg):
    return defense_proc_stage(hero, rat, dmg, floor.mobs, hero.pos.x, hero.pos.y, floor=floor, game=g)


def test_rock_armor_absorbs_half_of_an_attack_and_spends(duel):
    g, floor, hero, rat = duel
    add_rock_armor(hero, 0, 6)
    assert _attack(g, floor, hero, rat, 10) == 5
    assert get_buff(hero.buffs, "rock_armor").level == 1


def test_rock_armor_detaches_when_the_attack_outweighs_it(duel):
    g, floor, hero, rat = duel
    add_rock_armor(hero, 0, 3)
    assert _attack(g, floor, hero, rat, 10) == 7
    assert get_buff(hero.buffs, "rock_armor") is None


def test_rock_armor_does_not_touch_damage_that_is_not_an_attack(duel):
    g, floor, hero, rat = duel
    add_rock_armor(hero, 0, 16)
    hero.dr_min = hero.dr_max = 0
    assert hero.take_damage(10) == 10
    assert get_buff(hero.buffs, "rock_armor").level == 16


def test_rock_armor_applies_before_dr(duel, monkeypatch):
    g, floor, hero, rat = duel
    add_rock_armor(hero, 0, 50)
    after_proc = _attack(g, floor, hero, rat, 10)
    assert after_proc == 5
    monkeypatch.setattr(type(hero), "dr_roll", lambda self: 2)
    assert max(0, after_proc - hero.dr_roll()) == 3


def test_a_mob_is_not_given_rock_armors_absorb(duel):
    g, floor, hero, rat = duel
    add_rock_armor(rat, 0, 50)
    assert defense_proc_stage(rat, hero, 10, floor.mobs, rat.pos.x, rat.pos.y, floor=floor, game=g) == 10


def test_earthroot_blocks_the_full_hit_cap_then_detaches_when_spent():
    hero = GameInstance("er").add_player("h", "Hero", "warrior")
    add_buff(hero.buffs, "earthroot_armor", duration=100.0, level=1, source_id=f"{hero.pos.x},{hero.pos.y}")
    assert _apply_earthroot_armor(hero, 10, depth=1) == 7
    assert get_buff(hero.buffs, "earthroot_armor") is None


def test_earthroot_block_is_limited_by_the_hit_when_it_is_small():
    hero = GameInstance("er").add_player("h", "Hero", "warrior")
    add_buff(hero.buffs, "earthroot_armor", duration=100.0, level=20, source_id=f"{hero.pos.x},{hero.pos.y}")
    assert _apply_earthroot_armor(hero, 2, depth=1) == 0
    assert get_buff(hero.buffs, "earthroot_armor").level == 18


def test_chalice_prick_rolls_a_normal_int_range(monkeypatch):
    seen = []
    monkeypatch.setattr(aa, "normal_int_range", lambda lo, hi: seen.append((lo, hi)) or lo)
    assert aa._roll_prick_damage(2) == aa._min_prick_dmg(2)
    assert seen == [(aa._min_prick_dmg(2), aa._max_prick_dmg(2))]


def test_chalice_prick_hurts_once_with_rock_armor_not_twice(monkeypatch):
    g = GameInstance("pk")
    hero = g.add_player("h", "Hero", "warrior")
    hero.max_hp = hero.hp = 100
    monkeypatch.setattr(aa, "_roll_prick_damage", lambda level: 10)
    monkeypatch.setattr(type(hero), "dr_roll", lambda self: 0)
    add_rock_armor(hero, 0, 100)
    aa.action_prick(g, hero, ChaliceOfBlood(id="c"))
    assert hero.hp == 95
    assert get_buff(hero.buffs, "rock_armor").level == 11
