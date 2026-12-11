"""SPD-turn mechanics give the same result in real-time and turn rooms.

Real time advances `sim_unit` (1/GAME_LOOP_HZ of a turn) per tick; a turn room
advances one whole SPD turn per upkeep unit. Everything below is measured in
SPD turns, so N turns must mean the same thing in both modes.
"""

import pytest

from app.engine.entities.base import Position
from app.engine.entities.mobs import Rat
from app.engine.entities.talent_enum import ArmorAbilityType
from app.engine.game.constants import (
    ARMOR_CHARGE_PER_TURN,
    ENERGY_ARMOR_CHARGE_BASE,
    HEAL_TICK_TURNS,
    KINGS_CROWN_ARMOR_CHARGE,
)
from app.engine.game.tick_steps import run_buff_upkeep
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance
from app.engine.turn.world import _tick_player_turn

MODES = ("realtime", "turn")


def _make(mode, cls="warrior"):
    g = GameInstance("rt") if mode == "realtime" else TurnBasedGameInstance("tb")
    p = g.add_player("p1", "Hero", cls)
    return g, p


def _steps(g, turns):
    return round(turns / g.sim_unit)


def _advance_hero(g, p, turns):
    for _ in range(_steps(g, turns)):
        if isinstance(g, TurnBasedGameInstance):
            _tick_player_turn(g, p, g.sim_unit)
        else:
            g._tick_player(p, g.sim_unit)


def _advance_buffs(g, entity, turns):
    floor = g._get_or_create_floor(entity.floor_id if hasattr(entity, "floor_id") else 1)
    for _ in range(_steps(g, turns)):
        run_buff_upkeep(g, entity, floor, floor.floor_id, False, g.sim_unit)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("turns", [1, 3, 5])
def test_delayed_heal_pays_once_per_turn(mode, turns):
    g, p = _make(mode)
    p.hp = 1
    p.set_heal(20.0, 0.0, 1.0)
    _advance_hero(g, p, turns)
    assert p.heal_left == 20 - turns


@pytest.mark.parametrize("mode", MODES)
def test_topping_up_a_heal_keeps_its_cadence(mode):
    g, p = _make(mode)
    p.hp = 1
    p.set_heal(20.0, 0.0, 1.0)
    _advance_hero(g, p, 1)
    p.set_heal(30.0, 0.0, 1.0)
    assert p.heal_left == 30
    assert p.heal_cooldown > 0
    _advance_hero(g, p, 2)
    assert p.heal_left == 28


def test_a_fresh_heal_starts_immediately():
    g, p = _make("turn")
    p.hp = 1
    p.set_heal(5.0, 0.0, 1.0)
    assert p.heal_cooldown == 0
    _advance_hero(g, p, 1)
    assert p.heal_cooldown == HEAL_TICK_TURNS


@pytest.mark.parametrize("mode", MODES)
def test_armor_charge_gains_spd_rate(mode):
    g, p = _make(mode)
    p.armor_ability = ArmorAbilityType.HEROIC_LEAP
    p.armor_charge = 50.0
    _advance_hero(g, p, 5)
    assert p.armor_charge == pytest.approx(50.0 + 5 * ARMOR_CHARGE_PER_TURN)


@pytest.mark.parametrize("mode", MODES)
def test_armor_charge_needs_an_armor_ability(mode):
    g, p = _make(mode)
    _advance_hero(g, p, 5)
    assert p.armor_charge == 0


@pytest.mark.parametrize("mode", MODES)
def test_armor_charge_caps_at_full(mode):
    g, p = _make(mode)
    p.armor_ability = ArmorAbilityType.HEROIC_LEAP
    p.armor_charge = 99.9
    _advance_hero(g, p, 3)
    assert p.armor_charge == 100.0


@pytest.mark.parametrize("mode", MODES)
def test_armor_charge_pauses_in_an_expired_locked_floor(mode):
    g, p = _make(mode)
    p.armor_ability = ArmorAbilityType.HEROIC_LEAP
    p.armor_charge = 50.0
    p.locked_floor_left = 0.5
    _advance_hero(g, p, 3)
    assert p.armor_charge == 50.0


@pytest.mark.parametrize("mode", MODES)
def test_ring_of_energy_scales_armor_charge(mode, monkeypatch):
    import app.engine.entities.rings.rings as rings
    monkeypatch.setattr(rings, "ring_buffed_bonus", lambda player, kind: 2 if kind == "energy" else 0)
    g, p = _make(mode)
    p.armor_ability = ArmorAbilityType.HEROIC_LEAP
    p.armor_charge = 0.0
    _advance_hero(g, p, 2)
    assert p.armor_charge == pytest.approx(2 * ARMOR_CHARGE_PER_TURN * ENERGY_ARMOR_CHARGE_BASE ** 2)


def test_kings_crown_sets_half_charge(game):
    from app.engine.entities.items.consumables import KingsCrown
    hero = game.add_player("p1", "Hero", "warrior")
    hero.belongings.backpack.collect(KingsCrown(id="crown"))
    hero._kings_crown_worn = True
    assert game.choose_armor_ability(hero.id, ArmorAbilityType.HEROIC_LEAP)
    assert hero.armor_charge == KINGS_CROWN_ARMOR_CHARGE


@pytest.mark.parametrize("mode", MODES)
def test_hourglass_freeze_lasts_two_turns_per_charge(mode):
    import app.engine.entities.artifact_actions as aa
    from app.engine.entities.items.artifacts import TimekeepersHourglass
    g, p = _make(mode)
    floor = g._get_or_create_floor(p.floor_id)
    floor.mobs.clear()
    rat = Rat(id="rat1", pos=Position(x=p.pos.x + 2, y=p.pos.y))
    floor.mobs[rat.id] = rat
    hourglass = TimekeepersHourglass(id="hg")
    hourglass.charge = 5
    aa.action_freeze(g, p, hourglass)
    _advance_buffs(g, rat, 3)
    assert rat.has_buff("time_frozen")
    _advance_buffs(g, rat, 2)
    assert not rat.has_buff("time_frozen")


def test_time_bubble_stops_mobs_in_turn_rooms(monkeypatch):
    g = TurnBasedGameInstance("tb")
    p = g.add_player("p1", "Hero", "warrior")
    floor = g._get_or_create_floor(p.floor_id)
    floor.mobs.clear()
    rat = Rat(id="rat1", pos=Position(x=p.pos.x + 3, y=p.pos.y))
    floor.mobs[rat.id] = rat
    acted = []
    monkeypatch.setattr(g, "_tick_mob", lambda mob, fl, fid: acted.append(mob.id))
    p.add_buff("time_bubble", duration=6.0, level=1)
    g._run_mobs_until(g.scheduler.now + 1.0)
    assert acted == []
    p.remove_buff("time_bubble")
    g._run_mobs_until(g.scheduler.now + 1.0)
    assert acted == ["rat1"]
