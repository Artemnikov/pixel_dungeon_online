"""Degrade lowers the level of every item the hero carries, as `Item.buffedLvl` does,
in real-time and turn rooms.

Java references: actors/buffs/Degrade.java (reduceLevel), items/Item.java (buffedLvl),
items/weapon/melee/MeleeWeapon.java (buffedLvl, Twin Upgrades), items/armor/Armor.java (DRMax/DRMin),
items/rings/Ring.java (buffedLvl, getBuffedBonus), items/weapon/missiles/MissileWeapon.java (buffedLvl),
items/artifacts/Artifact.java (buffedLvl is the true level)."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities import degrade
from app.engine.entities.buff_type import buff_type
from app.engine.entities.base import Position
from app.engine.entities.items.equip import LeatherArmor, MeleeWeapon, ThrowingKnife, make_named_melee_weapon
from app.engine.entities.rings import RingOfAccuracy, ring_bonus, ring_buffed_bonus
from app.engine.entities.talent_enum import Talent
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def hero(request):
    g = request.param("degrade-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 12 for _ in range(12)]
    floor.mobs.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", "warrior")
    p.pos = Position(x=3, y=3)
    p.floor_id = 1
    yield p
    p.remove_buff("degrade")


def _degrade(p):
    p.add_buff("degrade", duration=30.0, level=1)


@pytest.mark.parametrize("level, reduced", [(-2, -2), (0, 0), (1, 1), (2, 2), (3, 3), (4, 3), (6, 4), (9, 5), (12, 6)])
def test_reduce_level_follows_degrade_reduce_level(level, reduced):
    assert degrade.reduce_level(level) == reduced


def test_the_degrade_buff_no_longer_trims_damage_dealt():
    assert "damage_dealt_mult" not in buff_type("degrade").hooks


def test_a_wielded_weapon_hits_as_its_degraded_level(hero):
    sword = make_named_melee_weapon("Sword")
    sword.level = 6
    hero.belongings.weapon = sword
    assert hero.get_damage_max() == sword.dmg_max(6)
    _degrade(hero)
    assert hero.get_damage_min() == sword.dmg_min(4)
    assert hero.get_damage_max() == sword.dmg_max(4)
    hero.remove_buff("degrade")
    assert hero.get_damage_max() == sword.dmg_max(6)


def test_a_weapon_carried_in_the_pack_is_degraded_too(hero):
    spare = make_named_melee_weapon("Sword")
    spare.level = 6
    hero.belongings.backpack.collect(spare)
    _degrade(hero)
    assert hero.get_effective_weapon_level(spare) == 4
    assert spare.buffed_lvl() == 4


def test_an_item_the_hero_does_not_carry_is_not_degraded(hero):
    stranger = make_named_melee_weapon("Sword")
    stranger.level = 6
    _degrade(hero)
    assert stranger.buffed_lvl() == 6


def test_twin_upgrades_compares_the_degraded_levels(hero):
    main = make_named_melee_weapon("Sword")
    main.level = 2
    second = make_named_melee_weapon("Sword")
    second.level = 9
    hero.belongings.weapon = main
    hero.belongings.secondary_weapon = second
    hero.talent_info.talents[Talent.TWIN_UPGRADES] = 3
    assert hero.get_effective_weapon_level(main) == 9
    _degrade(hero)
    assert hero.get_effective_weapon_level(main) == 5
    assert hero.get_effective_weapon_level(second) == 5


def test_armor_defends_as_its_degraded_level(hero):
    armor = LeatherArmor(level=6)
    hero.belongings.armor = armor
    hero.strength = 30
    assert (hero.get_dr_min(), hero.get_dr_max()) == (armor.dr_min(6), armor.dr_max(6))
    _degrade(hero)
    assert (hero.get_dr_min(), hero.get_dr_max()) == (armor.dr_min(4), armor.dr_max(4))


def test_armor_glyphs_and_rage_read_the_degraded_level(hero):
    armor = LeatherArmor(level=6)
    hero.belongings.armor = armor
    _degrade(hero)
    assert armor.buffed_lvl() == 4


def test_a_ring_gives_its_buffed_bonus_at_the_degraded_level_but_its_plain_bonus_in_full(hero):
    hero.belongings.ring = RingOfAccuracy(level=6)
    assert ring_buffed_bonus(hero, "accuracy") == 7
    _degrade(hero)
    assert ring_buffed_bonus(hero, "accuracy") == 5
    assert ring_bonus(hero, "accuracy") == 7


def test_a_missile_thrown_from_a_stack_reads_the_stacks_degraded_level(hero):
    stack = ThrowingKnife(quantity=3, level=6)
    hero.belongings.backpack.collect(stack)
    thrown = stack.split(1)
    assert thrown.buffed_lvl() == 6
    _degrade(hero)
    assert stack.buffed_lvl() == 4
    assert thrown.buffed_lvl() == 4


def test_a_melee_weapon_is_a_melee_weapon():
    assert isinstance(make_named_melee_weapon("Sword"), MeleeWeapon)
