"""SPD fidelity fixes for wands, Vulnerable and mob bolts: a zap always hits and
skips armor (Wand.onZap -> Char.damage), Blast Wave damages its centre once,
Frost ignores a frozen target, an unknown wand shows `?` charges, Vulnerable
multiplies attacks after armor, and Warlock/Shaman bolts skip armor."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.buffs import add_buff
from app.engine.entities.player import Mob as MobEntity, Player
from app.engine.entities.wands import (
    WandOfBlastWave, WandOfFrost, WandOfLightning, WandOfMagicMissile,
)
from app.engine.manager import GameInstance
from app.engine.systems.combat import resolve_melee_attack
from app.engine.turn.instance import TurnBasedGameInstance

ROOMS = [GameInstance, TurnBasedGameInstance]


def _arena(cls):
    g = cls("wand-fixes")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(14)] for _ in range(14)]
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = g.add_player("p1", "Hero", "warrior")
    hero.pos = Position(x=2, y=5)
    hero.floor_id = 1
    return g, floor, hero


def _mob(floor, mid="m", x=5, y=5, hp=1000, dr=0, evasion=0):
    mob = MobEntity(id=mid, name="Dummy", pos=Position(x=x, y=y), hp=hp, max_hp=hp,
                    attack=2, defense=0, defense_skill=evasion, damage_min=1, damage_max=1,
                    dr_min=dr, dr_max=dr)
    mob.floor_id = 1
    mob.ai_state = "hunting"
    floor.mobs[mob.id] = mob
    return mob


def _give(hero, wand):
    hero.add_to_inventory(wand)
    wand.charges = wand.max_charges = 10
    return wand


def _zap(g, hero, wand, tx=5, ty=5):
    hero.last_attack_time = 0.0
    return g.perform_ranged_attack(hero.id, wand.id, tx, ty)


@pytest.mark.parametrize("cls", ROOMS)
def test_zap_never_misses_and_ignores_armor(cls):
    g, floor, hero = _arena(cls)
    mob = _mob(floor, dr=500, evasion=100000)
    wand = _give(hero, WandOfMagicMissile(id="w1"))
    for _ in range(8):
        before = mob.hp
        _zap(g, hero, wand)
        assert 2 <= before - mob.hp <= 8


@pytest.mark.parametrize("cls", ROOMS)
def test_staff_zap_ignores_armor(cls):
    g, floor, hero = _arena(cls)
    mob = _mob(floor, dr=500, evasion=100000)
    mage = g.add_player("p2", "Mage", "mage")
    mage.pos = Position(x=2, y=6)
    mage.floor_id = 1
    mage.last_attack_time = 0.0
    g.perform_ranged_attack(mage.id, mage.belongings.weapon.id, 5, 5)
    assert mob.hp < 1000


def test_zap_damage_goes_through_magic_resistance(monkeypatch):
    g, floor, hero = _arena(GameInstance)
    _mob(floor)
    calls = []
    original = MobEntity.take_magic_damage
    monkeypatch.setattr(MobEntity, "take_magic_damage",
                        lambda self, amount: calls.append(amount) or original(self, amount))
    _zap(g, hero, _give(hero, WandOfMagicMissile(id="w1")))
    assert len(calls) == 1


@pytest.mark.parametrize("cls", ROOMS)
def test_lightning_chain_ignores_armor(cls):
    g, floor, hero = _arena(cls)
    _mob(floor, "a", 5, 5)
    side = _mob(floor, "b", 6, 5, hp=1000, dr=500)
    _zap(g, hero, _give(hero, WandOfLightning(id="w1")))
    assert side.hp < 1000


@pytest.mark.parametrize("cls", ROOMS)
def test_blast_wave_damages_the_centre_target_once(cls, monkeypatch):
    g, floor, hero = _arena(cls)
    mob = _mob(floor, "c", 5, 5)
    near = _mob(floor, "n", 5, 6)
    monkeypatch.setattr(WandOfBlastWave, "damage_roll", lambda self, lvl: 5)
    monkeypatch.setattr(WandOfBlastWave, "damage_roll_buffed", lambda self, lvl_bonus=0: 5)
    _zap(g, hero, _give(hero, WandOfBlastWave(id="w1")))
    assert mob.hp == 995
    assert near.hp == 995


@pytest.mark.parametrize("cls", ROOMS)
def test_frost_does_nothing_to_a_frozen_target(cls):
    g, floor, hero = _arena(cls)
    mob = _mob(floor)
    add_buff(mob.buffs, "frost", duration=10.0, level=1)
    wand = _give(hero, WandOfFrost(id="w1"))
    _zap(g, hero, wand)
    assert mob.hp == 1000
    assert not mob.has_buff("chill")
    assert wand.charges == 9


@pytest.mark.parametrize("cls", ROOMS)
def test_frost_still_hurts_and_chills_an_unfrozen_target(cls):
    g, floor, hero = _arena(cls)
    mob = _mob(floor)
    _zap(g, hero, _give(hero, WandOfFrost(id="w1")))
    assert mob.hp < 1000
    assert mob.has_buff("chill")


def test_frost_frozen_target_gets_no_wand_proc(monkeypatch):
    from app.engine.game.movement import ranged
    g, floor, hero = _arena(GameInstance)
    mob = _mob(floor)
    add_buff(mob.buffs, "frost", duration=10.0, level=1)
    procs = []
    monkeypatch.setattr(ranged, "wand_proc", lambda *a, **k: procs.append(a))
    _zap(g, hero, _give(hero, WandOfFrost(id="w1")))
    assert procs == []


def test_unknown_wand_charges_show_a_question_mark():
    wand = WandOfMagicMissile(id="w", charges=3, max_charges=3, level_known=True)
    assert wand.status() == "?/3"
    assert "?" in wand.description()
    assert not wand.is_identified() or wand.cur_charge_known


def test_wand_status_is_empty_while_its_level_is_unknown():
    assert WandOfMagicMissile(id="w").status() is None


def test_identify_makes_charges_known():
    wand = WandOfMagicMissile(id="w", charges=2, max_charges=3)
    wand.identify()
    assert wand.cur_charge_known
    assert wand.status() == "2/3"
    assert wand.is_identified()


def test_wand_with_known_level_but_unknown_charges_is_not_identified():
    wand = WandOfMagicMissile(id="w", level_known=True, cursed_known=True)
    assert not wand.is_identified()


def test_imbuing_a_wand_makes_its_charges_known():
    g, floor, hero = _arena(GameInstance)
    mage = g.add_player("p2", "Mage", "mage")
    wand = WandOfFrost(id="wf")
    assert not wand.cur_charge_known
    mage.belongings.weapon.imbue_wand(wand, mage)
    assert wand.cur_charge_known


def test_mage_starting_staff_charges_are_known():
    g, floor, hero = _arena(GameInstance)
    mage = g.add_player("p2", "Mage", "mage")
    assert mage.belongings.weapon.imbued_wand.cur_charge_known
    staff = mage.belongings.weapon
    assert staff.status() == f"{staff.imbued_wand.charges}/{staff.imbued_wand.max_charges}"


def test_unknown_charge_flag_is_serialized_with_the_inventory():
    g, floor, hero = _arena(GameInstance)
    hero.add_to_inventory(WandOfMagicMissile(id="w9", level_known=True))
    data = g._serialize_player(hero)
    wand = next(i for i in data["belongings"]["backpack"]["items"] if i["id"] == "w9")
    assert wand["cur_charge_known"] is False


def test_transmutation_keeps_the_charge_knowledge():
    from app.engine.entities.scroll_actions import _carry_over_enchantment
    old = WandOfMagicMissile(id="a", charges=2)
    old.cur_charge_known = True
    new = WandOfFrost(id="b")
    _carry_over_enchantment(old, new)
    assert new.cur_charge_known


def _melee_hero_hits(hero, mob):
    hero.belongings.weapon = None
    return resolve_melee_attack(hero, mob, {}, mob.pos.x, mob.pos.y, guaranteed_hit=True,
                                add_event=lambda *a, **k: None)


def test_vulnerable_multiplies_an_attack_after_armor(monkeypatch):
    g, floor, hero = _arena(GameInstance)
    monkeypatch.setattr(Player, "get_damage_min", lambda self: 10)
    monkeypatch.setattr(Player, "get_damage_max", lambda self: 10)
    plain = _mob(floor, "p", 5, 5, dr=4)
    marked = _mob(floor, "v", 5, 6, dr=4)
    add_buff(marked.buffs, "vulnerable", duration=10.0, level=1)
    assert _melee_hero_hits(hero, plain)["damage"] == 6
    assert _melee_hero_hits(hero, marked)["damage"] == int(6 * 1.33)


def test_vulnerable_hero_takes_more_from_a_mob_attack(monkeypatch):
    g, floor, hero = _arena(GameInstance)
    hero.belongings.armor = None
    mob = _mob(floor, "a", 3, 5)
    mob.damage_min = mob.damage_max = 10
    base = resolve_melee_attack(mob, hero, {}, hero.pos.x, hero.pos.y, guaranteed_hit=True,
                                add_event=lambda *a, **k: None)["damage"]
    add_buff(hero.buffs, "vulnerable", duration=10.0, level=1)
    hurt = resolve_melee_attack(mob, hero, {}, hero.pos.x, hero.pos.y, guaranteed_hit=True,
                                add_event=lambda *a, **k: None)["damage"]
    assert base == 10
    assert hurt == 13


def test_vulnerable_does_not_boost_a_wand_zap(monkeypatch):
    g, floor, hero = _arena(GameInstance)
    mob = _mob(floor)
    add_buff(mob.buffs, "vulnerable", duration=10.0, level=1)
    monkeypatch.setattr(WandOfMagicMissile, "damage_roll_buffed", lambda self, lvl_bonus=0: 8)
    _zap(g, hero, _give(hero, WandOfMagicMissile(id="w1")))
    assert mob.hp == 992


def _bolt_target(monkeypatch):
    g, floor, hero = _arena(GameInstance)
    hero.hp = hero.max_hp = 500
    monkeypatch.setattr(Player, "dr_roll", lambda self: 1000)
    monkeypatch.setattr(random, "randint", lambda lo, hi: hi)
    return g, floor, hero


def test_warlock_bolt_ignores_armor(monkeypatch):
    from app.engine.entities.mobs import Warlock
    from app.engine.game import ai_warlock
    g, floor, hero = _bolt_target(monkeypatch)
    warlock = Warlock(id="wl", pos=Position(x=5, y=5))
    floor.mobs[warlock.id] = warlock
    monkeypatch.setattr(ai_warlock, "ranged_accuracy_roll", lambda *a, **k: True)
    monkeypatch.setattr(ai_warlock, "normal_int_range", lambda lo, hi: hi)
    ai_warlock._warlock_zap(g, warlock, hero, floor, 1)
    assert hero.hp == 500 - round(warlock.damage_max * warlock.asc_mod)


def test_shaman_bolt_ignores_armor(monkeypatch):
    from app.engine.entities.mobs import RedShaman
    from app.engine.game import ai_shaman
    g, floor, hero = _bolt_target(monkeypatch)
    shaman = RedShaman(id="sh", pos=Position(x=5, y=5))
    floor.mobs[shaman.id] = shaman
    monkeypatch.setattr(ai_shaman, "ranged_accuracy_roll", lambda *a, **k: True)
    monkeypatch.setattr(ai_shaman, "normal_int_range", lambda lo, hi: hi)
    ai_shaman._shaman_zap(g, shaman, hero, floor, 1)
    assert hero.hp == 500 - round(15 * shaman.asc_mod)
