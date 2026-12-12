import asyncio

import pytest
from pydantic import ValidationError

from app.api.connection_manager import ConnectionManager, RoomMeta, manager
from app.api.routes import CreateRoomRequest, create_room
from app.engine.entities.player import Difficulty
from app.engine.game.constants import PUBLIC_ROOM_ID


def test_private_room_settings_applied_to_fresh_game():
    mgr = ConnectionManager()
    mgr.rooms["priv"] = RoomMeta("priv", "Priv", difficulty="hard", challenges="stronger_bosses")
    mgr._start_fresh_game("priv", None)
    game = mgr.game_instances["priv"]
    assert game.difficulty == Difficulty.HARD
    assert game.challenges == {"stronger_bosses"}


def test_public_room_stays_normal_without_challenges():
    mgr = ConnectionManager()
    mgr._start_fresh_game(PUBLIC_ROOM_ID, None)
    game = mgr.game_instances[PUBLIC_ROOM_ID]
    assert game.difficulty == Difficulty.NORMAL
    assert not game.challenges


def test_create_room_stores_difficulty_and_challenges():
    res = asyncio.run(create_room(CreateRoomRequest(name="settings-room", difficulty="easy", stronger_bosses=True)))
    try:
        room = manager.rooms[res["room_id"]]
        assert room.difficulty == "easy"
        assert room.challenges == "stronger_bosses"
    finally:
        manager.rooms.pop(res["room_id"], None)


def test_create_room_defaults():
    res = asyncio.run(create_room(CreateRoomRequest(name="settings-default")))
    try:
        room = manager.rooms[res["room_id"]]
        assert room.difficulty == "normal"
        assert room.challenges == ""
    finally:
        manager.rooms.pop(res["room_id"], None)


def test_create_room_rejects_invalid_difficulty():
    with pytest.raises(ValidationError):
        CreateRoomRequest(name="bad", difficulty="nightmare")


def test_request_difficulty_change_ignored_in_public_applied_in_private():
    mgr = ConnectionManager()
    mgr.rooms["priv"] = RoomMeta("priv", "Priv")
    mgr._start_fresh_game(PUBLIC_ROOM_ID, None)
    mgr._start_fresh_game("priv", None)
    public = mgr.game_instances[PUBLIC_ROOM_ID]
    private = mgr.game_instances["priv"]
    public.request_difficulty_change("hard")
    private.request_difficulty_change("hard")
    assert public.difficulty == Difficulty.NORMAL
    assert private.difficulty == Difficulty.HARD
