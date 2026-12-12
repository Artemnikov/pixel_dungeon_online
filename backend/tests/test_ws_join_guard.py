import asyncio

import pytest
from fastapi import WebSocketDisconnect

from app.api.connection_manager import manager
from app.api.routes import CreateRoomRequest, create_room
from app.main import game_websocket

ALLOWED_ORIGIN = "http://localhost:3000"


class DummyWebSocket:
    def __init__(self, headers=None):
        self.headers = headers if headers is not None else {"origin": ALLOWED_ORIGIN}
        self.accepted = False
        self.closed = None
        self.messages = []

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


def _cleanup_room(room_id: str) -> None:
    manager.active_connections.pop(room_id, None)
    manager.game_instances.pop(room_id, None)
    manager.rooms.pop(room_id, None)
    for attr in ("last_sent_floor", "last_sent_items", "last_sent_traps", "last_sent_plants", "last_sent_player"):
        getattr(manager, attr).pop(room_id, None)


def _run_join(room_name, ws, **kwargs):
    async def scenario():
        res = await create_room(CreateRoomRequest(name=room_name))
        room_id = res["room_id"]
        try:
            await game_websocket(ws, room_id, **kwargs)
            game = manager.game_instances.get(room_id)
            return list(game.players.values()) if game else []
        finally:
            _cleanup_room(room_id)

    return asyncio.run(scenario())


def _assert_refused(ws, players):
    assert ws.accepted is True
    assert ws.closed == (4002, "connection refused")
    assert ws.messages == []
    assert players == []


def test_missing_origin_rejected():
    ws = DummyWebSocket(headers={})
    players = _run_join("guard-no-origin", ws, name="Tester", session="s1")
    _assert_refused(ws, players)


def test_foreign_origin_rejected():
    ws = DummyWebSocket(headers={"origin": "https://evil.example"})
    players = _run_join("guard-evil-origin", ws, name="Tester", session="s1")
    _assert_refused(ws, players)


def test_missing_session_rejected():
    ws = DummyWebSocket()
    players = _run_join("guard-no-session", ws, name="Tester")
    _assert_refused(ws, players)


def test_blank_session_rejected():
    ws = DummyWebSocket()
    players = _run_join("guard-blank-session", ws, name="Tester", session="   ")
    _assert_refused(ws, players)


@pytest.mark.parametrize("name", [None, "", "   "])
def test_blank_name_rejected(name):
    ws = DummyWebSocket()
    players = _run_join("guard-blank-name", ws, name=name, session="s1")
    _assert_refused(ws, players)


def test_allowed_origin_session_and_name_joins():
    ws = DummyWebSocket(headers={"origin": "https://spd.online/"})
    players = _run_join("guard-ok", ws, name="  Tester  ", session="s1")
    assert ws.closed is None
    assert len(players) == 1
    assert players[0].name == "Tester"
    assert players[0].is_admin is False


def test_admin_default_secret_does_not_grant_admin(monkeypatch):
    monkeypatch.delenv("ADMIN_SECRET", raising=False)
    ws = DummyWebSocket()
    players = _run_join("guard-admin-unset", ws, name="Tester", session="s1", admin_secret="admin")
    assert len(players) == 1
    assert players[0].is_admin is False
    assert players[0].name == "Tester"


def test_admin_empty_secret_does_not_grant_admin(monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET", "")
    ws = DummyWebSocket()
    players = _run_join("guard-admin-empty", ws, name="Tester", session="s1", admin_secret="")
    assert players[0].is_admin is False


def test_admin_correct_secret_grants_admin(monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET", "s3cret")
    ws = DummyWebSocket()
    players = _run_join("guard-admin-ok", ws, name="Tester", session="s1", admin_secret="s3cret")
    assert len(players) == 1
    assert players[0].is_admin is True
    assert players[0].name == "admin"


def test_admin_wrong_secret_does_not_grant_admin(monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET", "s3cret")
    ws = DummyWebSocket()
    players = _run_join("guard-admin-wrong", ws, name="Tester", session="s1", admin_secret="nope")
    assert players[0].is_admin is False
