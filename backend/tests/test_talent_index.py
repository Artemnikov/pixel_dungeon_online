"""A hero's TalentList: rebuilt when its inputs change, hook order, variants."""

import copy

import pytest

from app.engine.entities.talent_enum import ArmorAbilityType, Subclass, Talent
from app.engine.entities.talent_list import NO_TALENTS, TalentPoints
from app.engine.entities.talent_type import (
    NULL_TALENT,
    TalentType,
    _IMPLS,
    register,
    register_for,
    talent_impl,
)


@pytest.fixture
def probes():
    """Register throwaway `strength` folds for two real talent ids."""
    keys = (Talent.HEARTY_MEAL, Talent.ENDLESS_RAGE, Talent.CLEAVE)
    saved = {k: dict(_IMPLS.get(k, {})) for k in keys}

    def add(tid, step, classes=None, priority=0):
        cls = type(f"Probe_{tid}_{step}", (TalentType,), {
            "key": tid,
            "priority": priority,
            "strength": lambda self, hero, pts, bonus, base: bonus * 10 + step * pts,
        })
        return register_for(*classes)(cls) if classes else register(cls)

    yield add
    for k, v in saved.items():
        _IMPLS[k] = v


def _hero(game, cls="warrior"):
    return game.add_player("p1", "Hero", cls)


def test_points_dict_survives_dump_and_validate(game):
    hero = _hero(game)
    hero.talent_info.talents[Talent.HEARTY_MEAL] = 1
    dumped = hero.subclass_info.model_dump()
    assert dumped["talent_info"]["talents"] == {Talent.HEARTY_MEAL: 1}
    restored = type(hero.subclass_info).model_validate(dumped)
    assert isinstance(restored.talent_info.talents, TalentPoints)


def test_index_follows_in_place_point_edits(game, probes):
    probes(Talent.HEARTY_MEAL, 1)
    hero = _hero(game)
    assert hero.talents.fold("strength", 0, 10) == 0
    hero.talent_info.talents[Talent.HEARTY_MEAL] = 2
    assert hero.talents.fold("strength", 0, 10) == 2
    del hero.talent_info.talents[Talent.HEARTY_MEAL]
    assert hero.talents.fold("strength", 0, 10) == 0


def test_index_follows_replaced_dicts(game, probes):
    probes(Talent.HEARTY_MEAL, 1)
    hero = _hero(game)
    hero.talents
    hero.talent_info.talents = {Talent.HEARTY_MEAL: 1}
    assert hero.talents.points(Talent.HEARTY_MEAL) == 1
    hero.talent_info.talents[Talent.HEARTY_MEAL] = 2
    assert hero.talents.points(Talent.HEARTY_MEAL) == 2


def test_tree_follows_subclass_ability_class_and_metamorph(game):
    hero = _hero(game)
    assert hero.talents.tier_of(Talent.CLEAVE) == 0
    hero.subclass_info.subclass = Subclass.GLADIATOR
    assert hero.talents.tier_of(Talent.CLEAVE) == 3
    hero.armor_ability = ArmorAbilityType.ENDURE
    assert hero.talents.tier_of(Talent.SHRUG_IT_OFF) == 4
    hero.subclass_info.metamorphed_talents[Talent.IRON_WILL] = Talent.SUCKER_PUNCH
    assert hero.talents.tier_of(Talent.SUCKER_PUNCH) == 1
    assert hero.talents.tier_of(Talent.IRON_WILL) == 0
    hero.class_type = "mage"
    assert hero.talents.tier_of(Talent.EMPOWERING_MEAL) == 1


def test_fold_order_is_priority_then_spd_order(game, probes):
    probes(Talent.HEARTY_MEAL, 1)
    probes(Talent.ENDLESS_RAGE, 2)
    hero = _hero(game)
    hero.talent_info.talents[Talent.HEARTY_MEAL] = 1
    hero.talent_info.talents[Talent.ENDLESS_RAGE] = 1
    assert hero.talents.fold("strength", 0, 0) == 12
    probes(Talent.HEARTY_MEAL, 1, priority=1)
    hero.talent_info.talents[Talent.HEARTY_MEAL] = 1
    assert hero.talents.fold("strength", 0, 0) == 21


def test_owner_class_variant_is_chosen_per_base_class(game, probes):
    probes(Talent.HEARTY_MEAL, 1)
    probes(Talent.HEARTY_MEAL, 5, classes=("warrior",))
    warrior = game.add_player("w", "W", "warrior")
    gnoll = game.add_player("g", "G", "gnoll")
    mage = game.add_player("m", "M", "mage")
    for hero in (warrior, gnoll, mage):
        hero.talent_info.talents[Talent.HEARTY_MEAL] = 1
    assert warrior.talents.fold("strength", 0, 0) == 5
    assert gnoll.talents.fold("strength", 0, 0) == 5
    assert mage.talents.fold("strength", 0, 0) == 1


def test_talents_without_behaviour_are_inert(game):
    assert talent_impl("no_such_talent", "warrior") is NULL_TALENT
    hero = _hero(game)
    hero.talent_info.talents["no_such_talent"] = 3
    assert hero.talents.fold("strength", 7, 10) == 7


def test_mobs_have_no_talents():
    from app.engine.entities.player import Mob, Position
    mob = Mob(id="m", name="Rat", hp=1, max_hp=1, pos=Position(x=0, y=0))
    assert mob.talents is NO_TALENTS
    assert mob.talents.fold("strength", 3, 10) == 3
    mob.talents.fire("strength")


def test_copied_hero_gets_its_own_index(game, probes):
    probes(Talent.HEARTY_MEAL, 1)
    hero = _hero(game)
    hero.talent_info.talents[Talent.HEARTY_MEAL] = 1
    hero.talents
    clone = copy.deepcopy(hero)
    assert clone.talents.hero is clone
    clone.talent_info.talents[Talent.HEARTY_MEAL] = 2
    assert clone.talents.fold("strength", 0, 0) == 2
    assert hero.talents.fold("strength", 0, 0) == 1


def test_strongman_folds_into_effective_strength(game):
    hero = _hero(game)
    hero.strength = 16
    hero.talent_info.talents[Talent.STRONGMAN] = 3
    assert hero.get_effective_strength() == 16 + 2
