"""Mage talents and subclasses against SPD: tier 1-3 talents, Battlemage,
Warlock (Soul Mark), in real-time and turn rooms.

Java references: actors/hero/Talent.java, items/wands/Wand.java,
items/weapon/melee/MagesStaff.java, actors/buffs/SoulMark.java,
actors/mobs/Mob.java, actors/Char.java."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.consumables import Food
from app.engine.entities.items.equip import Staff
from app.engine.entities.items.scrolls import Scroll
from app.engine.entities.mobs import Rat, Wraith
from app.engine.entities.player import CharacterClass
from app.engine.entities.talent_enum import Subclass, Talent
from app.engine.entities.talent_type import talent_impl
from app.engine.entities.wands import (
    DamageWand,
    WandOfFireblast,
    WandOfLightning,
    WandOfMagicMissile,
)
from app.engine.entities.items.actions import action_read
from app.engine.game import buff_types
from app.engine.game.buff_types.mage import (
    aware_char_ids,
    aware_of,
    mark_target,
    proc_chance_multiplier,
)
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import TICK_DURATION
from app.engine.turn.instance import TurnBasedGameInstance
from app.engine.manager import GameInstance

SIZE = 20


def _room(cls=None, **kw):
    g = (cls or GameInstance)("mage-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _mage(g, x=5, y=5, pid="m"):
    p = g.add_player(pid, "Mage", CharacterClass.MAGE)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.last_attack_time = 0.0
    return p


def _mob(g, floor, mid="m1", x=8, y=5, hp=200, faction=Faction.DUNGEON, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0,
              dr_min=0, dr_max=0, faction=faction, **kw)
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _pts(p, **talents):
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts


def _staff(p) -> Staff:
    return p.belongings.weapon


def _zap(g, p, x=8, y=5):
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, _staff(p).id, x, y)


@pytest.fixture
def fixed_wand_damage(monkeypatch):
    monkeypatch.setattr(DamageWand, "damage_roll", lambda self, lvl: 5)


@pytest.fixture
def room():
    g, floor = _room()
    p = _mage(g)
    mob = _mob(g, floor)
    return g, floor, p, mob


def _eat(g, p):
    g.on_food_eaten(p, Food(id="food", name="Food"))


# --- Empowering Meal / Energizing Meal ---------------------------------------

def test_empowering_meal_boost_is_one_plus_points_for_three_zaps(room, fixed_wand_damage):
    g, floor, p, mob = room
    p.belongings.weapon = None
    wand = WandOfMagicMissile(id="loose", level_known=True)
    wand.charges = 6
    p.belongings.backpack.collect(wand)
    _pts(p, **{Talent.EMPOWERING_MEAL: 2})
    _eat(g, p)
    buff = p.get_buff("wand_empower")
    assert (buff.state.dmg_boost, buff.level) == (3, 3)
    for expected_left in (2, 1):
        before = mob.hp
        p.last_attack_time = 0.0
        g.perform_ranged_attack(p.id, wand.id, 8, 5)
        assert before - mob.hp == 5 + 3
        assert p.get_buff("wand_empower").level == expected_left
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, wand.id, 8, 5)
    assert p.get_buff("wand_empower") is None
    before = mob.hp
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, wand.id, 8, 5)
    assert before - mob.hp == 5


def test_empowering_meal_keeps_the_larger_shot_count(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.EMPOWERING_MEAL: 1})
    _eat(g, p)
    p.get_buff("wand_empower").level = 1
    _eat(g, p)
    assert p.get_buff("wand_empower").level == 3


def test_energizing_meal_prolongs_recharging_by_two_plus_three_per_point(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.ENERGIZING_MEAL: 2})
    p.add_buff("recharging", duration=20.0)
    _eat(g, p)
    assert p.get_buff("recharging").remaining == 20.0
    p.remove_buff("recharging")
    _eat(g, p)
    assert p.get_buff("recharging").remaining == 8.0


# --- Scholar's Intuition -------------------------------------------------------

def test_scholars_intuition_identifies_a_wand_on_its_first_zap_at_two_points(room):
    g, floor, p, mob = room
    wand = _staff(p).imbued_wand
    wand.level_known = wand.cursed_known = False
    _pts(p, **{Talent.SCHOLARS_INTUITION: 1})
    _zap(g, p)
    assert not wand.is_identified()
    _pts(p, **{Talent.SCHOLARS_INTUITION: 2})
    _zap(g, p)
    assert wand.is_identified()


# --- Lingering Magic -------------------------------------------------------------

def test_lingering_magic_adds_one_or_two_damage_to_the_next_hit_only(room, monkeypatch):
    g, floor, p, mob = room
    _pts(p, **{Talent.LINGERING_MAGIC: 1})
    _zap(g, p)
    tracker = p.get_buff("lingering_magic_tracker")
    assert tracker is not None and tracker.remaining == 5.0
    mob.hp = 200
    _zap(g, p)
    assert p.get_buff("lingering_magic_tracker") is not None
    calls = []
    monkeypatch.setattr(random, "randint", lambda a, b: calls.append((a, b)) or b)
    mob.pos = Position(x=6, y=5)
    p.last_attack_time = 0.0
    g.attack_mob(p.id, "m1")
    assert (1, 2) in calls
    assert p.get_buff("lingering_magic_tracker") is None


def test_lingering_magic_is_set_by_any_wand_the_hero_zaps(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.LINGERING_MAGIC: 2})
    wand = WandOfMagicMissile(id="loose", level_known=True)
    p.belongings.backpack.collect(wand)
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, wand.id, 8, 5)
    assert p.get_buff("lingering_magic_tracker") is not None


# --- Backup Barrier ----------------------------------------------------------------

def test_backup_barrier_mage_only_shields_for_the_staffs_wand(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.BACKUP_BARRIER: 2})
    loose = WandOfMagicMissile(id="loose", level_known=True)
    loose.charges = 1
    p.belongings.backpack.collect(loose)
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, loose.id, 8, 5)
    assert p.get_shield("barrier") is None
    _staff(p).imbued_wand.charges = 1
    _zap(g, p)
    assert p.get_shield("barrier").amount == 5


def test_backup_barrier_is_the_barrier_buff_and_decays():
    g, floor = _room()
    p = _mage(g)
    _mob(g, floor)
    _pts(p, **{Talent.BACKUP_BARRIER: 1})
    _staff(p).imbued_wand.charges = 1
    _zap(g, p)
    shield = p.get_shield("barrier")
    assert (shield.amount, shield.priority, shield.decay) == (3, 0, 0)


def test_metamorphed_backup_barrier_follows_the_highest_level_wand():
    g, floor = _room()
    hero = g.add_player("w", "Warrior", CharacterClass.WARRIOR)
    hero.pos = Position(x=5, y=5)
    hero.floor_id = 1
    _mob(g, floor)
    _pts(hero, **{Talent.BACKUP_BARRIER: 1})
    weak = WandOfMagicMissile(id="weak", level=0, level_known=True)
    strong = WandOfMagicMissile(id="strong", level=2, level_known=True)
    weak.charges = strong.charges = 1
    hero.belongings.backpack.collect(weak)
    hero.belongings.backpack.collect(strong)
    hero.last_attack_time = 0.0
    g.perform_ranged_attack(hero.id, weak.id, 8, 5)
    assert hero.get_shield("barrier") is None
    hero.last_attack_time = 0.0
    g.perform_ranged_attack(hero.id, strong.id, 8, 5)
    assert hero.get_shield("barrier").amount == 3


def test_backup_barrier_has_a_variant_per_owner_class():
    owner = talent_impl(Talent.BACKUP_BARRIER, "mage")
    other = talent_impl(Talent.BACKUP_BARRIER, "warrior")
    assert type(owner) is not type(other)


# --- Inscribed Power ----------------------------------------------------------------

def test_inscribed_power_empowers_one_plus_points_zaps_by_two_levels(room, monkeypatch):
    g, floor, p, mob = room
    _pts(p, **{Talent.INSCRIBED_POWER: 2})
    scroll = Scroll(id="s1", name="Scroll")
    p.add_to_inventory(scroll)
    action_read(g, p, scroll)
    assert p.get_buff("scroll_empower").level == 3
    levels = []
    wand = _staff(p).imbued_wand
    wand.charges = 5
    original = type(wand).damage_roll
    monkeypatch.setattr(type(wand), "damage_roll", lambda self, lvl: levels.append(lvl) or original(self, lvl))
    _zap(g, p)
    assert levels == [wand.level + 2]


def test_inscribed_power_factor_doubles_for_upgrade_style_scrolls(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.INSCRIBED_POWER: 1})
    p.talents.fire("on_scroll_used", g, 2.0)
    assert p.get_buff("scroll_empower").level == 4


# --- Wand Preservation ----------------------------------------------------------------

def test_wand_preservation_keeps_the_old_wand_at_level_zero_once(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.WAND_PRESERVATION: 1})
    staff = _staff(p)
    old = staff.imbued_wand
    staff.imbue_wand(WandOfFireblast(id="w2", level_known=True), p)
    assert old.level == 0
    assert p.belongings.get_item(old.id) is old
    assert p.get_buff("wand_preservation_counter") is not None
    second = staff.imbued_wand
    staff.imbue_wand(WandOfLightning(id="w3", level_known=True), p)
    assert p.belongings.get_item(second.id) is None


def test_wand_preservation_resets_each_level_only_at_two_points(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.WAND_PRESERVATION: 1})
    _staff(p).imbue_wand(WandOfFireblast(id="w2", level_known=True), p)
    p.earn_exp(p.max_exp())
    assert p.get_buff("wand_preservation_counter") is not None
    _pts(p, **{Talent.WAND_PRESERVATION: 2})
    p.earn_exp(p.max_exp())
    assert p.get_buff("wand_preservation_counter") is None


def test_wand_preservation_no_longer_saves_charges(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.WAND_PRESERVATION: 2})
    wand = _staff(p).imbued_wand
    wand.charges = 3
    monkey_random = random.random
    random.random = lambda: 0.0
    try:
        _zap(g, p)
    finally:
        random.random = monkey_random
    assert wand.charges == 2


# --- Arcane Vision -----------------------------------------------------------------------

def test_arcane_vision_keeps_a_zapped_char_in_sight_for_five_plus_five_per_point(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.ARCANE_VISION: 2})
    _zap(g, p)
    assert dict(p.get_buff("char_awareness").state.turns_left) == {mob.id: 15.0}
    assert list(aware_char_ids(p)) == [mob.id]


def test_char_awareness_counts_down_per_turn_and_ends():
    g, floor = _room()
    p = _mage(g)
    aware_of(p, "a", 2.0)
    aware_of(p, "b", 5.0)
    buff = p.get_buff("char_awareness")
    bt = buff_types.mage.CharAwareness()
    bt.player_turn(g, p, buff)
    bt.player_turn(g, p, buff)
    assert list(aware_char_ids(p)) == ["b"]
    for _ in range(3):
        bt.player_turn(g, p, buff)
    assert p.get_buff("char_awareness") is None


def test_arcane_vision_reveals_the_aware_chars_surroundings():
    g, floor = _room()
    p = _mage(g, x=2, y=2)
    far = _mob(g, floor, x=17, y=17)
    _pts(p, **{Talent.ARCANE_VISION: 1})
    assert far.id not in {m["id"] for m in g.get_state(p.id)["mobs"]}
    aware_of(p, far.id, 10.0)
    assert far.id in {m["id"] for m in g.get_state(p.id)["mobs"]}


# --- Shield Battery -----------------------------------------------------------------------

def test_shield_battery_turns_the_wands_charges_into_a_shield(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.SHIELD_BATTERY: 1})
    wand = _staff(p).imbued_wand
    wand.charges = 3
    hp_before = mob.hp
    _zap(g, p, p.pos.x, p.pos.y)
    assert wand.charges == 0
    assert p.get_shield("barrier").amount == round(p.get_total_max_hp() * 0.04 * 3)
    assert mob.hp == hp_before


def test_shield_battery_second_point_is_half_again():
    g, floor = _room()
    p = _mage(g)
    _pts(p, **{Talent.SHIELD_BATTERY: 2})
    _staff(p).imbued_wand.charges = 2
    _zap(g, p, p.pos.x, p.pos.y)
    assert p.get_shield("barrier").amount == round(p.get_total_max_hp() * 0.04 * 2 * 1.5)


def test_shield_battery_fizzles_under_magic_immunity(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.SHIELD_BATTERY: 2})
    wand = _staff(p).imbued_wand
    wand.charges = 2
    p.add_buff("magic_immune", duration=10.0)
    _zap(g, p, p.pos.x, p.pos.y)
    assert p.get_shield("barrier") is None and wand.charges == 2


def test_shield_battery_costs_the_zap_turn_in_a_turn_room_and_a_fizzle_is_free():
    g, floor = _room(TurnBasedGameInstance)
    p = _mage(g)
    _pts(p, **{Talent.SHIELD_BATTERY: 1})
    g.update_tick(TICK_DURATION)
    actor = g._player_actors[p.id]
    wand = _staff(p).imbued_wand
    p.add_buff("magic_immune", duration=10.0)
    actor.spent = None
    _zap(g, p, p.pos.x, p.pos.y)
    assert actor.spent == 0.0
    p.remove_buff("magic_immune")
    wand.charges = 2
    actor.spent = None
    _zap(g, p, p.pos.x, p.pos.y)
    assert p.get_shield("barrier") is not None
    assert actor.spent is None


# --- Desperate Power -------------------------------------------------------------------------

def test_desperate_power_raises_the_level_of_a_last_charge_zap(room, monkeypatch):
    g, floor, p, mob = room
    _pts(p, **{Talent.DESPERATE_POWER: 3})
    wand = _staff(p).imbued_wand
    levels = []
    original = type(wand).damage_roll
    monkeypatch.setattr(type(wand), "damage_roll", lambda self, lvl: levels.append(lvl) or original(self, lvl))
    wand.charges = 2
    _zap(g, p)
    wand.charges = 1
    _zap(g, p)
    assert levels == [wand.level, wand.level + 3]
    assert getattr(wand, "_empower_bonus", 0) == 0


# --- Ally Warp ----------------------------------------------------------------------------------

def _ally(g, floor, x, y):
    return _mob(g, floor, mid="ally", x=x, y=y, faction=Faction.PLAYER)


def test_ally_warp_range_is_two_tiles_per_point(room):
    g, floor, p, mob = room
    assert p.talents.fold("ally_interact_range", 1) == 1
    _pts(p, **{Talent.ALLY_WARP: 3})
    assert p.talents.fold("ally_interact_range", 1) == 6


def test_ally_warp_swaps_places_with_an_ally_in_range(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.ALLY_WARP: 2})
    ally = _ally(g, floor, 9, 5)
    g.ally_interact(p.id, ally.id)
    assert (p.pos.x, ally.pos.x) == (9, 5)


def test_ally_warp_does_nothing_out_of_range_unreachable_or_for_enemies(room):
    g, floor, p, mob = room
    _pts(p, **{Talent.ALLY_WARP: 1})
    far = _ally(g, floor, 9, 5)
    g.ally_interact(p.id, far.id)
    assert p.pos.x == 5
    g.ally_interact(p.id, mob.id)
    assert p.pos.x == 5
    _pts(p, **{Talent.ALLY_WARP: 3})
    for y in range(SIZE):
        floor.grid[y][7] = TileType.WALL
    floor.rebuild_flags()
    g.ally_interact(p.id, far.id)
    assert p.pos.x == 5


def test_ally_warp_needs_the_talent(room):
    g, floor, p, mob = room
    ally = _ally(g, floor, 6, 5)
    g.ally_interact(p.id, ally.id)
    assert p.pos.x == 5


def test_ally_warp_adjacent_bump_swaps_without_spending_the_turn():
    g, floor = _room(TurnBasedGameInstance)
    p = _mage(g)
    ally = _ally(g, floor, 6, 5)
    ally.owner_id = p.id
    _pts(p, **{Talent.ALLY_WARP: 1})
    g.update_tick(TICK_DURATION)
    actor = g._player_actors[p.id]
    p.movement._cooldown_until = 0.0
    actor.spent = None
    g.move_entity(p.id, 1, 0)
    assert (p.pos.x, ally.pos.x) == (6, 5)
    assert actor.spent == 0.0


# --- Empowered Strike ------------------------------------------------------------------------------

def _battlemage(p):
    p.subclass_info.subclass = Subclass.BATTLEMAGE


def _melee(g, p, mob):
    mob.pos = Position(x=p.pos.x + 1, y=p.pos.y)
    p.last_attack_time = 0.0
    g.attack_mob(p.id, mob.id)


def test_empowered_strike_tracker_comes_from_the_staffs_wand_for_ten_turns(room):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.EMPOWERED_STRIKE: 2})
    loose = WandOfMagicMissile(id="loose", level_known=True)
    p.belongings.backpack.collect(loose)
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, loose.id, 8, 5)
    assert p.get_buff("empowered_strike_tracker") is None
    _zap(g, p, 9, 5)
    tracker = p.get_buff("empowered_strike_tracker")
    assert tracker is not None and tracker.remaining == 10.0


def test_empowered_strike_tracker_needs_no_damage_and_survives_a_miss(room):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.EMPOWERED_STRIKE: 1})
    _zap(g, p, 5, 15)
    assert p.get_buff("empowered_strike_tracker") is not None


def test_empowered_strike_multiplies_the_staff_hit_by_one_plus_points_over_six(room, monkeypatch):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.EMPOWERED_STRIKE: 3})
    seen = []
    original = type(p.talents).fold

    def spy(self, hook, value, *args):
        out = original(self, hook, value, *args)
        if hook == "staff_proc":
            seen.append((value, out))
        return out

    monkeypatch.setattr(type(p.talents), "fold", spy)
    p.add_buff("empowered_strike_tracker", duration=10.0)
    _melee(g, p, mob)
    value, out = seen[-1]
    assert out == java_round(value * 1.5)
    assert p.get_buff("empowered_strike_tracker") is None


def test_staff_melee_without_a_tracker_is_not_boosted(room, monkeypatch):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.EMPOWERED_STRIKE: 3})
    seen = []
    original = type(p.talents).fold

    def spy(self, hook, value, *args):
        out = original(self, hook, value, *args)
        if hook == "staff_proc":
            seen.append((value, out))
        return out

    monkeypatch.setattr(type(p.talents), "fold", spy)
    _melee(g, p, mob)
    assert seen and seen[-1][0] == seen[-1][1]


def test_empowered_strike_scales_wand_proc_chances():
    g, floor = _room()
    p = _mage(g)
    _pts(p, **{Talent.EMPOWERED_STRIKE: 2})
    assert proc_chance_multiplier(p) == 1.0
    p.add_buff("empowered_strike_tracker", duration=10.0)
    assert proc_chance_multiplier(p) == 2.0


# --- Battlemage staff hit -------------------------------------------------------------------------------

def test_battlemage_staff_hit_charges_the_wand_by_half_and_never_sets_a_tracker(room):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.EMPOWERED_STRIKE: 3})
    wand = _staff(p).imbued_wand
    wand.charges = 0
    _melee(g, p, mob)
    assert wand.charges + wand.partial_charge == pytest.approx(0.5)
    assert p.get_buff("empowered_strike_tracker") is None


def test_non_battlemage_staff_hit_does_not_charge_the_wand(room):
    g, floor, p, mob = room
    wand = _staff(p).imbued_wand
    wand.charges = 0
    _melee(g, p, mob)
    assert wand.charges == 0 and wand.partial_charge == 0.0


# --- Mystical Charge ----------------------------------------------------------------------------------------

def test_mystical_charge_recharges_artifacts_by_half_a_turn_per_point(room, monkeypatch):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.MYSTICAL_CHARGE: 3})
    charged = []
    monkeypatch.setattr(
        "app.engine.game.talent_types.mage.charge_artifacts", lambda game, hero, amount: charged.append(amount))
    _melee(g, p, mob)
    assert charged == [1.5]


# --- Excess Charge --------------------------------------------------------------------------------------------

def test_excess_charge_shields_for_the_wand_level_when_zapping_at_full_charge(room):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.EXCESS_CHARGE: 3})
    staff = _staff(p)
    staff.level = 3
    staff.update_wand()
    wand = staff.imbued_wand
    wand.charges = wand.max_charges
    _zap(g, p)
    assert p.get_shield("barrier").amount == round(wand.buffed_lvl() * 0.67 * 3)


def test_excess_charge_is_off_below_full_charge(room):
    g, floor, p, mob = room
    _battlemage(p)
    _pts(p, **{Talent.EXCESS_CHARGE: 3})
    wand = _staff(p).imbued_wand
    wand.charges = wand.max_charges - 1
    _zap(g, p)
    assert p.get_shield("barrier") is None


# --- Soul Mark -----------------------------------------------------------------------------------------------------

def _warlock(p):
    p.subclass_info.subclass = Subclass.WARLOCK


def test_warlock_zap_marks_with_one_minus_point92_pow_x_plus_seven_chance(room, monkeypatch):
    g, floor, p, mob = room
    _warlock(p)
    monkeypatch.setattr(random, "random", lambda: 0.99)
    _zap(g, p)
    marked = mob.get_buff("soul_mark")
    assert marked is not None and marked.source_id == p.id
    assert marked.remaining == pytest.approx(10.0 + _staff(p).imbued_wand.level)
    mob.remove_buff("soul_mark")
    monkeypatch.setattr(random, "random", lambda: 0.0)
    _zap(g, p)
    assert mob.get_buff("soul_mark") is None


def test_only_warlocks_mark(room, monkeypatch):
    g, floor, p, mob = room
    monkeypatch.setattr(random, "random", lambda: 0.99)
    _zap(g, p)
    assert mob.get_buff("soul_mark") is None


def test_soul_mark_is_applied_before_the_zap_so_a_killing_zap_counts(room, monkeypatch, fixed_wand_damage):
    g, floor, p, mob = room
    _warlock(p)
    mob.hp = 1
    monkeypatch.setattr(random, "random", lambda: 0.99)
    _zap(g, p)
    assert not mob.is_alive
    assert mob.get_buff("soul_mark") is not None


def test_marker_heals_forty_percent_of_its_own_melee_damage(room):
    g, floor, p, mob = room
    _warlock(p)
    mark_target(p, mob, 10.0)
    p.hp = 1
    _melee(g, p, mob)
    dealt = 200 - mob.hp
    assert dealt > 0
    assert p.hp == 1 + min(p.get_total_max_hp() - 1, -(-dealt * 4 // 10))


def test_soul_mark_only_heals_when_the_marker_is_hurt(room):
    g, floor, p, mob = room
    _warlock(p)
    mark_target(p, mob, 10.0)
    p.hunger = 100.0
    _pts(p, **{Talent.SOUL_EATER: 3})
    hp = p.hp = p.get_total_max_hp()
    _melee(g, p, mob)
    assert p.hp == hp
    assert p.hunger < 100.0


def test_soul_eater_feeds_points_over_three_of_the_damage(room):
    g, floor, p, mob = room
    _warlock(p)
    mark_target(p, mob, 10.0)
    _pts(p, **{Talent.SOUL_EATER: 3})
    p.hunger = 400.0
    _melee(g, p, mob)
    dealt = 200 - mob.hp
    assert p.hunger == pytest.approx(400.0 - dealt)


def test_soul_siphon_scales_what_allies_hits_restore(room):
    g, floor, p, mob = room
    _warlock(p)
    mark_target(p, mob, 10.0)
    ally = _ally(g, floor, 7, 5)
    p.hp = 1
    proc = buff_types.mage.SoulMark()
    buff = mob.get_buff("soul_mark")
    proc.mob_defense_proc(mob, buff, g, ally, 10)
    assert p.hp == 1
    _pts(p, **{Talent.SOUL_SIPHON: 3})
    proc.mob_defense_proc(mob, buff, g, ally, 10)
    assert p.hp == 1 + 2


def test_soul_mark_ignores_damage_beyond_what_the_mob_has_left(room):
    g, floor, p, mob = room
    _warlock(p)
    mark_target(p, mob, 10.0)
    mob.hp = 3
    p.hp = 1
    buff_types.mage.SoulMark().mob_defense_proc(mob, mob.get_buff("soul_mark"), g, p, 50)
    assert p.hp == 1 + 2


def test_wand_zaps_do_not_run_the_mobs_defense_procs(room, fixed_wand_damage):
    g, floor, p, mob = room
    _warlock(p)
    mark_target(p, mob, 10.0)
    p.hp = 1
    _zap(g, p)
    assert p.hp == 1


def test_soul_eater_death_roll_runs_the_food_talents(room, monkeypatch):
    g, floor, p, mob = room
    _warlock(p)
    _pts(p, **{Talent.SOUL_EATER: 2, Talent.ENERGIZING_MEAL: 1})
    mark_target(p, mob, 10.0)
    mob.max_lvl = 5
    mob.is_alive = False
    monkeypatch.setattr(random, "randrange", lambda n: 1)
    g.handle_mob_death(mob, floor, 1)
    assert p.get_buff("recharging") is not None
    p.remove_buff("recharging")
    monkeypatch.setattr(random, "randrange", lambda n: 2)
    g.handle_mob_death(mob, floor, 1)
    assert p.get_buff("recharging") is None


def test_soul_eater_death_roll_skips_overlevelled_kills(room, monkeypatch):
    g, floor, p, mob = room
    _warlock(p)
    _pts(p, **{Talent.SOUL_EATER: 3, Talent.ENERGIZING_MEAL: 1})
    mark_target(p, mob, 10.0)
    mob.max_lvl = 5
    p.level = 8
    mob.is_alive = False
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    g.handle_mob_death(mob, floor, 1)
    assert p.get_buff("recharging") is None


def test_necromancers_minions_raise_a_corrupted_wraith_owned_by_the_marker(room, monkeypatch):
    g, floor, p, mob = room
    _warlock(p)
    _pts(p, **{Talent.NECROMANCERS_MINIONS: 3})
    mark_target(p, mob, 10.0)
    mob.is_alive = False
    monkeypatch.setattr(random, "random", lambda: 0.39)
    g.handle_mob_death(mob, floor, 1)
    wraiths = [m for m in floor.mobs.values() if isinstance(m, Wraith)]
    assert len(wraiths) == 1
    wraith = wraiths[0]
    assert wraith.faction == p.faction and wraith.owner_id == p.id
    assert wraith.has_buff("corruption")
    assert (wraith.pos.x, wraith.pos.y) == (mob.pos.x, mob.pos.y)


def test_necromancers_minions_chance_and_wraiths_are_exempt(room, monkeypatch):
    g, floor, p, mob = room
    _warlock(p)
    _pts(p, **{Talent.NECROMANCERS_MINIONS: 1})
    mark_target(p, mob, 10.0)
    mob.is_alive = False
    monkeypatch.setattr(random, "random", lambda: 0.14)
    g.handle_mob_death(mob, floor, 1)
    assert not [m for m in floor.mobs.values() if isinstance(m, Wraith)]
    wraith = Wraith(id="w1", pos=Position(x=10, y=10), faction=Faction.DUNGEON)
    floor.mobs["w1"] = wraith
    mark_target(p, wraith, 10.0)
    wraith.is_alive = False
    _pts(p, **{Talent.NECROMANCERS_MINIONS: 3})
    monkeypatch.setattr(random, "random", lambda: 0.0)
    g.handle_mob_death(wraith, floor, 1)
    assert len([m for m in floor.mobs.values() if isinstance(m, Wraith)]) == 1


def test_soul_mark_heals_its_own_marker_when_another_hero_hits():
    g, floor = _room()
    warlock = _mage(g, pid="lock")
    other = _mage(g, x=7, y=7, pid="other")
    mob = _mob(g, floor)
    _warlock(warlock)
    _pts(warlock, **{Talent.SOUL_SIPHON: 3})
    mark_target(warlock, mob, 10.0)
    warlock.hp = other.hp = 1
    buff_types.mage.SoulMark().mob_defense_proc(mob, mob.get_buff("soul_mark"), g, other, 10)
    assert (warlock.hp, other.hp) == (1 + 2, 1)


def test_soul_mark_has_icon_and_marked_state_effect():
    from app.engine.game.buff_icons import BUFF_SPECS
    assert buff_types.mage.SoulMark.state_effect == "marked"
    assert "soul_mark" in BUFF_SPECS


def test_wand_empower_description_carries_the_boost():
    from app.engine.game.buff_icons import BUFF_SPECS
    g, floor = _room()
    p = _mage(g)
    buff_types.mage.empower_wands(p, 3, 3)
    assert BUFF_SPECS["wand_empower"].desc_args(p, p.get_buff("wand_empower")) == [3, 3]
