"""Rogue against SPD: tier 1-3 talents, Assassin (Preparation) and Freerunner
(Momentum), the Cloak of Shadows and the armor abilities, in real-time and
turn rooms.

Java references: actors/hero/Talent.java, actors/buffs/Preparation.java,
actors/buffs/Momentum.java, items/artifacts/CloakOfShadows.java,
actors/hero/abilities/rogue/*.java, actors/Char.java, actors/mobs/Mob.java,
levels/RegularLevel.java."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buff_type import buff_type
from app.engine.entities.buffs import add_buff, fold_buffs, get_buff
from app.engine.entities.items.consumables import Food
from app.engine.entities.items.scrolls import Scroll
from app.engine.entities.mobs import Rat
from app.engine.entities.rings import RingOfHaste
from app.engine.entities.subclasses import ArmorAbilityType, Subclass, Talent
from app.engine.entities.talent_type import talent_impl
from app.engine.game.buff_types.rogue import (
    CACHED_RATIONS_DROPPED,
    CLOAK_STEALTH,
    DEATH_MARK,
    DOUBLE_MARK_TRACKER,
    MOMENTUM,
    PREPARATION,
    PROTECTIVE_SHADOWS_TRACKER,
    activate_momentum,
    cached_rations_dropped,
    preparation_blink_distance,
    preparation_level,
)
from app.engine.game.constants import ACTOR_TICK, TICK_DURATION
from app.engine.game.tick_steps import run_buff_upkeep, run_player_turn_upkeep
from app.engine.manager import GameInstance
from app.engine.systems.combat import resolve_melee_attack, resolve_ranged_attack
from app.engine.systems.rogue_prep import PREP_BLINK_RANGES, PREP_KO_THRESHOLDS, prep_level
from app.engine.turn.instance import TurnBasedGameInstance

SIZE = 20


def _room(cls=None):
    g = (cls or GameInstance)("rogue-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _rogue(g, x=5, y=5, pid="r"):
    p = g.add_player(pid, "Rogue", "rogue")
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.last_attack_time = 0.0
    return p


def _mob(g, floor, mid="m1", x=6, y=5, hp=200, faction=Faction.DUNGEON, max_hp=None, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=max_hp or hp, defense_skill=0,
              dr_min=0, dr_max=0, faction=faction, **kw)
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _pts(p, **talents):
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts


def _fixed_damage(p, monkeypatch, amount=1):
    monkeypatch.setattr(type(p), "get_damage_min", lambda self: amount)
    monkeypatch.setattr(type(p), "get_damage_max", lambda self: amount)


def _turn(g, p, n=1):
    for _ in range(n):
        run_player_turn_upkeep(g, p, True)


@pytest.fixture
def room():
    g, floor = _room()
    p = _rogue(g)
    return g, floor, p


def _tick(g):
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(TICK_DURATION)
    else:
        g.update_tick()


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def either(request):
    g, floor = _room(request.param)
    p = _rogue(g)
    _tick(g)
    return g, floor, p


def _spent(g, p):
    actor = g._player_actors[p.id]
    return actor.spent


def _clear_spent(g, p):
    g._player_actors[p.id].spent = None


# --- starter gear and gating -------------------------------------------------

def test_rogue_starting_gear(room):
    g, floor, p = room
    assert p.belongings.weapon.kind == "dagger"
    assert p.belongings.artifact.kind == "cloak_of_shadows"
    assert "Throwing Knife" in [i.name for i in p.belongings.backpack.items]


def test_rogue_can_choose_assassin_not_berserker(room):
    g, floor, p = room
    p.level = 6
    assert g.choose_subclass(p.id, Subclass.BERSERKER) is False
    assert g.choose_subclass(p.id, Subclass.ASSASSIN) is False
    p._tengu_mask_worn = True
    assert g.choose_subclass(p.id, Subclass.BERSERKER) is False
    assert g.choose_subclass(p.id, Subclass.ASSASSIN) is True
    assert g.choose_subclass(p.id, Subclass.FREERUNNER) is False


def test_warrior_cannot_take_rogue_talent():
    g = GameInstance("t")
    w = g.add_player("w", "War", "warrior")
    w.level = 30
    assert g.upgrade_talent("w", Talent.SUCKER_PUNCH) is False


def test_rogue_can_take_rogue_talent(room):
    g, floor, p = room
    p.level = 30
    assert g.upgrade_talent(p.id, Talent.SUCKER_PUNCH) is True


def test_rogue_tiers_unlock_with_subclass_and_ability():
    g = GameInstance("t")
    p = _rogue(g)
    p.level = 13
    g.on_talent_level_up(p)
    assert g.talent_points_available(p, 3) == 0
    p._tengu_mask_worn = True
    g.choose_subclass(p.id, Subclass.ASSASSIN)
    assert g.talent_points_available(p, 3) == 1
    p.level = 25
    g.on_talent_level_up(p)
    assert g.talent_points_available(p, 4) == 0
    p._kings_crown_worn = True
    for ability in (ArmorAbilityType.SMOKE_BOMB, ArmorAbilityType.DEATH_MARK, ArmorAbilityType.SHADOW_CLONE):
        p._kings_crown_worn = True
        assert g.choose_armor_ability(p.id, ability) is True
        assert p.armor_ability == ability
        p.armor_ability = None


# --- Cloak of Shadows ----------------------------------------------------------

def test_cloak_hides_and_pays_its_first_charge_at_once(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.charge = 3
    assert g.toggle_cloak_stealth(p.id) is True
    assert p.invisible == 1 and p.has_buff(CLOAK_STEALTH)
    _turn(g, p)
    assert cloak.charge == 2
    _turn(g, p, 3)
    assert cloak.charge == 2
    _turn(g, p)
    assert cloak.charge == 1


def test_cloak_runs_dry_and_ends_the_stealth(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.charge = 1
    g.toggle_cloak_stealth(p.id)
    _turn(g, p)
    assert cloak.charge == 0 and p.invisible == 1
    _turn(g, p, 4)
    assert not p.has_buff(CLOAK_STEALTH) and p.invisible == 0
    assert cloak.charge == 0


def test_cloak_exp_levels_it_up(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.level = 0
    p.level = 1
    cloak.charge = 3
    g.toggle_cloak_stealth(p.id)
    _turn(g, p)
    assert cloak.exp == 10
    cloak.exp = 45
    cloak.charge = 3
    get_buff(p.buffs, CLOAK_STEALTH).state.turns_to_cost = 0
    _turn(g, p)
    assert cloak.level == 1 and cloak.charge_cap == 4


def test_cloak_toggle_off_is_free_and_drops_preparation(either):
    g, floor, p = either
    p.subclass_info.subclass = Subclass.ASSASSIN
    g.toggle_cloak_stealth(p.id)
    assert p.has_buff(PREPARATION)
    if isinstance(g, TurnBasedGameInstance):
        _clear_spent(g, p)
    g.toggle_cloak_stealth(p.id)
    assert not p.has_buff(CLOAK_STEALTH) and not p.has_buff(PREPARATION) and p.invisible == 0
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 0.0


def test_cloak_toggle_on_costs_a_turn_and_a_refusal_is_free():
    g, floor = _room(TurnBasedGameInstance)
    p = _rogue(g)
    g.update_tick(TICK_DURATION)
    _clear_spent(g, p)
    cloak = p.belongings.artifact
    cloak.charge = 0
    assert g.toggle_cloak_stealth(p.id) is False
    assert _spent(g, p) == 0.0
    cloak.charge = 2
    _clear_spent(g, p)
    assert g.toggle_cloak_stealth(p.id) is True
    assert _spent(g, p) == ACTOR_TICK


def test_attacking_dispels_the_cloak_and_pays_only_if_due(room):
    g, floor, p = room
    mob = _mob(g, floor)
    p.attack_skill = 100
    cloak = p.belongings.artifact
    cloak.charge = 3
    g.toggle_cloak_stealth(p.id)
    resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert not p.has_buff(CLOAK_STEALTH) and p.invisible == 0
    assert cloak.charge == 2
    g.toggle_cloak_stealth(p.id)
    _turn(g, p)
    assert cloak.charge == 1
    resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert cloak.charge == 1


def test_cloak_recharges_by_spd_turns_while_not_hiding(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.level = 0
    cloak.charge = 0
    g.tick_rogue(p, 0.0)
    assert p.has_buff("cloak_recharge")
    _turn(g, p, 41)
    assert cloak.charge == 0
    _turn(g, p, 2)
    assert cloak.charge == 1


def test_cloak_recharge_pauses_while_hiding_and_unequipped_needs_light_cloak(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.level = 0
    cloak.charge = 1
    g.tick_rogue(p, 0.0)
    g.toggle_cloak_stealth(p.id)
    cloak.partial_charge = 0.0
    _turn(g, p, 2)
    assert cloak.partial_charge == 0.0
    g.toggle_cloak_stealth(p.id)
    p.unequip_item(cloak.id)
    _turn(g, p, 5)
    assert cloak.partial_charge == 0.0
    _pts(p, **{Talent.LIGHT_CLOAK: 3})
    _turn(g, p, 5)
    assert cloak.partial_charge == pytest.approx(5 * 0.75 / (45 - (cloak.charge_cap - cloak.charge)))


def test_light_cloak_lets_the_cloak_hide_unequipped_and_keeps_stealth(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    p.unequip_item(cloak.id)
    assert "STEALTH" not in cloak.actions(p)
    assert g.toggle_cloak_stealth(p.id) is False
    _pts(p, **{Talent.LIGHT_CLOAK: 1})
    assert "STEALTH" in cloak.actions(p)
    assert g.toggle_cloak_stealth(p.id) is True
    _turn(g, p)
    assert p.has_buff(CLOAK_STEALTH)


def test_unequipping_the_cloak_ends_the_stealth_without_light_cloak(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    g.toggle_cloak_stealth(p.id)
    p.unequip_item(cloak.id)
    _turn(g, p)
    assert not p.has_buff(CLOAK_STEALTH) and p.invisible == 0


def test_light_cloak_unequipped_charge_api_is_scaled(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.charge = 0
    p.unequip_item(cloak.id)
    _pts(p, **{Talent.LIGHT_CLOAK: 3})
    cloak.recharge(p, 4.0)
    assert cloak.partial_charge == pytest.approx(0.25 * 4 * 0.75)


def test_cloak_stealth_ticks_in_real_time_rooms_too():
    g, floor = _room()
    p = _rogue(g)
    cloak = p.belongings.artifact
    cloak.charge = 3
    g.toggle_cloak_stealth(p.id)
    for _ in range(int(1.2 / TICK_DURATION)):
        g.update_tick()
    assert cloak.charge == 2


# --- Preparation -----------------------------------------------------------------

def test_invisibility_starts_preparation_for_an_assassin_only(room):
    g, floor, p = room
    p.add_buff("invisibility", duration=10.0)
    assert not p.has_buff(PREPARATION)
    p.remove_buff("invisibility")
    p.subclass_info.subclass = Subclass.ASSASSIN
    p.add_buff("invisibility", duration=10.0)
    assert p.has_buff(PREPARATION)


def test_preparation_counts_turns_and_ends_when_visible(room):
    g, floor, p = room
    p.subclass_info.subclass = Subclass.ASSASSIN
    p.add_buff("invisibility", duration=100.0)
    _turn(g, p, 5)
    assert get_buff(p.buffs, PREPARATION).state.turns_invis == 5
    assert preparation_level(p) == 2
    p.remove_buff("invisibility")
    _turn(g, p)
    assert not p.has_buff(PREPARATION)


def test_preparation_levels_and_tables():
    assert [prep_level(t) for t in (0, 1, 2, 3, 4, 5, 8, 9, 20)] == [0, 0, 0, 1, 1, 2, 2, 3, 3]
    assert PREP_KO_THRESHOLDS[3][3] == 1.0
    assert PREP_BLINK_RANGES[3][3] == 10


def _assassin(p, turns):
    p.subclass_info.subclass = Subclass.ASSASSIN
    p.add_buff("invisibility", duration=999.0)
    get_buff(p.buffs, PREPARATION).state.turns_invis = turns


def test_preparation_damage_is_the_best_roll_boosted(room):
    g, floor, p = room
    _assassin(p, 9)
    buff = get_buff(p.buffs, PREPARATION)
    rolls = iter([9, 6])
    assert buff_type(PREPARATION).attack_damage_roll(p, buff, 4, lambda: next(rolls)) == 14
    get_buff(p.buffs, PREPARATION).state.turns_invis = 1
    assert buff_type(PREPARATION).attack_damage_roll(p, buff, 10, lambda: 1 / 0) == 11


def test_preparation_ko_uses_level_points_and_boss_divisor(room):
    g, floor, p = room
    _assassin(p, 9)
    buff = get_buff(p.buffs, PREPARATION)
    bt = buff_type(PREPARATION)
    mob = _mob(g, floor, hp=10, max_hp=20)
    assert bt.attack_ko(p, buff, mob) is False
    mob.hp = 9
    assert bt.attack_ko(p, buff, mob) is True
    _pts(p, **{Talent.ENHANCED_LETHALITY: 3})
    mob.hp, mob.max_hp = 19, 20
    assert bt.attack_ko(p, buff, mob) is True
    mob.properties = ['BOSS']
    assert bt.attack_ko(p, buff, mob) is False
    mob.hp = 3
    assert bt.attack_ko(p, buff, mob) is True


def test_preparation_ko_finishes_a_wounded_foe_after_the_blow(room, monkeypatch):
    g, floor, p = room
    p.attack_skill = 100
    _assassin(p, 9)
    mob = _mob(g, floor, hp=50, max_hp=100)
    mob.hp = 49
    _fixed_damage(p, monkeypatch)
    res = resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert res.get("ko") is True
    assert not mob.is_alive and p.invisible == 0 and not p.has_buff(PREPARATION)


def test_preparation_ko_does_not_need_a_surprised_foe(room, monkeypatch):
    g, floor, p = room
    p.attack_skill = 100
    _assassin(p, 9)
    mob = _mob(g, floor, hp=40, max_hp=100, ai_state="hunting")
    mob.enemy_seen[p.id] = True
    _fixed_damage(p, monkeypatch)
    res = resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert res.get("ko") is True


def test_preparation_applies_to_thrown_weapons_too(room):
    g, floor, p = room
    p.attack_skill = 100
    _assassin(p, 9)
    mob = _mob(g, floor, hp=40, max_hp=100)
    knife = next(i for i in p.belongings.backpack.items if i.name == "Throwing Knife")
    res = resolve_ranged_attack(p, mob, knife, {}, mob.pos.x, mob.pos.y, damage_roll=1)
    assert res.get("ko") is True


def test_preparation_blink_distance_follows_level_and_reach(room):
    g, floor, p = room
    _assassin(p, 9)
    assert preparation_blink_distance(p) == 4
    _pts(p, **{Talent.ASSASSINS_REACH: 3})
    assert preparation_blink_distance(p) == 10


def test_preparation_strike_blinks_and_attacks(either):
    g, floor, p = either
    _assassin(p, 9)
    mob = _mob(g, floor, x=9, y=5, hp=500)
    p.attack_skill = 100
    assert g.preparation_strike(p.id, 9, 5) is True
    assert (p.pos.x, p.pos.y) == (8, 5)
    assert mob.hp < 500
    assert p.invisible == 0


def test_preparation_strike_out_of_reach_or_blind_costs_no_time():
    g, floor = _room(TurnBasedGameInstance)
    p = _rogue(g)
    g.update_tick(TICK_DURATION)
    _assassin(p, 1)
    _mob(g, floor, x=15, y=5)
    _clear_spent(g, p)
    assert g.preparation_strike(p.id, 15, 5) is False
    assert _spent(g, p) == 0.0
    assert (p.pos.x, p.pos.y) == (5, 5)
    _clear_spent(g, p)
    assert g.preparation_strike(p.id, 3, 3) is False
    assert _spent(g, p) == 0.0


def test_preparation_strike_is_a_refusable_turn_action():
    from app.engine.turn.actions import build_turn_action
    from app.schemas import messages as msg
    g, floor = _room(TurnBasedGameInstance)
    p = _rogue(g)
    action = build_turn_action(g, p, msg.PreparationStrike(type="PREPARATION_STRIKE", target_x=1, target_y=1))
    assert action.refund_on_refusal is True


def test_preparation_strike_needs_the_preparation_buff(room):
    g, floor, p = room
    _mob(g, floor, x=7, y=5)
    assert g.preparation_strike(p.id, 7, 5) is False


# --- Bounty Hunter --------------------------------------------------------------------

def test_bounty_hunter_tracker_raises_loot_chance_by_preparation_level(room, monkeypatch):
    g, floor, p = room
    p.attack_skill = 100
    _pts(p, **{Talent.BOUNTY_HUNTER: 2})
    _assassin(p, 9)
    mob = _mob(g, floor, hp=900, max_hp=900)
    _fixed_damage(p, monkeypatch)
    resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert p.has_buff("bounty_hunter_tracker")
    assert fold_buffs(p, "loot_chance", 0.0) == pytest.approx(0.02 * 2 ** 3 * 2)
    run_buff_upkeep(g, p, floor, 1, True, TICK_DURATION)
    assert not p.has_buff("bounty_hunter_tracker")
    assert fold_buffs(p, "loot_chance", 0.0) == 0.0


def test_bounty_hunter_scales_the_loot_roll_of_the_hero_who_struck(room, monkeypatch):
    from app.engine.systems import loot
    g, floor, p = room
    mob = _mob(g, floor)
    mob.loot_table = [loot.DropEntry(item_kind="gold", chance=0.5)]
    seen = []
    monkeypatch.setattr(loot.random, "random", lambda: seen.append(1) or 0.52)
    assert loot.roll_drops(mob, {}, 0, 0, players=[p]) == []
    tracker = add_buff(p.buffs, "bounty_hunter_tracker", 0.0)
    tracker.state.attack_level = 3
    _pts(p, **{Talent.BOUNTY_HUNTER: 1})
    drops = loot.roll_drops(mob, {}, 0, 0, players=[p])
    assert len(drops) == 1


# --- Momentum -------------------------------------------------------------------------------

def _freerunner(p):
    p.subclass_info.subclass = Subclass.FREERUNNER


def test_momentum_builds_per_step_for_freerunners_only(room):
    g, floor, p = room
    g.gain_momentum(p)
    assert not p.has_buff(MOMENTUM) and p.momentum_stacks == 0
    _freerunner(p)
    for _ in range(3):
        g.gain_momentum(p)
    assert p.momentum_stacks == 3
    for _ in range(20):
        g.gain_momentum(p)
    assert p.momentum_stacks == 10


def test_momentum_decays_by_two_thirds_once_per_idle_turn(room):
    g, floor, p = room
    _freerunner(p)
    for _ in range(10):
        g.gain_momentum(p)
    _turn(g, p)
    assert p.momentum_stacks == 10
    seen = []
    for _ in range(6):
        _turn(g, p)
        seen.append(p.momentum_stacks)
    assert seen == [7, 5, 3, 2, 1, 0]


def test_momentum_gain_is_a_move_per_turn_in_both_modes(either):
    g, floor, p = either
    _freerunner(p)
    for _ in range(3):
        g.gain_momentum(p)
        _turn(g, p)
    assert p.momentum_stacks == 3


def test_freerun_spends_the_stacks_for_double_speed_and_evasion(room):
    g, floor, p = room
    _freerunner(p)
    _pts(p, **{Talent.EVASIVE_ARMOR: 2})
    p.level = 10
    for _ in range(4):
        g.gain_momentum(p)
    base_speed = p.get_movement_speed()
    base_evasion = p.get_effective_defense_skill()
    assert g.trigger_momentum(p.id) is True
    state = get_buff(p.buffs, MOMENTUM).state
    assert (state.freerun_turns, state.freerun_cooldown, state.stacks) == (8, 26, 0)
    assert p.get_movement_speed() == pytest.approx(base_speed * 2)
    excess = max(0, p.get_effective_strength() - p.belongings.armor.strength_requirement)
    assert p.get_effective_defense_skill() == base_evasion + 5 + excess * 2
    for _ in range(8):
        _turn(g, p)
    assert p.get_movement_speed() == pytest.approx(base_speed)
    assert state.freerun_cooldown == 26 - 8


def test_no_stacks_while_freerunning_or_resting(room):
    g, floor, p = room
    _freerunner(p)
    g.gain_momentum(p)
    g.gain_momentum(p)
    activate_momentum(p)
    g.gain_momentum(p)
    assert p.momentum_stacks == 0
    state = get_buff(p.buffs, MOMENTUM).state
    state.freerun_turns = 0
    g.gain_momentum(p)
    assert p.momentum_stacks == 0
    state.freerun_cooldown = 0
    g.gain_momentum(p)
    assert p.momentum_stacks == 1


def test_trigger_momentum_without_stacks_does_nothing(room):
    g, floor, p = room
    _freerunner(p)
    assert g.trigger_momentum(p.id) is False


def test_trigger_momentum_is_a_free_turn_action():
    from app.engine.turn.actions import build_turn_action
    from app.schemas import messages as msg
    g, floor = _room(TurnBasedGameInstance)
    p = _rogue(g)
    action = build_turn_action(g, p, msg.TriggerMomentum(type="TRIGGER_MOMENTUM"))
    assert action.cost == 0.0


def test_speedy_stealth_builds_stacks_while_invisible_and_rested(room):
    g, floor, p = room
    _freerunner(p)
    _pts(p, **{Talent.SPEEDY_STEALTH: 1})
    g.gain_momentum(p)
    p.add_buff("invisibility", duration=999.0)
    state = get_buff(p.buffs, MOMENTUM).state
    _turn(g, p)
    assert state.stacks == 3
    _turn(g, p)
    assert state.stacks == 5
    state.freerun_cooldown = 5
    _turn(g, p)
    assert state.stacks == 3


def test_speedy_stealth_without_momentum_buff_does_nothing(room):
    g, floor, p = room
    _freerunner(p)
    _pts(p, **{Talent.SPEEDY_STEALTH: 1})
    p.add_buff("invisibility", duration=999.0)
    _turn(g, p, 3)
    assert p.momentum_stacks == 0


def test_speedy_stealth_two_points_freeze_the_run_while_invisible(room):
    g, floor, p = room
    _freerunner(p)
    _pts(p, **{Talent.SPEEDY_STEALTH: 2})
    for _ in range(2):
        g.gain_momentum(p)
    activate_momentum(p)
    state = get_buff(p.buffs, MOMENTUM).state
    p.add_buff("invisibility", duration=999.0)
    _turn(g, p, 3)
    assert state.freerun_turns == 4
    p.remove_buff("invisibility")
    _turn(g, p)
    assert state.freerun_turns == 3


def test_speedy_stealth_three_points_double_the_speed_while_invisible(room):
    g, floor, p = room
    _freerunner(p)
    _pts(p, **{Talent.SPEEDY_STEALTH: 3})
    g.gain_momentum(p)
    base = p.get_movement_speed()
    p.add_buff("invisibility", duration=999.0)
    assert p.get_movement_speed() == pytest.approx(base * 2)


def test_projectile_momentum_boosts_thrown_accuracy_and_damage_only_while_freerunning(room):
    g, floor, p = room
    _freerunner(p)
    _pts(p, **{Talent.PROJECTILE_MOMENTUM: 2})
    g.gain_momentum(p)
    assert fold_buffs(p, "accuracy", 10, True) == 10
    assert fold_buffs(p, "missile_damage_roll", 10) == 10
    activate_momentum(p)
    assert fold_buffs(p, "accuracy", 10, True) == 20
    assert fold_buffs(p, "accuracy", 10, False) == 10
    assert fold_buffs(p, "missile_damage_roll", 10) == 13


# --- Cached Rations ----------------------------------------------------------------------

def test_cached_rations_no_longer_heals(room):
    g, floor, p = room
    _pts(p, **{Talent.CACHED_RATIONS: 2})
    p.hp = 5
    g.on_food_eaten(p, Food(id="f", name="Food"))
    assert p.hp == 5 and p.heal_left == 0


def test_cached_rations_drop_supply_ration_chests_with_its_own_counter():
    g = GameInstance("cached-rations", seed="12345")
    p = g.add_player("r", "Rogue", "rogue")
    _pts(p, **{Talent.CACHED_RATIONS: 2})
    assert cached_rations_dropped(p) == 0
    for depth in range(1, 9):
        g._get_or_create_floor(depth)
    dropped = cached_rations_dropped(p)
    assert 2 <= dropped <= 2 + 2 * 2 and dropped % 2 == 0
    found = 0
    for floor in g.floors.values():
        for item in floor.items.values():
            contents = getattr(item, "contents", None) or []
            if any(getattr(c, "kind", "") == "supply_ration" for c in contents):
                found += 1
    assert found >= dropped // 2 - 1 and found >= 1


def test_cached_rations_do_nothing_without_the_talent():
    g = GameInstance("cached-rations", seed="12345")
    p = g.add_player("r", "Rogue", "rogue")
    for depth in range(1, 6):
        g._get_or_create_floor(depth)
    assert not p.has_buff(CACHED_RATIONS_DROPPED)


# --- Thief's Intuition ---------------------------------------------------------------------

def _ring(**kw):
    return RingOfHaste(id="ring1", name="Ring of Haste", **kw)


def test_thiefs_intuition_recognises_equipped_rings_and_identifies_at_two(room):
    g, floor, p = room
    ring = _ring()
    p.belongings.backpack.items.append(ring)
    _pts(p, **{Talent.THIEFS_INTUITION: 1})
    p.equip_item(ring.id)
    assert ring.kind in p.discovered_kinds
    assert not ring.is_identified()
    ring2 = _ring()
    ring2.id = "ring2"
    p.belongings.backpack.items.append(ring2)
    _pts(p, **{Talent.THIEFS_INTUITION: 2})
    p.equip_item(ring2.id)
    assert ring2.is_identified()


def test_thiefs_intuition_two_points_recognise_collected_rings(room):
    g, floor, p = room
    ring = _ring()
    _pts(p, **{Talent.THIEFS_INTUITION: 1})
    p.add_to_inventory(ring)
    assert ring.kind not in p.discovered_kinds
    _pts(p, **{Talent.THIEFS_INTUITION: 2})
    other = _ring()
    other.id = "ring3"
    p.add_to_inventory(other)
    assert other.kind in p.discovered_kinds


def test_thiefs_intuition_upgrade_recognises_carried_rings(room):
    g, floor, p = room
    ring = _ring()
    p.belongings.backpack.items.append(ring)
    _pts(p, **{Talent.THIEFS_INTUITION: 2})
    talent_impl(Talent.THIEFS_INTUITION, "rogue").on_upgraded(p, 2, g)
    assert ring.kind in p.discovered_kinds


def test_thiefs_intuition_speeds_up_ring_identification(room):
    g, floor, p = room
    ring = _ring(levels_to_id=1.0)
    p.belongings.backpack.items.append(ring)
    p.equip_item(ring.id)
    _pts(p, **{Talent.THIEFS_INTUITION: 1})
    ring.levels_to_id = 3.0
    p._try_id_rings()
    assert ring.levels_to_id == 1.0


# --- Sucker Punch -----------------------------------------------------------------------------

def test_sucker_punch_adds_damage_once_per_foe_without_a_stagger(room, monkeypatch):
    g, floor, p = room
    p.attack_skill = 100
    _pts(p, **{Talent.SUCKER_PUNCH: 2})
    p.add_buff("invisibility", duration=99.0)
    mob = _mob(g, floor, hp=500, max_hp=500)
    monkeypatch.setattr("app.engine.game.talent_types.rogue.random.randint", lambda a, b: b)
    res = resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert res["surprise"] and mob.has_buff("sucker_punch_tracker")
    assert not mob.has_buff("stagger")
    first = res["damage"]
    p.add_buff("invisibility", duration=99.0)
    res2 = resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert first >= 2
    assert res2["damage"] <= first


def test_sucker_punch_needs_surprise_and_the_talent(room):
    g, floor, p = room
    p.attack_skill = 100
    mob = _mob(g, floor, hp=500, max_hp=500)
    p.add_buff("invisibility", duration=99.0)
    resolve_melee_attack(p, mob, {}, p.pos.x, p.pos.y)
    assert not mob.has_buff("sucker_punch_tracker")
    _pts(p, **{Talent.SUCKER_PUNCH: 1})
    mob2 = _mob(g, floor, mid="m2", hp=500, max_hp=500, ai_state="hunting")
    mob2.enemy_seen[p.id] = True
    resolve_melee_attack(p, mob2, {}, p.pos.x, p.pos.y)
    assert not mob2.has_buff("sucker_punch_tracker")


# --- Protective Shadows ---------------------------------------------------------------------

def test_protective_shadows_grows_a_barrier_while_invisible(room):
    g, floor, p = room
    _pts(p, **{Talent.PROTECTIVE_SHADOWS: 2})
    p.add_buff("invisibility", duration=99.0)
    assert p.has_buff(PROTECTIVE_SHADOWS_TRACKER)
    seen = []
    for _ in range(8):
        _turn(g, p)
        shield = p.get_shield("barrier")
        seen.append(shield.amount if shield else 0)
    assert max(seen) == 5
    assert seen[0] == 1


def test_protective_shadows_one_point_grows_every_other_turn_to_three(room):
    g, floor, p = room
    _pts(p, **{Talent.PROTECTIVE_SHADOWS: 1})
    p.add_buff("invisibility", duration=99.0)
    seen = []
    for _ in range(8):
        _turn(g, p)
        shield = p.get_shield("barrier")
        seen.append(shield.amount if shield else 0)
    assert seen[:4] == [1, 1, 2, 2]
    assert max(seen) == 3


def test_protective_shadows_stops_when_visible_and_gives_no_damage_reduction(room):
    g, floor, p = room
    _pts(p, **{Talent.PROTECTIVE_SHADOWS: 2})
    p.add_buff("invisibility", duration=99.0)
    p.remove_buff("invisibility")
    _turn(g, p)
    assert not p.has_buff(PROTECTIVE_SHADOWS_TRACKER)
    p.add_buff("invisibility", duration=99.0)
    p.shields.clear()
    assert p.defense_proc(10, None, {}, 0, 0) == 10


def test_protective_shadows_upgrade_while_hidden_starts_the_tracker(room):
    g, floor, p = room
    p.add_buff("invisibility", duration=99.0)
    _pts(p, **{Talent.PROTECTIVE_SHADOWS: 1})
    talent_impl(Talent.PROTECTIVE_SHADOWS, "rogue").on_upgraded(p, 1, g)
    assert p.has_buff(PROTECTIVE_SHADOWS_TRACKER)


# --- Mystical Meal, Inscribed Stealth ------------------------------------------------------------

def test_mystical_meal_recharges_every_artifact(room):
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.charge = 0
    _pts(p, **{Talent.MYSTICAL_MEAL: 2})
    g.on_food_eaten(p, Food(id="f", name="Food"))
    assert cloak.charge == 1 and cloak.partial_charge == pytest.approx(0.25)


def test_mystical_meal_shortens_eating_and_spares_the_horn(room):
    from app.engine.entities.items.artifacts import HornOfPlenty
    from app.engine.entities.items.consumables import SupplyRation
    g, floor, p = room
    _pts(p, **{Talent.MYSTICAL_MEAL: 1})
    assert g.eating_time(p, Food(id="f", name="Food")) == 1.0
    assert g.eating_time(p, SupplyRation(id="s")) == 0.0
    cloak = p.belongings.artifact
    cloak.charge = 0
    horn = HornOfPlenty(id="h")
    horn.charge = 0
    p.belongings.backpack.items.append(horn)
    g.on_food_eaten(p, horn)
    assert horn.charge == 0 and horn.partial_charge == 0.0
    assert cloak.charge == 0 and cloak.partial_charge == pytest.approx(0.75)


def test_supply_ration_charges_a_carried_cloak(room):
    from app.engine.entities.items.consumables import SupplyRation
    g, floor, p = room
    cloak = p.belongings.artifact
    cloak.charge = 0
    p.unequip_item(cloak.id)
    g.on_food_eaten(p, SupplyRation(id="s"))
    assert cloak.charge == 1


def test_inscribed_stealth_hides_for_3_5_turns_and_stacks(room):
    g, floor, p = room
    _pts(p, **{Talent.INSCRIBED_STEALTH: 1})
    scroll = Scroll(id="s1", name="Scroll of Identify")
    p.belongings.backpack.items.append(scroll)
    from app.engine.entities.items.actions import action_read
    action_read(g, p, scroll)
    assert p.invisible > 0
    assert get_buff(p.buffs, "invisibility").remaining == pytest.approx(3.0)
    p.talents.fire("on_scroll_used", g, 2.0)
    assert get_buff(p.buffs, "invisibility").remaining == pytest.approx(9.0)


# --- Wide Search, Silent Steps, Rogue's Foresight --------------------------------------------------

def _search_cells(g, p):
    g.search(p.id)
    events = [e for e in g.events if e.get("type") == "SEARCH"]
    return events[-1]["data"]["cells"]


def test_rogue_searches_two_tiles_and_wide_search_adds_one(room):
    g, floor, p = room
    p.pos = Position(x=8, y=8)
    assert [10, 10] in _search_cells(g, p) and [11, 8] not in _search_cells(g, p)
    _pts(p, **{Talent.WIDE_SEARCH: 2})
    cells = _search_cells(g, p)
    assert [11, 11] in cells


def test_wide_search_one_point_is_circular(room):
    g, floor, p = room
    p.pos = Position(x=8, y=8)
    _pts(p, **{Talent.WIDE_SEARCH: 1})
    cells = _search_cells(g, p)
    assert [11, 8] in cells and [11, 11] not in cells


def test_other_classes_search_one_tile():
    g, floor = _room()
    w = g.add_player("w", "War", "warrior")
    w.pos = Position(x=8, y=8)
    w.floor_id = 1
    cells = _search_cells(g, w)
    assert [9, 9] in cells and [10, 8] not in cells


def test_silent_steps_hides_from_sleepers_at_distance(room):
    g, floor, p = room
    _pts(p, **{Talent.SILENT_STEPS: 1})
    assert p.talents.fold("mob_notice_chance", 0.5, 3) == 0.0
    assert p.talents.fold("mob_notice_chance", 0.5, 2) == 0.5
    _pts(p, **{Talent.SILENT_STEPS: 2})
    assert p.talents.fold("mob_notice_chance", 0.5, 2) == 0.0
    assert p.talents.fold("mob_notice_chance", 0.5, 1) == 0.5


def _foresight_floor(g, secret_rooms, feeling=False):
    floor = g._get_or_create_floor(2)
    floor.generation_meta["spd_generated"] = True
    floor.generation_meta["secret_rooms"] = secret_rooms
    floor.generation_meta["secrets_feeling"] = feeling
    return floor


def test_rogues_foresight_hints_at_a_secret_room_on_arrival(room):
    g, floor, p = room
    _pts(p, **{Talent.ROGUES_FORESIGHT: 2})
    _foresight_floor(g, 1)
    g.flush_events()
    g._move_player_to_floor(p, 2, TileType.STAIRS_UP)
    hints = [e for e in g.flush_events() if e["type"] == "MESSAGE" and "secret room" in e["data"].get("text", "")]
    assert len(hints) == 1


def test_rogues_foresight_stays_quiet_without_a_secret_room_or_with_a_secrets_feeling_short(room):
    g, floor, p = room
    _pts(p, **{Talent.ROGUES_FORESIGHT: 2})
    _foresight_floor(g, 0)
    g.flush_events()
    g._move_player_to_floor(p, 2, TileType.STAIRS_UP)
    assert not [e for e in g.flush_events() if "secret room" in e["data"].get("text", "")]
    _foresight_floor(g, 1, feeling=True)
    g._move_player_to_floor(p, 1, TileType.STAIRS_DOWN)
    g.flush_events()
    g._move_player_to_floor(p, 2, TileType.STAIRS_UP)
    assert not [e for e in g.flush_events() if "secret room" in e["data"].get("text", "")]


def test_rogues_foresight_one_point_hints_three_floors_in_four_by_the_level_seed(room):
    g, floor, p = room
    _pts(p, **{Talent.ROGUES_FORESIGHT: 1})
    results = set()
    for seed in range(40):
        g.master_seed = seed * 7919
        _foresight_floor(g, 1)
        g.flush_events()
        g._move_player_to_floor(p, 2, TileType.STAIRS_UP)
        first = bool([e for e in g.flush_events() if "secret room" in e["data"].get("text", "")])
        g._move_player_to_floor(p, 1, TileType.STAIRS_DOWN)
        g.flush_events()
        g._move_player_to_floor(p, 2, TileType.STAIRS_UP)
        again = bool([e for e in g.flush_events() if "secret room" in e["data"].get("text", "")])
        assert first == again
        results.add(first)
    assert results == {True, False}


# --- Enhanced Rings / Light Cloak ---------------------------------------------------------------------

def test_enhanced_rings_is_granted_by_artifact_use(room):
    g, floor, p = room
    _pts(p, **{Talent.ENHANCED_RINGS: 2})
    g.toggle_cloak_stealth(p.id)
    buff = get_buff(p.buffs, "enhanced_rings")
    assert buff is not None and buff.remaining == pytest.approx(6.0)


def test_enhanced_rings_needs_the_talent(room):
    g, floor, p = room
    g.toggle_cloak_stealth(p.id)
    assert not p.has_buff("enhanced_rings")


# --- Smoke Bomb ----------------------------------------------------------------------------------------

def _ability_rogue(g, floor, armor_ability, charge=100):
    p = _rogue(g)
    p.armor_ability = armor_ability
    p.armor_charge = charge
    return p


def test_smoke_bomb_blinks_and_costs_charge(either):
    g, floor, p = either
    p.armor_charge = 100
    _clear_spent(g, p) if isinstance(g, TurnBasedGameInstance) else None
    assert g.use_armor_ability(p.id, "smoke_bomb", 8, 5) is True
    assert (p.pos.x, p.pos.y) == (8, 5)
    assert p.armor_charge == 50
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == ACTOR_TICK


def test_smoke_bomb_heroic_energy_discounts_the_cost(room):
    g, floor, p = room
    p.armor_charge = 100
    _pts(p, **{Talent.HEROIC_ENERGY: 2})
    g.use_armor_ability(p.id, "smoke_bomb", 7, 5)
    assert p.armor_charge == pytest.approx(100 - 50 * 0.77)


def test_smoke_bomb_range_is_path_distance_six_in_sight(room):
    g, floor, p = room
    p.armor_charge = 100
    assert g.use_armor_ability(p.id, "smoke_bomb", 5, 12) is False
    assert p.armor_charge == 100
    for y in range(SIZE):
        floor.grid[y][8] = TileType.WALL
    floor.rebuild_flags()
    assert g.use_armor_ability(p.id, "smoke_bomb", 9, 5) is False
    assert p.armor_charge == 100
    assert g.use_armor_ability(p.id, "smoke_bomb", 5, 11) is True


def test_smoke_bomb_cannot_land_on_a_character_but_may_target_oneself(room):
    g, floor, p = room
    p.armor_charge = 100
    _mob(g, floor, x=8, y=5)
    assert g.use_armor_ability(p.id, "smoke_bomb", 8, 5) is False
    assert p.armor_charge == 100
    assert g.use_armor_ability(p.id, "smoke_bomb", 5, 5) is True
    assert p.armor_charge == 50


def test_smoke_bomb_rooted_hero_cannot_blink_but_can_target_self(room):
    g, floor, p = room
    p.armor_charge = 100
    p.add_buff("roots", duration=5.0)
    assert g.use_armor_ability(p.id, "smoke_bomb", 8, 5) is False
    assert p.armor_charge == 100


def test_smoke_bomb_refusal_costs_no_time():
    g, floor = _room(TurnBasedGameInstance)
    p = _rogue(g)
    g.update_tick(TICK_DURATION)
    p.armor_charge = 100
    _clear_spent(g, p)
    assert g.use_armor_ability(p.id, "smoke_bomb", 18, 18) is False
    assert _spent(g, p) == 0.0


def test_smoke_bomb_blinds_the_foes_next_to_where_the_hero_stood(room):
    g, floor, p = room
    p.armor_charge = 100
    near = _mob(g, floor, mid="near", x=6, y=5, ai_state="hunting")
    ally = _mob(g, floor, mid="ally", x=4, y=5, faction=Faction.PLAYER)
    far = _mob(g, floor, mid="far", x=10, y=5, ai_state="hunting")
    g.use_armor_ability(p.id, "smoke_bomb", 9, 5)
    assert near.has_buff("blindness") and near.ai_state == "wandering"
    assert get_buff(near.buffs, "blindness").remaining == pytest.approx(5.0)
    assert not ally.has_buff("blindness") and not far.has_buff("blindness")


def test_hasty_retreat_hastens_and_hides_for_067_plus_points(room):
    g, floor, p = room
    p.armor_charge = 100
    _pts(p, **{Talent.HASTY_RETREAT: 2})
    g.use_armor_ability(p.id, "smoke_bomb", 8, 5)
    assert get_buff(p.buffs, "haste").remaining == pytest.approx(2.67)
    assert get_buff(p.buffs, "invisibility").remaining == pytest.approx(2.67)
    assert p.invisible > 0


def test_body_replacement_leaves_a_log_where_the_hero_stood_and_kills_the_old_one(room):
    g, floor, p = room
    p.armor_charge = 100
    _pts(p, **{Talent.BODY_REPLACEMENT: 2})
    g.use_armor_ability(p.id, "smoke_bomb", 8, 5)
    logs = [m for m in floor.mobs.values() if m.type == "ninja_log" and m.is_alive]
    assert len(logs) == 1 and (logs[0].pos.x, logs[0].pos.y) == (5, 5) and logs[0].max_hp == 40
    p.armor_charge = 100
    g.use_armor_ability(p.id, "smoke_bomb", 8, 7)
    logs = [m for m in floor.mobs.values() if m.type == "ninja_log" and m.is_alive]
    assert len(logs) == 1 and (logs[0].pos.x, logs[0].pos.y) == (8, 5)


def test_shadow_step_is_cheaper_free_and_silent_while_invisible(either):
    g, floor, p = either
    p.armor_charge = 100
    _pts(p, **{Talent.SHADOW_STEP: 2, Talent.HASTY_RETREAT: 1, Talent.BODY_REPLACEMENT: 1})
    foe = _mob(g, floor, x=6, y=5, ai_state="hunting")
    p.add_buff("invisibility", duration=99.0)
    if isinstance(g, TurnBasedGameInstance):
        _clear_spent(g, p)
    g.use_armor_ability(p.id, "smoke_bomb", 8, 5)
    assert p.armor_charge == pytest.approx(100 - 50 * 0.84 ** 2)
    assert not foe.has_buff("blindness") and foe.ai_state == "hunting"
    assert not [m for m in floor.mobs.values() if m.type == "ninja_log"]
    assert not p.has_buff("haste")
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 0.0


# --- Death Mark ------------------------------------------------------------------------------------------

def _marked(g, floor, p, hp=40, **kw):
    mob = _mob(g, floor, x=7, y=5, hp=hp, max_hp=hp, **kw)
    p.armor_charge = 100
    assert g.use_armor_ability(p.id, "death_mark", 7, 5) is True
    return mob


def test_death_mark_marks_for_five_turns_at_a_free_action(either):
    g, floor, p = either
    if isinstance(g, TurnBasedGameInstance):
        _clear_spent(g, p)
    mob = _marked(g, floor, p)
    assert mob.has_buff(DEATH_MARK) and get_buff(mob.buffs, DEATH_MARK).remaining == pytest.approx(5.0)
    assert p.armor_charge == 75
    assert get_buff(mob.buffs, DEATH_MARK).state.initial_hp == 40
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 0.0


def test_death_mark_needs_a_visible_enemy(room):
    g, floor, p = room
    p.armor_charge = 100
    assert g.use_armor_ability(p.id, "death_mark", 7, 5) is False
    ally = _mob(g, floor, x=7, y=5, faction=Faction.PLAYER)
    assert g.use_armor_ability(p.id, "death_mark", 7, 5) is False
    assert not ally.has_buff(DEATH_MARK) and p.armor_charge == 100


def test_death_mark_amplifies_damage_by_a_quarter(room):
    g, floor, p = room
    mob = _marked(g, floor, p, hp=1000)
    base = _mob(g, floor, mid="plain", x=7, y=6, hp=1000)
    mob_dealt = fold_buffs(mob, "damage_taken_mult", 100)
    assert mob_dealt == 125
    assert fold_buffs(base, "damage_taken_mult", 100) == 100


def test_marked_foe_stays_up_at_zero_hp_and_dies_when_the_mark_runs_out(room):
    g, floor, p = room
    _pts(p, **{Talent.DEATHLY_DURABILITY: 2})
    mob = _marked(g, floor, p, hp=40)
    exp_before = p.experience
    mob.take_damage(500)
    assert mob.hp == 0 and mob.is_alive
    run_buff_upkeep(g, mob, floor, 1, False, 4.0)
    assert mob.is_alive
    run_buff_upkeep(g, mob, floor, 1, False, 1.5)
    assert not mob.is_alive
    shield = p.get_shield("barrier")
    assert shield is not None and shield.amount == round(40 * 0.125 * 2)
    assert p.experience > exp_before or p.level > 1


def test_deathly_durability_needs_the_talent_and_an_enemy(room):
    g, floor, p = room
    mob = _marked(g, floor, p, hp=40)
    mob.take_damage(500)
    run_buff_upkeep(g, mob, floor, 1, False, 6.0)
    assert not mob.is_alive and p.get_shield("barrier") is None


def test_fear_the_reaper_strikes_when_the_marked_foe_reaches_zero(room):
    g, floor, p = room
    _pts(p, **{Talent.FEAR_THE_REAPER: 4})
    mob = _marked(g, floor, p, hp=40)
    near = _mob(g, floor, mid="near", x=7, y=8)
    far = _mob(g, floor, mid="far", x=7, y=15)
    mob.take_damage(500)
    run_buff_upkeep(g, mob, floor, 1, False, 0.1)
    for victim in (mob, near):
        assert victim.has_buff("cripple") and victim.has_buff("terror")
    assert not far.has_buff("cripple")


def test_fear_the_reaper_levels(room):
    g, floor, p = room
    _pts(p, **{Talent.FEAR_THE_REAPER: 1})
    mob = _marked(g, floor, p, hp=40)
    near = _mob(g, floor, mid="near", x=7, y=8)
    mob.take_damage(500)
    run_buff_upkeep(g, mob, floor, 1, False, 0.1)
    assert mob.has_buff("cripple") and not mob.has_buff("terror") and not near.has_buff("cripple")
    _pts(p, **{Talent.FEAR_THE_REAPER: 3})
    mob2 = _mob(g, floor, mid="m2", x=9, y=9, hp=40, max_hp=40)
    near2 = _mob(g, floor, mid="near2", x=9, y=11)
    state_mark = add_buff(mob2.buffs, DEATH_MARK, 5.0)
    state_mark.state.caster = p
    mob2.take_damage(500)
    run_buff_upkeep(g, mob2, floor, 1, False, 0.1)
    assert mob2.has_buff("terror") and near2.has_buff("cripple") and not near2.has_buff("terror")


def test_double_mark_makes_the_second_cast_in_the_same_instant_cheaper(room):
    g, floor, p = room
    _pts(p, **{Talent.DOUBLE_MARK: 2})
    _mob(g, floor, mid="a", x=7, y=5)
    _mob(g, floor, mid="b", x=7, y=6)
    p.armor_charge = 100
    g.use_armor_ability(p.id, "death_mark", 7, 5)
    assert p.armor_charge == 75
    assert get_buff(p.buffs, DOUBLE_MARK_TRACKER).remaining == pytest.approx(0.01)
    g.use_armor_ability(p.id, "death_mark", 7, 6)
    assert p.armor_charge == pytest.approx(75 - 25 * 0.707 ** 2)
    assert not p.has_buff(DOUBLE_MARK_TRACKER)


def test_double_mark_window_closes_when_time_passes(room):
    g, floor, p = room
    _pts(p, **{Talent.DOUBLE_MARK: 2})
    _mob(g, floor, mid="a", x=7, y=5)
    p.armor_charge = 100
    g.use_armor_ability(p.id, "death_mark", 7, 5)
    p.buffs.tick(TICK_DURATION)
    assert not p.has_buff(DOUBLE_MARK_TRACKER)


def test_death_mark_heroic_energy(room):
    g, floor, p = room
    _pts(p, **{Talent.HEROIC_ENERGY: 4})
    _mob(g, floor, x=7, y=5)
    p.armor_charge = 100
    g.use_armor_ability(p.id, "death_mark", 7, 5)
    assert p.armor_charge == pytest.approx(100 - 25 * 0.6)


# --- Shadow Clone ---------------------------------------------------------------------------------------------

def test_shadow_clone_summons_one_ally_costing_charge_and_a_turn(either):
    g, floor, p = either
    p.armor_charge = 100
    p.add_buff("invisibility", duration=99.0)
    if isinstance(g, TurnBasedGameInstance):
        _clear_spent(g, p)
    assert g.use_armor_ability(p.id, "shadow_clone") is True
    clones = [m for m in floor.mobs.values() if m.type == "shadow_clone"]
    assert len(clones) == 1 and clones[0].faction == "player"
    assert clones[0].max_hp == 80 and clones[0].defense_skill == p.level + 4
    assert clones[0].attack_skill == p.level + 9
    assert p.armor_charge == 65
    assert p.invisible == 0
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == ACTOR_TICK


def test_shadow_clone_is_not_summoned_twice(room):
    g, floor, p = room
    p.armor_charge = 100
    g.use_armor_ability(p.id, "shadow_clone")
    assert g.use_armor_ability(p.id, "shadow_clone") is False
    assert p.armor_charge == 65
    assert len([m for m in floor.mobs.values() if m.type == "shadow_clone"]) == 1


def test_shadow_clone_with_no_room_is_refused_for_free():
    g, floor = _room(TurnBasedGameInstance)
    p = _rogue(g, x=0, y=0)
    for y in range(SIZE):
        for x in range(SIZE):
            if (x, y) != (0, 0):
                floor.grid[y][x] = TileType.WALL
    floor.rebuild_flags()
    g.update_tick(TICK_DURATION)
    p.armor_charge = 100
    _clear_spent(g, p)
    assert g.use_armor_ability(p.id, "shadow_clone") is False
    assert p.armor_charge == 100 and _spent(g, p) == 0.0


def test_perfect_copy_shadow_blade_and_cloned_armor_scale_the_clone(room):
    g, floor, p = room
    p.armor_charge = 100
    p.level = 10
    _pts(p, **{Talent.PERFECT_COPY: 3, Talent.SHADOW_BLADE: 2, Talent.CLONED_ARMOR: 2})
    g.use_armor_ability(p.id, "shadow_clone")
    clone = next(m for m in floor.mobs.values() if m.type == "shadow_clone")
    assert clone.max_hp == 80 + round(0.1 * 3 * (15 + 5 * 10))
    assert clone.damage_min > 10 and clone.damage_max > 20


def test_shadow_clone_heroic_energy(room):
    g, floor, p = room
    p.armor_charge = 100
    _pts(p, **{Talent.HEROIC_ENERGY: 1})
    g.use_armor_ability(p.id, "shadow_clone")
    assert p.armor_charge == pytest.approx(100 - 35 * 0.88)


# --- wire and icons ------------------------------------------------------------------------------------------------

def test_wire_fields_carry_preparation_turns_and_momentum_stacks(room):
    g, floor, p = room
    _assassin(p, 4)
    assert p.model_dump()["prep_turns"] == 4
    _freerunner(p)
    g.gain_momentum(p)
    assert p.model_dump()["momentum_stacks"] == 1
    assert "prep_seconds" not in p.model_dump()


def test_buff_icons_show_the_rogue_buffs(room):
    g, floor, p = room
    _assassin(p, 3)
    _freerunner(p)
    g.gain_momentum(p)
    g.toggle_cloak_stealth(p.id)
    from app.engine.game.buff_icons import collect_effects
    keys = {e.key for e in collect_effects(p)}
    assert {"preparation", "momentum", "cloak_stealth"} <= keys


# --- follow-ups from the mage phase ---------------------------------------------------------------------------------------

def test_elemental_blast_transfusion_heals_a_mob_ally_without_crashing():
    from app.engine.game.elemental_blast import _transfuse_ally
    g, floor = _room()
    g.add_player("m", "Mage", "mage")
    ally = _mob(g, floor, faction=Faction.PLAYER, hp=10, max_hp=40)
    _transfuse_ally(g, floor, ally, 1.0)
    assert ally.hp > 10
    ally.hp = ally.max_hp
    _transfuse_ally(g, floor, ally, 1.0)
    assert ally.get_shield("barrier") is not None
