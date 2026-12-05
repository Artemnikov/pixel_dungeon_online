"""Ring of Force's armed bonus, Ring of Might's max HP and Degrade, ally accuracy, thrown weapons never
equipped, Sword Dance and Nature's Power on throws, in real-time and turn rooms.

Java references: items/rings/RingOfForce.java (armedDamageBonus), actors/hero/Hero.java (damageRoll,
updateHT), items/rings/RingOfMight.java (HTMultiplier), actors/buffs/Degrade.java (attachTo/detach),
actors/mobs/npcs/MirrorImage.java (attackSkill), items/artifacts/DriedRose.java (GhostHero.attackSkill),
items/weapon/missiles/MissileWeapon.java (actions), items/weapon/Weapon.java (speedMultiplier),
items/weapon/SpiritBow.java (speedMultiplier)."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.artifacts import DriedRose
from app.engine.entities.items.darts import Dart, tipped_dart_for
from app.engine.entities.items.equip import Shuriken, SpiritBow, ThrowingKnife, make_named_melee_weapon
from app.engine.entities.mobs import GhostHeroMob, MirrorImage, Rat
from app.engine.entities.rings import RingOfAccuracy, RingOfMight, ring_buffed_bonus
from app.engine.entities.rings.ring_mechanics import RingOfForce
from app.engine.game.ai_mirror_image import _refresh_mirror_image_stats
from app.engine.game.missile_weapons import cast_delay, delay_factor
from app.engine.manager import GameInstance
from app.engine.systems.combat import _roll_damage
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g = request.param("audit")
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
    p.hp = p.max_hp = 20
    g.flush_events()
    return g, floor, p


def _rat(g, floor, x=6, y=5, mid="m", faction=Faction.DUNGEON):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=50, max_hp=50, defense_skill=0, dr_min=0, dr_max=0,
              faction=faction, ai_state="hunting")
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


# --- Ring of Force --------------------------------------------------------------

@pytest.mark.parametrize("class_type", ["warrior", "mage", "rogue", "huntress", "duelist"])
def test_ring_of_force_adds_its_level_to_every_armed_melee_roll(room, monkeypatch, class_type):
    g, floor, _ = room
    p = g.add_player("c", "C", class_type)
    p.pos = Position(x=4, y=4)
    p.floor_id = 1
    mob = _rat(g, floor, 5, 4)
    monkeypatch.setattr(random, "randint", lambda a, b: a)
    base = _roll_damage(p, {}, mob)
    p.belongings.ring = RingOfForce(level=2)
    armed = _roll_damage(p, {}, mob)
    assert not p.fighting_unarmed()
    assert armed == base + 3 == base + ring_buffed_bonus(p, "force")


def test_a_cursed_ring_of_force_lowers_the_roll_but_never_below_zero(room, monkeypatch):
    g, floor, p = room
    mob = _rat(g, floor)
    monkeypatch.setattr(random, "randint", lambda a, b: a)
    p.belongings.ring = RingOfForce(level=-30)
    assert _roll_damage(p, {}, mob) == 0


def test_ring_of_force_does_not_boost_thrown_weapons_but_does_boost_the_spirit_bow(room, monkeypatch):
    g, floor, p = room
    mob = _rat(g, floor)
    knife = ThrowingKnife(quantity=3)
    bow = SpiritBow()
    monkeypatch.setattr(random, "randint", lambda a, b: a)
    thrown = _roll_damage(p, {}, mob, item=knife)
    shot = _roll_damage(p, {}, mob, item=bow)
    p.belongings.ring = RingOfForce(level=3)
    assert _roll_damage(p, {}, mob, item=knife) == thrown
    assert _roll_damage(p, {}, mob, item=bow) == shot + 4


def test_ring_of_force_unarmed_damage_is_not_doubled_by_the_armed_bonus(room, monkeypatch):
    g, floor, p = room
    mob = _rat(g, floor)
    p.belongings.weapon = None
    p.belongings.ring = RingOfForce(level=3)
    monkeypatch.setattr(random, "randint", lambda a, b: a)
    assert p.fighting_unarmed()
    assert _roll_damage(p, {}, mob) == p.get_damage_min()


# --- Ring of Might and Degrade -------------------------------------------------------

def test_ring_of_might_scales_max_hp_once(room):
    g, floor, p = room
    p.belongings.ring = RingOfMight(level=2)
    assert p.get_total_max_hp() == round(20 * 1.035 ** 3) == 22
    assert p.max_hp == 20


def test_equipping_and_removing_ring_of_might_follows_hero_update_ht(room):
    g, floor, p = room
    ring = RingOfMight(level=9)
    ring.id = "might"
    p.belongings.backpack.collect(ring)
    p.equip_item("might")
    assert p.get_total_max_hp() == round(20 * 1.035 ** 10) == 28
    assert p.hp == 20
    p.hp = 28
    p.unequip_item("might")
    assert p.get_total_max_hp() == 20 and p.hp == 20


def test_elixir_of_might_adds_after_the_ring_multiplier(room):
    g, floor, p = room
    p.belongings.ring = RingOfMight(level=9)
    p.add_buff("ht_boost", duration=1.0e9, level=5)
    assert p.get_total_max_hp() == round(20 * 1.035 ** 10) + p.ht_boost()


def test_the_wire_max_hp_is_the_total(room):
    g, floor, p = room
    p.belongings.ring = RingOfMight(level=9)
    assert g._serialize_player(p, set())["max_hp"] == 28


def test_degrade_rescales_max_hp_on_attach_and_detach(room):
    g, floor, p = room
    p.belongings.ring = RingOfMight(level=8)
    full = p.get_total_max_hp()
    p.hp = full
    p.add_buff("degrade", duration=30.0, level=1)
    degraded = p.get_total_max_hp()
    assert degraded < full and p.hp == degraded
    p.remove_buff("degrade")
    assert p.get_total_max_hp() == full and p.hp == degraded


# --- ally accuracy ----------------------------------------------------------------------

def test_a_mirror_images_accuracy_uses_the_heros_weapon_factor(room):
    g, floor, p = room
    p.belongings.weapon = make_named_melee_weapon("Sword")
    p.belongings.weapon.acc_factor = 1.5
    clone = MirrorImage(id="mi", pos=Position(x=4, y=5))
    clone.owner_id = p.id
    floor.mobs[clone.id] = clone
    _refresh_mirror_image_stats(g, clone, p, floor, 1)
    assert clone.attack_skill == int(p.attack_skill * 1.5)
    p.belongings.ring = RingOfAccuracy(level=2)
    _refresh_mirror_image_stats(g, clone, p, floor, 1)
    from app.engine.entities.rings import accuracy_multiplier
    assert clone.attack_skill == int(int(p.attack_skill * accuracy_multiplier(p)) * 1.5)


def test_a_mirror_image_pays_no_strength_penalty_for_a_heavy_weapon(room):
    g, floor, p = room
    weapon = make_named_melee_weapon("Greataxe")
    p.belongings.weapon = weapon
    p.strength = 6
    clone = MirrorImage(id="mi", pos=Position(x=4, y=5))
    clone.owner_id = p.id
    floor.mobs[clone.id] = clone
    _refresh_mirror_image_stats(g, clone, p, floor, 1)
    assert clone.attack_skill == int(p.attack_skill * weapon.acc_factor)


def test_an_unarmed_hero_gives_the_image_her_plain_accuracy(room):
    g, floor, p = room
    p.belongings.weapon = None
    clone = MirrorImage(id="mi", pos=Position(x=4, y=5))
    clone.owner_id = p.id
    floor.mobs[clone.id] = clone
    _refresh_mirror_image_stats(g, clone, p, floor, 1)
    assert clone.attack_skill == p.attack_skill


def test_the_dried_rose_ghost_hits_with_its_weapons_accuracy(room):
    g, floor, p = room
    rose = DriedRose()
    rose.id = "rose"
    weapon = make_named_melee_weapon("Sword")
    weapon.acc_factor = 0.5
    rose.weapon = weapon
    p.belongings.backpack.collect(rose)
    ghost = GhostHeroMob(id="gh", pos=Position(x=4, y=5), owner_id=p.id)
    floor.mobs[ghost.id] = ghost
    g._refresh_ghost_hero_stats(ghost, p, floor, 1)
    assert ghost.attack_skill == int((p.level + 9) * 0.5)
    rose.weapon = None
    g._refresh_ghost_hero_stats(ghost, p, floor, 1)
    assert ghost.attack_skill == p.level + 9


# --- thrown weapons are never equipped ---------------------------------------------------

@pytest.mark.parametrize("item", [ThrowingKnife(quantity=3), Shuriken(quantity=3), Dart(quantity=3),
                                  tipped_dart_for("icecap", 2)])
def test_a_thrown_weapon_cannot_be_equipped(room, item):
    g, floor, p = room
    item.id = "thrown"
    p.belongings.backpack.collect(item)
    assert "EQUIP" not in item.actions(p) and "UNEQUIP" not in item.actions(p)
    assert "THROW" in item.actions(p)
    before = p.belongings.weapon
    g.execute_item_action(p.id, item.id, "EQUIP")
    g.equip_item_in_slot(p.id, item.id)
    assert p.belongings.weapon is before


def test_a_melee_weapon_can_still_be_equipped(room):
    g, floor, p = room
    sword = make_named_melee_weapon("Sword")
    sword.id = "sword"
    p.belongings.backpack.collect(sword)
    assert "EQUIP" in sword.actions(p)


# --- Sword Dance and Nature's Power speed throws --------------------------------------------

def test_sword_dance_speeds_up_a_throw_by_its_point_six(room):
    g, floor, p = room
    knife = ThrowingKnife(quantity=3)
    plain = delay_factor(p, knife)
    p.add_buff("sword_dance", duration=10.0, level=1)
    assert delay_factor(p, knife) == pytest.approx(plain / 1.6)


def test_a_throw_at_a_character_takes_the_sped_up_delay(room):
    g, floor, p = room
    _rat(g, floor, 9, 5)
    knife = ThrowingKnife(quantity=3)
    p.add_buff("sword_dance", duration=10.0, level=1)
    assert cast_delay(g, p, knife, 1.0, 9, 5) == pytest.approx(delay_factor(p, knife))
    assert cast_delay(g, p, knife, 1.0, 12, 12) == 1.0


def test_natures_power_speeds_the_spirit_bow_in_both_room_kinds(room):
    from app.engine.game.huntress_armor_abilities import natures_power_bow_bonus
    g, floor, _ = room
    h = g.add_player("hunt", "Hunt", "huntress")
    h.pos = Position(x=3, y=3)
    h.floor_id = 1
    _rat(g, floor, 9, 3)
    bow = next(i for i in h.belongings.all_items() if isinstance(i, SpiritBow))
    plain = cast_delay(g, h, bow, 1.0, 9, 3)
    h.add_buff("natures_power", duration=8.0, level=1)
    fast = cast_delay(g, h, bow, 1.0, 9, 3)
    assert fast == pytest.approx(plain / (1.0 + natures_power_bow_bonus(h)))


def test_a_turn_rooms_bow_shot_costs_less_under_natures_power():
    from app.engine.turn.actions import build_turn_action
    from app.schemas import messages as msg
    g = TurnBasedGameInstance("np")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 16 for _ in range(16)]
    floor.mobs.clear()
    floor.rebuild_flags()
    h = g.add_player("hunt", "Hunt", "huntress")
    h.pos = Position(x=3, y=3)
    h.floor_id = 1
    _rat(g, floor, 9, 3)
    bow = next(i for i in h.belongings.all_items() if isinstance(i, SpiritBow))
    shot = msg.RangedAttack(type="RANGED_ATTACK", item_id=bow.id, target_x=9, target_y=3, target_entity_id="m")
    plain = build_turn_action(g, h, shot).cost
    h.add_buff("natures_power", duration=8.0, level=1)
    assert build_turn_action(g, h, shot).cost < plain
