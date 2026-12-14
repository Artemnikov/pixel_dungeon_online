import pickle

from app.api.room_snapshot import deserialize_room_snapshot, serialize_room_snapshot
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState, RunState
from app.engine.entities.items.equip import KindOfWeapon
from app.engine.game.floor_state import FloorState


def test_floor_state_pickled_with_legacy_branch_field_still_loads():
    floor = FloorState(floor_id=1012, grid=[[0]], rooms=[], mobs={}, items={})
    floor.__dict__["branch"] = 1
    restored = pickle.loads(pickle.dumps(floor))

    assert (restored.depth, restored.branch) == (12, 1)

    normal = pickle.loads(pickle.dumps(FloorState(floor_id=7, grid=[[0]], rooms=[], mobs={}, items={})))
    assert (normal.depth, normal.branch) == (7, 0)


def test_game_pickled_with_legacy_depth_attribute_restores_current_floor_id(game):
    game.__dict__.pop("current_floor_id")
    game.__dict__["depth"] = 4

    loaded, _, _ = deserialize_room_snapshot(serialize_room_snapshot(game, {}, []))

    assert loaded.current_floor_id == 4
    assert "depth" not in loaded.__dict__


def test_game_pickled_with_current_floor_id_keeps_it(game):
    game.current_floor_id = 7

    loaded, _, _ = deserialize_room_snapshot(serialize_room_snapshot(game, {}, []))

    assert loaded.current_floor_id == 7


def test_get_state_without_player_reports_depth_and_branch(game):
    state = game.get_state()

    assert state["depth"] == 1
    assert state["branch"] == 0
    assert state["region"] == "sewers"


def test_run_state_missing_new_attributes_get_defaults():
    rs = RunState()
    rs.lab_room_count = 3
    for attr in ("rose_petals_eligible", "rose_dropped_petals"):
        del rs.__dict__[attr]

    loaded = pickle.loads(pickle.dumps(rs))

    assert loaded.rose_petals_eligible is False
    assert loaded.rose_dropped_petals == 0
    assert loaded.lab_room_count == 3


def test_run_state_present_attributes_keep_their_values():
    rs = RunState()
    rs.rose_dropped_petals = 2

    loaded = pickle.loads(pickle.dumps(rs))

    assert loaded.rose_dropped_petals == 2


def test_weapon_missing_enchant_hardened_defaults_to_false():
    w = KindOfWeapon(id="w1", level=3, enchantment="blazing")
    del w.__dict__["enchant_hardened"]

    loaded = pickle.loads(pickle.dumps(w))

    assert loaded.enchant_hardened is False
    assert loaded.level == 3
    assert loaded.enchantment == "blazing"
    assert loaded.id == "w1"


def test_weapon_present_enchant_hardened_is_preserved():
    w = KindOfWeapon(id="w1", enchant_hardened=True)

    assert pickle.loads(pickle.dumps(w)).enchant_hardened is True


def test_room_snapshot_without_blacksmith_quest_still_loads(game):
    del game.run_state.__dict__["blacksmith_quest"]

    payload = serialize_room_snapshot(game, {}, [])
    loaded, _sessions, _corpses = deserialize_room_snapshot(payload)

    quest = loaded.run_state.blacksmith_quest
    assert isinstance(quest, BlacksmithQuestState)
    quest.favor += 100
    assert quest.favor == 100

