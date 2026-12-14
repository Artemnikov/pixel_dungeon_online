"""Troll Blacksmith quest state: service costs and the favor formula."""

import pytest

from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState


def test_quest_cost_spend_and_complete():
    quest = BlacksmithQuestState()
    assert [quest.cost(a) for a in ("pickaxe", "reforge", "harden", "upgrade", "smith")] == [
        250, 500, 500, 1000, 2000,
    ]

    quest.favor = 10000
    assert quest.spend("reforge") == 500
    assert quest.spend("reforge") == 1500
    assert quest.reforges == 2
    assert quest.spend("harden") == 500
    assert quest.cost("harden") == 1500
    assert quest.spend("upgrade") == 1000
    assert quest.cost("upgrade") == 2000
    assert quest.spend("smith") == 2000
    assert quest.smiths == 1 and quest.smith_pending is True
    quest.pickaxe_available = True
    assert quest.spend("pickaxe") == 250
    assert quest.pickaxe_available is False
    assert quest.favor == 10000 - 500 - 1500 - 500 - 1000 - 2000 - 250

    quest.boss_beaten = True
    quest.complete(100)
    assert quest.free_pickaxe is True
    assert quest.cost("pickaxe") == 0


def test_unknown_service_is_rejected():
    with pytest.raises(KeyError):
        BlacksmithQuestState().cost("polish")
