"""Thrown weapons take their strength encumbrance and Ring of Furor into the time a throw
takes, and a Sniper's special shot adds the Spirit Bow's excess strength.

Java references: items/weapon/missiles/MissileWeapon.java (castDelay, damageRoll),
items/weapon/Weapon.java (delayFactor, baseDelay, speedMultiplier), items/Item.java (castDelay,
TIME_TO_THROW), items/rings/RingOfFuror.java (attackSpeedMultiplier),
items/weapon/SpiritBow.java (damageRoll: augment, excess strength, then sniperSpecial)."""

import random
import uuid

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.equip import SpiritBow, ThrowingKnife
from app.engine.entities.mobs import Rat
from app.engine.entities.rings import RingOfFuror
from app.engine.game.missile_weapons import delay_factor
from app.engine.game.sniper import SniperShot, roll_special
from app.engine.manager import GameInstance
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg


def _room(cls):
    g = cls("thrown-delay")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 20 for _ in range(12)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _hero(g, cls="warrior"):
    p = g.add_player("h", "Hero", cls)
    p.pos = Position(x=2, y=5)
    p.floor_id = 1
    p.attack_skill = 1000
    return p


def _mob(g, floor, x, y=5):
    mob = Rat(id="m", pos=Position(x=x, y=y), hp=500, max_hp=500, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON, ai_state="hunting")
    mob.enemy_seen["h"] = True
    floor.mobs["m"] = mob
    g.mobs["m"] = mob
    return mob


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g, floor = _room(request.param)
    return g, floor, _hero(g)


def _knives(p, quantity=3, level=0):
    knives = ThrowingKnife(id=str(uuid.uuid4()), quantity=quantity, level=level)
    p.belongings.backpack.collect(knives)
    return knives


def _delay_of_throw(g, p, item, x=8, y=5):
    """The time the throw of `item` at (x, y) takes: the turn cost, or the real-time cooldown."""
    if isinstance(g, TurnBasedGameInstance):
        message = msg.RangedAttack(type="RANGED_ATTACK", item_id=item.id, target_x=x, target_y=y)
        return build_turn_action(g, p, message).cost
    p.last_attack_time = 0.0
    g.flush_events()
    assert g.perform_ranged_attack(p.id, item.id, x, y) is not None
    shot = next(e for e in g.flush_events() if e["type"] == "RANGED_ATTACK")
    return shot["data"]["next_attack_in_ms"] / 1000.0


def test_a_throw_at_a_character_takes_one_turn_for_a_hero_who_meets_the_strength(room):
    g, floor, p = room
    _mob(g, floor, x=8)
    assert _delay_of_throw(g, p, _knives(p)) == pytest.approx(1.0, abs=0.01)


def test_a_throw_at_a_character_is_slowed_by_missing_strength(room):
    g, floor, p = room
    _mob(g, floor, x=8)
    knives = _knives(p)
    p.strength = knives.str_req() - 2
    assert _delay_of_throw(g, p, knives) == pytest.approx(1.2 ** 2, abs=0.01)


def test_a_throw_at_a_character_is_sped_by_ring_of_furor(room):
    g, floor, p = room
    _mob(g, floor, x=8)
    p.belongings.ring = RingOfFuror(level=2)
    assert _delay_of_throw(g, p, _knives(p)) == pytest.approx(1.0 / 1.09051 ** 3, abs=0.01)


def test_strength_and_furor_apply_together(room):
    g, floor, p = room
    _mob(g, floor, x=8)
    knives = _knives(p)
    p.strength = knives.str_req() - 1
    p.belongings.ring = RingOfFuror(level=0)
    assert _delay_of_throw(g, p, knives) == pytest.approx(1.2 / 1.09051, abs=0.01)


def test_a_throw_at_empty_ground_takes_a_plain_turn_whatever_the_hero_wears(room):
    g, floor, p = room
    knives = _knives(p)
    p.strength = knives.str_req() - 3
    p.belongings.ring = RingOfFuror(level=4)
    assert _delay_of_throw(g, p, knives, x=9) == pytest.approx(1.0, abs=0.01)


def test_a_spirit_bow_shot_takes_the_same_encumbrance_and_furor(room):
    g, floor, p = room
    g.players.pop("h")
    p = _hero(g, "huntress")
    _mob(g, floor, x=8)
    bow = next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))
    p.strength = bow.strength_requirement - 1
    assert _delay_of_throw(g, p, bow) == pytest.approx(1.2, abs=0.01)


def test_delay_factor_is_the_augment_the_encumbrance_and_furor_in_one(room):
    g, floor, p = room
    knives = _knives(p)
    knives.augment = "speed"
    p.strength = knives.str_req() - 1
    p.belongings.ring = RingOfFuror(level=1)
    assert delay_factor(p, knives) == pytest.approx((2 / 3) * 1.2 / 1.09051 ** 2)


def test_a_sniper_special_shot_adds_the_bows_excess_strength_before_the_sniper_factors(monkeypatch):
    g, floor = _room(GameInstance)
    p = _hero(g, "huntress")
    bow = next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))
    p.strength = bow.strength_requirement + 4
    monkeypatch.setattr(random, "randint", lambda a, b: 10)
    monkeypatch.setattr("app.engine.game.missile_weapons.hero_damage_int_range", lambda hero, lo, hi: hi)
    bow.augment = None
    expected = round((10 + 4) * 0.667)
    assert expected != round(10 * 0.667)
    assert roll_special(bow, p, SniperShot(0.0, None), (3, 5)) == expected


def test_a_sniper_special_shot_without_excess_strength_is_unchanged(monkeypatch):
    g, floor = _room(GameInstance)
    p = _hero(g, "huntress")
    bow = next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))
    p.strength = bow.strength_requirement
    monkeypatch.setattr(random, "randint", lambda a, b: 10)
    assert roll_special(bow, p, SniperShot(0.0, None), (3, 5)) == round(10 * 0.667)
