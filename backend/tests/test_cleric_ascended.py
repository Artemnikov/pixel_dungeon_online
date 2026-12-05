"""Ascended Form and its T4 spells against SPD (AscendedForm.java, DivineIntervention.java,
Judgement.java, Flash.java, ClericSpell.onSpellCast, Weapon.reachFactor, Hero.canAttack).

Supersedes the Ascended Form / Divine Intervention / Judgement / Flash cases of
tests/test_cleric.py and tests/test_cleric_talents_spd.py."""

import random

import pytest

from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import get_buff
from app.engine.entities.player import CharacterClass, Mob
from app.engine.entities.subclasses import ArmorAbilityType
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.cleric_ascended import ascended_shielding
from app.engine.game.constants import ASCENDED_FORM_COST
from app.engine.game.tick_steps import run_player_turn_upkeep
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game


@pytest.fixture(autouse=True)
def _keep_global_random_state():
    state = random.getstate()
    yield
    random.setstate(state)


def _cleric(g, x=5, y=5, pid="c", **talents):
    p = g.add_player(pid, "Cleric", CharacterClass.CLERIC)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    tome = p.belongings.artifact
    tome.charge = tome.charge_cap = 10
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts
    p.armor_charge = 100
    return p


def _mob(g, mid, x, y, hp=500, faction=Faction.DUNGEON):
    m = Mob(id=mid, name="Rat", pos=Position(x=x, y=y), hp=hp, max_hp=hp, attack=4, defense=0,
            defense_skill=0, dr_min=0, dr_max=0, faction=faction)
    g._get_or_create_floor(1).mobs[mid] = m
    return m


def _ascend(g, p):
    assert g.use_armor_ability(p.id, ArmorAbilityType.ASCENDED_FORM, None, None)
    return get_buff(p.buffs, "ascended_form")


def _shield(ch):
    return sum(s.amount for s in ch.shields)


def _turn(g, p, n=1):
    for _ in range(n):
        run_player_turn_upkeep(g, p, True)


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    g = make_open_game(20, 20)
    if request.param == "turn":
        g = TurnBasedGameInstance("t-room")
        floor = g._get_or_create_floor(1)
        from app.engine.dungeon.constants import TileType
        floor.grid = [[TileType.FLOOR] * 20 for _ in range(20)]
        floor.mobs.clear()
        floor.rebuild_flags()
    g.players = {}
    return g


def test_ascended_form_costs_50_and_shields_30(room):
    p = _cleric(room)
    buff = _ascend(room, p)
    assert p.armor_charge == 100 - ASCENDED_FORM_COST
    assert ascended_shielding(p) == 30 and _shield(p) == 30
    assert buff.state.left == 10


def test_ascended_form_needs_charge(room):
    p = _cleric(room)
    p.armor_charge = 49
    assert not room.use_armor_ability(p.id, ArmorAbilityType.ASCENDED_FORM, None, None)
    assert get_buff(p.buffs, "ascended_form") is None


def test_heroic_energy_discounts_cost(room):
    p = _cleric(room, **{Talent.HEROIC_ENERGY: 1})
    _ascend(room, p)
    assert p.armor_charge == pytest.approx(100 - 50 * 0.88)


def test_ascended_form_lasts_ten_turns_and_drops_shield(room):
    p = _cleric(room)
    _ascend(room, p)
    _turn(room, p, 9)
    assert get_buff(p.buffs, "ascended_form") is not None
    _turn(room, p)
    assert get_buff(p.buffs, "ascended_form") is None
    assert _shield(p) == 0


def test_recasting_resets_timer_and_keeps_counters(room):
    p = _cleric(room)
    buff = _ascend(room, p)
    buff.state.spell_casts = 2
    buff.state.left = 3
    p.armor_charge = 100
    _ascend(room, p)
    assert buff.state.left == 10 and buff.state.spell_casts == 2 and ascended_shielding(p) == 30


def test_turn_room_actions_are_refusable_and_ability_runs():
    from app.engine.turn.actions import build_turn_action
    from app.schemas import messages as msg
    g = TurnBasedGameInstance("t-time")
    g.players = {}
    p = _cleric(g, **{Talent.FLASH: 1})
    flash = build_turn_action(g, p, msg.CastClericSpell(type="CAST_CLERIC_SPELL", spell="flash", target_x=6, target_y=5))
    assert flash.refund_on_refusal and flash.run(g, p, flash.message) is False
    ability = build_turn_action(g, p, msg.UseArmorAbility(type="USE_ARMOR_ABILITY", ability=ArmorAbilityType.ASCENDED_FORM))
    assert ability.refund_on_refusal and ability.run(g, p, ability.message) is not False
    assert get_buff(p.buffs, "ascended_form") is not None


def test_spell_cast_grows_shield_and_counter(room):
    p = _cleric(room)
    buff = _ascend(room, p)
    assert room.cast_spell(p, "holy_ward")
    assert buff.state.spell_casts == 1
    assert ascended_shielding(p) == 30 + 10


def test_flash_needs_ascended_form_and_talent(room):
    p = _cleric(room, **{Talent.FLASH: 2})
    assert not room.cast_spell(p, "flash", 7, 5)
    _ascend(room, p)
    assert room.cast_spell(p, "flash", 10, 5) is False
    assert (p.pos.x, p.pos.y) == (5, 5)
    assert room.cast_spell(p, "flash", 9, 5)
    assert (p.pos.x, p.pos.y) == (9, 5)


def test_flash_cost_grows_per_use_and_adds_shield(room):
    p = _cleric(room, **{Talent.FLASH: 4})
    buff = _ascend(room, p)
    tome = p.get_holy_tome()
    assert room.cast_spell(p, "flash", 8, 5)
    assert tome.charge == 8 and buff.state.flash_casts == 1
    assert ascended_shielding(p) == 30 + 20
    assert room.cast_spell(p, "flash", 11, 5)
    assert tome.charge == 5


def test_flash_refuses_occupied_and_solid_cells(room):
    from app.engine.dungeon.constants import TileType
    p = _cleric(room, **{Talent.FLASH: 2})
    _ascend(room, p)
    _mob(room, "m", 7, 5)
    floor = room._get_or_create_floor(1)
    floor.grid[5][6] = TileType.WALL
    floor.rebuild_flags()
    tome = p.get_holy_tome()
    assert not room.cast_spell(p, "flash", 7, 5)
    assert not room.cast_spell(p, "flash", 6, 5)
    assert tome.charge == 10


def test_judgement_damage_scales_with_casts_and_resets(room):
    random.seed(1)
    p = _cleric(room, **{Talent.JUDGEMENT: 2})
    buff = _ascend(room, p)
    m = _mob(room, "m", 7, 5)
    buff.state.spell_casts = 3
    assert room.cast_spell(p, "judgement")
    dealt = 500 - m.hp
    assert 30 <= dealt <= 60
    assert buff.state.spell_casts == 0
    assert p.get_holy_tome().charge == 7


def test_judgement_requires_form_and_spares_allies(room):
    p = _cleric(room, **{Talent.JUDGEMENT: 1})
    ally = _mob(room, "a", 6, 5, faction=Faction.PLAYER)
    assert not room.cast_spell(p, "judgement")
    _ascend(room, p)
    assert room.cast_spell(p, "judgement")
    assert ally.hp == 500


def test_divine_intervention_shields_allies_extends_and_once(room):
    p = _cleric(room, **{Talent.DIVINE_INTERVENTION: 2})
    other = _cleric(room, x=7, pid="o")
    ally = _mob(room, "a", 6, 5, faction=Faction.PLAYER)
    foe = _mob(room, "f", 8, 5)
    buff = _ascend(room, p)
    assert room.cast_spell(p, "divine_intervention")
    assert ascended_shielding(p) == 200
    assert _shield(ally) == 200 and _shield(other) == 200
    assert _shield(foe) == 0
    assert buff.state.left == 10 + 2 + 2 and buff.state.divine_intervention_cast
    assert p.get_holy_tome().charge == 5
    assert not room.cast_spell(p, "divine_intervention")


def test_divine_shield_ends_with_ascended_form(room):
    p = _cleric(room, **{Talent.DIVINE_INTERVENTION: 1})
    ally = _mob(room, "a", 6, 5, faction=Faction.PLAYER)
    _ascend(room, p)
    room.cast_spell(p, "divine_intervention")
    _turn(room, p, 13)
    assert get_buff(p.buffs, "ascended_form") is None
    assert _shield(ally) == 0
    assert get_buff(ally.buffs, "divine_shield") is None


def test_reach_gains_with_ascended_form(room):
    p = _cleric(room)
    base = p.melee_reach()
    assert base == 1
    _ascend(room, p)
    assert p.melee_reach() == 3
