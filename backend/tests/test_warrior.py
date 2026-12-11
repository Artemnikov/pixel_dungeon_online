"""Warrior talent tree: tier-gating formula, T1/T2 talent effects, Berserk,
Combo (Gladiator) mechanics + finisher moves, and armor abilities."""

import random

from app.engine.manager import GameInstance
from app.engine.entities.base import Position, Action
from app.engine.entities.items.consumables import KingsCrown, TenguMask
from app.engine.entities.items.broken_seal import BrokenSeal
from app.engine.entities.items.equip import Armor
from app.engine.game.buff_types.warrior import warrior_shield_buff
from app.engine.entities.player import Mob as MobEntity
from app.engine.entities.subclasses import Subclass, Talent, ArmorAbilityType
from app.engine.entities.talent_data.tree import CLASS_ABILITIES
from app.engine.systems.loot import _make_item


def _warrior(game, pid="w"):
    return game.add_player(pid, "Warrior", "warrior")


def _sealed_armor(name="Cloth Armor", tier=1):
    armor = Armor(name=name, tier=tier, strength_requirement=10)
    armor.affix_seal(BrokenSeal(id="seal"))
    return armor


def _seal_state(p):
    return warrior_shield_buff(p).state


def _mob(hp=20, max_hp=20, x=2, y=1, **kw):
    kw.setdefault("dr_min", 0)
    kw.setdefault("dr_max", 0)
    return MobEntity(id="m", name="Rat", pos=Position(x=x, y=y),
                     hp=hp, max_hp=max_hp, attack=2, defense=0,
                     defense_skill=0, **kw)


def _grant_mask(p):
    """Simulate wearing Tengu's Mask (grants the subclass choice)."""
    p._tengu_mask_worn = True
    return p


def _grant_crown(p):
    """Simulate wearing the King's Crown (grants the armor ability choice)."""
    p._kings_crown_worn = True
    return p


def _level_up(game, player, level):
    player.level = level
    game.on_talent_level_up(player)


# --- talent_points_available formula ---------------------------------------

def test_tier1_points_available_at_level_2():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 2)
    assert g.talent_points_available(p, 1) == 1


def test_tier1_points_capped_at_5_after_level_7():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 7)
    assert g.talent_points_available(p, 1) == 5


def test_tier1_points_increase_every_level():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 2)
    assert g.talent_points_available(p, 1) == 1
    _level_up(g, p, 3)
    assert g.talent_points_available(p, 1) == 2
    _level_up(g, p, 4)
    assert g.talent_points_available(p, 1) == 3
    _level_up(g, p, 5)
    assert g.talent_points_available(p, 1) == 4
    _level_up(g, p, 6)
    assert g.talent_points_available(p, 1) == 5


def test_tier3_locked_without_subclass():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 13)
    assert g.talent_points_available(p, 3) == 0


def test_tier3_unlocked_with_subclass():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 13)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    assert g.talent_points_available(p, 3) == 1


def test_tier4_locked_without_armor_ability():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 21)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    assert g.talent_points_available(p, 4) == 0


def test_tier4_unlocked_with_armor_ability():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 21)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    _grant_crown(p)
    assert g.choose_armor_ability(p.id, ArmorAbilityType.SHOCKWAVE) is True
    assert g.talent_points_available(p, 4) == 1
    _level_up(g, p, 25)
    assert g.talent_points_available(p, 4) == 5


# --- choose_armor_ability gating --------------------------------------------

def test_choose_armor_ability_requires_crown_not_level_or_subclass():
    # Matches SPD: King's Crown gates the choice, not level/subclass.
    g = GameInstance("t")
    p = _warrior(g)
    # Without the crown, no choice can be made regardless of level.
    assert g.choose_armor_ability(p.id, ArmorAbilityType.ENDURE) is False
    _grant_crown(p)
    assert g.choose_armor_ability(p.id, ArmorAbilityType.ENDURE) is True
    assert p.armor_ability == ArmorAbilityType.ENDURE
    # cannot pick again
    assert g.choose_armor_ability(p.id, ArmorAbilityType.HEROIC_LEAP) is False


def test_choose_armor_ability_rejects_invalid_choice():
    g = GameInstance("t")
    p = _warrior(g)
    _grant_crown(p)
    assert g.choose_armor_ability(p.id, "spectral_blades") is False


# --- King's Crown (WEAR -> ARMOR_ABILITY_CHOICE_AVAILABLE) -------------------

def test_make_item_kings_crown():
    item = _make_item("kings_crown")
    assert isinstance(item, KingsCrown)
    assert item.kind == "kings_crown"


def test_wear_kings_crown_with_armor_emits_choice_event():
    g = GameInstance("t")
    p = _warrior(g)
    p.belongings.armor = Armor(name="Cloth Armor", tier=1, strength_requirement=10)
    crown = KingsCrown(id="crown", name="King's Crown")
    p.belongings.backpack.collect(crown)

    g.execute_item_action(p.id, crown.id, Action.WEAR)

    raw_events = g.flush_events()
    events = [e for e in raw_events if e["type"] == "ARMOR_ABILITY_CHOICE_AVAILABLE"]
    assert len(events) == 1
    assert events[0]["data"]["player"] == p.id
    assert events[0]["data"]["options"] == list(CLASS_ABILITIES.get(p.class_type, ()))
    filtered = [e for e in g.filter_events_for_player(raw_events, p.id) if e["type"] == "ARMOR_ABILITY_CHOICE_AVAILABLE"]
    assert len(filtered) == 1
    # Wearing opens the choice window but does NOT consume the crown (SPD:
    # it is only detached once an ability is actually picked), so the choice
    # can be re-opened by re-wearing after dismissing.
    assert p.belongings.get_item(crown.id) is not None
    assert p._kings_crown_worn is True


def test_wear_kings_crown_then_pick_consumes_crown():
    g = GameInstance("t")
    p = _warrior(g)
    p.belongings.armor = Armor(name="Cloth Armor", tier=1, strength_requirement=10)
    crown = KingsCrown(id="crown", name="King's Crown")
    p.belongings.backpack.collect(crown)

    g.execute_item_action(p.id, crown.id, Action.WEAR)
    g.flush_events()
    assert g.choose_armor_ability(p.id, ArmorAbilityType.ENDURE) is True
    assert p.armor_ability == ArmorAbilityType.ENDURE
    # The pick consumed the crown and closed the window.
    assert p.belongings.get_item(crown.id) is None
    assert p._kings_crown_worn is False


def test_wear_kings_crown_without_armor_is_noop():
    g = GameInstance("t")
    p = _warrior(g)
    p.belongings.armor = None
    crown = KingsCrown(id="crown", name="King's Crown")
    p.belongings.backpack.collect(crown)

    g.execute_item_action(p.id, crown.id, Action.WEAR)

    events = [e for e in g.flush_events() if e["type"] == "ARMOR_ABILITY_CHOICE_AVAILABLE"]
    assert events == []
    assert p.belongings.get_item(crown.id) is not None
    assert p._kings_crown_worn is False


def test_wear_kings_crown_without_armor_emits_message():
    g = GameInstance("t")
    p = _warrior(g)
    p.belongings.armor = None
    crown = KingsCrown(id="crown", name="King's Crown")
    p.belongings.backpack.collect(crown)

    g.execute_item_action(p.id, crown.id, Action.WEAR)

    messages = [e for e in g.flush_events()
                if e["type"] == "MESSAGE" and e.get("_player_id") == p.id]
    assert any("wearing armor" in m["data"]["text"] for m in messages)


def test_wear_tengu_mask_opens_choice_without_consuming():
    g = GameInstance("t")
    p = _warrior(g)
    mask = TenguMask(id="mask", name="Tengu's Mask")
    p.belongings.backpack.collect(mask)

    g.execute_item_action(p.id, mask.id, Action.WEAR)

    raw_events = g.flush_events()
    events = [e for e in raw_events if e["type"] == "SUBCLASS_CHOICE_AVAILABLE"]
    assert len(events) == 1
    assert events[0]["data"]["player"] == p.id
    filtered = [e for e in g.filter_events_for_player(raw_events, p.id) if e["type"] == "SUBCLASS_CHOICE_AVAILABLE"]
    assert len(filtered) == 1
    # Still in the backpack: dismissing the window keeps the choice re-openable.
    assert p.belongings.get_item(mask.id) is not None
    assert p._tengu_mask_worn is True
    # The mask must be worn before a subclass can be chosen.
    assert g.choose_subclass(p.id, Subclass.GLADIATOR) is True
    assert p.subclass_info.subclass == Subclass.GLADIATOR
    assert p.belongings.get_item(mask.id) is None
    assert p._tengu_mask_worn is False


def test_wear_tengu_mask_dismiss_keeps_choice_reopenable():
    g = GameInstance("t")
    p = _warrior(g)
    mask = TenguMask(id="mask", name="Tengu's Mask")
    p.belongings.backpack.collect(mask)

    # Wear (choice window opens), then "dismiss" (client just closes the modal).
    g.execute_item_action(p.id, mask.id, Action.WEAR)
    g.flush_events()
    # Re-wearing re-opens the window; the choice still works afterwards.
    g.execute_item_action(p.id, mask.id, Action.WEAR)
    events = [e for e in g.flush_events() if e["type"] == "SUBCLASS_CHOICE_AVAILABLE"]
    assert len(events) == 1
    assert g.choose_subclass(p.id, Subclass.GLADIATOR) is True


def test_wear_kings_crown_after_ability_chosen_is_noop():
    g = GameInstance("t")
    p = _warrior(g)
    p.belongings.armor = Armor(name="Cloth Armor", tier=1, strength_requirement=10)
    _grant_crown(p)
    g.choose_armor_ability(p.id, ArmorAbilityType.ENDURE)
    crown = KingsCrown(id="crown", name="King's Crown")
    p.belongings.backpack.collect(crown)

    g.execute_item_action(p.id, crown.id, Action.WEAR)

    events = [e for e in g.flush_events() if e["type"] == "ARMOR_ABILITY_CHOICE_AVAILABLE"]
    assert events == []
    assert p.belongings.get_item(crown.id) is not None


# --- upgrade_talent gating ---------------------------------------------------

def test_upgrade_talent_t3_requires_subclass():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 13)
    assert g.upgrade_talent(p.id, Talent.HOLD_FAST) is False
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    assert g.upgrade_talent(p.id, Talent.HOLD_FAST) is True


def test_upgrade_talent_t3_subclass_specific_requires_match():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 13)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    # Berserker-only talent, player is Gladiator
    assert g.upgrade_talent(p.id, Talent.ENDLESS_RAGE) is False
    assert g.upgrade_talent(p.id, Talent.CLEAVE) is True


def test_upgrade_talent_t4_requires_matching_armor_ability():
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 24)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    _grant_crown(p)
    g.choose_armor_ability(p.id, ArmorAbilityType.HEROIC_LEAP)
    # Shockwave talent gated out
    assert g.upgrade_talent(p.id, Talent.EXPANDING_WAVE) is False
    # Heroic Leap talent allowed
    assert g.upgrade_talent(p.id, Talent.BODY_SLAM) is True
    # Universal HEROIC_ENERGY available regardless of chosen ability
    assert g.upgrade_talent(p.id, Talent.HEROIC_ENERGY) is True


# --- T1/T2 talent effect hooks -----------------------------------------------

def test_hearty_meal_heals_when_low_hp():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.HEARTY_MEAL] = 1
    p.hp = 1
    p.max_hp = 30
    from app.engine.entities.items.consumables import Food
    food = Food(id="f", name="Mango", energy=8)
    g.on_food_eaten(p, food)
    assert p.hp == 1 + 2 + 2 * 1


def test_iron_stomach_shortens_eating_and_grants_food_immunity():
    # Food.eatingTime: TIME_TO_EAT - 2; Talent.onFoodEaten: WarriorFoodImmunity
    # for the eating time; Hero.damage: 1/4 damage at +1, none at +2.
    from app.engine.entities.items.consumables import Berry, Food
    g = GameInstance("t")
    p = _warrior(g)
    p.max_hp = p.hp = 100
    p.subclass_info.talent_info.talents[Talent.IRON_STOMACH] = 2
    food = Food(id="f", name="Mango", energy=8)
    assert g.eating_time(p, food) == 1.0
    assert g.eating_time(p, Berry()) == 0.0
    g.on_food_eaten(p, food)
    assert p.has_buff("warrior_food_immunity")
    assert p.take_damage(10) == 0
    p.subclass_info.talent_info.talents[Talent.IRON_STOMACH] = 1
    assert p.take_damage(10) == 3  # Math.round(10 / 4f)


def test_no_iron_stomach_means_full_eating_time():
    from app.engine.entities.items.consumables import Food
    g = GameInstance("t")
    p = _warrior(g)
    assert g.eating_time(p, Food(id="f", name="Mango", energy=8)) == 3.0


def test_liquid_willpower_sets_barrier_to_max_not_sum():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.LIQUID_WILLPOWER] = 1
    p.max_hp = 100
    from app.engine.entities.items.potions import Potion
    potion = Potion(id="pot", name="Potion")
    g.on_potion_drunk(p, potion)
    g.on_potion_drunk(p, potion)
    shield = p.get_shield("barrier")
    assert shield is not None
    assert shield.amount == 7  # Math.round(100 * (0.030 + 0.035))


def test_provoked_anger_grants_bonus_on_next_attack():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.PROVOKED_ANGER] = 2
    p.hp = 50
    p.max_hp = 50

    p.take_damage(5)
    assert not p.has_buff("provoked_anger_tracker")

    p.add_shield("barrier", 10, priority=0, decay=0)
    p.take_damage(4)
    assert not p.has_buff("provoked_anger_tracker")

    p.take_damage(6)
    assert p.has_buff("provoked_anger_tracker")
    # Talent.onAttackProc: +1+2*points after armor, once.
    assert p.talents.fold("on_attack_proc", 10, _mob()) == 10 + 1 + 2 * 2
    assert not p.has_buff("provoked_anger_tracker")
    assert p.talents.fold("on_attack_proc", 10, _mob()) == 10


def test_lethal_momentum_makes_the_killing_attack_free(monkeypatch):
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.LETHAL_MOMENTUM] = 2  # 100% chance
    monkeypatch.setattr(random, "random", lambda: 0.0)
    g.on_kill(p, _mob(), {}, p.floor_id)
    assert p.has_buff("lethal_momentum_tracker")
    p.last_attack_time = 123.0
    g.hero_attack_done(p, _mob(), True)
    assert p.last_attack_time == 0.0
    assert not p.has_buff("lethal_momentum_tracker")
    assert p.get_attack_delay() > 0


def test_lethal_momentum_kill_refunds_the_turn_in_turn_rooms(monkeypatch):
    from app.engine.turn.instance import TurnBasedGameInstance
    g = TurnBasedGameInstance("t")
    p = g.add_player("w", "Warrior", "warrior")
    p.subclass_info.talent_info.talents[Talent.LETHAL_MOMENTUM] = 2
    monkeypatch.setattr(random, "random", lambda: 0.0)
    g.update_tick(0.025)
    actor = g._player_actors[p.id]
    actor.spent = None
    g.on_kill(p, _mob(), {}, p.floor_id)
    g.hero_attack_done(p, _mob(), True)
    assert actor.spent == 0.0


def test_hold_fast_attaches_on_rest_and_slows_decay():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.HOLD_FAST] = 2
    from app.engine.game.buff_types.warrior import hold_fast_factor
    assert hold_fast_factor(p) == 1.0
    g.wait(p.id)
    assert p.has_buff("hold_fast")
    assert hold_fast_factor(p) == 0.25
    p.pos = Position(x=p.pos.x + 1, y=p.pos.y)
    assert hold_fast_factor(p) == 1.0
    assert not p.has_buff("hold_fast")


def test_hold_fast_adds_armor_while_held():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.HOLD_FAST] = 3
    p.belongings.armor = None
    g.wait(p.id)
    assert all(3 <= p.dr_roll() <= 6 for _ in range(30))


def test_improvised_projectiles_blinds_and_cools_down():
    from app.engine.entities.items.consumables import Stone
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.IMPROVISED_PROJECTILES] = 2
    mob = _mob()
    p.talents.fire("on_item_thrown", g, Stone(), mob)
    assert mob.has_buff("blindness")
    assert p.has_buff("improvised_projectile_cooldown")
    mob2 = _mob()
    p.talents.fire("on_item_thrown", g, Stone(), mob2)
    assert not mob2.has_buff("blindness")


def test_veterans_intuition_speeds_armor_id_and_identifies_at_two():
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.VETERANS_INTUITION] = 2
    assert p.talents.fold("armor_id_speed", 1.0) == 3.0
    assert p.talents.fold("weapon_id_speed", 1.0) == 2.5
    armor = Armor(name="Cloth Armor", tier=1, strength_requirement=10)
    armor.level_known = False
    p.belongings.armor = armor
    p.talents.fire("on_item_equipped", armor)
    assert armor.level_known


def test_iron_will_adds_to_the_seal_shield_and_needs_no_points():
    g = GameInstance("t")
    p = _warrior(g)
    p.belongings.armor = _sealed_armor("Leather", 2)
    assert p.get_broken_seal_max_shield() == 3 + 2 * 2
    p.subclass_info.talent_info.talents[Talent.IRON_WILL] = 2
    assert p.get_broken_seal_max_shield() == 3 + 2 * 2 + 2
    p.belongings.armor = None
    assert p.get_broken_seal_max_shield() == 0


def test_metamorphed_iron_will_shields_without_a_seal():
    g = GameInstance("t")
    p = g.add_player("m", "Mage", "mage")
    p.subclass_info.talent_info.talents[Talent.IRON_WILL] = 2
    assert p.get_broken_seal_max_shield() == 2


def test_broken_seal_cooldown_floors_at_minus_150_and_reactivates_additively():
    from app.engine.game.buff_types.warrior import reduce_seal_cooldown
    g = GameInstance("t")
    p = _warrior(g)
    p.belongings.armor = _sealed_armor()
    _seal_state(p).cooldown = -100
    reduce_seal_cooldown(p, 1.0)
    assert _seal_state(p).cooldown == -150
    p.hp = p.max_hp = 20
    p.hp = 5
    p.take_damage(1)
    assert _seal_state(p).cooldown == 0


# --- Berserk -----------------------------------------------------------------

def _berserker(g, pid="w"):
    p = _warrior(g, pid)
    _level_up(g, p, 6)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.BERSERKER)
    return p


def _hit_taken(p, dmg):
    p.defense_proc(dmg, _mob(), {}, p.pos.x, p.pos.y)


def test_rage_comes_from_damage_taken():
    g = GameInstance("t")
    p = _berserker(g)
    p.max_hp = p.hp = 40
    _hit_taken(p, 20)
    assert p.berserk_power == 20 / 40 / 4
    assert p.buffs.get("berserk").state.power_loss_buffer == 3


def test_attacking_gives_no_rage():
    g = GameInstance("t")
    p = _berserker(g)
    p.attack_proc(_mob())
    assert p.berserk_power == 0.0


def test_endless_rage_raises_the_cap():
    g = GameInstance("t")
    p = _berserker(g)
    p.max_hp = p.hp = 10
    p.subclass_info.talent_info.talents[Talent.ENDLESS_RAGE] = 3
    _hit_taken(p, 1000)
    assert abs(p.berserk_power - (1.0 + 0.1667 * 3)) < 1e-9


def test_rage_decays_after_the_buffer_and_buff_detaches_at_zero():
    from app.engine.entities.buffs import get_buff
    g = GameInstance("t")
    p = _berserker(g)
    p.max_hp = p.hp = 100
    _hit_taken(p, 20)
    buff = p.buffs.get("berserk")
    from app.engine.game.tick_steps import run_buff_turn_upkeep
    start = buff.state.power
    for _ in range(3):
        run_buff_turn_upkeep(g, p, True)
    assert buff.state.power == start
    run_buff_turn_upkeep(g, p, True)
    assert buff.state.power < start
    buff.state.power = 0.001
    run_buff_turn_upkeep(g, p, True)
    assert get_buff(p.buffs, "berserk") is None


def test_berserking_needs_full_rage_and_a_seal_and_shields_by_missing_hp():
    g = GameInstance("t")
    p = _berserker(g)
    p.belongings.armor = _sealed_armor()
    p.max_hp = p.hp = 100
    _hit_taken(p, 1)
    assert g.trigger_berserk(p.id) is False
    p.buffs.get("berserk").state.power = 1.0
    assert g.trigger_berserk(p.id) is True
    assert p.get_shield("berserk").amount == 8
    assert p.berserk_power == 0.0
    assert p.buffs.get("berserk").state.turn_recovery == 100


def test_berserk_shield_scales_with_missing_hp_and_decays():
    from app.engine.game.tick_steps import run_buff_turn_upkeep
    g = GameInstance("t")
    p = _berserker(g)
    p.belongings.armor = _sealed_armor()
    p.max_hp = 100
    p.hp = 0 + 1
    _hit_taken(p, 1)
    p.buffs.get("berserk").state.power = 1.0
    g.trigger_berserk(p.id)
    amount = p.get_shield("berserk").amount
    assert amount > 8 * 2.9
    run_buff_turn_upkeep(g, p, True)
    assert p.get_shield("berserk").amount < amount


def test_berserk_damage_factor_applies_at_any_state():
    g = GameInstance("t")
    p = _berserker(g)
    p.max_hp = p.hp = 100
    _hit_taken(p, 100)
    from app.engine.entities.buffs import fold_buffs
    assert fold_buffs(p, "attack_mult", 100, _mob()) == int(100 * (1 + 0.25 / 2))


def test_deathless_fury_keeps_the_hero_up_at_zero_hp():
    from app.engine.game.tick_steps import run_buff_turn_upkeep
    g = GameInstance("t")
    p = _berserker(g)
    p.belongings.armor = Armor(name="Cloth Armor", tier=1, strength_requirement=10)
    p.subclass_info.talent_info.talents[Talent.DEATHLESS_FURY] = 1
    p.max_hp = 50
    p.hp = 5
    _hit_taken(p, 1)
    st = p.buffs.get("berserk").state
    st.power = 1.0
    p.take_damage(100)
    assert p.is_alive
    assert p.hp == 0
    assert st.mode == "berserk"
    assert st.level_recovery == 3.0  # LEVEL_RECOVER_START - DEATHLESS_FURY
    for _ in range(200):
        run_buff_turn_upkeep(g, p, True)
        if not p.is_alive:
            break
    assert not p.is_alive and st.mode == "recovering"


def test_berserk_recovery_by_levels_and_turns():
    from app.engine.game.tick_steps import run_buff_turn_upkeep
    g = GameInstance("t")
    p = _berserker(g)
    p.max_hp = p.hp = 100
    _hit_taken(p, 1)
    st = p.buffs.get("berserk").state
    st.mode, st.turn_recovery = "recovering", 2
    run_buff_turn_upkeep(g, p, True)
    run_buff_turn_upkeep(g, p, True)
    assert st.mode == "normal"
    st.mode, st.level_recovery, st.turn_recovery = "recovering", 1.0, 0
    p.buffs.get("berserk").state.mode = "recovering"
    p.earn_exp(p.max_exp() * 2)
    assert st.mode == "normal"


def test_enraged_catalyst_scales_enchant_chance_without_a_grim_weapon():
    from app.engine.entities.buffs import fold_buffs
    g = GameInstance("t")
    p = _berserker(g)
    p.max_hp = p.hp = 10
    p.subclass_info.talent_info.talents[Talent.ENRAGED_CATALYST] = 2
    _hit_taken(p, 1000)
    assert abs(fold_buffs(p, "enchant_factor", 1.0) - (1.0 + 0.15 * 2)) < 1e-9
    assert p.grim_max_chance == 0.0


def test_berserk_ticks_in_a_turn_room_too():
    from app.engine.turn.instance import TurnBasedGameInstance
    g = TurnBasedGameInstance("t")
    p = g.add_player("w", "Warrior", "warrior")
    p.subclass_info.subclass = Subclass.BERSERKER
    p.max_hp = p.hp = 100
    _hit_taken(p, 40)
    start = p.buffs.get("berserk").state.power
    for _ in range(8):
        g._resolve_dungeon_phase()
        g._run_due_upkeep()
    assert p.buffs.get("berserk") is None or p.buffs.get("berserk").state.power < start


# --- Combo (Gladiator) --------------------------------------------------------

def _gladiator(g, pid="w"):
    p = _warrior(g, pid)
    _level_up(g, p, 6)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    return p


def _set_combo(p, count, time=5.0):
    from app.engine.entities.buffs import add_buff
    buff = add_buff(p.buffs, "combo", 999999.0)
    buff.state.count = count
    buff.state.combo_time = time
    buff.state.initial_combo_time = time
    return buff.state


def test_combo_hit_counts_and_extends_the_timer():
    from app.engine.game.buff_types.warrior import combo_hit
    g = GameInstance("t")
    p = _gladiator(g)
    combo_hit(g, p, _mob())
    assert p.combo_count == 1
    st = p.buffs.get("combo").state
    assert st.combo_time == 5.0 and st.initial_combo_time == 5.0


def test_cleave_extends_the_combo_on_a_kill():
    from app.engine.game.buff_types.warrior import combo_hit
    g = GameInstance("t")
    p = _gladiator(g)
    p.subclass_info.talent_info.talents[Talent.CLEAVE] = 2
    dead = _mob()
    dead.is_alive = False
    combo_hit(g, p, dead)
    assert p.buffs.get("combo").state.combo_time == 15.0 + 15.0 * 2


def test_melee_hit_on_an_enemy_builds_combo_via_hero_attack_done():
    g = GameInstance("t")
    p = _gladiator(g)
    g.hero_attack_done(p, _mob(), True)
    g.hero_attack_done(p, _mob(), False)
    assert p.combo_count == 1


def test_combo_times_out_per_turn_and_hold_fast_slows_it():
    from app.engine.game.tick_steps import run_buff_turn_upkeep
    g = GameInstance("t")
    p = _gladiator(g)
    st = _set_combo(p, 5, time=2.0)
    p.subclass_info.talent_info.talents[Talent.HOLD_FAST] = 1
    g.wait(p.id)
    run_buff_turn_upkeep(g, p, True)
    assert st.combo_time == 1.5
    p.pos = Position(x=p.pos.x + 1, y=p.pos.y)
    run_buff_turn_upkeep(g, p, True)
    run_buff_turn_upkeep(g, p, True)
    assert p.combo_count == 0


def test_combo_ticks_in_a_turn_room_too():
    from app.engine.turn.instance import TurnBasedGameInstance
    g = TurnBasedGameInstance("t")
    p = g.add_player("w", "Warrior", "warrior")
    p.subclass_info.subclass = Subclass.GLADIATOR
    _set_combo(p, 3, time=2.0)
    for _ in range(4):
        g._resolve_dungeon_phase()
        g._run_due_upkeep()
    assert p.combo_count == 0


def _arena(g, p, target):
    floor = g._get_or_create_floor(p.floor_id)
    floor.mobs.clear()
    floor.mobs[target.id] = target
    return floor


def test_clobber_knocks_back_adds_a_hit_and_keeps_the_combo():
    g = GameInstance("t")
    p = _gladiator(g)
    target = _mob(hp=100, max_hp=100, x=p.pos.x, y=p.pos.y + 1)
    _arena(g, p, target)
    st = _set_combo(p, 2)
    orig_y = target.pos.y
    assert g.use_combo_move(p.id, "clobber", target.pos.x, target.pos.y) is True
    assert target.pos.y > orig_y
    assert st.clobber_used
    assert p.combo_count == 3
    assert g.use_combo_move(p.id, "clobber", target.pos.x, target.pos.y) is False


def test_slam_deals_damage_and_ends_the_combo():
    g = GameInstance("t")
    p = _gladiator(g)
    target = _mob(hp=100, max_hp=100, x=p.pos.x + 1, y=p.pos.y)
    _arena(g, p, target)
    _set_combo(p, 4)
    assert g.use_combo_move(p.id, "slam", target.pos.x, target.pos.y) is True
    assert target.hp < 100
    assert p.combo_count == 0


def test_fury_hits_count_times_and_ends_the_combo():
    g = GameInstance("t")
    p = _gladiator(g)
    target = _mob(hp=1000, max_hp=1000, x=p.pos.x + 1, y=p.pos.y)
    _arena(g, p, target)
    _set_combo(p, 10)
    assert g.use_combo_move(p.id, "fury", target.pos.x, target.pos.y) is True
    assert target.hp < 1000
    assert p.combo_count == 0


def test_move_rejected_below_threshold():
    g = GameInstance("t")
    p = _gladiator(g)
    _set_combo(p, 1)
    assert g.use_combo_move(p.id, "slam", 0, 0) is False


def test_parry_primes_a_one_turn_tracker_and_a_miss_loses_the_combo():
    from app.engine.entities.buffs import remove_buff
    g = GameInstance("t")
    p = _gladiator(g)
    st = _set_combo(p, 6, time=2.0)
    assert g.use_combo_move(p.id, "parry") is True
    assert st.parry_used and st.combo_time == 5.0
    assert p.has_buff("combo_parry_tracker")
    remove_buff(p.buffs, "combo_parry_tracker")
    assert p.combo_count == 0


def test_parried_attack_misses_and_keeps_the_combo():
    from app.engine.entities.buffs import fold_buffs  # noqa: F401
    g = GameInstance("t")
    p = _gladiator(g)
    _set_combo(p, 6)
    g.use_combo_move(p.id, "parry")
    from app.engine.systems.combat import _parry
    assert _parry(p) == "parried"
    assert not p.has_buff("combo_parry_tracker")
    assert p.combo_count == 6


def test_lethal_defense_refunds_the_seal_on_a_combo_kill():
    g = GameInstance("t")
    p = _gladiator(g)
    p.subclass_info.talent_info.talents[Talent.LETHAL_DEFENSE] = 2
    _seal_state(p).cooldown = 120
    target = _mob(hp=1, max_hp=1, x=p.pos.x + 1, y=p.pos.y)
    _arena(g, p, target)
    _set_combo(p, 4)
    g.use_combo_move(p.id, "slam", target.pos.x, target.pos.y)
    assert _seal_state(p).cooldown == 20


def test_enhanced_combo_extends_move_reach(open_game_factory):
    g = open_game_factory(12, 6, 1)
    p = _gladiator(g)
    p.pos = Position(x=2, y=2)
    target = _mob(hp=100, max_hp=100, x=p.pos.x + 3, y=p.pos.y)
    _arena(g, p, target)
    _set_combo(p, 6)
    p.subclass_info.talent_info.talents[Talent.ENHANCED_COMBO] = 3
    assert g.use_combo_move(p.id, "slam", target.pos.x, target.pos.y) is True
    assert (p.pos.x, p.pos.y) == (target.pos.x - 1, target.pos.y)


def test_endure_adds_combo_time():
    from app.engine.game.warrior_armor_abilities import EndureArmorAbility
    g = GameInstance("t")
    p = _gladiator(g)
    st = _set_combo(p, 3, time=2.0)
    EndureArmorAbility().perform(g, p, None, None)
    assert st.combo_time == 5.0


# --- Armor abilities -----------------------------------------------------------

def test_heroic_energy_reduces_charge_cost():
    from app.engine.entities.subclasses import heroic_energy_mult
    g = GameInstance("t")
    p = _warrior(g)
    _level_up(g, p, 6)
    _grant_mask(p)
    g.choose_subclass(p.id, Subclass.GLADIATOR)
    p.subclass_info.talent_info.talents[Talent.HEROIC_ENERGY] = 4
    assert heroic_energy_mult(p) == 0.60


def test_heroic_energy_reduces_charge_use_for_warrior_abilities():
    from app.engine.game.warrior_armor_abilities import EndureArmorAbility, HeroicLeapArmorAbility
    g = GameInstance("t")
    p = _warrior(g)
    assert HeroicLeapArmorAbility().get_cost(p) == 35
    p.subclass_info.talent_info.talents[Talent.HEROIC_ENERGY] = 4
    assert abs(HeroicLeapArmorAbility().get_cost(p) - 35 * 0.6) < 1e-9
    assert abs(EndureArmorAbility().get_cost(p) - 50 * 0.6) < 1e-9


def test_double_jump_discounts_the_next_leap_only():
    from app.engine.game.warrior_armor_abilities import HeroicLeapArmorAbility
    g = GameInstance("t")
    p = _warrior(g)
    p.subclass_info.talent_info.talents[Talent.DOUBLE_JUMP] = 2
    leap = HeroicLeapArmorAbility()
    p.armor_ability = ArmorAbilityType.HEROIC_LEAP
    p.armor_charge = 100
    floor = g._get_or_create_floor(p.floor_id)
    floor.mobs.clear()
    tx, ty = p.pos.x, p.pos.y
    assert leap.get_cost(p) == 35
    leap.perform(g, p, tx, ty)
    assert p.has_buff("double_jump_tracker")
    assert abs(leap.get_cost(p) - 35 * 0.84 ** 2) < 1e-9
    leap.perform(g, p, tx, ty)
    assert not p.has_buff("double_jump_tracker")


def test_endure_banks_half_then_pays_it_back_on_the_next_hits():
    from app.engine.entities.buffs import fold_buffs
    from app.engine.game.warrior_armor_abilities import EndureArmorAbility
    g = GameInstance("t")
    p = _warrior(g)
    p.max_hp = p.hp = 100
    p.subclass_info.talent_info.talents[Talent.SUSTAINED_RETRIBUTION] = 1
    EndureArmorAbility().perform(g, p, None, None)
    assert p.take_damage(20) == 10
    st = p.buffs.get("endure_tracker").state
    assert st.damage_bonus == 10
    from app.engine.game.tick_steps import run_buff_turn_upkeep
    for _ in range(3):
        run_buff_turn_upkeep(g, p, True)
    assert not st.enduring and st.hits_left == 2 and st.damage_bonus == int(10 * 1.15) // 2
    assert fold_buffs(p, "attack_mult", 10, _mob()) == 10 + 5
    assert fold_buffs(p, "attack_mult", 10, _mob()) == 10 + 5
    assert not p.has_buff("endure_tracker")


def test_mage_starts_with_identified_cloth_armor_and_can_use_crown():
    g = GameInstance("t")
    p = g.add_player("m", "Mage", "mage")
    armor = p.belongings.armor
    assert armor is not None and armor.kind == "cloth_armor"
    assert armor.level_known and armor.cursed_known

    crown = KingsCrown(id="crown", name="King's Crown")
    p.belongings.backpack.collect(crown)
    g.execute_item_action(p.id, crown.id, Action.WEAR)
    events = [e for e in g.flush_events() if e["type"] == "ARMOR_ABILITY_CHOICE_AVAILABLE"]
    assert len(events) == 1
    assert events[0]["data"]["options"] == list(CLASS_ABILITIES.get(p.class_type, ()))
