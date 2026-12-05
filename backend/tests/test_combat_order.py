"""Char.attack / Char.damage order: roll, multipliers, enemy.defenseProc on the
damage before armor, armor, then the attacker's attackProc (SPD Char.java)."""

import random

import pytest

from app.engine.entities.base import Position
from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff
from app.engine.entities.player import Mob as MobEntity, Player
from app.engine.entities.subclasses import Subclass, Talent
from app.engine.game.tick_steps import run_shield_decay_upkeep
from app.engine.manager import GameInstance
from app.engine.systems.combat import resolve_melee_attack
from app.engine.turn.instance import TurnBasedGameInstance


class _SpyState:
    seen = []


@register
class _DefenseSpy(BuffType):
    key = "test_defense_spy"

    def mob_defense_proc(self, entity, buff, game, attacker, damage):
        _SpyState.seen.append(damage)


def _mob(dmg=10, dr=0, hp=100, x=2, y=1):
    return MobEntity(id="m", name="Rat", pos=Position(x=x, y=y), hp=hp, max_hp=hp,
                     attack=2, defense=0, defense_skill=0, damage_min=dmg, damage_max=dmg,
                     dr_min=dr, dr_max=dr)


def _warrior(g, pid="w"):
    return g.add_player(pid, "Warrior", "warrior")


def _berserker(g, pid="w"):
    p = _warrior(g, pid)
    p.level = 6
    g.on_talent_level_up(p)
    p._tengu_mask_worn = True
    g.choose_subclass(p.id, Subclass.BERSERKER)
    p.max_hp = p.hp = 100
    return p


def _set_dr(monkeypatch, dr):
    monkeypatch.setattr(Player, "dr_roll", lambda self: dr)


def _hero_hits(monkeypatch, hero, mob, dmg=10):
    monkeypatch.setattr(Player, "get_damage_min", lambda self: dmg)
    monkeypatch.setattr(Player, "get_damage_max", lambda self: dmg)
    hero.belongings.weapon = None
    return resolve_melee_attack(hero, mob, {}, mob.pos.x, mob.pos.y, guaranteed_hit=True,
                                add_event=lambda *a, **k: None)


def _mob_hits(hero, mob):
    return resolve_melee_attack(mob, hero, {}, hero.pos.x, hero.pos.y, guaranteed_hit=True,
                                add_event=lambda *a, **k: None)


def test_berserk_damage_factor_applies_before_armor(monkeypatch):
    g = GameInstance("t")
    p = _berserker(g)
    p.defense_proc(100, _mob(), {}, p.pos.x, p.pos.y)
    p.buffs.get("berserk").state.power = 1.0
    mob = _mob(dr=4)
    result = _hero_hits(monkeypatch, p, mob)
    assert result["damage"] == 15 - 4


def test_fury_multiplies_before_armor(monkeypatch):
    g = GameInstance("t")
    p = _warrior(g)
    p.has_fury = True
    mob = _mob(dr=4)
    assert _hero_hits(monkeypatch, p, mob)["damage"] == 15 - 4


def test_berserk_then_fury_then_the_endure_bonus_then_armor(monkeypatch):
    g = GameInstance("t")
    p = _berserker(g)
    p.defense_proc(100, _mob(), {}, p.pos.x, p.pos.y)
    p.buffs.get("berserk").state.power = 1.0
    p.has_fury = True
    endure = add_buff(p.buffs, "endure_tracker", duration=12.0, level=1)
    endure.state.enduring = False
    endure.state.damage_bonus = 6
    endure.state.hits_left = 1
    mob = _mob(dr=4)
    assert _hero_hits(monkeypatch, p, mob)["damage"] == int(int(10 * 1.5) * 1.5) + 6 - 4


def test_endure_reduces_and_banks_the_damage_before_armor(monkeypatch):
    g = GameInstance("t")
    p = _warrior(g)
    p.max_hp = p.hp = 100
    _set_dr(monkeypatch, 3)
    endure = add_buff(p.buffs, "endure_tracker", duration=12.0, level=1)
    result = _mob_hits(p, _mob(dmg=10))
    assert endure.state.damage_bonus == 5
    assert result["damage"] == 5 - 3
    assert p.hp == 98


def test_endure_still_halves_damage_that_is_no_attack():
    g = GameInstance("t")
    p = _warrior(g)
    p.max_hp = p.hp = 100
    endure = add_buff(p.buffs, "endure_tracker", duration=12.0, level=1)
    assert p.take_damage(10) == 5
    assert endure.state.damage_bonus == 5


def test_berserker_rage_sees_the_damage_before_armor(monkeypatch):
    g = GameInstance("t")
    p = _berserker(g)
    _set_dr(monkeypatch, 6)
    _mob_hits(p, _mob(dmg=10))
    assert p.buffs.get("berserk").state.power == pytest.approx((10 / 100) / 4)


def test_mob_buffs_see_the_damage_before_armor(monkeypatch):
    g = GameInstance("t")
    p = _warrior(g)
    mob = _mob(dr=4)
    add_buff(mob.buffs, "test_defense_spy", duration=50.0)
    _SpyState.seen.clear()
    _hero_hits(monkeypatch, p, mob, dmg=10)
    assert _SpyState.seen == [10]


def test_attack_procs_come_after_armor(monkeypatch):
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.PROVOKED_ANGER] = 2
    add_buff(p.buffs, "provoked_anger_tracker", duration=5.0, level=1)
    mob = _mob(dr=5)
    assert _hero_hits(monkeypatch, p, mob, dmg=3)["damage"] == 0 + 1 + 2 * 2


# --- magic bolts and boss attacks -------------------------------------------

def _arena(g, p, mob):
    floor = g._get_or_create_floor(p.floor_id)
    mob.floor_id = p.floor_id
    floor.mobs[mob.id] = mob
    return floor


def test_dark_bolts_skip_the_heros_defense_procs(monkeypatch):
    from app.engine.entities.mobs import Warlock
    from app.engine.game import ai_warlock
    g = GameInstance("t")
    p = _berserker(g)
    warlock = Warlock(id="wl", pos=Position(x=p.pos.x + 2, y=p.pos.y))
    floor = _arena(g, p, warlock)
    monkeypatch.setattr(ai_warlock, "ranged_accuracy_roll", lambda *a, **k: True)
    ai_warlock._warlock_zap(g, warlock, p, floor, p.floor_id)
    assert p.hp < 100
    assert p.buffs.get("berserk") is None


def test_dm100_lightning_skips_the_heros_defense_procs(monkeypatch):
    from app.engine.entities.mobs import DM100
    from app.engine.game import ai_dm100
    g = GameInstance("t")
    p = _berserker(g)
    dm = DM100(id="dm", pos=Position(x=p.pos.x + 2, y=p.pos.y))
    _arena(g, p, dm)
    monkeypatch.setattr(ai_dm100, "ranged_accuracy_roll", lambda *a, **k: True)
    ai_dm100._dm100_zap(g, dm, p, p.floor_id)
    assert p.hp < 100
    assert p.buffs.get("berserk") is None


def test_the_pumped_goo_attack_is_an_attack_that_runs_defense_procs(monkeypatch):
    from app.engine.entities.mobs import Goo
    from app.engine.game import ai_goo
    g = GameInstance("t")
    p = _berserker(g)
    goo = Goo(id="goo", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    _arena(g, p, goo)
    _set_dr(monkeypatch, 2)
    monkeypatch.setattr(random, "random", lambda: 0.9)
    monkeypatch.setattr(random, "randint", lambda a, b: 12)
    g.boss_scores = {0: 0}
    ai_goo._goo_release_charge(g, goo, p, p.floor_id)
    assert p.buffs.get("berserk").state.power == pytest.approx((12 / 100) / 4)
    assert p.hp == 100 - (12 - 2)


def test_a_pumped_goo_attack_meets_endure_before_armor(monkeypatch):
    from app.engine.entities.mobs import Goo
    from app.engine.game import ai_goo
    g = GameInstance("t")
    p = _warrior(g)
    p.max_hp = p.hp = 100
    goo = Goo(id="goo", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    _arena(g, p, goo)
    _set_dr(monkeypatch, 2)
    endure = add_buff(p.buffs, "endure_tracker", duration=12.0, level=1)
    monkeypatch.setattr(random, "random", lambda: 0.9)
    monkeypatch.setattr(random, "randint", lambda a, b: 12)
    g.boss_scores = {0: 0}
    ai_goo._goo_release_charge(g, goo, p, p.floor_id)
    assert endure.state.damage_bonus == 6
    assert p.hp == 100 - (6 - 2)


# --- Hold Fast slows Blocking's 5-turn BlockBuff (Blocking.BlockBuff.act) ----

def _blocked(p, left=5.0):
    p.shields = []
    shield = p.add_shield("block", 8, priority=0, decay=0)
    shield.left = left
    p.add_shield("dew", 8, priority=0, decay=5)
    return shield


def test_hold_fast_slows_only_the_blocking_countdown():
    g = GameInstance("t")
    p = _warrior(g)
    shield = _blocked(p)
    add_buff(p.buffs, "hold_fast", 999999.0).state.pos = (p.pos.x, p.pos.y)
    p.subclass_info.talent_info.talents[Talent.HOLD_FAST] = 1
    run_shield_decay_upkeep(p, True)
    assert shield.left == 4.5
    assert shield.amount == 8
    assert p.get_shield("dew").amount < 8


def test_a_blocking_shield_is_not_worn_down_between_turns():
    g = GameInstance("t")
    p = _warrior(g)
    shield = _blocked(p)
    run_shield_decay_upkeep(p, False)
    assert (shield.left, shield.amount) == (5.0, 8)


def test_a_blocking_shield_lapses_after_five_turns():
    g = GameInstance("t")
    p = _warrior(g)
    _blocked(p)
    for _ in range(4):
        run_shield_decay_upkeep(p, True)
    assert p.get_shield("block").amount == 8
    run_shield_decay_upkeep(p, True)
    assert p.get_shield("block") is None


def test_hold_fast_gating_is_the_same_in_turn_rooms():
    g = TurnBasedGameInstance("hf")
    p = _warrior(g)
    shield = _blocked(p)
    add_buff(p.buffs, "hold_fast", 999999.0).state.pos = (p.pos.x, p.pos.y)
    p.subclass_info.talent_info.talents[Talent.HOLD_FAST] = 3
    from app.engine.turn.world import _tick_player_turn
    _tick_player_turn(g, p, 1.0)
    assert shield.left == 5.0
    assert p.get_shield("block").amount == 8
    assert p.get_shield("dew").amount < 8
