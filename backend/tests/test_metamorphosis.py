"""Scroll of Metamorphosis (SPD `ScrollOfMetamorphosis`, `TalentButton` METAMORPH_REPLACE):
which class talents can be chosen, the random per-class replacements, points carried
over and the `metamorphedTalents` folding, in real-time and turn rooms."""

import random

import pytest

from app.engine.entities.items.scrolls import ScrollOfMetamorphosis
from app.engine.entities.scroll_actions import action_read
from app.engine.entities.subclasses import Subclass, Talent
from app.engine.entities.talent_data.metamorphosis import (
    choosable_talents,
    record_replacement,
    replacement_options,
    tiers_available,
)
from app.engine.entities.talent_data.tree import CLASS_TALENTS, TALENT_TIER
from app.engine.game.buff_types.warrior import warrior_shield_buff
from app.engine.game.constants import TIME_TO_READ
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg
from tests.conftest import make_open_game

ALL_CLASSES = ("warrior", "mage", "rogue", "huntress", "duelist", "cleric")


class First:
    @staticmethod
    def choice(seq):
        return seq[0]


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    g = make_open_game(12, 12) if request.param == "realtime" else _turn_room()
    return g


def _turn_room():
    from app.engine.dungeon.constants import TileType
    g = TurnBasedGameInstance("meta-turn")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 12 for _ in range(12)]
    floor.mobs.clear()
    floor.rebuild_flags()
    return g


def _hero(g, cls="warrior", level=1, subclass=None, **points):
    p = g.add_player("p1", "Hero", cls)
    p.level = level
    p.subclass_info.subclass = subclass
    for tid, pts in points.items():
        p.subclass_info.talent_info.talents[tid] = pts
    g._recompute_talent_points(p)
    return p


def _scroll(g, p, known=True):
    scroll = ScrollOfMetamorphosis(id="meta")
    p.belongings.backpack.items.append(scroll)
    if known:
        g.identified_kinds.add(scroll.kind)
    g.events.clear()
    return scroll


def _events(g, kind):
    return [e["data"] for e in g.events if e["type"] == kind]


def _read_and_pick(g, p, old, known=True):
    scroll = _scroll(g, p, known)
    action_read(g, p, scroll)
    assert g.metamorph_choose(p.id, old)
    return _events(g, "METAMORPH_OPTIONS")[-1]["options"]


def test_choose_window_shows_only_class_talents_of_unlocked_tiers():
    assert tiers_available(1, False, False) == 1
    assert tiers_available(6, False, False) == 2
    assert tiers_available(12, False, False) == 2
    assert tiers_available(12, True, False) == 3
    assert tiers_available(20, True, False) == 3
    assert tiers_available(20, True, True) == 4
    low = choosable_talents("warrior", {}, 1, False, False)
    assert low == (CLASS_TALENTS["warrior"][0],)
    high = choosable_talents("warrior", {}, 30, True, True)
    assert high == CLASS_TALENTS["warrior"]
    assert Talent.CLEAVE not in high[2] and len(high) == 3


def test_choose_window_follows_earlier_replacements():
    tiers = choosable_talents("warrior", {Talent.IRON_WILL: Talent.SUCKER_PUNCH}, 6, False, False)
    assert tiers[0][3] == Talent.SUCKER_PUNCH


def test_options_are_one_talent_of_the_tier_from_each_other_class():
    options = replacement_options(CLASS_TALENTS["warrior"][0], 1, Talent.IRON_WILL, random)
    assert len(options) == 5
    assert {TALENT_TIER[o] for o in options} == {1}
    owners = {cls for cls in ALL_CLASSES for o in options if o in CLASS_TALENTS[cls][0]}
    assert owners == set(ALL_CLASSES) - {"warrior"}


def test_options_skip_talents_the_hero_already_has():
    hero_tier = CLASS_TALENTS["warrior"][0][:3] + (Talent.SUCKER_PUNCH,)
    for _ in range(30):
        options = replacement_options(hero_tier, 1, Talent.HEARTY_MEAL, random)
        assert Talent.SUCKER_PUNCH not in options
    assert Talent.THIEFS_INTUITION in {
        o for _ in range(60) for o in replacement_options(hero_tier, 1, Talent.HEARTY_MEAL, random)}


def test_a_class_holding_the_replaced_talent_gives_no_option():
    with_foreign = (Talent.HEARTY_MEAL, Talent.VETERANS_INTUITION, Talent.PROVOKED_ANGER, Talent.SUCKER_PUNCH)
    options = replacement_options(with_foreign, 1, Talent.SUCKER_PUNCH, First)
    assert not any(o in CLASS_TALENTS["rogue"][0] for o in options)
    assert Talent.HEARTY_MEAL not in options


def test_tier_three_options_come_from_class_talents_only():
    for _ in range(30):
        options = replacement_options(CLASS_TALENTS["warrior"][2], 3, Talent.STRONGMAN, random)
        assert len(options) == 5
        assert all(o in CLASS_TALENTS[cls][2] for o, cls in zip(options, ALL_CLASSES[1:]))


def test_record_replacement_folds_chains():
    m = {}
    record_replacement(m, "a", "b")
    assert m == {"a": "b"}
    record_replacement(m, "b", "a")
    assert m == {}
    record_replacement(m, "a", "b")
    record_replacement(m, "b", "c")
    assert m == {"a": "c"}
    record_replacement(m, "x", "y")
    assert m == {"a": "c", "x": "y"}


def test_reading_an_identified_scroll_keeps_it_until_a_talent_is_picked(room):
    p = _hero(room, level=7, **{Talent.HEARTY_MEAL: 1})
    scroll = _scroll(room, p)
    action_read(room, p, scroll)
    opened = _events(room, "METAMORPH_OPEN")
    assert len(opened) == 1 and opened[0]["by_id"] is False
    assert opened[0]["choices"] == [list(t) for t in CLASS_TALENTS["warrior"][:2]]
    assert p.belongings.get_item("meta") is not None
    assert not _events(room, "READ")
    options = _read_and_pick_after_open(room, p, Talent.HEARTY_MEAL)
    assert p.belongings.get_item("meta") is None
    assert len(options) == 5


def _read_and_pick_after_open(g, p, old):
    assert g.metamorph_choose(p.id, old)
    return _events(g, "METAMORPH_OPTIONS")[-1]["options"]


def test_reading_an_unknown_scroll_uses_it_up_at_once(room):
    p = _hero(room, level=7)
    scroll = _scroll(room, p, known=False)
    action_read(room, p, scroll)
    assert p.belongings.get_item("meta") is None
    assert _events(room, "METAMORPH_OPEN")[0]["by_id"] is True


def test_replacing_carries_points_and_takes_the_slot(room):
    p = _hero(room, level=7, **{Talent.IRON_STOMACH: 2, Talent.HEARTY_MEAL: 1})
    options = _read_and_pick(room, p, Talent.IRON_STOMACH)
    new = options[0]
    before = {t: room.talent_points_available(p, t) for t in (1, 2)}
    assert room.metamorph_replace(p.id, Talent.IRON_STOMACH, new)
    info = p.subclass_info
    assert info.metamorphed_talents == {Talent.IRON_STOMACH: new}
    assert Talent.IRON_STOMACH not in info.talent_info.talents
    assert p.talents.points(new) == 2 and p.talents.points(Talent.HEARTY_MEAL) == 1
    assert p.talents.tiers()[1][0] == new and p.talents.tier_of(new) == 2
    assert {t: room.talent_points_available(p, t) for t in (1, 2)} == before
    done = _events(room, "TALENT_METAMORPHED")
    assert done == [{"player": p.id, "old_talent": Talent.IRON_STOMACH, "new_talent": new, "tier": 2}]
    assert _events(room, "READ")[0]["item"] == "meta"


def test_a_talent_without_points_can_be_metamorphosed_too(room):
    p = _hero(room, level=7)
    options = _read_and_pick(room, p, Talent.PROVOKED_ANGER)
    assert room.metamorph_replace(p.id, Talent.PROVOKED_ANGER, options[0])
    assert p.talents.points(options[0]) == 0
    assert p.talents.tier_of(options[0]) == 1


def test_a_replacement_that_has_points_runs_its_upgrade_effect(room):
    p = _hero(room, "mage", level=7, **{Talent.BACKUP_BARRIER: 1})
    _scroll(room, p)
    action_read(room, p, room_scroll(p))
    room.metamorph_choose(p.id, Talent.BACKUP_BARRIER)
    pending = p._pending_metamorph
    pending["options"] = [Talent.IRON_WILL]
    assert warrior_shield_buff(p) is None
    assert room.metamorph_replace(p.id, Talent.BACKUP_BARRIER, Talent.IRON_WILL)
    assert warrior_shield_buff(p) is not None


def room_scroll(p):
    return p.belongings.get_item("meta")


def test_metamorphosing_back_restores_the_original(room):
    p = _hero(room, level=7, **{Talent.HEARTY_MEAL: 2})
    _read_and_pick(room, p, Talent.HEARTY_MEAL)
    room.metamorph_replace(p.id, Talent.HEARTY_MEAL, p._pending_metamorph["options"][0])
    (new,) = p.subclass_info.metamorphed_talents.values()
    _read_and_pick(room, p, new)
    p._pending_metamorph["options"] = [Talent.HEARTY_MEAL]
    assert room.metamorph_replace(p.id, new, Talent.HEARTY_MEAL)
    assert dict(p.subclass_info.metamorphed_talents) == {}
    assert p.talents.points(Talent.HEARTY_MEAL) == 2


def test_replacements_chain_into_one_entry(room):
    p = _hero(room, level=7, **{Talent.HEARTY_MEAL: 1})
    _read_and_pick(room, p, Talent.HEARTY_MEAL)
    p._pending_metamorph["options"] = [Talent.SUCKER_PUNCH]
    room.metamorph_replace(p.id, Talent.HEARTY_MEAL, Talent.SUCKER_PUNCH)
    _read_and_pick(room, p, Talent.SUCKER_PUNCH)
    p._pending_metamorph["options"] = [Talent.NATURES_BOUNTY]
    assert room.metamorph_replace(p.id, Talent.SUCKER_PUNCH, Talent.NATURES_BOUNTY)
    assert dict(p.subclass_info.metamorphed_talents) == {Talent.HEARTY_MEAL: Talent.NATURES_BOUNTY}
    assert p.talents.points(Talent.NATURES_BOUNTY) == 1


def test_only_unlocked_class_talents_can_be_chosen(room):
    p = _hero(room, level=7, subclass=Subclass.BERSERKER)
    action_read(room, p, _scroll(room, p))
    assert not room.metamorph_choose(p.id, Talent.HOLD_FAST)
    assert not room.metamorph_choose(p.id, Talent.ENDLESS_RAGE)
    assert not room.metamorph_choose(p.id, Talent.SUCKER_PUNCH)
    assert room.metamorph_choose(p.id, Talent.IRON_STOMACH)


def test_a_replacement_must_be_one_of_the_offered_options(room):
    p = _hero(room, level=7, **{Talent.HEARTY_MEAL: 1})
    options = _read_and_pick(room, p, Talent.HEARTY_MEAL)
    outsider = next(t for t in CLASS_TALENTS["rogue"][0] if t not in options)
    assert not room.metamorph_replace(p.id, Talent.HEARTY_MEAL, outsider)
    assert not room.metamorph_replace(p.id, Talent.IRON_WILL, options[0])
    assert room.metamorph_replace(p.id, Talent.HEARTY_MEAL, options[0])
    assert not room.metamorph_replace(p.id, Talent.HEARTY_MEAL, options[0])


def test_closing_the_first_window_of_a_known_scroll_is_free(room):
    p = _hero(room, level=7)
    action_read(room, p, _scroll(room, p))
    assert room.metamorph_cancel(p.id) is False
    assert p.belongings.get_item("meta") is not None
    assert p._pending_metamorph is None


def test_closing_after_the_scroll_is_used_up_still_costs_the_time(room):
    p = _hero(room, level=7)
    _read_and_pick(room, p, Talent.HEARTY_MEAL)
    assert p.belongings.get_item("meta") is None
    assert room.metamorph_cancel(p.id) is True
    assert not room.metamorph_replace(p.id, Talent.HEARTY_MEAL, "anything")


def test_closing_the_window_of_a_scroll_read_unidentified_costs_the_time(room):
    p = _hero(room, level=7)
    action_read(room, p, _scroll(room, p, known=False))
    assert room.metamorph_cancel(p.id) is True


def test_the_scroll_must_still_be_there_when_a_talent_is_picked(room):
    p = _hero(room, level=7)
    scroll = _scroll(room, p)
    action_read(room, p, scroll)
    p.belongings.backpack.detach("meta")
    assert not room.metamorph_choose(p.id, Talent.HEARTY_MEAL)
    assert p._pending_metamorph is None


def test_reconnecting_reopens_the_pending_window(room):
    p = _hero(room, level=7)
    action_read(room, p, _scroll(room, p))
    room.events.clear()
    room.reemit_pending_choices(p.id)
    assert len(_events(room, "METAMORPH_OPEN")) == 1
    room.metamorph_choose(p.id, Talent.HEARTY_MEAL)
    room.events.clear()
    room.reemit_pending_choices(p.id)
    assert _events(room, "METAMORPH_OPTIONS")[0]["old_talent"] == Talent.HEARTY_MEAL


def test_scroll_talent_procs_run_when_the_replacement_is_made(room, monkeypatch):
    from app.engine.entities.talent_list import TalentList
    p = _hero(room, level=7)
    procs = []
    fire = TalentList.fire
    monkeypatch.setattr(TalentList, "fire", lambda self, hook, *args: (procs.append(hook), fire(self, hook, *args))[1])
    action_read(room, p, _scroll(room, p))
    room.metamorph_choose(p.id, Talent.HEARTY_MEAL)
    assert "on_scroll_used" not in procs
    room.metamorph_replace(p.id, Talent.HEARTY_MEAL, p._pending_metamorph["options"][0])
    assert procs.count("on_scroll_used") == 1


def test_turn_room_charges_the_read_time_on_the_answer_only():
    g = _turn_room()
    p = _hero(g, level=7)
    scroll = _scroll(g, p)
    use = build_turn_action(g, p, msg.UseItem(type="USE_ITEM", item_id=scroll.id))
    assert use.cost == 0.0
    use.run(g, p, use.message)
    choose = build_turn_action(g, p, msg.MetamorphChoose(type="METAMORPH_CHOOSE", talent=Talent.HEARTY_MEAL))
    assert choose.cost == 0.0
    choose.run(g, p, choose.message)
    new = p._pending_metamorph["options"][0]
    replace = build_turn_action(
        g, p, msg.MetamorphReplace(type="METAMORPH_REPLACE", old_talent=Talent.HEARTY_MEAL, new_talent=new))
    assert replace.cost == TIME_TO_READ and replace.refund_on_refusal
    assert replace.run(g, p, replace.message) is True
    again = build_turn_action(g, p, msg.MetamorphCancel(type="METAMORPH_CANCEL"))
    assert again.refund_on_refusal and again.run(g, p, again.message) is False
