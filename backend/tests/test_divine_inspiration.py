"""Potion of Divine Inspiration (SPD `PotionOfDivineInspiration`, `Hero.bonusTalentPoints`):
pick a tier, two bonus points in it, once per tier, in real-time and turn rooms."""

import pytest

from app.engine.entities.buffs import get_buff
from app.engine.entities.items.actions import action_drink
from app.engine.entities.items.potions import PotionOfDivineInspiration
from app.engine.entities.subclasses import Subclass, Talent
from app.engine.game.buff_types.divine_inspiration import DIVINE_INSPIRATION_TRACKER, enabled_tiers
from app.engine.game.constants import TIME_TO_DRINK
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg
from tests.conftest import make_open_game


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    if request.param == "realtime":
        return make_open_game(12, 12)
    from app.engine.dungeon.constants import TileType
    g = TurnBasedGameInstance("divine-turn")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 12 for _ in range(12)]
    floor.mobs.clear()
    floor.rebuild_flags()
    return g


def _hero(g, level=1, subclass=None, ability=""):
    p = g.add_player("p1", "Hero", "warrior")
    p.level = level
    p.subclass_info.subclass = subclass
    p.armor_ability = ability
    g._recompute_talent_points(p)
    return p


def _potion(g, p, known=True, pid="div"):
    potion = PotionOfDivineInspiration(id=pid)
    p.belongings.backpack.items.append(potion)
    if known:
        g.identified_kinds.add(potion.kind)
    g.events.clear()
    return potion


def _events(g, kind):
    return [e["data"] for e in g.events if e["type"] == kind]


def _points(g, p):
    return {t: g.talent_points_available(p, t) for t in (1, 2, 3, 4)}


def test_drinking_opens_the_tier_window_and_keeps_the_potion(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    assert _events(room, "DIVINE_INSPIRATION") == [
        {"player": p.id, "item": "div", "by_id": False, "enabled": [1, 2, 3, 4]}]
    assert p.belongings.get_item("div") is not None
    assert not _events(room, "DRINK")
    assert get_buff(p.buffs, DIVINE_INSPIRATION_TRACKER) is None


def test_picking_a_tier_gives_two_points_and_uses_the_potion_up(room):
    p = _hero(room)
    assert _points(room, p)[1] == 0
    action_drink(room, p, _potion(room, p))
    assert room.choose_divine_inspiration_tier(p.id, 1)
    assert p.belongings.get_item("div") is None
    assert _points(room, p) == {1: 2, 2: 0, 3: 0, 4: 0}
    assert p.subclass_info.talent_points[1] == 2
    assert p.subclass_info.bonus_talent_points == {1: 2, 2: 0, 3: 0, 4: 0}
    assert [d["type"] for d in _events(room, "DRINK")] == ["divine_inspiration"]
    assert enabled_tiers(p) == [2, 3, 4]


def test_the_points_can_be_spent_on_that_tier(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    room.choose_divine_inspiration_tier(p.id, 1)
    assert room.upgrade_talent(p.id, Talent.HEARTY_MEAL)
    assert room.upgrade_talent(p.id, Talent.HEARTY_MEAL)
    assert not room.upgrade_talent(p.id, Talent.VETERANS_INTUITION)
    assert _points(room, p)[1] == 0


def test_each_tier_can_be_boosted_once(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    room.choose_divine_inspiration_tier(p.id, 2)
    room.events.clear()
    action_drink(room, p, _potion(room, p, pid="div2"))
    assert _events(room, "DIVINE_INSPIRATION")[0]["enabled"] == [1, 3, 4]
    assert not room.choose_divine_inspiration_tier(p.id, 2)
    assert p.belongings.get_item("div2") is not None


def test_a_locked_tier_can_be_boosted_but_pays_out_when_it_unlocks(room):
    p = _hero(room, level=1)
    action_drink(room, p, _potion(room, p))
    room.choose_divine_inspiration_tier(p.id, 3)
    assert _points(room, p)[3] == 0 and p.subclass_info.bonus_talent_points[3] == 0
    p.level = 12
    p.subclass_info.subclass = Subclass.BERSERKER
    room._recompute_talent_points(p)
    assert _points(room, p)[3] == 2
    assert p.subclass_info.bonus_talent_points[3] == 2


def test_with_every_tier_boosted_no_window_opens(room):
    p = _hero(room)
    for tier, pid in zip((1, 2, 3, 4), ("a", "b", "c", "d")):
        action_drink(room, p, _potion(room, p, pid=pid))
        assert room.choose_divine_inspiration_tier(p.id, tier)
    room.events.clear()
    action_drink(room, p, _potion(room, p, pid="e"))
    assert not _events(room, "DIVINE_INSPIRATION")
    assert p.belongings.get_item("e") is not None
    assert [e for e in room.events if e["type"] == "MESSAGE"]
    assert p._pending_divine_inspiration is None


def test_an_unknown_potion_is_used_up_at_once_and_cannot_be_dismissed(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p, known=False))
    assert p.belongings.get_item("div") is None
    assert _events(room, "DIVINE_INSPIRATION")[0]["by_id"] is True
    room.cancel_divine_inspiration(p.id)
    assert p._pending_divine_inspiration is not None
    assert room.choose_divine_inspiration_tier(p.id, 4)
    assert p._pending_divine_inspiration is None


def test_a_known_potion_window_can_be_dismissed(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    room.cancel_divine_inspiration(p.id)
    assert p._pending_divine_inspiration is None
    assert p.belongings.get_item("div") is not None
    assert not room.choose_divine_inspiration_tier(p.id, 1)


def test_the_potion_must_still_be_there_when_the_tier_is_picked(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    p.belongings.backpack.detach("div")
    assert not room.choose_divine_inspiration_tier(p.id, 1)
    assert enabled_tiers(p) == [1, 2, 3, 4]


def test_an_unlisted_tier_is_refused(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    assert not room.choose_divine_inspiration_tier(p.id, 0)
    assert not room.choose_divine_inspiration_tier(p.id, 5)


def test_reconnecting_reopens_the_window(room):
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    room.events.clear()
    room.reemit_pending_choices(p.id)
    assert len(_events(room, "DIVINE_INSPIRATION")) == 1


def test_the_tracker_is_not_a_debuff_so_a_resurrection_keeps_it(room):
    from app.engine.game.players import HARMFUL_BUFFS
    p = _hero(room)
    action_drink(room, p, _potion(room, p))
    room.choose_divine_inspiration_tier(p.id, 1)
    assert DIVINE_INSPIRATION_TRACKER not in HARMFUL_BUFFS
    assert get_buff(p.buffs, DIVINE_INSPIRATION_TRACKER) is not None


def test_turn_room_spends_the_drink_time_on_the_pick_only():
    from app.engine.dungeon.constants import TileType
    g = TurnBasedGameInstance("divine-cost")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 12 for _ in range(12)]
    floor.rebuild_flags()
    p = _hero(g)
    potion = _potion(g, p)
    use = build_turn_action(g, p, msg.UseItem(type="USE_ITEM", item_id=potion.id))
    assert use.cost == 0.0
    use.run(g, p, use.message)
    pick = build_turn_action(
        g, p, msg.ChooseDivineInspirationTier(type="CHOOSE_DIVINE_INSPIRATION_TIER", tier=1))
    assert pick.cost == TIME_TO_DRINK and pick.refund_on_refusal
    assert pick.run(g, p, pick.message) is True
    assert pick.run(g, p, pick.message) is False
