import asyncio

from fastapi import WebSocketDisconnect

from app.api.connection_manager import ConnectionManager, RoomMeta, manager
from app.api.routes import CreateRoomRequest, create_room
from app.main import game_websocket


class DummyWebSocket:
    def __init__(self):
        self.accepted = False
        self.closed = None
        self.messages = []
        self.headers = {"origin": "http://localhost:3000"}

    async def accept(self):
        self.accepted = True

    async def close(self, code=1000, reason=""):
        self.closed = (code, reason)

    async def send_json(self, payload):
        self.messages.append(payload)

    async def receive_json(self):
        raise WebSocketDisconnect()

    async def receive_text(self):
        raise WebSocketDisconnect()


def _cleanup_global_room(room_id: str) -> None:
    manager.active_connections.pop(room_id, None)
    manager.game_instances.pop(room_id, None)
    manager.last_sent_floor.pop(room_id, None)
    manager.last_sent_items.pop(room_id, None)
    manager.last_sent_traps.pop(room_id, None)
    manager.last_sent_plants.pop(room_id, None)
    manager.last_sent_player.pop(room_id, None)
    manager.last_sent_visible.pop(room_id, None)
    manager.last_sent_mapped.pop(room_id, None)
    manager.last_sent_amulet.pop(room_id, None)
    manager.sessions.pop(room_id, None)
    manager.disconnect_deadline.pop(room_id, None)
    manager.retained_corpses.pop(room_id, None)
    manager.rooms.pop(room_id, None)


def test_create_room_with_password():
    res = asyncio.run(create_room(CreateRoomRequest(name="pw-room", password="secret")))
    try:
        room = manager.rooms[res["room_id"]]
        assert room.has_password is True
        assert room.check_password("secret") is True
        assert room.check_password("wrong") is False
    finally:
        manager.rooms.pop(res["room_id"], None)


def test_create_room_preserves_non_whitespace_password_verbatim():
    res = asyncio.run(create_room(CreateRoomRequest(name="pw-spaced", password=" secret ")))
    try:
        room = manager.rooms[res["room_id"]]
        assert room.has_password is True
        assert room.check_password(" secret ") is True
        assert room.check_password("secret") is False
    finally:
        manager.rooms.pop(res["room_id"], None)


def test_create_room_with_none_password():
    res = asyncio.run(create_room(CreateRoomRequest(name="pw-none", password=None)))
    try:
        room = manager.rooms[res["room_id"]]
        assert room.has_password is False
    finally:
        manager.rooms.pop(res["room_id"], None)


def test_create_room_with_empty_password():
    res = asyncio.run(create_room(CreateRoomRequest(name="pw-empty", password="")))
    try:
        room = manager.rooms[res["room_id"]]
        assert room.has_password is False
    finally:
        manager.rooms.pop(res["room_id"], None)


def test_create_room_with_whitespace_only_password():
    res = asyncio.run(create_room(CreateRoomRequest(name="pw-spaces", password="   ")))
    try:
        room = manager.rooms[res["room_id"]]
        assert room.has_password is False
    finally:
        manager.rooms.pop(res["room_id"], None)


def test_check_room_join_no_password_allows_empty_or_arbitrary():
    cm = ConnectionManager()
    cm.rooms["open"] = RoomMeta("open", "Open")
    assert cm.check_room_join("open", "s1", "") is None
    assert cm.check_room_join("open", "s2", "anything") is None


def test_check_room_join_with_password_allows_exact():
    cm = ConnectionManager()
    cm.rooms["locked"] = RoomMeta("locked", "Locked", password="Secret123")
    assert cm.check_room_join("locked", "s1", "Secret123") is None


def test_check_room_join_with_password_rejects_wrong_empty_and_wrong_case():
    cm = ConnectionManager()
    cm.rooms["locked"] = RoomMeta("locked", "Locked", password="Secret123")
    assert cm.check_room_join("locked", "s1", "wrong") == "wrong password"
    assert cm.check_room_join("locked", "s2", "") == "wrong password"
    assert cm.check_room_join("locked", "s3", "secret123") == "wrong password"


def test_check_room_join_reconnect_bypasses_password():
    async def scenario():
        cm = ConnectionManager()
        game_id = "locked-reconnect"
        session_id = "sess-1"
        cm.rooms[game_id] = RoomMeta(game_id, "Locked", password="secret")

        ws = DummyWebSocket()
        player_id, _ = await cm.connect(game_id, ws, session_id)
        cm.game_instances[game_id].add_player(player_id, "Hero")
        cm.disconnect(game_id, ws)

        assert cm.check_room_join(game_id, session_id, "") is None

    asyncio.run(scenario())


def test_check_room_join_room_full():
    async def scenario():
        cm = ConnectionManager()
        game_id = "capped"
        cm.rooms[game_id] = RoomMeta(game_id, "Capped", max_players=1)

        ws = DummyWebSocket()
        player_id, _ = await cm.connect(game_id, ws, "sess-1")
        cm.game_instances[game_id].add_player(player_id, "Hero")

        assert cm.check_room_join(game_id, "sess-2", "") == "room full"

    asyncio.run(scenario())


def test_check_room_join_dungeon_faction_disabled():
    cm = ConnectionManager()
    cm.rooms["no-dungeon"] = RoomMeta("no-dungeon", "No Dungeon", is_public=False, allow_dungeon_faction=False)
    assert cm.check_room_join("no-dungeon", "s1", "", faction="dungeon") == "dungeon faction disabled"


def test_check_room_join_unknown_room_rejected():
    cm = ConnectionManager()
    assert cm.check_room_join("unregistered-legacy-room", "s1", "") == "room not found"


def test_check_room_join_public_room_allowed():
    cm = ConnectionManager()
    assert cm.check_room_join("public", "s1", "") is None


def test_game_websocket_unknown_room_closes_4002_without_creating_game():
    async def scenario():
        ws = DummyWebSocket()
        await game_websocket(ws, "does-not-exist", name="Tester", session="sess-1")
        assert ws.accepted is True
        assert ws.closed == (4002, "room not found")
        assert ws.messages == []
        assert "does-not-exist" not in manager.game_instances

    asyncio.run(scenario())


def test_game_websocket_wrong_password_closes_4001_without_creating_game():
    async def scenario():
        res = await create_room(CreateRoomRequest(name="ws-wrong-pw", password="secret"))
        room_id = res["room_id"]
        try:
            ws = DummyWebSocket()
            await game_websocket(ws, room_id, room_password="wrong", name="Tester", session="sess-1")
            assert ws.accepted is True
            assert ws.closed == (4001, "wrong password")
            assert ws.messages == []
            assert room_id not in manager.game_instances
        finally:
            _cleanup_global_room(room_id)

    asyncio.run(scenario())


def test_game_websocket_empty_password_closes_4001_without_creating_game():
    async def scenario():
        res = await create_room(CreateRoomRequest(name="ws-empty-pw", password="secret"))
        room_id = res["room_id"]
        try:
            ws = DummyWebSocket()
            await game_websocket(ws, room_id, room_password="", name="Tester", session="sess-1")
            assert ws.accepted is True
            assert ws.closed == (4001, "wrong password")
            assert ws.messages == []
            assert room_id not in manager.game_instances
        finally:
            _cleanup_global_room(room_id)

    asyncio.run(scenario())


def test_game_websocket_correct_password_connects_and_sends_init():
    async def scenario():
        res = await create_room(CreateRoomRequest(name="ws-good-pw", password="secret"))
        room_id = res["room_id"]
        try:
            ws = DummyWebSocket()
            await game_websocket(ws, room_id, room_password="secret", name="Tester", session="sess-1")
            assert ws.accepted is True
            assert ws.closed is None
            assert room_id in manager.game_instances
            game = manager.game_instances[room_id]
            assert len(game.players) == 1
            assert len(ws.messages) == 1
            assert ws.messages[0]["type"] == "INIT"
            assert ws.messages[0]["player_id"] in game.players
        finally:
            _cleanup_global_room(room_id)

    asyncio.run(scenario())


def test_game_websocket_no_password_room_connects_and_sends_init():
    async def scenario():
        res = await create_room(CreateRoomRequest(name="ws-open-room"))
        room_id = res["room_id"]
        try:
            ws = DummyWebSocket()
            await game_websocket(ws, room_id, name="OpenTester", session="sess-1")
            assert ws.accepted is True
            assert ws.closed is None
            assert room_id in manager.game_instances
            game = manager.game_instances[room_id]
            assert len(game.players) == 1
            assert len(ws.messages) == 1
            assert ws.messages[0]["type"] == "INIT"
            assert ws.messages[0]["player_id"] in game.players
        finally:
            _cleanup_global_room(room_id)

    asyncio.run(scenario())
