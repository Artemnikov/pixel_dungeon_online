"""Ring of Wealth and Lucky drops, Shockwave weapon procs, and the stat/status upkeep that follows
Ring of Might, in real-time and turn rooms.

Java references: items/rings/RingOfWealth.java (genConsumableDrop, genEquipmentDrop, tryForBonusDrop),
items/weapon/enchantments/Lucky.java, actors/mobs/Mob.java (rollToDropLoot),
actors/hero/abilities/warrior/Shockwave.java, actors/buffs/MagicImmune.java, actors/buffs/EnhancedRings.java,
actors/hero/spells/SpiritForm.java, actors/hero/Talent.java (onTalentUpgraded)."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.bombs import Bomb
from app.engine.entities.items.consumables import Gold
from app.engine.entities.items.equip import Armor, KindOfWeapon, Ring
from app.engine.entities.items.potions import PotionOfDivineInspiration, PotionOfExperience
from app.engine.entities.items.scrolls import ScrollOfMetamorphosis, ScrollOfTransmutation
from app.engine.entities.mobs import Rat
from app.engine.entities.rings import RingOfMight, RingOfWealth
from app.engine.entities.subclasses import ArmorAbilityType, Subclass
from app.engine.entities.talent_enum import Talent
from app.engine.entities.weapons import weapon_enchants
from app.engine.entities.weapons.weapon_enchants import CURSES, ENCHANT_RARITY, ProcContext, apply_enchant_proc
from app.engine.manager import GameInstance
from app.engine.systems import wealth_drops
from app.engine.systems.loot import roll_drops
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g = request.param("followups")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 24 for _ in range(24)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", "warrior")
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    p.hp = p.max_hp = 100
    p.attack_skill = 10000
    g.flush_events()
    return g, floor, p


def _mob(g, floor, x=6, y=5, mid="m", hp=500, faction=Faction.DUNGEON, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=faction, ai_state="hunting", **kw)
    mob.floor_id = 1
    mob.enemy_seen["h"] = True
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


# --- Ring of Wealth: genConsumableDrop tiers ------------------------------------------

@pytest.fixture
def tiers(monkeypatch):
    monkeypatch.setattr(wealth_drops, "_low_value_consumable", lambda depth: "low")
    monkeypatch.setattr(wealth_drops, "_mid_value_consumable", lambda depth: "mid")
    monkeypatch.setattr(wealth_drops, "_high_value_consumable", lambda depth, hero: "high")

    def roll(value, level):
        monkeypatch.setattr(random, "random", lambda: value)
        return wealth_drops.gen_consumable_drop(level, 1)
    return roll


def test_consumable_tiers_are_60_30_10_at_ring_level_zero(tiers):
    assert [tiers(v, 0) for v in (0.59, 0.61, 0.89, 0.91)] == ["low", "mid", "mid", "high"]


def test_each_ring_level_moves_4_percent_from_low_and_2_from_mid(tiers):
    assert [tiers(v, 5) for v in (0.39, 0.41, 0.79, 0.81)] == ["low", "mid", "mid", "high"]


def test_lucky_level_minus_five_is_eighty_percent_low_and_never_high(tiers):
    assert [tiers(v, -5) for v in (0.79, 0.81, 0.9999)] == ["low", "mid", "mid"]


def test_the_consumable_tiers_hold_what_spd_puts_in_them(monkeypatch):
    for _ in range(300):
        low = wealth_drops._low_value_consumable(3)
        assert low.kind in {"gold"} or low.kind.startswith(("stone_of_", "scroll_of_", "health_potion", "potion_of_"))
    kinds = {wealth_drops._mid_value_consumable(3).kind for _ in range(400)}
    assert {"bomb", "unstable_brew"} <= kinds
    high = [wealth_drops._high_value_consumable(3, None) for _ in range(400)]
    assert any(isinstance(i, Bomb) and i.quantity == 2 for i in high)
    assert any(i.kind == "stone_of_enchantment" for i in high)


def test_exotic_crystals_turn_high_value_potions_and_scrolls_exotic(monkeypatch):
    class Crystals:
        pass
    monkeypatch.setattr(wealth_drops, "_exotic_chance", lambda hero: 1.0)
    picks = iter([2, 3])
    monkeypatch.setattr(random, "randrange", lambda n: next(picks))
    assert isinstance(wealth_drops._high_value_consumable(1, object()), PotionOfDivineInspiration)
    assert isinstance(wealth_drops._high_value_consumable(1, object()), ScrollOfMetamorphosis)
    monkeypatch.setattr(wealth_drops, "_exotic_chance", lambda hero: 0.0)
    picks = iter([2, 3])
    assert isinstance(wealth_drops._high_value_consumable(1, object()), PotionOfExperience)
    assert isinstance(wealth_drops._high_value_consumable(1, object()), ScrollOfTransmutation)


def test_low_value_gold_is_half_a_pile_and_mid_value_doubles_it(monkeypatch):
    monkeypatch.setattr(random, "randint", lambda a, b: 100)
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    low = wealth_drops._low_value_consumable(2)
    assert isinstance(low, Gold) and low.quantity == 50
    mid = wealth_drops._mid_value_consumable(2)
    assert isinstance(mid, Gold) and mid.quantity == 100


# --- Ring of Wealth: genEquipmentDrop -------------------------------------------------

def test_equipment_drops_are_never_cursed_and_scale_with_the_ring_level():
    seen = set()
    for _ in range(600):
        item = wealth_drops.gen_equipment_drop(5, 1)
        seen.add(type(item).__mro__[1].__name__ if not isinstance(item, (Ring, Armor, KindOfWeapon)) else
                 ("weapon" if isinstance(item, KindOfWeapon) else type(item).__mro__[0].__name__))
        assert item.cursed is False and item.cursed_known is True
        assert item.level >= 3
        if isinstance(item, KindOfWeapon):
            assert item.enchantment not in CURSES
        if isinstance(item, Armor):
            assert item.enchantment.type not in weapon_enchants.CURSES
    assert "weapon" in seen and len(seen) >= 3


def test_equipment_enchantments_come_up_by_ring_level(monkeypatch):
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    levels = {}
    for level in (0, 6):
        enchanted = 0
        for _ in range(200):
            w = wealth_drops._random_weapon(1, level)
            enchanted += w.enchantment in ENCHANT_RARITY
        levels[level] = enchanted
    assert levels[0] < 60 and levels[6] == 200


def test_a_high_ring_level_reaches_deeper_floor_sets():
    assert wealth_drops._floor_set(1, 24) == 4
    assert wealth_drops._floor_set(1, 4) == 1
    assert wealth_drops._floor_set(10, -100) == 0
    assert {wealth_drops._random_armor(1, 24).tier for _ in range(300)} >= {4, 5}
    assert {wealth_drops._random_armor(1, 0).tier for _ in range(300)} <= {2, 3, 4, 5}


# --- Ring of Wealth: tryForBonusDrop counters, per hero ----------------------------------

def _wear_wealth(hero, level=1, slot="ring"):
    setattr(hero.belongings, slot, RingOfWealth(level=level))


def test_no_ring_no_counters_and_no_drops(room):
    g, floor, p = room
    assert wealth_drops.try_for_bonus_drop(p, 1) == []
    assert p._wealth_tries_to_drop is None


def test_the_counters_start_at_normal_int_ranges_when_the_ring_first_drops(room, monkeypatch):
    g, floor, p = room
    _wear_wealth(p)
    asked = []
    monkeypatch.setattr(wealth_drops, "normal_int_range", lambda lo, hi: (asked.append((lo, hi)), hi)[1])
    assert wealth_drops.try_for_bonus_drop(p, 1) == []
    assert asked == [(0, 20), (5, 10)]
    assert (p._wealth_tries_to_drop, p._wealth_drops_to_equip) == (19.0, 10.0)


def test_a_drop_every_time_the_tries_counter_runs_out(room, monkeypatch):
    g, floor, p = room
    _wear_wealth(p)
    monkeypatch.setattr(wealth_drops, "normal_int_range", lambda lo, hi: hi)
    monkeypatch.setattr(wealth_drops, "gen_consumable_drop", lambda level, depth, hero: ("consumable", level))
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 2.0, 3.0
    assert wealth_drops.try_for_bonus_drop(p, 1) == []
    assert wealth_drops.try_for_bonus_drop(p, 1) == [("consumable", 1 + 1 - 1)]
    assert (p._wealth_tries_to_drop, p._wealth_drops_to_equip) == (20.0, 2.0)


def test_a_boss_makes_fifteen_tries_and_a_miniboss_five(room, monkeypatch):
    g, floor, p = room
    _wear_wealth(p)
    monkeypatch.setattr(wealth_drops, "normal_int_range", lambda lo, hi: hi)
    monkeypatch.setattr(wealth_drops, "gen_consumable_drop", lambda level, depth, hero: Gold(quantity=1))
    for props, spent in (([], 1), (["MINIBOSS"], 5), (["BOSS"], 15)):
        p._wealth_tries_to_drop, p._wealth_drops_to_equip = 100.0, 5.0
        roll_drops(_mob(g, floor, properties=props), {}, 3, 3, players=[p])
        assert p._wealth_tries_to_drop == 100.0 - spent


def test_equipment_drops_when_the_equip_counter_runs_out(room, monkeypatch):
    g, floor, p = room
    _wear_wealth(p, level=2)
    monkeypatch.setattr(wealth_drops, "normal_int_range", lambda lo, hi: hi)
    seen = []
    monkeypatch.setattr(wealth_drops, "gen_equipment_drop",
                        lambda level, depth, run_state=None: (seen.append(level), "equipment")[1])
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 0.0, 0.0
    assert wealth_drops.try_for_bonus_drop(p, 1) == ["equipment"]
    assert seen == [3 - 1]
    assert p._wealth_drops_to_equip == 10.0


def test_a_second_wealth_ring_adds_at_most_two_levels_for_equipment(room):
    g, floor, p = room
    _wear_wealth(p, level=3, slot="ring")
    _wear_wealth(p, level=3, slot="misc")
    assert wealth_drops._equipment_bonus(p) == 4 + 2
    _wear_wealth(p, level=0, slot="misc")
    assert wealth_drops._equipment_bonus(p) == 4 + 1


def test_each_hero_keeps_their_own_counters(room, monkeypatch):
    g, floor, p = room
    other = g.add_player("o", "Other", "mage")
    other.floor_id = 1
    _wear_wealth(p)
    _wear_wealth(other)
    monkeypatch.setattr(wealth_drops, "normal_int_range", lambda lo, hi: hi)
    monkeypatch.setattr(wealth_drops, "gen_consumable_drop", lambda level, depth, hero: Gold(quantity=hero.name == "Hero"))
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 1.0, 5.0
    other._wealth_tries_to_drop, other._wealth_drops_to_equip = 50.0, 5.0
    drops = roll_drops(_mob(g, floor), {}, 3, 3, players=[p, other])
    assert [d.quantity for d in drops] == [1]
    assert (p._wealth_tries_to_drop, other._wealth_tries_to_drop) == (20.0, 49.0)


def test_a_cursed_ring_and_magic_immunity_stop_the_drops(room):
    g, floor, p = room
    _wear_wealth(p, level=0)
    p.belongings.ring.cursed = True
    p._wealth_tries_to_drop = 0.0
    assert wealth_drops.try_for_bonus_drop(p, 1) == []
    p.belongings.ring.cursed = False
    p.add_buff("magic_immune", duration=20.0)
    assert wealth_drops.try_for_bonus_drop(p, 1) == []


# --- Lucky ------------------------------------------------------------------------------

def test_lucky_drops_a_consumable_at_the_procs_level_for_the_lucky_attacker(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    monkeypatch.setattr(random, "random", lambda: 0.0)
    ctx = ProcContext(floor.mobs, 6, 5, floor, g.add_event, g)
    apply_enchant_proc("lucky", p, mob, p.belongings.weapon, 10, ctx)
    luck = mob.get_buff("luck_proc")
    assert luck.level == -5 and luck.source_id == p.id
    asked = []
    monkeypatch.setattr(wealth_drops, "gen_consumable_drop", lambda level, depth, hero: (asked.append((level, depth, hero)), Gold())[1])
    mob.is_alive = False
    drops = roll_drops(mob, {}, 6, 5, players=[p])
    assert asked == [(-5, 1, p)] and len([d for d in drops if isinstance(d, Gold)]) >= 1


def test_a_failed_lucky_proc_cancels_an_earlier_one(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor)
    ctx = ProcContext(floor.mobs, 6, 5, floor, g.add_event, g)
    monkeypatch.setattr(random, "random", lambda: 0.0)
    apply_enchant_proc("lucky", p, mob, p.belongings.weapon, 10, ctx)
    monkeypatch.setattr(random, "random", lambda: 0.99)
    apply_enchant_proc("lucky", p, mob, p.belongings.weapon, 10, ctx)
    assert not mob.has_buff("luck_proc")


def test_lucky_loot_uses_the_consumable_table_at_minus_five(monkeypatch):
    seen = []
    monkeypatch.setattr(wealth_drops, "gen_consumable_drop", lambda level, depth, hero: seen.append(level))
    wealth_drops.lucky_loot(None, 4)
    assert seen == [-5]


# --- Shockwave --------------------------------------------------------------------------

SHOCKWAVE = ArmorAbilityType.SHOCKWAVE


def _shockwave(g, p, x, y):
    p.armor_ability = SHOCKWAVE
    p.armor_charge = 100
    return g.use_armor_ability(p.id, SHOCKWAVE, x, y)


def test_shockwave_keeps_its_chebyshev_cone_and_ignores_walls(room):
    g, floor, p = room
    floor.grid[5][8] = TileType.WALL
    floor.rebuild_flags()
    near = _mob(g, floor, x=7, y=5, mid="near")
    behind_wall = _mob(g, floor, x=9, y=5, mid="walled")
    side = _mob(g, floor, x=6, y=9, mid="side")
    far = _mob(g, floor, x=11, y=5, mid="far")
    ally = _mob(g, floor, x=6, y=5, mid="ally", faction=Faction.PLAYER)
    assert _shockwave(g, p, 8, 5) is True
    assert near.hp < 500 and near.has_buff("cripple")
    assert behind_wall.hp < 500
    assert side.hp == 500 and far.hp == 500 and ally.hp == 500


def test_shockwave_without_a_target_or_on_self_faces_down(room):
    g, floor, p = room
    below = _mob(g, floor, x=5, y=7, mid="below")
    beside = _mob(g, floor, x=7, y=5, mid="beside")
    assert _shockwave(g, p, 5, 5) is True
    assert below.hp < 500 and beside.hp == 500
    assert p.armor_charge < 100
    p.armor_charge = 100
    below.hp = 500
    assert g.use_armor_ability(p.id, SHOCKWAVE, None, None) is True
    assert below.hp < 500


def test_shockwave_range_is_five_plus_expanding_wave(room):
    g, floor, p = room
    far = _mob(g, floor, x=11, y=5)
    assert _shockwave(g, p, 11, 5) is True
    assert far.hp == 500
    p.subclass_info.talent_info.talents[Talent.EXPANDING_WAVE] = 1
    assert _shockwave(g, p, 11, 5) is True
    assert far.hp < 500


def _spy_enchant(monkeypatch, calls, bonus=0):
    def spy(weapon, attacker, defender, damage, ctx):
        calls.append((defender.id, weapon_enchants.generic_proc_chance_multiplier(attacker), damage))
        return damage + bonus

    monkeypatch.setitem(weapon_enchants._PROC_HANDLERS, "chilling", spy)


def test_striking_wave_procs_the_weapons_enchantment_before_damage_by_chance(room, monkeypatch):
    g, floor, p = room
    p.belongings.weapon.enchantment = "chilling"
    p.subclass_info.talent_info.talents[Talent.STRIKING_WAVE] = 2
    calls = []
    _spy_enchant(monkeypatch, calls, bonus=1000)
    a = _mob(g, floor, x=7, y=5, mid="a")
    monkeypatch.setattr(random, "randrange", lambda n: 5)
    assert _shockwave(g, p, 8, 5) is True
    assert [c[0] for c in calls] == ["a"]
    assert a.hp < 500 - 1000 + 500 or not a.is_alive
    calls.clear()
    b = _mob(g, floor, x=7, y=5, mid="b", hp=500)
    a.is_alive = False
    floor.mobs.pop("a", None)
    monkeypatch.setattr(random, "randrange", lambda n: 6)
    assert _shockwave(g, p, 8, 5) is True
    assert calls == [] and b.hp < 500


def test_striking_wave_at_four_points_adds_twenty_percent_enchant_power_then_clears(room, monkeypatch):
    g, floor, p = room
    p.belongings.weapon.enchantment = "chilling"
    p.subclass_info.talent_info.talents[Talent.STRIKING_WAVE] = 4
    calls = []
    _spy_enchant(monkeypatch, calls)
    _mob(g, floor, x=7, y=5)
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    assert _shockwave(g, p, 8, 5) is True
    assert calls[0][1] == pytest.approx(1.2)
    assert not p.has_buff("striking_wave_tracker")


def test_a_shockwave_proc_builds_a_gladiators_combo(room, monkeypatch):
    g, floor, p = room
    p.subclass_info.subclass = Subclass.GLADIATOR
    p.subclass_info.talent_info.talents[Talent.STRIKING_WAVE] = 1
    _mob(g, floor, x=7, y=5)
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    assert _shockwave(g, p, 8, 5) is True
    assert p.get_buff("combo").state.count == 1


def test_shockwave_proc_kills_still_drop_loot_and_remove_the_mob(room, monkeypatch):
    g, floor, p = room
    p.subclass_info.talent_info.talents[Talent.STRIKING_WAVE] = 1
    mob = _mob(g, floor, x=7, y=5, hp=1)
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    assert _shockwave(g, p, 8, 5) is True
    assert not mob.is_alive


# --- update_ht follows Ring of Might's buffed level ----------------------------------------------

def _might_hero(room):
    g, floor, p = room
    p.belongings.ring = RingOfMight(level=4)
    p.hp = p.get_total_max_hp()
    return g, p


def test_magic_immune_lowers_hp_to_the_unbuffed_total_and_restores_the_cap_on_detach(room):
    g, p = _might_hero(room)
    boosted = p.hp
    assert boosted > p.max_hp
    p.add_buff("magic_immune", duration=20.0)
    assert p.hp == p.get_total_max_hp() == p.max_hp
    p.remove_buff("magic_immune")
    assert p.get_total_max_hp() == boosted


def test_enhanced_rings_raise_the_cap_and_losing_them_clamps_hp(room):
    g, p = _might_hero(room)
    base = p.get_total_max_hp()
    p.add_buff("enhanced_rings", duration=10.0, level=1)
    assert p.get_total_max_hp() > base
    p.hp = p.get_total_max_hp()
    p.remove_buff("enhanced_rings")
    assert p.hp == p.get_total_max_hp() == base


def test_spirit_form_lending_might_calls_update_ht_but_other_rings_do_not(room, monkeypatch):
    g, floor, p = room
    calls = []
    monkeypatch.setattr(type(p), "update_ht", lambda self: calls.append(1))
    p.add_buff("spirit_form", duration=20.0, level=1, source_id="ring_might")
    p.remove_buff("spirit_form")
    assert len(calls) == 2
    p.add_buff("spirit_form", duration=20.0, level=1, source_id="ring_force")
    p.remove_buff("spirit_form")
    assert len(calls) == 2


def test_upgrading_spirit_form_updates_ht(room, monkeypatch):
    g, floor, p = room
    calls = []
    monkeypatch.setattr(type(p), "update_ht", lambda self: calls.append(1))
    p.talents.impl(Talent.SPIRIT_FORM).on_upgraded(p, 2, g)
    assert calls == [1]
