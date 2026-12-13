import pickle

from app.api.room_snapshot import deserialize_room_snapshot, serialize_room_snapshot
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
