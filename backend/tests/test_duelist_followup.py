"""Duelist follow-ups against SPD: weapon accuracy factors, Champion slot choice,
Brawler's Stance, Elemental Strike enchantments, Feint, Meditate, Monk energy from
converted allies, Swift Equip, Patient Strike pickup and Charged Shot.

Java references: Weapon.accuracyFactor, KindOfWeapon.execute, RingOfForce,
ElementalStrike, Feint.AfterImage, MonkEnergy.Meditate, AllyBuff.affectAndLoot,
Crossbow.doUnequip, Toolbar (wait/pickup button)."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.buffs import add_buff, get_buff, has_buff
from app.engine.entities.items.equip import Ring
from app.engine.entities.rings.ring_mechanics import RingOfForce
from app.engine.entities.subclasses import ArmorAbilityType, Subclass
from app.engine.game.buff_types.duelist import ensure_monk_energy
from app.engine.manager import GameInstance
from app.engine.systems.combat import resolve_melee_attack, weapon_accuracy_factor
from app.engine.turn.instance import TurnBasedGameInstance

from test_duelist import (
    _duelist, _heroic, _mob, _monk, _pts, _room, _see, _wep,
)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g, floor = _room(request.param)
    return g, floor


def _force_ring(level=0):
    return RingOfForce(id="force", level=level)


def test_weapon_accuracy_factor_uses_weapon_acc_and_strength_encumbrance(room):
    g, _ = room
    p = _duelist(g, weapon="Cudgel", strength=20)
    assert weapon_accuracy_factor(p) == pytest.approx(1.40)
    p.belongings.weapon = _wep("Sickle")
    assert weapon_accuracy_factor(p) == pytest.approx(0.68)
    p.strength = p.belongings.weapon.strength_requirement - 2
    assert weapon_accuracy_factor(p) == pytest.approx(0.68 / 1.5 ** 2)
    p.belongings.weapon = None
    assert weapon_accuracy_factor(p) == 1.0


def test_weapon_accuracy_factor_wayward_divides_by_five(room):
    g, _ = room
    p = _duelist(g, weapon="Sword", strength=20)
    p.belongings.weapon.enchantment = "wayward"
    add_buff(p.buffs, "wayward_buff", 10.0)
    assert weapon_accuracy_factor(p) == pytest.approx(0.2)


def test_melee_accuracy_roll_uses_weapon_factor(room, monkeypatch):
    g, floor = room
    import app.engine.systems.combat as combat
    monkeypatch.setattr(combat, "_is_surprise_attack", lambda *a, **k: False)
    p = _duelist(g, weapon="Cudgel", strength=20)
    p.attack_skill = 10
    mob = _mob(g, floor, hp=10000)
    mob.defense_skill = 13
    _see(g)
    rolls = iter([0.99, 0.95])
    monkeypatch.setattr(combat.random, "random", lambda: next(rolls))
    assert resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)["hit"]
    p.belongings.weapon = _wep("Sickle")
    rolls = iter([0.99, 0.95])
    monkeypatch.setattr(combat.random, "random", lambda: next(rolls))
    assert resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)["missed"]


def test_champion_chooses_the_weapon_slot(room):
    g, _ = room
    p = _duelist(g, weapon="Sword")
    p.subclass_info.subclass = Subclass.CHAMPION
    other = _wep("Mace")
    p.belongings.backpack.collect(other)
    g.equip_item_in_slot("d", other.id, "secondary")
    assert p.belongings.weapon.name == "Sword" and p.belongings.secondary_weapon.name == "Mace"
    third = _wep("Dagger")
    p.belongings.backpack.collect(third)
    g.equip_item_in_slot("d", third.id, "primary")
    assert p.belongings.weapon.name == "Dagger" and p.belongings.secondary_weapon.name == "Mace"


def test_non_champion_ignores_the_slot_choice(room):
    g, _ = room
    p = _duelist(g, weapon="Sword")
    other = _wep("Mace")
    p.belongings.backpack.collect(other)
    g.equip_item_in_slot("d", other.id, "secondary")
    assert p.belongings.weapon.name == "Mace" and p.belongings.secondary_weapon is None


def test_equip_message_carries_slot():
    from app.schemas import messages as msg
    assert msg.EquipItem(type="EQUIP_ITEM", item_id="x", slot="secondary").slot == "secondary"
    assert msg.EquipItem(type="EQUIP_ITEM", item_id="x").slot is None


def _stance_hero(g, level=0):
    p = _duelist(g, weapon="Sword", strength=20)
    p.belongings.ring = _force_ring(level)
    return p


def test_brawlers_stance_toggles_with_a_weapon_equipped(room):
    g, _ = room
    p = _stance_hero(g)
    assert g.use_weapon_ability("d", use_ring=True)
    assert p.brawler_stance and p.fighting_unarmed()
    assert g.use_weapon_ability("d", use_ring=True)
    assert not p.brawler_stance and not p.fighting_unarmed()


def test_brawlers_stance_without_ring_is_refused(room):
    g, _ = room
    p = _duelist(g, weapon="Sword")
    assert not g.use_weapon_ability("d", use_ring=True)


def test_brawlers_stance_uses_ring_damage_plus_bonus_and_augment(room):
    from app.engine.entities.rings.ring_mechanics import brawler_damage_bonus, force_damage_range
    g, _ = room
    p = _stance_hero(g, level=2)
    armed = (p.get_damage_min(), p.get_damage_max())
    assert armed == (p.belongings.weapon.dmg_min(0), p.belongings.weapon.dmg_max(0))
    g.use_weapon_ability("d", use_ring=True)
    lo, hi = force_damage_range(p)
    bonus = brawler_damage_bonus(p)
    assert (p.get_damage_min(), p.get_damage_max()) == (lo + bonus, hi + bonus)
    assert weapon_accuracy_factor(p) == 1.0
    assert p.melee_reach() == 1
    assert p.get_surprise_damage_floor() == 0.0


def test_brawlers_stance_lapses_without_the_ring(room):
    g, _ = room
    p = _stance_hero(g)
    g.use_weapon_ability("d", use_ring=True)
    p.belongings.ring = None
    assert not p.fighting_unarmed()
    assert not p.brawler_stance


def test_brawlers_stance_weapon_enchantment_still_procs(room, monkeypatch):
    g, floor = room
    p = _stance_hero(g)
    p.belongings.weapon.enchantment = "grim"
    g.use_weapon_ability("d", use_ring=True)
    assert p.unarmed_gets_weapon_enchantment() and p.unarmed_gets_weapon_augment()


def test_bare_hands_hit_for_one_to_strength_minus_eight(room):
    g, _ = room
    p = _duelist(g, strength=14)
    p.belongings.weapon = None
    assert (p.get_damage_min(), p.get_damage_max()) == (1, 6)


def test_cursed_ring_of_force_still_counts_as_force(room):
    g, _ = room
    p = _duelist(g)
    p.belongings.weapon = None
    ring = _force_ring()
    ring.cursed = True
    p.belongings.ring = ring
    from app.engine.entities.rings.ring_mechanics import using_force
    assert using_force(p)


def _es(g, p, x, y):
    _heroic(p, ArmorAbilityType.ELEMENTAL_STRIKE)
    _see(g)
    g.use_armor_ability("d", ArmorAbilityType.ELEMENTAL_STRIKE, x, y)


def _es_setup(g, floor, ench):
    p = _duelist(g, weapon="Sword")
    p.belongings.weapon.enchantment = ench
    near = _mob(g, floor, "a", 6, 5, hp=100000)
    side = _mob(g, floor, "b", 7, 5, hp=100000)
    return p, near, side


def test_elemental_strike_kinetic_spends_stored_damage_on_others(room):
    g, floor = room
    p, near, side = _es_setup(g, floor, "kinetic")
    p.conserved_damage = 50
    hp = side.hp
    _es(g, p, 6, 5)
    assert hp - side.hp == pytest.approx(20, abs=0)
    assert p.conserved_damage == 0


def test_elemental_strike_kinetic_clears_store_without_primary(room):
    g, floor = room
    p, near, side = _es_setup(g, floor, "kinetic")
    p.conserved_damage = 50
    near.pos.x, near.pos.y = 9, 9
    _es(g, p, 6, 5)
    assert p.conserved_damage == 0


def test_elemental_strike_lucky_drops_loot_once_per_foe(room, monkeypatch):
    g, floor = room
    p, near, side = _es_setup(g, floor, "lucky")
    monkeypatch.setattr("random.random", lambda: 0.0)
    _es(g, p, 6, 5)
    assert has_buff(near.buffs, "elemental_strike_lucky_tracker")
    assert len(floor.items) >= 1


def test_elemental_strike_friendly_charms_cone(room, monkeypatch):
    g, floor = room
    p, near, side = _es_setup(g, floor, "friendly")
    monkeypatch.setattr("random.random", lambda: 0.0)
    _es(g, p, 6, 5)
    assert get_buff(side.buffs, "charm").source_id == p.id


def test_elemental_strike_displacing_teleports(room, monkeypatch):
    g, floor = room
    p, near, side = _es_setup(g, floor, "displacing")
    side.ai_state = "hunting"
    monkeypatch.setattr("random.random", lambda: 0.0)
    _es(g, p, 6, 5)
    assert (side.pos.x, side.pos.y) != (7, 5)


def test_elemental_strike_corrupting_converts_and_feeds_monk(room, monkeypatch):
    g, floor = room
    p, near, side = _es_setup(g, floor, "corrupting")
    p.subclass_info.subclass = Subclass.MONK
    ensure_monk_energy(p)
    monkeypatch.setattr("random.random", lambda: 0.0)
    _es(g, p, 6, 5)
    assert has_buff(side.buffs, "corruption") and side.faction == p.faction
    assert p.monk_energy > 0


def test_elemental_strike_explosive_blasts_a_foe(room, monkeypatch):
    g, floor = room
    p, near, side = _es_setup(g, floor, "explosive")
    monkeypatch.setattr("random.random", lambda: 0.0)
    before = (near.hp, side.hp)
    _es(g, p, 6, 5)
    assert side.hp < before[1] or near.hp < before[0]


def test_elemental_strike_unstable_procs_a_random_enchantment(room, monkeypatch):
    g, floor = room
    p, near, side = _es_setup(g, floor, "unstable")
    called = []
    import app.engine.entities.weapons.weapon_enchants as we
    monkeypatch.setattr(we, "apply_enchant_proc", lambda name, att, d, w, damage, ctx: (called.append((name, d.id)), damage)[1])
    _es(g, p, 6, 5)
    assert called.count(("unstable", "b")) == 1 and called.count(("unstable", "a")) == 1


def test_elemental_strike_blooming_grows_high_grass_then_furrowed(room):
    from app.engine.game.buff_types.huntress import count_up
    from app.engine.game.buff_types.duelist_armor import ES_FURROW_COUNTER
    g, floor = room
    p = _duelist(g, weapon="Sword")
    p.belongings.weapon.enchantment = "blooming"
    _es(g, p, 9, 5)
    tiles = {floor.grid[y][x] for y in range(floor.height) for x in range(floor.width)}
    assert TileType.HIGH_GRASS in tiles and TileType.FLOOR_GRASS in tiles
    assert get_buff(p.buffs, ES_FURROW_COUNTER).state.count == 4
    count_up(p, ES_FURROW_COUNTER, 40)
    p.armor_charge = 100
    _es(g, p, 9, 5)
    assert TileType.FURROWED_GRASS in {floor.grid[y][x] for y in range(floor.height) for x in range(floor.width)}


def test_feint_confuses_and_makes_the_attacker_lose_track(room):
    from app.engine.game.duelist_armor_abilities import DUELIST_ARMOR_ABILITY_MAP
    g, floor = room
    p = _duelist(g)
    foe = _mob(g, floor, "f", 9, 9)
    foe.ai_state = "hunting"
    foe.aggro_target_id = p.id
    foe.enemy_seen[p.id] = True
    DUELIST_ARMOR_ABILITY_MAP[ArmorAbilityType.FEINT].on_afterimage_struck(g, p, foe)
    assert has_buff(foe.buffs, "feint_confusion")
    assert foe.ai_state == "wandering" and foe.aggro_target_id is None and not foe.enemy_seen


def test_meditate_recharge_starts_on_the_last_turn(room):
    g, floor = room
    p = _monk(g)
    get_buff(p.buffs, "monk_energy").state.energy = 5.0
    assert g.use_monk_ability("d", "meditate")
    assert not has_buff(p.buffs, "recharging") and has_buff(p.buffs, "meditate_recharge_delay")


def test_liquid_agility_accuracy_is_spent_on_a_sneak_attack(room):
    g, floor = room
    p = _duelist(g, weapon="Sword")
    _pts(p, liquid_agility=1)
    add_buff(p.buffs, "liquid_agility_accuracy", 5.0).state.uses = 2
    mob = _mob(g, floor, hp=10000)
    mob.ai_state = "sleeping"
    res = resolve_melee_attack(p, mob, floor.mobs, 6, 5, floor=floor, game=g)
    assert res["surprise"] and get_buff(p.buffs, "liquid_agility_accuracy").state.uses == 1


def test_converting_an_ally_feeds_monk_energy(room):
    g, floor = room
    p = _monk(g)
    mob = _mob(g, floor)
    g.ally_converted(p, mob)
    assert p.monk_energy == 1.0


def test_swift_equip_applies_to_quick_use_of_an_unequipped_weapon(room):
    g, _ = room
    p = _duelist(g, weapon="Sword")
    _pts(p, swift_equip=1)
    mace = _wep("Mace")
    p.belongings.backpack.collect(mace)
    p.quickslot.set_slot(0, mace)
    assert p.talents.fold("equip_time", 1.0, mace) == 0.0
    g.use_quickslot("d", 0)
    assert p.belongings.weapon.name == "Mace"
    assert has_buff(p.buffs, "swift_equip_cooldown")


def test_swift_equip_not_for_an_item_already_worn(room):
    g, _ = room
    p = _duelist(g, weapon="Sword")
    _pts(p, swift_equip=1)
    assert p.talents.fold("equip_time", 1.0, p.belongings.weapon) == 1.0


def test_pickup_with_a_heap_primes_patient_strike(room):
    from app.engine.entities.items.consumables import Ration
    from app.engine.entities.base import Position
    g, floor = room
    p = _duelist(g)
    _pts(p, patient_strike=1)
    r = Ration(id="r1", name="Ration")
    r.pos = Position(x=p.pos.x, y=p.pos.y)
    floor.items[r.id] = r
    g.pickup_floor_items("d")
    assert has_buff(p.buffs, "patient_strike_tracker")


def test_pickup_without_a_heap_does_not_prime_patient_strike(room):
    g, _ = room
    p = _duelist(g)
    _pts(p, patient_strike=1)
    g.pickup_floor_items("d")
    assert not has_buff(p.buffs, "patient_strike_tracker")


def test_charged_shot_lapses_when_the_crossbow_is_unequipped(room):
    g, _ = room
    p = _duelist(g, weapon="Crossbow")
    add_buff(p.buffs, "charged_shot", 999999.0)
    assert p.unequip_item(p.belongings.weapon.id)
    assert not has_buff(p.buffs, "charged_shot")


def test_charged_shot_stays_while_another_crossbow_is_wielded(room):
    g, _ = room
    p = _duelist(g, weapon="Crossbow")
    p.subclass_info.subclass = Subclass.CHAMPION
    p.belongings.secondary_weapon = _wep("Crossbow")
    add_buff(p.buffs, "charged_shot", 999999.0)
    p.unequip_item(p.belongings.weapon.id)
    assert has_buff(p.buffs, "charged_shot")
