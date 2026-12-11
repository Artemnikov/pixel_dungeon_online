"""ShardOfOblivion.java and its call sites: ready-to-identify instead of identified, the IDENTIFY action,
the additive loot-chance term."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.items.equip import Armor, Dagger, Ring
from app.engine.entities.items.artifacts import HornOfPlenty
from app.engine.entities.mobs import Rat
from app.engine.entities.player import CharacterClass
from app.engine.entities.talent_enum import Talent
from app.engine.entities.trinkets import ShardOfOblivion
from app.engine.entities.wands import WandOfMagicMissile
from app.engine.game import shard_of_oblivion as shard
from app.engine.game.missile_weapons import identify_by_use
from app.engine.systems.combat import defense_proc_stage, resolve_melee_attack
from app.engine.systems.loot import roll_drops
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    g = make_open_game(12, 12) if request.param == "realtime" else TurnBasedGameInstance("shard")
    g.players = {}
    floor = g._get_or_create_floor(1)
    if request.param == "turn":
        floor.grid = [[TileType.FLOOR] * 12 for _ in range(12)]
        floor.mobs.clear()
        floor.rebuild_flags()
    p = g.add_player("h", "Hero", CharacterClass.WARRIOR)
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    return g, floor, p


def _shard(p):
    item = ShardOfOblivion(id="shard")
    p.belongings.backpack.collect(item)
    return item


def _unknown(item):
    item.level_known = False
    item.cursed_known = False
    return item


def test_weapon_hits_only_make_it_ready_while_the_shard_is_carried(room):
    g, floor, p = room
    _shard(p)
    dagger = _unknown(Dagger(id="d"))
    p.belongings.weapon = dagger
    dagger.uses_left_to_id = 0.5
    dagger.available_uses_to_id = 5.0
    mob = Rat(id="r", pos=Position(x=6, y=5), hp=500, max_hp=500, defense_skill=0, dr_min=0, dr_max=0)
    floor.mobs["r"] = mob
    resolve_melee_attack(p, mob, floor.mobs, 6, 5, guaranteed_hit=True, game=g, floor=floor, add_event=g.add_event)
    assert dagger.uses_left_to_id <= 0 and not dagger.is_identified() and shard.ready_to_identify(dagger)


def test_weapon_hits_identify_without_the_shard(room):
    g, floor, p = room
    dagger = _unknown(Dagger(id="d"))
    p.belongings.weapon = dagger
    dagger.uses_left_to_id = 0.5
    dagger.available_uses_to_id = 5.0
    mob = Rat(id="r", pos=Position(x=6, y=5), hp=500, max_hp=500, defense_skill=0, dr_min=0, dr_max=0)
    floor.mobs["r"] = mob
    resolve_melee_attack(p, mob, floor.mobs, 6, 5, guaranteed_hit=True, game=g, floor=floor, add_event=g.add_event)
    assert dagger.is_identified()


def test_armor_hits_make_it_ready_and_announce_once(room):
    g, floor, p = room
    _shard(p)
    armor = _unknown(Armor(name="Cloth Armor", tier=1, strength_requirement=10))
    p.belongings.armor = armor
    armor.uses_left_to_id = 0.5
    armor.available_uses_to_id = 5.0
    mob = Rat(id="r", pos=Position(x=6, y=5))
    events = []
    add_event = lambda kind, data, **kw: events.append((kind, data))
    defense_proc_stage(p, mob, 5, {}, 5, 5, add_event=add_event)
    assert not armor.is_identified() and armor.uses_left_to_id == -1.0
    texts = [d["text"] for k, d in events if k == "MESSAGE"]
    assert len(texts) == 1 and "ready to identify" in texts[0]
    defense_proc_stage(p, mob, 5, {}, 5, 5, add_event=add_event)
    assert len([1 for k, _ in events if k == "MESSAGE"]) == 1


def test_ring_levels_only_make_it_ready(room):
    g, floor, p = room
    _shard(p)
    ring = _unknown(Ring(id="ring"))
    ring.levels_to_id = 0.5
    p.belongings.ring = ring
    p._try_id_rings()
    assert not ring.is_identified() and shard.ready_to_identify(ring)


def test_a_thrown_weapon_and_its_stack_become_ready(room):
    from app.engine.entities.items.equip import ThrowingKnife
    g, floor, p = room
    _shard(p)
    stack = _unknown(ThrowingKnife(id="k", quantity=3))
    p.belongings.backpack.collect(stack)
    thrown = stack.split(1)
    thrown.uses_left_to_id = 0.5
    thrown.available_uses_to_id = 5.0
    identify_by_use(g, p, thrown)
    assert not thrown.level_known and shard.ready_to_identify(thrown)


def test_scroll_of_identify_only_readies_gear_but_identifies_other_items(room):
    from app.engine.entities.scroll_actions import _apply_identify
    g, floor, p = room
    _shard(p)
    dagger = _unknown(Dagger(id="d"))
    wand = WandOfMagicMissile(id="w")
    wand.level_known = False
    wand.cursed_known = False
    wand.cur_charge_known = False
    horn = _unknown(HornOfPlenty(id="horn"))
    for item in (dagger, wand, horn):
        _apply_identify(g, p, item)
    assert not dagger.is_identified() and shard.ready_to_identify(dagger)
    assert not wand.is_identified() and shard.ready_to_identify(wand)
    assert horn.is_identified()


def test_scholars_intuition_makes_a_zapped_wand_ready_not_identified(room):
    g, floor, p = room
    _shard(p)
    p.talent_info.talents[Talent.SCHOLARS_INTUITION] = 2
    wand = WandOfMagicMissile(id="w")
    wand.level_known = False
    wand.cursed_known = False
    wand.cur_charge_known = False
    wand.use_to_identify(p, True)
    assert not wand.is_identified() and wand.ready_to_identify()


def test_talent_identifications_are_deferred_by_the_shard(room):
    g, floor, p = room
    _shard(p)
    p.talent_info.talents[Talent.VETERANS_INTUITION] = 2
    armor = _unknown(Armor(name="Cloth Armor", tier=1, strength_requirement=10))
    p.belongings.armor = armor
    p.talents.fire("on_item_equipped", armor)
    assert not armor.is_identified() and shard.ready_to_identify(armor)
    armor.uses_left_to_id = 10.0
    p.talents.fire("on_upgraded", g)
    assert not armor.is_identified()


def test_identify_action_identifies_ready_items_and_refuses_the_rest(room):
    g, floor, p = room
    item = _shard(p)
    assert "IDENTIFY" in item.actions(p)
    dagger = _unknown(Dagger(id="d"))
    p.belongings.backpack.collect(dagger)
    shard.apply_identify_selection(g, p, dagger)
    assert not dagger.is_identified()
    shard.set_id_ready(dagger)
    shard.apply_identify_selection(g, p, dagger)
    assert dagger.is_identified()
    assert "d" not in shard.candidates(p)


def test_identify_action_asks_for_an_unidentified_upgradable_item(room):
    g, floor, p = room
    item = _shard(p)
    dagger = _unknown(Dagger(id="d"))
    p.belongings.backpack.collect(dagger)
    g.execute_item_action(p.id, item.id, "IDENTIFY")
    assert "d" in shard.candidates(p)


def test_worn_unidentified_count_ignores_artifacts_and_second_weapons(room):
    g, floor, p = room
    p.belongings.weapon = _unknown(Dagger(id="d1"))
    p.belongings.secondary_weapon = _unknown(Dagger(id="d2"))
    p.belongings.artifact = _unknown(HornOfPlenty(id="horn"))
    assert p.count_worn_unidentified() == 1


def test_loot_chance_is_an_additive_term_and_never_duplicates_drops(room, monkeypatch):
    from app.engine.entities.mobs import Skeleton
    g, floor, p = room
    _shard(p)
    p.belongings.weapon = _unknown(Dagger(id="d1"))
    p.belongings.armor = _unknown(Armor(name="Cloth Armor", tier=1, strength_requirement=10))
    other = g.add_player("o", "Other", CharacterClass.WARRIOR)
    skel = Skeleton(id="s", pos=Position(x=6, y=5))
    skel.loot_table[0].chance = 0.5
    skel.loot_table[0].decay_key = None
    monkeypatch.setattr("app.engine.systems.loot.random.random", lambda: 0.55)
    assert len(roll_drops(skel, {}, 6, 5, players=[p], killer=p)) == 1
    assert roll_drops(skel, {}, 6, 5, players=[p], killer=other) == []
    monkeypatch.setattr("app.engine.systems.loot.random.random", lambda: 0.0)
    assert len(roll_drops(skel, {}, 6, 5, players=[p], killer=p)) == 1
