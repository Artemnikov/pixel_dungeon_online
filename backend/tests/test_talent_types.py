import pytest
from app.engine.manager import GameInstance
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import _IMPLS, TalentType, register


def _make_game(seed="1"):
    return GameInstance(game_id="test_game", seed=seed)


def _make_player(game, class_name="warrior", pid="p1"):
    return game.add_player(pid, "Hero", class_name)


def test_fire_only_runs_for_owned_talents():
    game = _make_game()
    player = _make_player(game)
    calls = []
    keys = ("talent_a", "talent_b")
    saved = {k: dict(_IMPLS.get(k, {})) for k in keys}

    @register
    class A(TalentType):
        key = "talent_a"

        def on_kill(self, hero, pts, game, target, floor_id):
            calls.append(("a", pts))

    @register
    class B(TalentType):
        key = "talent_b"

        def on_kill(self, hero, pts, game, target, floor_id):
            calls.append(("b", pts))

    try:
        player.subclass_info.talent_info.talents["talent_a"] = 2
        player.subclass_info.talent_info.talents["talent_b"] = 0
        player.talents.fire("on_kill", game, None, 1)
    finally:
        for k, v in saved.items():
            _IMPLS[k] = v
    assert calls == [("a", 2)]


def test_fold_chains_active_talents():
    game = _make_game()
    player = _make_player(game)
    keys = ("talent_str1", "talent_str2")
    saved = {k: dict(_IMPLS.get(k, {})) for k in keys}

    @register
    class AddTwo(TalentType):
        key = "talent_str1"

        def strength(self, hero, pts, bonus, base):
            return bonus + 2 * pts

    @register
    class MultTwo(TalentType):
        key = "talent_str2"
        priority = 1

        def strength(self, hero, pts, bonus, base):
            return bonus * pts

    try:
        player.subclass_info.talent_info.talents["talent_str1"] = 3
        player.subclass_info.talent_info.talents["talent_str2"] = 2
        res = player.talents.fold("strength", 10, 0)
    finally:
        for k, v in saved.items():
            _IMPLS[k] = v
    assert res == 32


def test_passive_stats_strongman_modifier():
    game = _make_game()
    player = _make_player(game)
    player.strength = 10
    player.subclass_info.talent_info.talents[Talent.STRONGMAN] = 2

    assert player.get_effective_strength() == 11


def test_passive_stats_farsight_modifier():
    game = _make_game()
    player = _make_player(game)
    player.view_distance = 6
    player.subclass_info.talent_info.talents[Talent.FARSIGHT] = 2

    eff_vd = player.talents.fold("view_distance", player.view_distance)
    assert eff_vd == 10


def test_speedy_stealth_speed_modifier():
    game = _make_game()
    player = _make_player(game)
    player.subclass_info.talent_info.talents[Talent.SPEEDY_STEALTH] = 3
    player.invisible = 5

    speed = player.talents.fold("movement_speed", 1.0)
    assert speed == 2.0

    player.invisible = 0
    speed_normal = player.talents.fold("movement_speed", 1.0)
    assert speed_normal == 1.0


def test_speedy_stealth_momentum_trigger():
    game = _make_game()
    player = _make_player(game, "rogue")
    player.subclass_info.talent_info.talents[Talent.SPEEDY_STEALTH] = 1
    player.invisible = 5
    player.momentum_stacks = 0

    player.talents.fire("tick_momentum")
    assert player.momentum_stacks == 2


def test_hearty_meal_eat_trigger():
    game = _make_game()
    player = _make_player(game)
    player.max_hp = 30
    player.hp = 5
    player.subclass_info.talent_info.talents[Talent.HEARTY_MEAL] = 2

    player.talents.fire("on_food_eaten", game, None)
    assert player.hp == 11


def test_liquid_willpower_potion_trigger():
    game = _make_game()
    player = _make_player(game)
    player.max_hp = 100
    player.hp = 100
    player.subclass_info.talent_info.talents[Talent.LIQUID_WILLPOWER] = 2

    player.talents.fire("on_potion_used", game, None)
    assert player.get_total_shield() == 10
