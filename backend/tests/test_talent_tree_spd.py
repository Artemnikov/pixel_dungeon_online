"""SPD talent trees and talent points (Talent.init*Talents, Hero.talentPointsAvailable)."""

import pytest

from app.engine.entities.talent_data.tree import (
    ARMOR_ABILITY_TALENTS,
    CLASS_ABILITIES,
    CLASS_SUBCLASSES,
    CLASS_TALENTS,
    SUBCLASS_TALENTS,
    TALENT_TIER,
    build_tree,
    max_points,
)
from app.engine.entities.talent_enum import ArmorAbilityType, Subclass, Talent
from app.engine.entities.talent_type import TalentType, register_for, _IMPLS

CLASSES = ("warrior", "mage", "rogue", "huntress", "duelist", "cleric")


def _hero(game, cls="warrior", pid="p1"):
    return game.add_player(pid, "Hero", cls)


@pytest.mark.parametrize("cls", CLASSES)
def test_class_tree_shape_matches_spd(cls):
    t1, t2, t3, t4 = build_tree(cls, None, None)
    assert (len(t1), len(t2), len(t3), len(t4)) == (4, 5, 2, 0)
    assert (t1, t2, t3) == CLASS_TALENTS[cls]


@pytest.mark.parametrize("cls", CLASSES)
def test_subclass_talents_join_tier_three(cls):
    for sub in CLASS_SUBCLASSES[cls]:
        t3 = build_tree(cls, sub, None)[2]
        assert t3 == CLASS_TALENTS[cls][2] + SUBCLASS_TALENTS[sub]


@pytest.mark.parametrize("cls", CLASSES)
def test_armor_ability_talents_end_with_heroic_energy(cls):
    for ability in CLASS_ABILITIES[cls]:
        t4 = build_tree(cls, None, ability)[3]
        assert len(t4) == 4 and t4[-1] == Talent.HEROIC_ENERGY
        assert t4 == ARMOR_ABILITY_TALENTS[ability]


def test_ratmogrify_tree():
    assert build_tree("rogue", None, ArmorAbilityType.RATMOGRIFY)[3] == (
        Talent.RATSISTANCE, Talent.RATLOMACY, Talent.RATFORCEMENTS, Talent.HEROIC_ENERGY)


def test_spd_examples():
    assert build_tree("warrior", Subclass.GLADIATOR, ArmorAbilityType.ENDURE) == (
        (Talent.HEARTY_MEAL, Talent.VETERANS_INTUITION, Talent.PROVOKED_ANGER, Talent.IRON_WILL),
        (Talent.IRON_STOMACH, Talent.LIQUID_WILLPOWER, Talent.RUNIC_TRANSFERENCE,
         Talent.LETHAL_MOMENTUM, Talent.IMPROVISED_PROJECTILES),
        (Talent.HOLD_FAST, Talent.STRONGMAN, Talent.CLEAVE, Talent.LETHAL_DEFENSE, Talent.ENHANCED_COMBO),
        (Talent.SUSTAINED_RETRIBUTION, Talent.SHRUG_IT_OFF, Talent.EVEN_THE_ODDS, Talent.HEROIC_ENERGY),
    )
    assert build_tree("cleric", Subclass.PRIEST, None)[2] == (
        Talent.CLEANSE, Talent.LIGHT_READING, Talent.HOLY_LANCE, Talent.HALLOWED_GROUND,
        Talent.MNEMONIC_PRAYER)


def test_alt_classes_use_their_base_tree():
    assert build_tree("gnoll", None, None) == build_tree("warrior", None, None)
    assert build_tree("thief", None, None) == build_tree("rogue", None, None)
    assert build_tree("necromancer", None, None) == build_tree("mage", None, None)


def test_metamorph_replacement_keeps_slot():
    tree = build_tree("warrior", None, None, {Talent.IRON_WILL: Talent.SUCKER_PUNCH})
    assert tree[0] == (Talent.HEARTY_MEAL, Talent.VETERANS_INTUITION,
                       Talent.PROVOKED_ANGER, Talent.SUCKER_PUNCH)


def test_max_points_by_tier():
    assert max_points(Talent.HEARTY_MEAL) == 2
    assert max_points(Talent.LETHAL_MOMENTUM) == 2
    assert max_points(Talent.STRONGMAN) == 3
    assert max_points(Talent.CLEAVE) == 3
    assert max_points(Talent.BODY_SLAM) == 4
    assert max_points(Talent.HEROIC_ENERGY) == 4
    assert max_points(Talent.RATFORCEMENTS) == 4


def test_every_tree_talent_has_one_tier():
    seen = {}
    for tiers in CLASS_TALENTS.values():
        for t, talents in enumerate(tiers, start=1):
            for tid in talents:
                assert seen.setdefault(tid, t) == t
    for talents in SUBCLASS_TALENTS.values():
        for tid in talents:
            assert seen.setdefault(tid, 3) == 3
    for talents in ARMOR_ABILITY_TALENTS.values():
        for tid in talents:
            assert seen.setdefault(tid, 4) == 4
    assert seen == TALENT_TIER


@pytest.mark.parametrize("level, expected", [
    (1, {1: 0, 2: 0, 3: 0, 4: 0}),
    (2, {1: 1, 2: 0, 3: 0, 4: 0}),
    (6, {1: 5, 2: 0, 3: 0, 4: 0}),
    (7, {1: 5, 2: 1, 3: 0, 4: 0}),
    (12, {1: 5, 2: 6, 3: 0, 4: 0}),
    (13, {1: 5, 2: 6, 3: 0, 4: 0}),
    (30, {1: 5, 2: 6, 3: 0, 4: 0}),
])
def test_points_without_subclass_or_ability(game, level, expected):
    hero = _hero(game)
    hero.level = level
    assert {t: game.talent_points_available(hero, t) for t in (1, 2, 3, 4)} == expected


@pytest.mark.parametrize("level, t3, t4", [
    (12, 0, 0), (13, 1, 0), (20, 8, 0), (21, 8, 1), (30, 8, 10), (31, 8, 10), (40, 8, 10),
])
def test_points_with_subclass_and_ability(game, level, t3, t4):
    hero = _hero(game)
    hero.level = level
    hero.subclass_info.subclass = Subclass.BERSERKER
    hero.armor_ability = ArmorAbilityType.ENDURE
    assert game.talent_points_available(hero, 3) == t3
    assert game.talent_points_available(hero, 4) == t4


def test_points_spent_only_count_the_tier(game):
    hero = _hero(game)
    hero.level = 12
    hero.talent_info.talents[Talent.HEARTY_MEAL] = 2
    hero.talent_info.talents[Talent.IRON_STOMACH] = 1
    assert game.talent_points_available(hero, 1) == 3
    assert game.talent_points_available(hero, 2) == 5


def test_upgrade_spends_a_point_and_stops_at_max(game):
    hero = _hero(game)
    hero.level = 6
    assert game.upgrade_talent(hero.id, Talent.HEARTY_MEAL)
    assert game.upgrade_talent(hero.id, Talent.HEARTY_MEAL)
    assert not game.upgrade_talent(hero.id, Talent.HEARTY_MEAL)
    assert hero.talent_info.level(Talent.HEARTY_MEAL) == 2
    assert game.talent_points_available(hero, 1) == 3


def test_upgrade_refuses_talents_outside_the_tree(game):
    hero = _hero(game)
    hero.level = 30
    assert not game.upgrade_talent(hero.id, Talent.EMPOWERING_MEAL)
    assert not game.upgrade_talent(hero.id, Talent.ENDLESS_RAGE)
    hero.subclass_info.subclass = Subclass.GLADIATOR
    assert not game.upgrade_talent(hero.id, Talent.ENDLESS_RAGE)
    assert game.upgrade_talent(hero.id, Talent.CLEAVE)
    assert not game.upgrade_talent(hero.id, Talent.BODY_SLAM)
    hero.armor_ability = ArmorAbilityType.ENDURE
    assert not game.upgrade_talent(hero.id, Talent.BODY_SLAM)
    assert game.upgrade_talent(hero.id, Talent.SHRUG_IT_OFF)
    assert game.upgrade_talent(hero.id, Talent.HEROIC_ENERGY)


def test_metamorphed_talent_can_be_upgraded(game):
    hero = _hero(game)
    hero.level = 6
    hero.subclass_info.metamorphed_talents[Talent.IRON_WILL] = Talent.SUCKER_PUNCH
    assert not game.upgrade_talent(hero.id, Talent.IRON_WILL)
    assert game.upgrade_talent(hero.id, Talent.SUCKER_PUNCH)
    assert hero.talent_info.level(Talent.SUCKER_PUNCH) == 1


def test_upgrade_runs_on_upgraded_of_that_talent_only(game):
    calls = []

    class _Probe(TalentType):
        def on_upgraded(self, hero, pts, game_):
            calls.append((self.key, pts))

    class _Hearty(_Probe):
        key = Talent.HEARTY_MEAL

    class _Iron(_Probe):
        key = Talent.IRON_WILL

    saved = {k: dict(_IMPLS.get(k, {})) for k in (Talent.HEARTY_MEAL, Talent.IRON_WILL)}
    try:
        register_for("warrior")(_Hearty)
        register_for("warrior")(_Iron)
        hero = _hero(game)
        hero.level = 6
        hero.talent_info.talents[Talent.IRON_WILL] = 1
        game.upgrade_talent(hero.id, Talent.HEARTY_MEAL)
        game.upgrade_talent(hero.id, Talent.HEARTY_MEAL)
        assert calls == [(Talent.HEARTY_MEAL, 1), (Talent.HEARTY_MEAL, 2)]
    finally:
        for k, v in saved.items():
            _IMPLS[k] = v
