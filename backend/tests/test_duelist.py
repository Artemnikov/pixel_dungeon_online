"""Duelist against SPD: the weapon Charger, talents, Champion, Monk and the
three armor abilities, in real-time and turn rooms.

Java references: actors/hero/Talent.java, items/weapon/melee/MeleeWeapon.java
and the weapons next to it, items/KindOfWeapon.java, actors/buffs/MonkEnergy.java,
actors/hero/Hero.java, actors/Char.java, actors/hero/abilities/duelist/*.java."""

import random
import uuid

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import add_buff, get_buff, has_buff
from app.engine.entities.items.actions import action_equip
from app.engine.entities.items.consumables import Ration
from app.engine.entities.items.equip import (
    ClothArmor, make_named_melee_weapon,
)
from app.engine.entities.items.potions import HealthPotion
from app.engine.entities.mobs import Rat
from app.engine.entities.subclasses import Subclass, Talent
from app.engine.entities.talent_type import talent_impl
from app.engine.game.buff_types.duelist import (
    charge_cap, charge_total, gain_charge, gain_energy, get_charger,
    ensure_monk_energy, abilities_empowered,
)
from app.engine.game.tick_steps import run_player_turn_upkeep
from app.engine.manager import GameInstance
from app.engine.systems.combat import resolve_melee_attack
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg

SIZE = 20


def _wep(name, level=0):
    return make_named_melee_weapon(name, level=level, id=uuid.uuid4().hex)


def _room(cls=None):
    g = (cls or GameInstance)("duelist-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _duelist(g, x=5, y=5, pid="d", cls="duelist", weapon=None, strength=20):
    p = g.add_player(pid, "Duelist", cls)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.strength = strength
    p.last_attack_time = 0.0
    if weapon is not None:
        p.belongings.weapon = _wep(weapon) if isinstance(weapon, str) else weapon
    return p


def _mob(g, floor, mid="m1", x=6, y=5, hp=500, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON, **kw)
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _pts(p, **talents):
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts


def _turn(p, g, n=1):
    for _ in range(n):
        run_player_turn_upkeep(g, p, True)


def _see(g):
    g._invalidate_fov_cache()


# --- Charger -----------------------------------------------------------------

def test_duelist_starts_with_a_charger_of_two_charges():
    g, _ = _room()
    p = _duelist(g)
    assert get_charger(p).state.charges == 2
    assert p.weapon_charge == 2.0 and p.get_max_weapon_charges() == 2


def test_charge_cap_grows_with_level_and_champion():
    g, _ = _room()
    p = _duelist(g)
    p.level = 19
    assert charge_cap(p) == 8
    p.subclass_info.subclass = Subclass.CHAMPION
    assert charge_cap(p) == 10
    p.level = 1
    assert charge_cap(p) == 4


def test_charger_regenerates_one_charge_over_about_sixty_turns():
    g, _ = _room()
    p = _duelist(g)
    st = get_charger(p).state
    st.charges = 0
    _turn(p, g, 56)
    assert st.charges == 0 and st.partial == pytest.approx(56 / 57)
    _turn(p, g, 1)
    assert st.charges == 1


def test_champion_charges_half_again_as_fast_and_brawlers_stance_halves_it():
    g, _ = _room()
    p = _duelist(g)
    st = get_charger(p).state
    st.charges = 0
    p.subclass_info.subclass = Subclass.CHAMPION
    cap = charge_cap(p)
    _turn(p, g)
    assert st.partial == pytest.approx(1.5 / (60 - 1.5 * cap))
    st.partial = 0.0
    from app.engine.game.buff_types.duelist import reset_brawlers_stance
    reset_brawlers_stance(p)
    _turn(p, g)
    assert st.partial == pytest.approx(0.75 / (60 - 1.5 * cap))


def test_weapon_recharging_speeds_the_charger_while_recharging():
    g, _ = _room()
    p = _duelist(g)
    _pts(p, weapon_recharging=2)
    st = get_charger(p).state
    st.charges = 0
    add_buff(p.buffs, "recharging", 10.0)
    _turn(p, g)
    assert st.partial == pytest.approx(1 / 57 + 1 / 10)


def test_gain_charge_carries_into_whole_charges_and_caps():
    g, _ = _room()
    p = _duelist(g)
    p.level = 7
    st = get_charger(p).state
    st.charges, st.partial = 1, 0.5
    gain_charge(p, 0.67)
    assert st.charges == 2 and st.partial == pytest.approx(0.17)
    gain_charge(p, 10)
    assert st.charges == charge_cap(p) and st.partial == 0.0


def test_duelist_starting_kit():
    g, _ = _room()
    p = g.add_player("kit", "Duelist", "duelist")
    assert p.belongings.weapon.name == "Rapier" and p.belongings.weapon.level_known
    assert p.belongings.armor.name == "Cloth Armor" and p.belongings.armor.level_known
    names = [i.name for i in p.belongings.backpack.items]
    for expected in ("Ration", "Waterskin", "Velvet Pouch", "Scroll of Identify", "Throwing Spikes",
                     "Potion of Strength", "Scroll of Mirror Image"):
        assert expected in names
    assert p.quickslot.slots[0].item_id == p.belongings.weapon.id
    assert p.weapon_charge == 2.0 and p.finisher_ready is True


@pytest.mark.parametrize("level,base,champion", [(1, 2, 4), (4, 3, 5), (7, 4, 6), (19, 8, 10), (25, 8, 10)])
def test_charge_cap_formula_by_level(level, base, champion):
    g, _ = _room()
    p = _duelist(g)
    p.level = level
    assert charge_cap(p) == base
    p.subclass_info.subclass = Subclass.CHAMPION
    assert charge_cap(p) == champion


# --- Tier 1 ------------------------------------------------------------------

def test_strengthening_meal_gives_three_damage_for_two_or_three_hits():
    g, _ = _room()
    p = _duelist(g)
    _pts(p, strengthening_meal=1)
    g.on_food_eaten(p, Ration(id="r", name="Ration"))
    buff = get_buff(p.buffs, "physical_empower")
    assert (buff.state.dmg, buff.level) == (3, 2)
    _pts(p, strengthening_meal=2)
    g.on_food_eaten(p, Ration(id="r2", name="Ration"))
    assert get_buff(p.buffs, "physical_empower").level == 3


def test_adventurers_intuition_identifies_the_main_weapon_at_two_points():
    g, _ = _room()
    p = _duelist(g)
    other = _wep("Sword")
    other.level_known = False
    p.belongings.weapon.level_known = False
    _pts(p, adventurers_intuition=2)
    talent_impl(Talent.ADVENTURERS_INTUITION, "duelist").on_upgraded(p, 2, g)
    assert p.belongings.weapon.level_known
    p.belongings.backpack.collect(other)
    p.equip_item(other.id)
    assert other.level_known


def test_adventurers_intuition_scales_weapon_and_armor_identification():
    g, _ = _room()
    p = _duelist(g)
    _pts(p, adventurers_intuition=1)
    assert p.talents.fold("weapon_id_speed", 1.0) == pytest.approx(2.5)
    assert p.talents.fold("armor_id_speed", 1.0) == pytest.approx(1.75)


def test_patient_strike_primes_on_rest_and_adds_one_to_two_damage_once():
    g, floor = _room()
    p = _duelist(g)
    _pts(p, patient_strike=1)
    mob = _mob(g, floor)
    g.rest(p)
    assert has_buff(p.buffs, "patient_strike_tracker") and p.patient_strike_ready
    random.seed(3)
    dmg = p.talents.fold("on_attack_proc", 10, mob, False, False)
    assert dmg in (11, 12)
    assert not has_buff(p.buffs, "patient_strike_tracker")
    assert p.talents.fold("on_attack_proc", 10, mob, False, False) == 10


def test_patient_strike_is_spent_by_moving_and_ignores_missiles():
    g, floor = _room()
    p = _duelist(g)
    _pts(p, patient_strike=2)
    mob = _mob(g, floor)
    g.rest(p)
    assert p.talents.fold("on_attack_proc", 10, mob, False, True) == 10
    assert has_buff(p.buffs, "patient_strike_tracker")
    p.pos = Position(x=4, y=5)
    _turn(p, g)
    assert not has_buff(p.buffs, "patient_strike_tracker")


def test_aggressive_barrier_duelist_shields_on_ability_below_half_health():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    mob = _mob(g, floor)
    _pts(p, aggressive_barrier=2)
    p.hp = p.get_total_max_hp() // 2
    assert g.use_weapon_ability("d", 6, 5)
    assert p.get_shield("barrier").amount >= 5


def test_aggressive_barrier_other_classes_shield_when_attacking_with_a_cooldown():
    g, floor = _room()
    p = _duelist(g, cls="warrior")
    mob = _mob(g, floor)
    _pts(p, aggressive_barrier=1)
    p.hp = p.get_total_max_hp() // 2
    p.talents.fire("on_attack_started", g, mob)
    assert p.get_shield("barrier").amount == 3
    assert get_buff(p.buffs, "aggressive_barrier_cooldown").remaining == pytest.approx(50.0)
    p.get_shield("barrier").amount = 0
    p.talents.fire("on_attack_started", g, mob)
    assert p.get_shield("barrier").amount == 0


# --- Tier 2 ------------------------------------------------------------------

def test_focused_meal_gives_duelists_charge_and_others_damage():
    g, _ = _room()
    p = _duelist(g)
    p.level = 7
    st = get_charger(p).state
    st.charges, st.partial = 0, 0.0
    _pts(p, focused_meal=1)
    g.on_food_eaten(p, Ration(id="r", name="Ration"))
    assert p.weapon_charge == pytest.approx(2 / 3)
    _pts(p, focused_meal=2)
    g.on_food_eaten(p, Ration(id="r2", name="Ration"))
    assert p.weapon_charge == pytest.approx(2 / 3 + 1.0)
    w = _duelist(g, pid="w", cls="warrior")
    w.level = 8
    _pts(w, focused_meal=2)
    g.on_food_eaten(w, Ration(id="r3", name="Ration"))
    assert (get_buff(w.buffs, "physical_empower").state.dmg, get_buff(w.buffs, "physical_empower").level) == (4, 1)


def test_liquid_agility_potion_triples_evasion_and_accuracy_then_two_points_never_miss():
    g, floor = _room()
    p = _duelist(g)
    _pts(p, liquid_agility=1)
    p.talents.fire("on_potion_used", g, HealthPotion(id="hp"), None, 1.0)
    eva = get_buff(p.buffs, "liquid_agility_evasion")
    acc = get_buff(p.buffs, "liquid_agility_accuracy")
    assert eva.level == 1 and acc.state.uses == 1 and acc.remaining == pytest.approx(5.0)
    from app.engine.entities.buffs import fold_buffs
    assert fold_buffs(p, "evasion", 10, False) == 30
    assert fold_buffs(p, "accuracy", 10, False) == 30
    mob = _mob(g, floor)
    resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert not has_buff(p.buffs, "liquid_agility_accuracy")


def test_liquid_agility_second_point_makes_the_next_attack_land_and_spends_with_it():
    g, floor = _room()
    p = _duelist(g)
    _pts(p, liquid_agility=2)
    mob = _mob(g, floor)
    mob.defense_skill = 10 ** 6
    p.talents.fire("on_potion_used", g, HealthPotion(id="hp"), None, 1.0)
    p.attack_skill = 1
    res = resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert res["hit"]
    assert not has_buff(p.buffs, "liquid_agility_accuracy")
    assert get_buff(p.buffs, "liquid_agility_evasion").level == 2


def test_weapon_recharging_boosts_non_duelist_damage_while_recharging():
    g, _ = _room()
    w = _duelist(g, cls="warrior")
    _pts(w, weapon_recharging=2)
    assert w.talents.fold("hero_damage_roll", 40) == 40
    add_buff(w.buffs, "recharging", 5.0)
    assert w.talents.fold("hero_damage_roll", 40) == round(40 * 1.025 + 0.05)


def test_lethal_haste_non_duelist_on_kill_with_cooldown_duelist_on_ability_kill():
    g, floor = _room()
    w = _duelist(g, cls="warrior")
    _pts(w, lethal_haste=2)
    mob = _mob(g, floor)
    w.talents.fire("on_kill", g, mob, 1)
    assert get_buff(w.buffs, "greater_haste").level == 6
    assert get_buff(w.buffs, "lethal_haste_cooldown").remaining == pytest.approx(100.0)
    w.buffs.discard("greater_haste")
    w.talents.fire("on_kill", g, mob, 1)
    assert not has_buff(w.buffs, "greater_haste")

    p = _duelist(g, pid="d2", weapon="Sword")
    _pts(p, lethal_haste=1)
    p.talents.fire("on_kill", g, mob, 1)
    assert not has_buff(p.buffs, "greater_haste")
    p.talents.fire("on_ability_kill", g, mob)
    assert get_buff(p.buffs, "greater_haste").level == 4
    assert not has_buff(p.buffs, "lethal_haste_cooldown")


def test_swift_equip_equips_free_then_cools_down_nineteen_turns():
    g, _ = _room()
    p = _duelist(g)
    _pts(p, swift_equip=1)
    a, b = _wep("Sword"), _wep("Mace")
    p.belongings.backpack.collect(a)
    p.belongings.backpack.collect(b)
    assert p.talents.fold("equip_time", 1.0, a) == 0.0
    assert p.talents.fold("equip_time", 1.0, ClothArmor(id="c")) == 1.0
    action_equip(g, p, a)
    cd = get_buff(p.buffs, "swift_equip_cooldown")
    assert cd.remaining == pytest.approx(19.0) and not cd.state.second_use
    assert p.talents.fold("equip_time", 1.0, b) == 1.0


def test_swift_equip_two_points_allows_a_second_free_equip():
    g, _ = _room()
    p = _duelist(g)
    _pts(p, swift_equip=2)
    a, b = _wep("Sword"), _wep("Mace")
    for w in (a, b):
        p.belongings.backpack.collect(w)
    action_equip(g, p, a)
    assert get_buff(p.buffs, "swift_equip_cooldown").state.second_use
    assert p.talents.fold("equip_time", 1.0, b) == 0.0
    action_equip(g, p, b)
    assert not get_buff(p.buffs, "swift_equip_cooldown").state.second_use
    assert p.talents.fold("equip_time", 1.0, a) == 1.0


# --- Tier 3 ------------------------------------------------------------------

def test_precise_assault_tracker_after_an_ability_is_spent_by_the_next_attack():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    mob = _mob(g, floor)
    mob.defense_skill = 10 ** 6
    _pts(p, precise_assault=3)
    assert g.use_weapon_ability("d", 6, 5)
    tracker = get_buff(p.buffs, "precise_assault_tracker")
    assert tracker.level == 3 and tracker.remaining >= 4.0
    p.attack_skill = 1
    res = resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert res["hit"] and not has_buff(p.buffs, "precise_assault_tracker")


def test_precise_assault_other_classes_gain_ten_percent_accuracy_per_point():
    g, _ = _room()
    w = _duelist(g, cls="warrior")
    _pts(w, precise_assault=3)
    assert w.talents.fold("hero_accuracy", 100, False) == 130
    assert w.talents.fold("hero_accuracy", 100, True) == 100


def test_deadly_followup_marks_the_target_of_a_missile_and_boosts_melee():
    g, floor = _room()
    p = _duelist(g)
    _pts(p, deadly_followup=2)
    mob, other = _mob(g, floor), _mob(g, floor, "m2", 7, 5)
    assert p.talents.fold("on_attack_proc", 10, mob, False, True) == 10
    tracker = get_buff(p.buffs, "deadly_followup_tracker")
    assert tracker.source_id == mob.id and tracker.remaining == pytest.approx(5.0)
    assert p.talents.fold("on_attack_proc", 10, mob, False, False) == 12
    assert p.talents.fold("on_attack_proc", 10, other, False, False) == 10


def test_deadly_followup_ignores_spirit_arrows():
    g, floor = _room()
    p = _duelist(g)
    _pts(p, deadly_followup=1)
    mob = _mob(g, floor)
    p.talents.fold("on_attack_proc", 10, mob, False, True, True)
    assert not has_buff(p.buffs, "deadly_followup_tracker")


def test_varied_charge_refunds_when_two_different_weapons_use_abilities():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    p.subclass_info.subclass = Subclass.CHAMPION
    p.level = 7
    _pts(p, varied_charge=3)
    _mob(g, floor)
    get_charger(p).state.charges = 4
    assert g.use_weapon_ability("d", 6, 5)
    assert get_buff(p.buffs, "varied_charge_tracker").state.weapon == "Sword"
    p.belongings.weapon = _wep("Mace")
    assert g.use_weapon_ability("d", 6, 5)
    assert not has_buff(p.buffs, "varied_charge_tracker")
    assert charge_total(p) == pytest.approx(2 + 0.5)


def test_twin_upgrades_lifts_the_lower_tier_weapon_to_the_other_ones_level():
    g, _ = _room()
    p = _duelist(g, weapon="Sword")
    p.subclass_info.subclass = Subclass.CHAMPION
    high = _wep("Sword", level=3)
    low = _wep("Shortsword", level=0)
    p.belongings.weapon, p.belongings.secondary_weapon = low, high
    _pts(p, twin_upgrades=1)
    assert p.get_effective_weapon_level(low) == 0
    _pts(p, twin_upgrades=2)
    assert p.get_effective_weapon_level(low) == 3
    assert p.get_effective_weapon_level(high) == 3
    p.belongings.secondary_weapon = None
    assert p.get_effective_weapon_level(low) == 0


def test_combined_lethality_executes_a_wounded_foe_with_the_other_weapons_attack():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    p.subclass_info.subclass = Subclass.CHAMPION
    p.belongings.secondary_weapon = _wep("Mace")
    p.level = 7
    get_charger(p).state.charges = 4
    _pts(p, combined_lethality=3)
    victim = _mob(g, floor, hp=100)
    victim.hp = 40
    _mob(g, floor, "m2", 6, 6)
    assert g.use_weapon_ability("d", 6, 6)
    tracker = get_buff(p.buffs, "combined_lethality_ability_tracker")
    assert tracker.state.weapon == p.belongings.weapon.id
    assert g.use_weapon_ability("d", 6, 5, use_secondary=True)
    assert not victim.is_alive
    assert get_buff(p.buffs, "combined_lethality_ability_tracker").state.weapon == p.belongings.secondary_weapon.id


def test_combined_lethality_spares_bosses_and_the_same_weapon():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    p.subclass_info.subclass = Subclass.CHAMPION
    _pts(p, combined_lethality=3)
    boss = _mob(g, floor, hp=100)
    boss.properties = list(boss.properties) + ["BOSS"]
    boss.hp = 10
    tracker = add_buff(p.buffs, "combined_lethality_ability_tracker", 5.0)
    tracker.state.weapon = "other"
    p.attack_skill = 1000
    resolve_melee_attack(p, boss, floor.mobs, 6, 5, floor=floor, game=g)
    assert boss.is_alive
    assert not has_buff(p.buffs, "combined_lethality_ability_tracker")


# --- Weapon abilities --------------------------------------------------------

@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def either(request):
    g, floor = _room(request.param)
    p = _duelist(g)
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(0.05)
    return g, floor, p


def _spent(g, p):
    actor = getattr(g, "_player_actors", {}).get(p.id)
    return None if actor is None else actor.spent


def _clear_spent(g, p):
    if p.id in getattr(g, "_player_actors", {}):
        g._player_actors[p.id].spent = None


@pytest.fixture
def attacks(monkeypatch):
    """Records `hero.attack(enemy, dmgMulti, dmgBonus)` of every ability."""
    from app.engine.game import duelist_weapon_skills as skills
    calls = []
    real = skills.hero_attack

    def spy(game, player, floor, enemy, weapon, dmg_multi=1.0, flat=0, hit_sound=True):
        calls.append((dmg_multi, flat))
        return real(game, player, floor, enemy, weapon, dmg_multi, flat, hit_sound)

    monkeypatch.setattr(skills, "hero_attack", spy)
    return calls


@pytest.mark.parametrize("name,boost", [("Worn Shortsword", 3), ("Shortsword", 4), ("Sword", 5),
                                         ("Longsword", 6), ("Greatsword", 7)])
def test_cleave_family_adds_its_boost_plus_level(name, boost, attacks):
    g, floor = _room()
    p = _duelist(g, weapon=_wep(name, level=2))
    _mob(g, floor)
    assert g.use_weapon_ability("d", 6, 5)
    assert attacks == [(1.0, boost + 2)]
    assert charge_total(p) == pytest.approx(1.0)


def test_cleave_kill_is_free_makes_the_next_cleave_free_and_costs_no_time(either):
    g, floor, p = either
    p.belongings.weapon = _wep("Sword")
    victim = _mob(g, floor, hp=1)
    _mob(g, floor, "m2", 5, 6)
    _clear_spent(g, p)
    assert g.use_weapon_ability("d", 6, 5)
    assert not victim.is_alive and charge_total(p) == pytest.approx(1.0)
    assert get_buff(p.buffs, "cleave_tracker").remaining == pytest.approx(4.0)
    if _spent(g, p) is not None:
        assert _spent(g, p) == 0.0
    assert g.use_weapon_ability("d", 5, 6)
    assert charge_total(p) == pytest.approx(1.0)


def test_cleave_without_a_kill_costs_the_attack_delay_and_spends_the_tracker(either):
    g, floor, p = either
    p.belongings.weapon = _wep("Sword")
    _mob(g, floor, hp=1000)
    add_buff(p.buffs, "cleave_tracker", 4.0)
    _clear_spent(g, p)
    assert g.use_weapon_ability("d", 6, 5)
    assert charge_total(p) == pytest.approx(2.0)
    assert not has_buff(p.buffs, "cleave_tracker")
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == pytest.approx(p.get_attack_delay())


def test_abilities_refuse_without_a_target_enough_strength_or_charge():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    assert g.use_weapon_ability("d", 6, 5) is False
    _mob(g, floor)
    p.strength = 1
    assert g.use_weapon_ability("d", 6, 5) is False
    p.strength = 20
    get_charger(p).state.charges = 0
    assert g.use_weapon_ability("d", 6, 5) is False
    get_charger(p).state.partial = 0.99
    assert g.use_weapon_ability("d", 6, 5) is False
    assert charge_total(p) == pytest.approx(0.99)


def test_only_duelists_use_weapon_abilities():
    g, floor = _room()
    w = _duelist(g, cls="warrior", weapon="Sword")
    _mob(g, floor)
    assert g.use_weapon_ability("d", 6, 5) is False


def test_ability_attacks_use_the_ability_weapon_and_it_resets():
    g, floor = _room()
    p = _duelist(g, weapon="Dagger")
    p.belongings.secondary_weapon = _wep("Greatsword")
    p.subclass_info.subclass = Subclass.CHAMPION
    mob = _mob(g, floor, hp=10000)
    assert g.use_weapon_ability("d", 6, 5, use_secondary=True)
    assert p.belongings.attacking_weapon() is p.belongings.weapon
    assert 10000 - mob.hp >= 5 * 6 // 6 + 7


@pytest.mark.parametrize("name,base,per", [("Cudgel", 3, 1.5), ("Hand Axe", 4, 1.5), ("Mace", 5, 1.5),
                                            ("Battle Axe", 5, 1.5), ("War Hammer", 6, 1.5)])
def test_heavy_blow_boost_only_against_a_surprised_foe(name, base, per, attacks):
    g, floor = _room()
    p = _duelist(g, weapon=_wep(name, level=2))
    mob = _mob(g, floor)
    mob.ai_state = "hunting"
    assert g.use_weapon_ability("d", 6, 5)
    assert attacks[-1] == (1.0, 0)
    mob.ai_state = "sleeping"
    get_charger(p).state.charges = 2
    assert g.use_weapon_ability("d", 6, 5)
    assert attacks[-1] == (1.0, base + round(per * 2))


def test_heavy_blow_dazes_a_survivor():
    g, floor = _room()
    _duelist(g, weapon="Mace")
    mob = _mob(g, floor, hp=10000)
    assert g.use_weapon_ability("d", 6, 5)
    assert get_buff(mob.buffs, "daze").remaining == pytest.approx(5.0)


def test_spike_needs_distance_and_shoves_its_target_back(attacks):
    g, floor = _room()
    p = _duelist(g, weapon="Spear")
    near = _mob(g, floor, hp=10000)
    assert g.use_weapon_ability("d", 6, 5) is False
    near.pos = Position(x=7, y=5)
    _see(g)
    assert g.use_weapon_ability("d", 7, 5)
    assert attacks == [(1.0, 9)]
    assert near.pos.x == 8


@pytest.mark.parametrize("name,boost", [("Gloves", 3), ("Sai", 4), ("Gauntlet", 5)])
def test_combo_strike_grows_with_recent_hits(name, boost, attacks):
    g, floor = _room()
    p = _duelist(g, weapon=_wep(name, level=1))
    mob = _mob(g, floor, hp=10000)
    mob.defense_skill = 0
    for _ in range(3):
        g.on_duelist_hit(p)
    assert get_buff(p.buffs, "combo_hits_tracker").level == 3
    assert g.use_weapon_ability("d", 6, 5)
    assert attacks == [(1.0, (boost + 1) * 3)]
    assert not has_buff(p.buffs, "combo_hits_tracker")


def test_sickle_turns_the_blow_into_bleeding():
    g, floor = _room()
    p = _duelist(g, weapon=_wep("Sickle", level=2))
    mob = _mob(g, floor, hp=1000)
    assert g.use_weapon_ability("d", 6, 5)
    assert mob.hp == 1000
    assert get_buff(mob.buffs, "bleeding").state.level == 20.0
    assert not has_buff(mob.buffs, "harvest_bleed_tracker")


def test_war_scythe_bleed_scales_with_level():
    g, floor = _room()
    _duelist(g, weapon=_wep("War Scythe", level=2))
    mob = _mob(g, floor, hp=1000)
    assert g.use_weapon_ability("d", 6, 5)
    assert get_buff(mob.buffs, "bleeding").state.level == 39.0


def test_lunge_leaps_beside_a_foe_two_cells_away_and_strikes(attacks):
    g, floor = _room()
    p = _duelist(g, weapon="Rapier")
    mob = _mob(g, floor, x=7, y=5, hp=10000)
    _see(g)
    assert g.use_weapon_ability("d", 7, 5)
    assert (p.pos.x, p.pos.y) == (6, 5)
    assert attacks == [(1.0, 5)]


def test_lunge_refuses_a_foe_next_to_her_or_too_far():
    g, floor = _room()
    p = _duelist(g, weapon="Rapier")
    near = _mob(g, floor, x=6, y=5)
    _see(g)
    assert g.use_weapon_ability("d", 6, 5) is False
    near.pos = Position(x=10, y=5)
    _see(g)
    assert g.use_weapon_ability("d", 10, 5) is False
    assert charge_total(p) == 2.0


def test_lunge_at_an_empty_cell_spends_a_charge_and_does_not_count_as_an_ability():
    g, floor = _room()
    p = _duelist(g, weapon="Katana")
    _pts(p, precise_assault=1)
    floor.grid[5][6] = TileType.WALL
    floor.rebuild_flags()
    _see(g)
    assert g.use_weapon_ability("d", 7, 5)
    assert charge_total(p) == pytest.approx(1.0)
    assert not has_buff(p.buffs, "precise_assault_tracker")
    assert (p.pos.x, p.pos.y) != (5, 5)


@pytest.mark.parametrize("name,reach", [("Dagger", 5), ("Dirk", 4), ("Assassin's Blade", 3)])
def test_sneak_steps_to_a_nearby_cell_and_vanishes(name, reach):
    g, floor = _room()
    p = _duelist(g, weapon=_wep(name, level=1))
    _see(g)
    assert g.use_weapon_ability("d", 5 + reach, 5)
    assert (p.pos.x, p.pos.y) == (5 + reach, 5)
    assert get_buff(p.buffs, "invisibility").remaining == pytest.approx(2 + 1 - 1)


def test_sneak_refuses_far_or_occupied_cells():
    g, floor = _room()
    p = _duelist(g, weapon="Assassin's Blade")
    _mob(g, floor, x=7, y=5)
    _see(g)
    assert g.use_weapon_ability("d", 9, 5) is False
    assert g.use_weapon_ability("d", 7, 5) is False
    assert charge_total(p) == 2.0


def test_guard_blocks_every_attack_until_she_attacks_after_blocking():
    g, floor = _room()
    p = _duelist(g, weapon=_wep("Round Shield", level=1))
    mob = _mob(g, floor, hp=100)
    assert g.use_weapon_ability("d", None, None)
    guard = get_buff(p.buffs, "guard_tracker")
    assert guard.remaining == pytest.approx(6.0)
    mob.attack_skill = 10 ** 6
    res = resolve_melee_attack(mob, p, floor.mobs, 5, 5, floor=floor, game=g)
    assert res["missed"] and res["defense_verb"] == "guarded"
    assert guard.state.has_blocked
    resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert not has_buff(p.buffs, "guard_tracker")


def test_greatshield_guards_for_three_plus_level():
    g, floor = _room()
    p = _duelist(g, weapon=_wep("Greatshield", level=2))
    assert g.use_weapon_ability("d", None, None)
    assert get_buff(p.buffs, "guard_tracker").remaining == pytest.approx(5.0)


@pytest.mark.parametrize("name,buff", [("Quarterstaff", "defensive_stance"), ("Scimitar", "sword_dance")])
def test_stances_last_three_plus_level_turns_and_are_instant(name, buff, either):
    g, floor, p = either
    p.belongings.weapon = _wep(name, level=2)
    _clear_spent(g, p)
    assert g.use_weapon_ability("d", None, None)
    assert get_buff(p.buffs, buff).remaining == pytest.approx(5.0)
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 0.0


def test_defensive_stance_triples_evasion_and_sword_dance_raises_accuracy_and_speed():
    from app.engine.entities.buffs import fold_buffs
    g, floor = _room()
    p = _duelist(g)
    add_buff(p.buffs, "defensive_stance", 4.0)
    assert fold_buffs(p, "evasion", 10, False) == 30
    add_buff(p.buffs, "sword_dance", 4.0)
    assert fold_buffs(p, "accuracy", 10, False) == 15


def test_whip_lashes_every_enemy_in_reach():
    g, floor = _room()
    p = _duelist(g, weapon="Whip")
    near = _mob(g, floor, "a", 6, 5, hp=10000)
    far = _mob(g, floor, "b", 8, 5, hp=10000)
    too_far = _mob(g, floor, "c", 15, 15, hp=10000)
    _see(g)
    assert g.use_weapon_ability("d", None, None)
    assert near.hp < 10000 and far.hp < 10000 and too_far.hp == 10000


def test_whip_with_nobody_in_reach_is_refused():
    g, floor = _room()
    p = _duelist(g, weapon="Whip")
    assert g.use_weapon_ability("d", None, None) is False
    assert charge_total(p) == 2.0


def test_flail_spins_up_to_three_times_and_the_attack_after_hits_harder(attacks):
    g, floor = _room()
    p = _duelist(g, weapon=_wep("Flail", level=1))
    p.level = 7
    get_charger(p).state.charges = 4
    for expected in (1, 2, 3):
        assert g.use_weapon_ability("d", None, None)
        assert get_buff(p.buffs, "spin_tracker").level == expected
    assert charge_total(p) == pytest.approx(3.0)
    assert g.use_weapon_ability("d", None, None) is False
    bonus = 0
    for _p, _s, bt, buff in tuple(p.buffs.hooked("melee_bonus")):
        bonus = bt.melee_bonus(p, buff, bonus)
    assert bonus == 3 * (8 + 2 * 1)
    assert not has_buff(p.buffs, "spin_tracker")


def test_flail_spin_charge_is_free_while_spinning_and_spin_takes_a_turn(either):
    g, floor, p = either
    p.belongings.weapon = _wep("Flail")
    _clear_spent(g, p)
    assert g.use_weapon_ability("d", None, None)
    assert charge_total(p) == pytest.approx(1.0)
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 1.0
    assert g.use_weapon_ability("d", None, None)
    assert charge_total(p) == pytest.approx(1.0)


def test_crossbow_charges_a_shot_once():
    g, floor = _room()
    p = _duelist(g, weapon="Crossbow")
    assert g.use_weapon_ability("d", None, None)
    assert has_buff(p.buffs, "charged_shot")
    assert g.use_weapon_ability("d", None, None) is False
    assert charge_total(p) == pytest.approx(1.0)


def test_charged_shot_never_misses_and_flings_the_target():
    g, floor = _room()
    p = _duelist(g, weapon="Crossbow")
    mob = _mob(g, floor, hp=10000)
    mob.defense_skill = 10 ** 6
    p.attack_skill = 1
    add_buff(p.buffs, "charged_shot", 1000.0)
    res = resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert res["hit"]
    assert mob.pos.x > 6
    assert not has_buff(p.buffs, "charged_shot")


def test_runic_slash_boosts_the_next_enchantment_proc_by_three_plus_half_a_level():
    from app.engine.entities.buffs import fold_buffs
    g, floor = _room()
    p = _duelist(g, weapon=_wep("Runic Blade", level=2))
    _mob(g, floor, hp=10000)
    tracker = add_buff(p.buffs, "runic_slash_tracker", 1000.0)
    tracker.level = 8
    assert fold_buffs(p, "enchant_factor", 1.0) == pytest.approx(5.0)
    assert not has_buff(p.buffs, "runic_slash_tracker")


def test_runic_slash_ability_leaves_no_tracker_behind():
    g, floor = _room()
    p = _duelist(g, weapon="Runic Blade")
    _mob(g, floor, hp=10000)
    assert g.use_weapon_ability("d", 6, 5)
    assert not has_buff(p.buffs, "runic_slash_tracker")


def test_greataxe_retribution_needs_less_than_half_health(attacks):
    g, floor = _room()
    p = _duelist(g, weapon=_wep("Greataxe", level=1))
    p.strength = 30
    mob = _mob(g, floor, hp=10000)
    assert g.use_weapon_ability("d", 6, 5) is False
    p.hp = p.get_total_max_hp() // 4
    assert g.use_weapon_ability("d", 6, 5)
    assert attacks == [(1.0, 17)]


def test_pickaxe_strikes_bonus_against_inorganic_and_leaves_vulnerable(attacks):
    g, floor = _room()
    p = _duelist(g, weapon=_wep("Pickaxe", level=1))
    mob = _mob(g, floor, hp=10000)
    assert g.use_weapon_ability("d", 6, 5)
    assert attacks[-1] == (1.0, 0)
    assert get_buff(mob.buffs, "vulnerable").remaining == pytest.approx(3.0)
    mob.properties = ["INORGANIC"]
    get_charger(p).state.charges = 2
    assert g.use_weapon_ability("d", 6, 5)
    assert attacks[-1] == (1.0, 10)


def test_weapon_ability_events_name_the_ability():
    g, floor = _room()
    _duelist(g, weapon="Sword")
    _mob(g, floor)
    g.flush_events()
    assert g.use_weapon_ability("d", 6, 5)
    used = [e for e in g.flush_events() if e["type"] == "WEAPON_ABILITY_USED"]
    assert used and used[0]["data"]["ability"] == "cleave"


# --- Champion ----------------------------------------------------------------

def test_champion_swaps_weapons_for_free_and_others_cannot():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    second = _wep("Mace")
    p.belongings.secondary_weapon = second
    assert g.swap_weapons("d") is False
    p.subclass_info.subclass = Subclass.CHAMPION
    first = p.belongings.weapon
    assert g.swap_weapons("d") is True
    assert p.belongings.weapon is second and p.belongings.secondary_weapon is first


def test_swap_weapons_is_free_in_a_turn_room():
    g, floor = _room(TurnBasedGameInstance)
    p = _duelist(g, weapon="Sword")
    p.subclass_info.subclass = Subclass.CHAMPION
    p.belongings.secondary_weapon = _wep("Mace")
    action = build_turn_action(g, p, msg.SwapWeapons(type="SWAP_WEAPONS"))
    assert action is not None and action.cost == 0.0


# --- Monk --------------------------------------------------------------------

def _monk(g, **kw):
    p = _duelist(g, **kw)
    p.subclass_info.subclass = Subclass.MONK
    ensure_monk_energy(p)
    return p


def _energy(p, value):
    get_buff(p.buffs, "monk_energy").state.energy = float(value)


@pytest.mark.parametrize("name,expected", [("Rat", 1.0)])
def test_monk_kills_feed_energy(name, expected):
    g, floor = _room()
    p = _monk(g)
    mob = _mob(g, floor)
    gain_energy(p, mob)
    assert p.monk_energy == expected


def test_monk_energy_per_kill_by_mob_kind():
    from app.engine.entities.mobs import Ghoul, Wraith
    g, floor = _room()
    p = _monk(g)
    for mob, gain in ((Ghoul(id="g", pos=Position(x=1, y=1)), 0.5), (Wraith(id="w", pos=Position(x=1, y=1)), 0.5)):
        _energy(p, 0)
        gain_energy(p, mob)
        assert p.monk_energy == gain
    boss = _mob(g, floor)
    boss.properties = ["BOSS"]
    _energy(p, 0)
    gain_energy(p, boss)
    assert p.monk_energy == 5.0
    boss.properties = ["MINIBOSS"]
    _energy(p, 0)
    gain_energy(p, boss)
    assert p.monk_energy == 3.0


def test_monk_energy_caps_at_ten_rising_with_level():
    g, floor = _room()
    p = _monk(g)
    mob = _mob(g, floor)
    _energy(p, 9.5)
    gain_energy(p, mob)
    assert p.monk_energy == 10.0 and p.get_max_monk_energy() == 10
    p.level = 30
    assert p.get_max_monk_energy() == 20


def test_unencumbered_spirit_multiplies_energy_by_light_gear_tier():
    g, floor = _room()
    p = _monk(g, weapon="Gloves")
    p.belongings.armor = ClothArmor(id="c")
    mob = _mob(g, floor)
    _pts(p, unencumbered_spirit=3)
    gain_energy(p, mob)
    assert p.monk_energy == pytest.approx(3.0)
    _energy(p, 0)
    p.belongings.armor = None
    _pts(p, unencumbered_spirit=1)
    gain_energy(p, mob)
    assert p.monk_energy == pytest.approx(1.5)


def test_unencumbered_spirit_at_three_points_gifts_cloth_armor_and_gloves_once():
    g, _ = _room()
    p = _monk(g)
    before = len(p.belongings.backpack.items)
    talent_impl(Talent.UNENCUMBERED_SPIRIT, "duelist").on_upgraded(p, 2, g)
    assert len(p.belongings.backpack.items) == before
    talent_impl(Talent.UNENCUMBERED_SPIRIT, "duelist").on_upgraded(p, 3, g)
    assert len(p.belongings.backpack.items) == before + 2


@pytest.mark.parametrize("vigor,threshold", [(0, 1.2), (1, 1.0), (2, 0.8), (3, 0.6)])
def test_monastic_vigor_lowers_the_empowerment_threshold(vigor, threshold):
    g, _ = _room()
    p = _monk(g)
    if vigor:
        _pts(p, monastic_vigor=vigor)
    cap = p.get_max_monk_energy()
    _energy(p, min(cap, threshold * cap - 0.01))
    assert not abilities_empowered(p)
    _energy(p, min(cap, threshold * cap))
    assert abilities_empowered(p) == (threshold * cap <= cap)


def test_flurry_strikes_twice_ignoring_armor_costs_one_energy_and_no_time(either):
    g, floor, p = either
    p.subclass_info.subclass = Subclass.MONK
    ensure_monk_energy(p)
    _energy(p, 3)
    mob = _mob(g, floor, hp=100000)
    mob.dr_min = mob.dr_max = 50
    _clear_spent(g, p)
    assert g.use_monk_ability("d", "flurry", 6, 5)
    assert p.monk_energy == 2.0
    assert mob.hp < 100000
    assert has_buff(p.buffs, "flurry_cooldown_tracker")
    assert not has_buff(p.buffs, "unarmed_ability_tracker")
    assert g.use_monk_ability("d", "flurry", 6, 5) is False
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 0.0


def test_flurry_unarmed_damage_comes_from_strength_not_the_weapon(monkeypatch):
    g, floor = _room()
    p = _monk(g, weapon="Greatsword")
    _energy(p, 3)
    add_buff(p.buffs, "unarmed_ability_tracker", 10.0)
    assert (p.get_damage_min(), p.get_damage_max()) == (1, p.strength - 8)
    p.buffs.discard("unarmed_ability_tracker")
    assert p.get_damage_min() == p.belongings.weapon.tier


def test_flurry_refuses_without_target_or_energy_and_keeps_the_energy():
    g, floor = _room()
    p = _monk(g)
    _energy(p, 0)
    mob = _mob(g, floor)
    assert g.use_monk_ability("d", "flurry", 6, 5) is False
    _energy(p, 5)
    assert g.use_monk_ability("d", "flurry", 9, 9) is False
    assert p.monk_energy == 5.0


def test_flurry_empowered_procs_the_weapon_enchantment():
    g, floor = _room()
    p = _monk(g, weapon="Sword")
    _pts(p, monastic_vigor=1)
    _energy(p, 10)
    mob = _mob(g, floor, hp=100000)
    seen = []
    from app.engine.entities.weapons import weapon_enchants
    monkeypatch_target = weapon_enchants.apply_enchant_proc

    def spy(*a, **kw):
        seen.append(a[0])
        return monkeypatch_target(*a, **kw)

    weapon_enchants.apply_enchant_proc = spy
    try:
        p.belongings.weapon.enchantment = "vampiric"
        assert abilities_empowered(p)
        assert g.use_monk_ability("d", "flurry", 6, 5)
    finally:
        weapon_enchants.apply_enchant_proc = monkeypatch_target
    assert seen


def test_focus_makes_the_next_attack_miss_once_and_takes_a_turn_unless_empowered(either):
    g, floor, p = either
    p.subclass_info.subclass = Subclass.MONK
    ensure_monk_energy(p)
    _energy(p, 5)
    mob = _mob(g, floor)
    _clear_spent(g, p)
    assert g.use_monk_ability("d", "focus")
    assert p.monk_energy == 3.0 and has_buff(p.buffs, "focus_parry_buff")
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 1.0
    assert g.use_monk_ability("d", "focus") is False
    mob.attack_skill = 10 ** 6
    res = resolve_melee_attack(mob, p, floor.mobs, 5, 5, floor=floor, game=g)
    assert res["missed"] and not has_buff(p.buffs, "focus_parry_buff")


def test_empowered_focus_is_instant():
    g, floor = _room(TurnBasedGameInstance)
    p = _monk(g)
    g.update_tick(0.05)
    _pts(p, monastic_vigor=1)
    _energy(p, 10)
    _clear_spent(g, p)
    assert g.use_monk_ability("d", "focus")
    assert _spent(g, p) == 0.0


def test_dash_leaps_up_to_four_cells_eight_when_empowered():
    g, floor = _room()
    p = _monk(g)
    _energy(p, 5)
    _see(g)
    assert g.use_monk_ability("d", "dash", 5 + 5, 5) is False
    assert g.use_monk_ability("d", "dash", 5 + 4, 5)
    assert (p.pos.x, p.pos.y) == (9, 5) and p.monk_energy == 2.0
    _pts(p, monastic_vigor=1)
    _energy(p, 10)
    p.pos = Position(x=1, y=5)
    _see(g)
    assert g.use_monk_ability("d", "dash", 9, 5)


def test_dash_is_refused_onto_an_occupied_cell_or_while_rooted():
    g, floor = _room()
    p = _monk(g)
    _energy(p, 5)
    _mob(g, floor, x=7, y=5)
    _see(g)
    assert g.use_monk_ability("d", "dash", 7, 5) is False
    add_buff(p.buffs, "roots", 5.0)
    assert g.use_monk_ability("d", "dash", 8, 5) is False
    assert p.monk_energy == 5.0


def test_dragon_kick_hits_six_times_unarmed_and_flings_the_foe_paralysed():
    g, floor = _room()
    p = _monk(g)
    _energy(p, 5)
    mob = _mob(g, floor, hp=100000)
    assert g.use_monk_ability("d", "dragon_kick", 6, 5)
    assert p.monk_energy == 1.0
    assert mob.pos.x > 6
    assert get_buff(mob.buffs, "paralysis") is not None
    assert not has_buff(p.buffs, "unarmed_ability_tracker")


def test_empowered_dragon_kick_flings_every_adjacent_enemy():
    g, floor = _room()
    p = _monk(g)
    _pts(p, monastic_vigor=1)
    _energy(p, 10)
    a = _mob(g, floor, "a", 6, 5, hp=100000)
    b = _mob(g, floor, "b", 5, 6, hp=100000)
    assert g.use_monk_ability("d", "dragon_kick", 6, 5)
    assert b.pos.y > 6 and get_buff(b.buffs, "paralysis") is not None


def test_meditate_cleanses_recharges_and_takes_five_turns(either):
    g, floor, p = either
    p.subclass_info.subclass = Subclass.MONK
    ensure_monk_energy(p)
    _energy(p, 5)
    add_buff(p.buffs, "poison", 10.0, level=3)
    _clear_spent(g, p)
    assert g.use_monk_ability("d", "meditate")
    assert not has_buff(p.buffs, "poison")
    assert not has_buff(p.buffs, "recharging")
    delay = get_buff(p.buffs, "meditate_recharge_delay")
    assert delay.remaining == pytest.approx(4.0)
    from app.engine.game.buff_types.duelist import MeditateRechargeDelay
    MeditateRechargeDelay().expire_player(g, p, delay, floor, p.floor_id)
    assert get_buff(p.buffs, "recharging").remaining == pytest.approx(8.0)
    assert get_buff(p.buffs, "artifact_recharge").remaining == pytest.approx(8.0)
    assert p.monk_energy == 0.0
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 5.0


def test_empowered_meditate_heals_a_fifth_of_missing_health_and_cuts_damage_to_a_fifth():
    g, floor = _room()
    p = _monk(g)
    _pts(p, monastic_vigor=1)
    _energy(p, 10)
    p.hp = 10
    assert g.use_monk_ability("d", "meditate")
    assert p.heal_left == pytest.approx(round((p.get_total_max_hp() - 10) / 5))
    assert has_buff(p.buffs, "meditate_resistance")
    hp = p.hp
    p.take_damage(10)
    assert hp - p.hp == 2


def test_meditate_resistance_cuts_attacks_to_a_fifth_before_armor():
    g, floor = _room()
    p = _monk(g)
    add_buff(p.buffs, "meditate_resistance", 5.0)
    from app.engine.entities.buffs import fold_buffs
    assert p.buffs.get("meditate_resistance") is not None
    assert fold_buffs(p, "attack_taken", 50) == pytest.approx(10.0)


def test_monk_energy_kill_through_the_game_flow():
    g, floor = _room()
    p = _monk(g, weapon="Sword")
    mob = _mob(g, floor, hp=1)
    p.attack_skill = 1000
    g.move_entity("d", 1, 0)
    assert not mob.is_alive and p.monk_energy == 1.0


def test_combined_energy_refunds_one_energy_in_either_order():
    g, floor = _room()
    p = _monk(g, weapon="Sword")
    _pts(p, combined_energy=3)
    _energy(p, 6)
    _mob(g, floor, hp=100000)
    assert g.use_monk_ability("d", "dash", 5, 6)
    assert get_buff(p.buffs, "combined_energy_ability_tracker").state.monk_used
    assert p.monk_energy == 3.0
    p.pos = Position(x=5, y=5)
    assert g.use_weapon_ability("d", 6, 5)
    assert p.monk_energy == 4.0
    assert not has_buff(p.buffs, "combined_energy_ability_tracker")


def test_combined_energy_weapon_ability_first_then_monk_ability():
    g, floor = _room()
    p = _monk(g, weapon="Sword")
    _pts(p, combined_energy=1)
    _energy(p, 6)
    _mob(g, floor, hp=100000)
    assert g.use_weapon_ability("d", 6, 5)
    assert get_buff(p.buffs, "combined_energy_ability_tracker").state.wep_used
    assert g.use_monk_ability("d", "dragon_kick", 6, 5)
    assert p.monk_energy == 6 - 4 + 1
    assert not has_buff(p.buffs, "combined_energy_ability_tracker")


def test_combined_energy_ignores_cheap_abilities_below_the_threshold():
    g, floor = _room()
    p = _monk(g)
    _pts(p, combined_energy=1)
    _energy(p, 6)
    assert g.use_monk_ability("d", "focus")
    assert not has_buff(p.buffs, "combined_energy_ability_tracker")


def test_the_monk_tracker_expires_after_five_turns():
    g, floor = _room()
    p = _monk(g)
    _pts(p, combined_energy=3)
    _energy(p, 6)
    assert g.use_monk_ability("d", "focus")
    tracker = get_buff(p.buffs, "combined_energy_ability_tracker")
    assert tracker.remaining == pytest.approx(5.0)


# --- Armor abilities ---------------------------------------------------------

def _heroic(p, ability, charge=100.0):
    p.armor_ability = ability
    p.armor_charge = charge
    p.level = 25


def test_challenge_freezes_spectators_and_marks_both_duelists():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.CHALLENGE)
    foe = _mob(g, floor, "foe", 6, 5, hp=1000)
    other = _mob(g, floor, "other", 9, 9, hp=1000)
    _see(g)
    assert g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5)
    assert p.armor_charge == 65
    assert has_buff(p.buffs, "duel_participant") and get_buff(foe.buffs, "duel_participant").source_id == "d"
    spectators = get_buff(other.buffs, "spectator_freeze")
    assert spectators is not None and not has_buff(foe.buffs, "spectator_freeze")
    assert other.take_damage(50) == 0 and other.hp == 1000
    assert get_buff(p.buffs, "duel_participant").state.left == 10


def test_challenge_refuses_allies_unseen_foes_and_a_second_duel():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.CHALLENGE)
    ally = _mob(g, floor, "ally", 6, 5)
    ally.faction = p.faction
    _see(g)
    assert g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5) is False
    ally.faction = Faction.DUNGEON
    assert g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5)
    assert g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5) is False
    assert p.armor_charge == 65


def test_challenge_ends_after_ten_turns_and_wakes_the_spectators():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.CHALLENGE)
    _pts(p, elimination_match=1)
    foe = _mob(g, floor, "foe", 6, 5, hp=1000)
    other = _mob(g, floor, "other", 9, 9, hp=1000)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5)
    _turn(p, g, 10)
    assert not has_buff(p.buffs, "duel_participant") and not has_buff(foe.buffs, "duel_participant")
    assert not has_buff(other.buffs, "spectator_freeze")
    assert get_buff(p.buffs, "elimination_match_tracker").remaining == pytest.approx(3.0)


def test_challenge_ends_when_the_foe_walks_away():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.CHALLENGE)
    foe = _mob(g, floor, "foe", 6, 5, hp=1000)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5)
    foe.pos = Position(x=15, y=5)
    _turn(p, g)
    assert not has_buff(p.buffs, "duel_participant")


def test_invigorating_victory_heals_a_share_of_the_damage_taken_plus_five_per_point():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    p.level = 25
    p.max_hp = p.hp = 100
    _heroic(p, ArmorAbilityType.CHALLENGE)
    _pts(p, invigorating_victory=2)
    foe = _mob(g, floor, "foe", 6, 5, hp=10)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5)
    p.take_damage(40)
    assert get_buff(p.buffs, "duel_participant").state.taken_dmg == 40
    hp = p.hp
    foe.hp, foe.is_alive = 0, False
    g.handle_mob_death(foe, floor, 1)
    assert p.hp - hp == round(40 * (1 - 0.707 ** 2)) + 10
    assert not has_buff(p.buffs, "duel_participant")


def test_close_the_gap_blinks_toward_the_foe_up_to_one_plus_points_cells():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.CHALLENGE)
    _pts(p, close_the_gap=2)
    _mob(g, floor, "foe", 5, 9, hp=1000)
    _see(g)
    assert g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 5, 9)
    assert (p.pos.x, p.pos.y) == (5, 8)


def test_challenge_is_refused_beyond_five_cells_without_close_the_gap():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.CHALLENGE)
    _mob(g, floor, "foe", 5, 11, hp=1000)
    _see(g)
    assert g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 5, 11) is False
    assert p.armor_charge == 100


def test_elimination_match_cheapens_the_next_challenge_once():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    ability = g.ARMOR_ABILITY_MAP[ArmorAbilityType.CHALLENGE]
    _pts(p, elimination_match=2)
    assert ability.get_cost(p) == pytest.approx(35)
    add_buff(p.buffs, "elimination_match_tracker", 3.0)
    assert ability.get_cost(p) == pytest.approx(35 * 0.84 ** 2)


def test_heroic_energy_lowers_every_duelist_ability_cost():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _pts(p, heroic_energy=4)
    for ability, base in ((ArmorAbilityType.CHALLENGE, 35), (ArmorAbilityType.ELEMENTAL_STRIKE, 25),
                          (ArmorAbilityType.FEINT, 50)):
        assert g.ARMOR_ABILITY_MAP[ability].get_cost(p) == pytest.approx(base * 0.6)


def test_elemental_strike_without_an_enchantment_hurts_every_enemy_in_the_cone():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    _heroic(p, ArmorAbilityType.ELEMENTAL_STRIKE)
    front = _mob(g, floor, "a", 6, 5, hp=10000)
    behind = _mob(g, floor, "b", 8, 5, hp=10000)
    off = _mob(g, floor, "c", 5, 12, hp=10000)
    _see(g)
    assert g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, 8, 5)
    assert p.armor_charge == 75
    assert front.hp < 10000 and behind.hp < 10000 and off.hp == 10000


def test_elemental_strike_reach_widens_the_cone_and_range():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    _heroic(p, ArmorAbilityType.ELEMENTAL_STRIKE)
    far = _mob(g, floor, "far", 10, 5, hp=10000)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, 10, 5)
    assert far.hp == 10000
    _pts(p, elemental_reach=1)
    p.armor_charge = 100
    g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, 10, 5)
    assert far.hp < 10000


def test_elemental_strike_blooming_roots_the_cone_and_striking_force_lengthens_it():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    p.belongings.weapon.enchantment = "blooming"
    _heroic(p, ArmorAbilityType.ELEMENTAL_STRIKE)
    _pts(p, striking_force=2)
    mob = _mob(g, floor, "a", 7, 5, hp=10000)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, 7, 5)
    assert get_buff(mob.buffs, "roots").remaining == pytest.approx(round(6 * 1.6))


def test_elemental_strike_blocking_shields_per_enemy_and_directed_power_marks_the_strike():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    p.belongings.weapon.enchantment = "blocking"
    _heroic(p, ArmorAbilityType.ELEMENTAL_STRIKE)
    _mob(g, floor, "a", 6, 5, hp=10000)
    _mob(g, floor, "b", 7, 5, hp=10000)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, 7, 5)
    assert p.get_shield("barrier").amount == 12
    assert not has_buff(p.buffs, "directed_power_tracker")


def test_elemental_strike_takes_the_attack_delay_in_a_turn_room():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room(TurnBasedGameInstance)
    p = _duelist(g, weapon="Sword")
    g.update_tick(0.05)
    _heroic(p, ArmorAbilityType.ELEMENTAL_STRIKE)
    _mob(g, floor, "a", 6, 5, hp=10000)
    _see(g)
    _clear_spent(g, p)
    assert g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, 6, 5)
    assert _spent(g, p) == pytest.approx(p.get_attack_delay())


def test_feint_leaps_one_cell_leaving_an_afterimage_that_draws_attackers():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.FEINT)
    mob = _mob(g, floor, "foe", 7, 5, hp=100)
    mob.ai_state = "hunting"
    mob.aggro_target_id = "d"
    _see(g)
    assert g.use_armor_ability("d", ArmorAbilityType.FEINT, 4, 5)
    assert (p.pos.x, p.pos.y) == (4, 5) and p.armor_charge == 50
    image = next(m for m in floor.mobs.values() if m.type == "afterimage")
    assert (image.pos.x, image.pos.y) == (5, 5) and mob.aggro_target_id == image.id
    assert has_buff(image.buffs, "afterimage_fade")


def test_feint_refuses_far_or_blocked_cells_and_spends_a_turn(either):
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor, p = either
    _heroic(p, ArmorAbilityType.FEINT)
    _mob(g, floor, "blocker", 4, 5)
    _see(g)
    assert g.use_armor_ability("d", ArmorAbilityType.FEINT, 3, 5) is False
    assert g.use_armor_ability("d", ArmorAbilityType.FEINT, 4, 5) is False
    _clear_spent(g, p)
    assert g.use_armor_ability("d", ArmorAbilityType.FEINT, 5, 6)
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 1.0
    assert p.armor_charge == 50


def test_the_afterimage_fades_just_before_the_next_action():
    from app.engine.entities.subclasses import ArmorAbilityType
    from app.engine.game.tick_steps import run_buff_upkeep
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.FEINT)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.FEINT, 4, 5)
    image = next(m for m in floor.mobs.values() if m.type == "afterimage")
    for _ in range(3):
        run_buff_upkeep(g, image, floor, 1, False, 1.0)
    assert image.id not in floor.mobs


def test_striking_the_afterimage_grants_haste_weakens_the_attacker_and_arms_counter_ability():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g)
    _heroic(p, ArmorAbilityType.FEINT)
    _pts(p, feigned_retreat=2, expose_weakness=2, counter_ability=2)
    mob = _mob(g, floor, "foe", 7, 5, hp=100)
    mob.ai_state = "hunting"
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.FEINT, 4, 5)
    image = next(m for m in floor.mobs.values() if m.type == "afterimage")
    resolve_melee_attack(mob, image, floor.mobs, 5, 5, floor=floor, game=g)
    assert get_buff(p.buffs, "haste").remaining == pytest.approx(4.0)
    assert get_buff(mob.buffs, "vulnerable").remaining == pytest.approx(4.0)
    assert get_buff(mob.buffs, "weakness").remaining == pytest.approx(4.0)
    assert get_buff(p.buffs, "counter_ability_tracker").remaining == pytest.approx(3.0)


def test_counter_ability_refunds_weapon_charge_on_the_next_ability():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    p.level = 7
    _pts(p, counter_ability=2)
    get_charger(p).state.charges = 2
    _mob(g, floor)
    add_buff(p.buffs, "counter_ability_tracker", 3.0)
    assert g.use_weapon_ability("d", 6, 5)
    assert charge_total(p) == pytest.approx(1.0 + 0.75)
    assert not has_buff(p.buffs, "counter_ability_tracker")


# --- Wire --------------------------------------------------------------------

def test_the_wire_view_carries_charge_energy_and_stance_from_buffs():
    g, floor = _room()
    p = _monk(g)
    _energy(p, 4)
    data = g._serialize_player(p)
    assert data["weapon_charge"] == 2.0 and data["finisher_ready"] is True
    assert data["max_weapon_charges"] == 2 and data["monk_energy"] == 4.0
    assert data["brawler_stance"] is False


def test_buff_icons_show_monk_energy_and_duel_but_not_the_charger():
    from app.engine.entities.subclasses import ArmorAbilityType
    from app.engine.game.buff_icons import collect_effects
    g, floor = _room()
    p = _monk(g)
    _energy(p, 4)
    foe = _mob(g, floor, "foe", 6, 5, hp=1000)
    _heroic(p, ArmorAbilityType.CHALLENGE)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.CHALLENGE, 6, 5)
    keys = [e.key for e in collect_effects(p)]
    assert "monk_energy" in keys and "duel_participant" in keys and "weapon_charger" not in keys
    assert [e.key for e in collect_effects(foe)].count("duel_participant") == 0


def test_brawlers_stance_toggles_and_persists_for_fifty_turns():
    g, floor = _room()
    p = _duelist(g)
    from app.engine.game.duelist_weapon_skills import BRAWLERS_STANCE_ABILITY
    assert BRAWLERS_STANCE_ABILITY.use(g, p, None, None, None)
    assert p.brawler_stance
    assert BRAWLERS_STANCE_ABILITY.use(g, p, None, None, None)
    assert not p.brawler_stance and has_buff(p.buffs, "brawlers_stance")
    _turn(p, g, 49)
    assert has_buff(p.buffs, "brawlers_stance")
    _turn(p, g, 1)
    assert not has_buff(p.buffs, "brawlers_stance")


# --- Through the real flows --------------------------------------------------

def test_a_bump_attack_fires_aggressive_barrier_and_patient_strike_reads_the_rest():
    g, floor = _room()
    p = _duelist(g, cls="warrior", weapon="Sword")
    _pts(p, aggressive_barrier=2)
    p.hp = 5
    p.attack_skill = 1000
    mob = _mob(g, floor, hp=10000)
    g.move_entity("d", 1, 0)
    assert p.get_shield("barrier").amount == 5
    assert has_buff(p.buffs, "aggressive_barrier_cooldown")


def test_patient_strike_after_waiting_adds_damage_to_a_bump_attack():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    _pts(p, patient_strike=2)
    p.attack_skill = 1000
    p.talents.fire("on_rest", g)
    assert has_buff(p.buffs, "patient_strike_tracker")
    mob = _mob(g, floor, hp=10000)
    g.move_entity("d", 1, 0)
    assert not has_buff(p.buffs, "patient_strike_tracker")


def test_an_ability_kill_grants_lethal_haste_and_a_regular_kill_does_not():
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    _pts(p, lethal_haste=2)
    _mob(g, floor, hp=1)
    assert g.use_weapon_ability("d", 6, 5)
    assert get_buff(p.buffs, "greater_haste").level == 6
    p.buffs.discard("greater_haste")
    mob = _mob(g, floor, "m2", 5, 6, hp=1)
    p.attack_skill = 1000
    g.move_entity("d", 0, 1)
    assert not mob.is_alive and not has_buff(p.buffs, "greater_haste")


def test_a_harvest_bleed_that_kills_counts_as_an_ability_kill():
    from app.engine.game.bleeding import tick_bleeding
    g, floor = _room()
    p = _duelist(g, weapon="Sickle")
    _pts(p, lethal_haste=1)
    mob = _mob(g, floor, hp=1000)
    assert g.use_weapon_ability("d", 6, 5)
    mob.hp = 1
    for _ in range(5):
        tick_bleeding(g, mob, 1)
        if not mob.is_alive:
            break
    assert not mob.is_alive
    assert get_buff(p.buffs, "greater_haste").level == 4


def test_elemental_strike_blazing_seeds_fire_over_the_cone():
    from app.engine.entities.subclasses import ArmorAbilityType
    g, floor = _room()
    p = _duelist(g, weapon="Sword")
    p.belongings.weapon.enchantment = "blazing"
    _heroic(p, ArmorAbilityType.ELEMENTAL_STRIKE)
    _mob(g, floor, "a", 7, 5, hp=10000)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, 7, 5)
    fire = [b for b in floor.blob_areas.values() if b["type"] == "fire"]
    assert fire and (7, 5) in fire[0]["cells"] and fire[0]["volume"][(7, 5)] == 8


def test_turn_room_charger_regenerates_per_turn_and_ability_cost_is_decided_by_the_ability():
    g, floor = _room(TurnBasedGameInstance)
    p = _duelist(g, weapon="Sword")
    g.update_tick(0.05)
    get_charger(p).state.charges = 0
    for _ in range(6):
        g.submit_turn_action(p.id, msg.Wait(type="WAIT"))
        for _ in range(4):
            p.movement._cooldown_until = 0.0
            g.update_tick(0.05)
    assert get_charger(p).state.partial > 0
    _mob(g, floor)
    get_charger(p).state.charges = 2
    _see(g)
    action = build_turn_action(g, p, msg.UseWeaponAbility(type="USE_WEAPON_ABILITY", target_x=6, target_y=5))
    assert action is not None and action.refund_on_refusal
