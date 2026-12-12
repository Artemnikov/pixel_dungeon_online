import asyncio
from datetime import datetime, timedelta, timezone
import json
import time
from typing import Dict, List, Optional

from fastapi import WebSocketDisconnect
import pytest

from app.api.connection_manager import ConnectionManager, RoomMeta, RoomUnavailableError, manager
from app.api.leaderboard import format_utc_iso, parse_utc_iso
from app.api.room_snapshot import (
    deserialize_room_snapshot,
    extract_saved_heroes,
    room_max_depth,
    serialize_room_snapshot,
)
from app.api.room_store import (
    DisabledRoomStore,
    FirestoreRoomStore,
    InMemoryRoomStore,
    LocalFileRoomStore,
    SavedRoomMeta,
    create_room_store,
    flush_room_saves,
    set_room_store,
)
from app.api.routes import CreateRoomRequest, create_room
from app.engine.entities.buffs import add_buff
from app.engine.entities.items.bombs import Bomb
from app.engine.entities.player import CharacterClass
from app.engine.entities.subclasses import Subclass
from app.engine.dungeon.constants import TileType
from app.engine.game.blobs import seed_gas, tick_blob_areas
from app.engine.game.constants import (
    PUBLIC_ROOM_ID,
    ROOM_HIBERNATE_IDLE_SECONDS,
    SAVED_ROOM_MIN_DEPTH,
    SAVED_ROOM_TTL_SECONDS,
)
from app.engine.game.movement.controller import HeroAction
from app.engine.manager import GameInstance
from app.engine.turn.actions import TurnAction
from app.engine.turn.instance import TurnBasedGameInstance
from app.engine.turn.world import run_turn_upkeep
from app.main import app, game_websocket


class DummyWebSocket:
    def __init__(self, *, disconnect_on_recv: bool = True):
        self.accepted = False
        self.closed = None
        self.messages: List[dict] = []
        self.headers = {"origin": "http://localhost:3000"}
        self._disconnect_on_recv = disconnect_on_recv

    async def accept(self):
        self.accepted = True

    async def close(self, code=1000, reason=""):
        self.closed = (code, reason)

    async def send_json(self, payload):
        self.messages.append(payload)

    async def receive_text(self):
        if self._disconnect_on_recv:
            raise WebSocketDisconnect()
        await asyncio.sleep(10)
        return "{}"


def _asgi_request(method: str, path: str, body_obj: Optional[dict] = None):
    raw_req = json.dumps(body_obj).encode("utf-8") if body_obj is not None else b""

    async def _call():
        headers = [(b"content-type", b"application/json")] if body_obj is not None else []
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "headers": headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }
        status_code = None
        chunks: List[bytes] = []
        sent_req = False

        async def receive():
            nonlocal sent_req
            if not sent_req:
                sent_req = True
                return {"type": "http.request", "body": raw_req, "more_body": False}
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))

        await app(scope, receive, send)
        return status_code, json.loads(b"".join(chunks).decode("utf-8"))

    return asyncio.run(_call())


@pytest.fixture(autouse=True)
def isolated_room_store():
    store = InMemoryRoomStore()
    set_room_store(store)
    yield store
    asyncio.run(flush_room_saves())
    set_room_store(None)


def _cleanup_global_room(room_id: str) -> None:
    manager._drop_room_memory(room_id)
    manager._room_locks.pop(room_id, None)
    manager.rooms.pop(room_id, None)


# --- Snapshot round-trip (realtime + RNG parity, turn-based + identity) ------


def test_snapshot_roundtrip_realtime_and_rng_parity():
    game = GameInstance("snap-rt", seed="TESTSEED42")
    p1 = game.add_player("p1", "Alice", CharacterClass.WARRIOR)
    p1.gold = 345
    p1.level = 4
    p1.subclass_info.subclass = Subclass.BERSERKER
    p1.action_until = time.time() + 10.0
    game.next_floor("p1")
    assert game.max_depth_reached == 2
    assert p1.floor_id == 2
    p1.movement.set_hero_action(HeroAction(kind="MOVE", x=2, y=2, floor_id=2))
    p1.movement.enqueue_step(5, 1, 0)
    game.events.append({"type": "MESSAGE", "data": {"text": "live"}})
    pre_events_len = len(game.events)
    game.floors[2].pending_unlocks[(1, 1)] = {"ready_at": time.monotonic() + 5.0}

    payload = serialize_room_snapshot(game, {"sess-1": "p1"}, ["corpse-1"])

    # Live game and controller must never be mutated by snapshot serialization.
    assert len(game.events) == pre_events_len
    assert p1.movement.has_queued_step()
    assert (1, 1) in game.floors[2].pending_unlocks

    # Generate floor 3 on live game BEFORE deserialization for RNG parity comparison.
    expected_floor3_grid = [row[:] for row in game.generate_floor(3).grid]

    restored, sessions, retained = deserialize_room_snapshot(payload)
    assert sessions == {"sess-1": "p1"}
    assert retained == ["corpse-1"]
    assert restored._preserve_afk_players is True
    assert restored.events == []
    assert restored.max_depth_reached == 2

    rp1 = restored.players["p1"]
    assert rp1.gold == 345
    assert rp1.level == 4
    assert rp1.floor_id == 2
    assert rp1.is_afk is True
    assert rp1.action_until == 0.0
    assert rp1.movement.last_processed_seq == 0
    assert rp1.movement._cooldown_until == 0.0
    assert not rp1.movement.has_queued_step()
    assert not rp1.movement.has_hero_action()
    assert restored.floors[2].flags is not None
    assert restored.floors[2].pending_unlocks == {(1, 1): {"ready_at": 0.0}}

    # Next floor generation on restored game matches original seed/run_state exactly.
    restored_floor3_grid = restored.generate_floor(3).grid
    assert restored_floor3_grid == expected_floor3_grid

    heroes = extract_saved_heroes(restored)
    assert heroes == [
        {
            "player_id": "p1",
            "name": "Alice",
            "class_type": "warrior",
            "subclass": "berserker",
            "level": 4,
            "floor_id": 2,
            "faction": "player",
        }
    ]


def test_snapshot_roundtrip_turnbased_strips_lambda_and_preserves_identity():
    game = TurnBasedGameInstance("snap-tb", seed="TBSEED99")
    game.add_player("p1", "Bob", CharacterClass.MAGE)
    game.next_floor("p1")
    game.update_tick()

    actor = game._player_actors["p1"]
    unpicklable_action = TurnAction(cost=1.0, run=lambda g, p, m: None, label="TEST_LAMBDA")
    actor.pending_action = unpicklable_action
    game._turn_deadline = time.monotonic() + 30.0
    game._forced_wait_pending = True

    payload = serialize_room_snapshot(game, {"sess-tb": "p1"}, [])

    # Live actor's pending_action stays untouched.
    assert actor.pending_action is unpicklable_action

    restored, sessions, _ = deserialize_room_snapshot(payload)
    assert sessions == {"sess-tb": "p1"}
    assert restored._turn_deadline is None
    assert restored._forced_wait_pending is False
    assert restored._broadcast_dirty is True

    restored_actor = restored._player_actors["p1"]
    assert restored_actor.pending_action is None
    assert restored_actor.player is restored.players["p1"]

    restored.scheduler.now = 10.0
    restored_actor.scheduled_time = 2.0
    restored.on_player_reconnect("p1")
    assert restored_actor.scheduled_time == 10.0
    assert restored._broadcast_dirty is True


# --- Eligibility & AFK preservation ------------------------------------------


def test_save_eligibility_floor1_vs_floor2_and_public():
    cm = ConnectionManager()
    cm.rooms["priv"] = RoomMeta("priv", "Priv")
    cm._start_fresh_game("priv", "SEED1")
    game = cm.game_instances["priv"]
    p = game.add_player("p1", "Hero")

    assert room_max_depth(game) == 1
    assert cm.is_room_save_eligible(cm.rooms["priv"], game) is False

    # Public room on floor 2 is still NOT eligible.
    cm._start_fresh_game(PUBLIC_ROOM_ID, "SEED1")
    pub_game = cm.game_instances[PUBLIC_ROOM_ID]
    pub_game.add_player("pub1", "PubHero")
    pub_game.next_floor("pub1")
    assert room_max_depth(pub_game) >= SAVED_ROOM_MIN_DEPTH
    assert cm.is_room_save_eligible(cm.rooms[PUBLIC_ROOM_ID], pub_game) is False

    # Private room descending to floor 2 becomes eligible.
    game.next_floor("p1")
    assert game.max_depth_reached == 2
    assert cm.is_room_save_eligible(cm.rooms["priv"], game) is True

    # Chasm fall updates max_depth_reached too.
    game._perform_chasm_fall(p, 2, p.pos.x, p.pos.y)
    assert game.max_depth_reached == 3


def test_afk_preservation_in_tick_and_reaper():
    async def scenario():
        cm = ConnectionManager()
        room_id = "afk-safe"
        cm.rooms[room_id] = RoomMeta(room_id, "AFK Safe")

        ws1 = DummyWebSocket()
        ws2 = DummyWebSocket()
        p1_id, _ = await cm.connect(room_id, ws1, "sess-1")
        p2_id, _ = await cm.connect(room_id, ws2, "sess-2")
        game = cm.game_instances[room_id]
        p1 = game.add_player(p1_id, "Hero1")
        p2 = game.add_player(p2_id, "Hero2")
        game.next_floor(p1_id)
        game.next_floor(p2_id)

        # Apply burning + bleeding to p1 before disconnect.
        p1.hp = 15
        add_buff(p1.buffs, "burning", duration=8.0, level=1)
        add_buff(p1.buffs, "bleeding", duration=10.0, level=5)

        cm.disconnect(room_id, ws1)
        assert p1.is_afk is True
        assert game._preserve_afk_players is True
        assert p1_id not in cm.disconnect_deadline.get(room_id, {})

        # Reaper must not kill preserved AFK hero even if a stale deadline existed.
        cm.disconnect_deadline.setdefault(room_id, {})[p1_id] = 0.0
        cm.reap_expired_players(room_id)
        assert p1.is_alive is True
        assert p1_id not in cm.disconnect_deadline[room_id]

        # Run many real-time ticks while p2 is still online; p1 must stay unharmed.
        for _ in range(120):
            game.update_tick()
        assert p1.is_alive is True
        assert p1.hp == 15
        assert p2.is_alive is True

    asyncio.run(scenario())


# --- Pause, hibernate, hydrate, password & concurrent join race --------------


def test_pause_hibernate_hydrate_and_password_bypass(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "hib-room"
        cm.rooms[room_id] = RoomMeta(room_id, "Hibernate Room", password="secret")

        ws1 = DummyWebSocket()
        p1_id, _ = await cm.connect(room_id, ws1, "sess-owner")
        game = cm.game_instances[room_id]
        p1 = game.add_player(p1_id, "Owner")
        p1.gold = 777
        game.next_floor(p1_id)

        cm.disconnect(room_id, ws1)
        await flush_room_saves()
        assert cm.rooms[room_id].is_saved is True
        assert cm.rooms[room_id].idle_since is not None

        # While empty and eligible, broadcast_state pauses (does not tick).
        tick_calls = 0
        orig_tick = game.update_tick

        def _counting_tick():
            nonlocal tick_calls
            tick_calls += 1
            orig_tick()

        game.update_tick = _counting_tick
        await cm.broadcast_state(room_id)
        assert tick_calls == 0
        game.update_tick = orig_tick

        # cleanup_if_empty must NOT tear down a save-eligible room.
        cm.cleanup_if_empty(room_id)
        assert room_id in cm.game_instances

        # Advance idle_since past hibernate threshold and hibernate asynchronously.
        cm.rooms[room_id].idle_since = time.monotonic() - (ROOM_HIBERNATE_IDLE_SECONDS + 5.0)
        scheduled = cm.maybe_hibernate_room(room_id)
        assert scheduled is True
        await flush_room_saves()
        assert room_id not in cm.game_instances
        assert room_id in cm.rooms
        assert cm.rooms[room_id].is_saved is True

        # cleanup_if_empty on a hibernated saved room must NOT delete it.
        cm.cleanup_if_empty(room_id)
        assert room_id in cm.rooms

        # Returning session bypasses password while hibernated; stranger needs password.
        assert cm.check_room_join(room_id, "sess-owner", "") is None
        assert cm.check_room_join(room_id, "sess-stranger", "wrong") == "wrong password"
        assert cm.check_room_join(room_id, "sess-stranger", "secret") is None

        # Simulate server restart into a fresh ConnectionManager.
        cm2 = ConnectionManager()
        loaded_count = await cm2.load_saved_rooms()
        assert loaded_count == 1
        assert room_id in cm2.rooms
        assert room_id not in cm2.game_instances
        assert cm2.check_room_join(room_id, "sess-owner", "") is None
        assert cm2.check_room_join(room_id, "sess-stranger", "wrong") == "wrong password"

        # Concurrent hydration race: load_snapshot must be invoked only once.
        load_calls = 0
        orig_load = isolated_room_store.load_snapshot

        async def _slow_load(*args, **kwargs):
            nonlocal load_calls
            load_calls += 1
            await asyncio.sleep(0.05)
            return await orig_load(*args, **kwargs)

        isolated_room_store.load_snapshot = _slow_load
        r1, r2 = await asyncio.gather(
            cm2.ensure_room_loaded(room_id),
            cm2.ensure_room_loaded(room_id),
        )
        assert r1 is True and r2 is True
        assert load_calls == 1
        assert room_id in cm2.game_instances

        # Reconnecting owner rebinds to the saved hero with gold and floor intact.
        ws2 = DummyWebSocket()
        rejoined_id, is_new = await cm2.connect(room_id, ws2, "sess-owner")
        assert is_new is False
        assert rejoined_id == p1_id
        restored_p = cm2.game_instances[room_id].players[p1_id]
        assert restored_p.gold == 777
        assert restored_p.floor_id == 2
        assert restored_p.is_afk is False

    asyncio.run(scenario())


# --- Hero reclaim (claim_player_id) & POST /api/rooms/{room_id}/saved-heroes -


def test_claim_player_id_and_saved_heroes_endpoint():
    async def setup_saved_room():
        res = await create_room(CreateRoomRequest(name="reclaim-room", password="pw"))
        room_id = res["room_id"]
        ws1 = DummyWebSocket()
        ws2 = DummyWebSocket()
        p1_id, _ = await manager.connect(room_id, ws1, "sess-1")
        p2_id, _ = await manager.connect(room_id, ws2, "sess-2")
        game = manager.game_instances[room_id]
        p1 = game.add_player(p1_id, "OfflineHero", CharacterClass.ROGUE)
        game.add_player(p2_id, "OnlineHero", CharacterClass.WARRIOR)
        p1.gold = 999
        game.next_floor(p1_id)
        game.next_floor(p2_id)

        # Disconnect p1 (offline), keep p2 online.
        manager.disconnect(room_id, ws1)
        await manager.save_room_now(room_id)
        return room_id, p1_id, p2_id, ws2

    room_id, p1_id, p2_id, ws2 = asyncio.run(setup_saved_room())
    try:
        # 404 for unknown room.
        status, data = _asgi_request("POST", "/api/rooms/no-such-room/saved-heroes", {})
        assert status == 404
        assert data["detail"] == "room not found"

        # 403 for wrong password.
        status, data = _asgi_request("POST", f"/api/rooms/{room_id}/saved-heroes", {"password": "bad"})
        assert status == 403
        assert data["detail"] == "wrong password"

        # 200 with correct password returns all living heroes with accurate online/is_mine/faction.
        status, data = _asgi_request("POST", f"/api/rooms/{room_id}/saved-heroes", {"password": "pw"})
        assert status == 200
        assert data["room_id"] == room_id
        by_id = {h["player_id"]: h for h in data["heroes"]}
        assert set(by_id.keys()) == {p1_id, p2_id}
        assert by_id[p1_id]["name"] == "OfflineHero"
        assert by_id[p1_id]["class_type"] == "rogue"
        assert by_id[p1_id]["faction"] == "player"
        assert by_id[p1_id]["online"] is False
        assert by_id[p1_id]["is_mine"] is False
        assert by_id[p2_id]["online"] is True
        assert by_id[p2_id]["is_mine"] is False

        # 200 with returning session_id (no password) bypasses password and marks is_mine.
        status, data = _asgi_request(
            "POST", f"/api/rooms/{room_id}/saved-heroes", {"session_id": "sess-1"}
        )
        assert status == 200
        by_id = {h["player_id"]: h for h in data["heroes"]}
        assert set(by_id.keys()) == {p1_id, p2_id}
        assert by_id[p1_id]["is_mine"] is True
        assert by_id[p1_id]["online"] is False
        assert by_id[p2_id]["is_mine"] is False
        assert by_id[p2_id]["online"] is True

        # 403 when an explicit wrong password is supplied even if session_id is known.
        status, data = _asgi_request(
            "POST",
            f"/api/rooms/{room_id}/saved-heroes",
            {"password": "wrong", "session_id": "sess-1"},
        )
        assert status == 403
        assert data["detail"] == "wrong password"

        # GET /api/rooms exposes additive persistence metadata.
        status, rooms_data = _asgi_request("GET", "/api/rooms")
        assert status == 200
        entry = next(g for g in rooms_data["groups"] if g["room_id"] == room_id)
        assert entry["is_saved"] is True
        assert entry["max_depth"] == 2
        assert entry["saved_hero_count"] == 2
        assert entry["expires_at"] is not None

        # Guard: cannot claim an ONLINE hero (p2) — spawns fresh hero instead.
        async def test_claims():
            ws_steal = DummyWebSocket()
            pid_steal, is_new_steal = await manager.connect(
                room_id, ws_steal, "sess-new-1", claim_player_id=p2_id
            )
            assert is_new_steal is True
            assert pid_steal != p2_id
            manager.disconnect(room_id, ws_steal)

            # Reclaim offline living hero p1 from a brand-new session.
            ws_claim = DummyWebSocket()
            claimed_id, is_new_claim = await manager.connect(
                room_id, ws_claim, "sess-device-2", claim_player_id=p1_id
            )
            assert is_new_claim is False
            assert claimed_id == p1_id
            assert manager.game_instances[room_id].players[p1_id].gold == 999
            assert manager.game_instances[room_id].players[p1_id].is_afk is False
            # Old session key evicted; new session key bound.
            assert "sess-1" not in manager.sessions[room_id]
            assert manager.sessions[room_id]["sess-device-2"] == p1_id

            # Guard: cannot claim a DEAD hero.
            game = manager.game_instances[room_id]
            dead_p = game.add_player("dead-1", "Corpse")
            dead_p.is_alive = False
            ws_dead = DummyWebSocket()
            pid_dead, is_new_dead = await manager.connect(
                room_id, ws_dead, "sess-new-2", claim_player_id="dead-1"
            )
            assert is_new_dead is True
            assert pid_dead != "dead-1"

        asyncio.run(test_claims())
    finally:
        _cleanup_global_room(room_id)


def test_websocket_corrupt_snapshot_closes_4002(isolated_room_store):
    async def scenario():
        room_id = "corrupt-room"
        now = datetime.now(timezone.utc).replace(microsecond=0)
        meta = SavedRoomMeta(
            room_id=room_id,
            name="Corrupt",
            max_depth=2,
            created_at=format_utc_iso(now),
            last_played_at=format_utc_iso(now),
            expires_at=format_utc_iso(now + timedelta(days=14)),
            snapshot_id="s1",
            chunk_count=1,
            payload_bytes=10,
        )
        await isolated_room_store.save_room(meta, b"not-valid-zlib-data")
        await manager.load_saved_rooms()
        assert room_id in manager.rooms

        ws = DummyWebSocket()
        await game_websocket(ws, room_id, name="Tester", session="sess-1")
        assert ws.accepted is True
        assert ws.closed == (4002, "room not found")
        assert room_id not in manager.rooms
        assert room_id not in manager.game_instances

    try:
        asyncio.run(scenario())
    finally:
        _cleanup_global_room("corrupt-room")


# --- Victory & all-dead deletion ---------------------------------------------


def test_all_dead_deletes_saved_room(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "wipe-room"
        cm.rooms[room_id] = RoomMeta(room_id, "Wipe Room")
        ws = DummyWebSocket()
        pid, _ = await cm.connect(room_id, ws, "s1")
        game = cm.game_instances[room_id]
        p = game.add_player(pid, "Doomed")
        game.next_floor(pid)
        assert await cm.save_room_now(room_id) is True
        assert len(await isolated_room_store.list_rooms()) == 1

        # Hero dies, disconnects, grace expires -> room deleted from memory and store.
        p.is_alive = False
        p.death_processed = True
        cm.disconnect(room_id, ws)
        cm.disconnect_deadline[room_id][pid] = 0.0
        cm.reap_expired_players(room_id)
        cm.cleanup_if_empty(room_id)
        await flush_room_saves()

        assert room_id not in cm.game_instances
        assert room_id not in cm.rooms
        assert await isolated_room_store.list_rooms() == []

    asyncio.run(scenario())


def test_victory_deletes_saved_room(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "win-room"
        cm.rooms[room_id] = RoomMeta(room_id, "Win Room")
        ws = DummyWebSocket()
        pid, _ = await cm.connect(room_id, ws, "s1")
        game = cm.game_instances[room_id]
        p = game.add_player(pid, "Champion")
        game.next_floor(pid)
        assert await cm.save_room_now(room_id) is True
        assert len(await isolated_room_store.list_rooms()) == 1

        game.end_run_victory(p, "won")
        cm.disconnect(room_id, ws)
        cm.cleanup_if_empty(room_id)
        await flush_room_saves()

        assert room_id not in cm.game_instances
        assert room_id not in cm.rooms
        assert await isolated_room_store.list_rooms() == []

    asyncio.run(scenario())


# --- 14-day TTL expiry -------------------------------------------------------


def test_ttl_expiry_on_join_sweep_and_startup(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "old-room"
        cm.rooms[room_id] = RoomMeta(room_id, "Old Room")
        ws = DummyWebSocket()
        pid, _ = await cm.connect(room_id, ws, "s1")
        game = cm.game_instances[room_id]
        game.add_player(pid, "OldHero")
        game.next_floor(pid)
        cm.disconnect(room_id, ws)
        assert await cm.save_room_now(room_id) is True

        # Check expires_at is ~14 days ahead of last_played_at.
        room = cm.rooms[room_id]
        delta = parse_utc_iso(room.expires_at) - parse_utc_iso(room.last_played_at)
        assert int(delta.total_seconds()) == SAVED_ROOM_TTL_SECONDS

        # Force expiry into the past -> check_room_join rejects & cleans up.
        past = format_utc_iso(datetime.now(timezone.utc) - timedelta(seconds=10))
        room.expires_at = past
        assert cm.check_room_join(room_id, "s1", "") == "room not found"
        await flush_room_saves()
        assert room_id not in cm.rooms
        assert await isolated_room_store.list_rooms() == []

        # Expired room stored in backend is skipped & deleted on startup load_saved_rooms.
        expired_meta = SavedRoomMeta(
            room_id="stale-startup",
            name="Stale",
            max_depth=3,
            created_at=past,
            last_played_at=past,
            expires_at=past,
            snapshot_id="s1",
            chunk_count=1,
            payload_bytes=5,
        )
        await isolated_room_store.save_room(expired_meta, b"12345")
        cm2 = ConnectionManager()
        assert await cm2.load_saved_rooms() == 0
        assert "stale-startup" not in cm2.rooms
        assert await isolated_room_store.list_rooms() == []

    asyncio.run(scenario())


# --- Store backends (auto selection, LocalFileRoomStore, FirestoreRoomStore) -


def test_room_store_backend_selection(monkeypatch):
    monkeypatch.delenv("ROOM_STORE_BACKEND", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test")
    assert isinstance(create_room_store(), InMemoryRoomStore)

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert isinstance(create_room_store(), LocalFileRoomStore)

    monkeypatch.setenv("K_SERVICE", "opd-backend")
    assert isinstance(create_room_store(), FirestoreRoomStore)

    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "localhost:8080")
    assert isinstance(create_room_store(), FirestoreRoomStore)

    monkeypatch.setenv("ROOM_STORE_BACKEND", "disabled")
    assert isinstance(create_room_store(), DisabledRoomStore)
    monkeypatch.setenv("ROOM_STORE_BACKEND", "memory")
    assert isinstance(create_room_store(), InMemoryRoomStore)
    monkeypatch.setenv("ROOM_STORE_BACKEND", "file")
    assert isinstance(create_room_store(), LocalFileRoomStore)
    monkeypatch.setenv("ROOM_STORE_BACKEND", "firestore")
    assert isinstance(create_room_store(), FirestoreRoomStore)


def test_local_file_room_store_atomic_roundtrip(tmp_path):
    async def scenario():
        store = LocalFileRoomStore(tmp_path)
        now = format_utc_iso(datetime.now(timezone.utc).replace(microsecond=0))
        meta = SavedRoomMeta(
            room_id="file-room",
            name="File Room",
            max_depth=4,
            created_at=now,
            last_played_at=now,
            expires_at=now,
            snapshot_id="snap1",
            chunk_count=1,
            payload_bytes=12,
        )
        payload = b"hello-world!"
        await store.save_room(meta, payload)

        # No temp files left behind.
        files = sorted(p.name for p in tmp_path.iterdir())
        assert files == ["file-room.meta.json", "file-room.snap.zlib"]

        # Read back from a fresh store instance.
        store2 = LocalFileRoomStore(tmp_path)
        listed = await store2.list_rooms()
        assert len(listed) == 1
        assert listed[0].room_id == "file-room"
        assert listed[0].max_depth == 4
        assert await store2.load_snapshot("file-room") == payload

        await store2.delete_room("file-room")
        assert await store2.list_rooms() == []
        assert await store2.load_snapshot("file-room") is None

    asyncio.run(scenario())


# --- Mocked Firestore AsyncClient for FirestoreRoomStore ---------------------


class _FakeDocSnapshot:
    def __init__(self, doc_id: str, data: Optional[dict]):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _FakeSubCollection:
    def __init__(self, log: List[str], prefix: str):
        self._docs: Dict[str, dict] = {}
        self._log = log
        self._prefix = prefix
        self.select_calls: List[List[str]] = []

    def document(self, doc_id: str) -> "_FakeDocRef":
        return _FakeDocRef(self, doc_id)

    def select(self, fields: List[str]) -> "_FakeSubCollection":
        self.select_calls.append(list(fields))
        return self

    def stream(self):
        items = list(self._docs.items())

        async def _gen():
            for doc_id, data in items:
                yield _FakeDocSnapshot(doc_id, data)

        return _gen()


class _FakeDocRef:
    def __init__(self, parent: "_FakeSubCollection", doc_id: str):
        self._parent = parent
        self._doc_id = doc_id
        self._subcollections: Dict[str, _FakeSubCollection] = {}

    def collection(self, name: str) -> _FakeSubCollection:
        key = f"{self._parent._prefix}/{self._doc_id}/{name}"
        if name not in self._subcollections:
            self._subcollections[name] = _FakeSubCollection(self._parent._log, key)
        return self._subcollections[name]

    async def set(self, data: dict):
        self._parent._log.append(f"set:{self._parent._prefix}/{self._doc_id}")
        self._parent._docs[self._doc_id] = dict(data)

    async def get(self) -> _FakeDocSnapshot:
        return _FakeDocSnapshot(self._doc_id, self._parent._docs.get(self._doc_id))

    async def delete(self):
        self._parent._log.append(f"del:{self._parent._prefix}/{self._doc_id}")
        self._parent._docs.pop(self._doc_id, None)


class _FakeFirestoreClient:
    def __init__(self):
        self.log: List[str] = []
        self._collections: Dict[str, _FakeSubCollection] = {}
        self._doc_refs: Dict[tuple, _FakeDocRef] = {}

    def collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = _FakeSubCollection(self.log, name)
        col = self._collections[name]
        orig_doc = col.document

        def _memo_doc(doc_id: str) -> _FakeDocRef:
            key = (name, doc_id)
            if key not in self._doc_refs:
                self._doc_refs[key] = orig_doc(doc_id)
            return self._doc_refs[key]

        col.document = _memo_doc
        return col


def test_firestore_room_store_chunking_ordering_and_cleanup():
    async def scenario():
        client = _FakeFirestoreClient()
        store = FirestoreRoomStore(client=client, chunk_size=64)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        expires = now + timedelta(days=14)

        payload1 = bytes(range(200))
        meta1 = SavedRoomMeta(
            room_id="fs-room",
            name="FS Room",
            max_depth=3,
            created_at=format_utc_iso(now),
            last_played_at=format_utc_iso(now),
            expires_at=format_utc_iso(expires),
            snapshot_id="snapA",
        )
        await store.save_room(meta1, payload1)

        # Chunks must be written BEFORE the metadata document.
        meta_idx = client.log.index("set:saved_rooms/fs-room")
        chunk_indices = [
            client.log.index(f"set:saved_rooms/fs-room/chunks/snapA_{i}")
            for i in range(4)
        ]
        assert all(ci < meta_idx for ci in chunk_indices)

        # Timestamps stored as UTC datetimes in Firestore.
        stored_meta = client._collections["saved_rooms"]._docs["fs-room"]
        assert isinstance(stored_meta["created_at"], datetime)
        assert isinstance(stored_meta["expires_at"], datetime)
        assert stored_meta["chunk_count"] == 4
        assert stored_meta["payload_bytes"] == 200

        # list_rooms converts datetimes back to ISO strings.
        listed = await store.list_rooms()
        assert len(listed) == 1
        assert listed[0].room_id == "fs-room"
        assert listed[0].created_at.endswith("Z")
        assert listed[0].chunk_count == 4

        # load_snapshot reassembles exact payload (both via metadata lookup and explicit args).
        assert await store.load_snapshot("fs-room") == payload1
        assert await store.load_snapshot("fs-room", snapshot_id="snapA", chunk_count=4) == payload1

        # Second save with new snapshot_id writes new chunks and deletes old snapA_* chunks.
        payload2 = b"B" * 100
        meta2 = meta1.model_copy(update={"snapshot_id": "snapB", "max_depth": 4})
        await store.save_room(meta2, payload2)

        chunks_col = client.collection("saved_rooms").document("fs-room").collection("chunks")
        assert sorted(chunks_col._docs.keys()) == ["snapB_0", "snapB_1"]
        assert await store.load_snapshot("fs-room") == payload2

        # Missing chunk returns None cleanly.
        chunks_col._docs.pop("snapB_1")
        assert await store.load_snapshot("fs-room") is None

        # delete_room removes all remaining chunks AND metadata doc using select([]).
        await store.delete_room("fs-room")
        assert chunks_col._docs == {}
        assert await store.list_rooms() == []
        assert chunks_col.select_calls == [[], [], []]

    asyncio.run(scenario())


# --- Regression tests for code-review findings -------------------------------


def test_claim_player_id_blocked_in_public_and_floor1_rooms():
    async def scenario():
        cm = ConnectionManager()

        # Public room (even on floor 2): claim_player_id must be ignored.
        ws_pub1 = DummyWebSocket()
        pub_pid, _ = await cm.connect(PUBLIC_ROOM_ID, ws_pub1, "pub-sess-1")
        pub_game = cm.game_instances[PUBLIC_ROOM_ID]
        pub_game.add_player(pub_pid, "PubHero")
        pub_game.next_floor(pub_pid)
        cm.disconnect(PUBLIC_ROOM_ID, ws_pub1)

        ws_pub2 = DummyWebSocket()
        new_pub_pid, is_new_pub = await cm.connect(
            PUBLIC_ROOM_ID, ws_pub2, "pub-sess-2", claim_player_id=pub_pid
        )
        assert is_new_pub is True
        assert new_pub_pid != pub_pid

        # Unsaved private floor-1 room: claim_player_id must be ignored.
        cm.rooms["f1-priv"] = RoomMeta("f1-priv", "Floor1 Private")
        ws_f1_1 = DummyWebSocket()
        f1_pid, _ = await cm.connect("f1-priv", ws_f1_1, "f1-sess-1")
        cm.game_instances["f1-priv"].add_player(f1_pid, "Floor1Hero")
        cm.disconnect("f1-priv", ws_f1_1)

        ws_f1_2 = DummyWebSocket()
        new_f1_pid, is_new_f1 = await cm.connect(
            "f1-priv", ws_f1_2, "f1-sess-2", claim_player_id=f1_pid
        )
        assert is_new_f1 is True
        assert new_f1_pid != f1_pid

    asyncio.run(scenario())


def test_disabled_room_store_does_not_leak_or_skip_reaping():
    async def scenario():
        set_room_store(DisabledRoomStore())
        cm = ConnectionManager()
        room_id = "disabled-store-room"
        cm.rooms[room_id] = RoomMeta(room_id, "Disabled Store")

        ws = DummyWebSocket()
        pid, _ = await cm.connect(room_id, ws, "sess-1")
        game = cm.game_instances[room_id]
        p = game.add_player(pid, "Hero")
        game.next_floor(pid)

        assert cm.is_room_save_eligible(cm.rooms[room_id], game) is False

        # Disconnect sets normal grace deadline rather than preserving forever.
        cm.disconnect(room_id, ws)
        assert pid in cm.disconnect_deadline.get(room_id, {})

        # Grace expires -> player reaped and room torn down cleanly.
        cm.disconnect_deadline[room_id][pid] = 0.0
        cm.reap_expired_players(room_id)
        assert p.is_alive is False
        cm.cleanup_if_empty(room_id)
        assert room_id not in cm.game_instances
        assert room_id not in cm.rooms

    asyncio.run(scenario())


def test_turnbased_afk_preservation_and_active_floor_ids_and_hazards():
    game = TurnBasedGameInstance("tb-afk", seed="TBAFK1")
    game._preserve_afk_players = True
    p_afk = game.add_player("p-afk", "AwayHero", CharacterClass.WARRIOR)
    p_live = game.add_player("p-live", "LiveHero", CharacterClass.MAGE)
    game.next_floor("p-afk")
    game.next_floor("p-live")
    game.next_floor("p-live")  # p-live on floor 3, p-afk alone on floor 2

    p_afk.is_afk = True
    p_afk.hp = 15
    p_afk.hunger = 50.0
    add_buff(p_afk.buffs, "burning", duration=8.0, level=1)
    add_buff(p_afk.buffs, "bleeding", duration=10.0, level=5)

    # active_floor_ids excludes the floor occupied only by preserved AFK hero.
    assert 2 not in game.active_floor_ids
    assert 3 in game.active_floor_ids

    # run_turn_upkeep must not damage, tick buffs, or starve preserved AFK hero.
    for _ in range(10):
        run_turn_upkeep(game)
    assert p_afk.is_alive is True
    assert p_afk.hp == 15
    assert p_afk.hunger == 50.0

    # Even when a live hero shares floor 2, blobs and bombs skip preserved AFK hero.
    p_live.floor_id = 2
    assert 2 in game.active_floor_ids
    floor2 = game.floors[2]
    seed_gas(floor2, "toxic_gas", (p_afk.pos.x, p_afk.pos.y), 100)
    tick_blob_areas({2: floor2}, game.players, game.sim_unit, game.sim_ticks, preserve_afk=True)
    assert p_afk.hp == 15

    bomb = Bomb(id="b1")
    bomb.pos = p_afk.pos.model_copy()
    floor2.items[bomb.id] = bomb
    game.explode_bomb(floor2, 2, bomb)
    assert p_afk.hp == 15

    # Non-saved mode (_preserve_afk_players=False) still includes AFK floor and damages hero.
    game._preserve_afk_players = False
    p_live.floor_id = 3
    assert 2 in game.active_floor_ids


def test_pending_unlocks_preserved_with_ready_at_zero_and_completes_on_tick():
    game = GameInstance("unlock-rt", seed="UNLOCK42")
    game.add_player("p1", "KeyMaster")
    game.next_floor("p1")
    floor = game.floors[2]
    door_x, door_y = 2, 2
    floor.grid[door_y][door_x] = TileType.LOCKED_DOOR
    floor.rebuild_flags()
    floor.pending_unlocks[(door_x, door_y)] = {
        "ready_at": time.time() + 10.0,
        "kind": "door",
        "player": "p1",
        "chest_id": None,
    }

    payload = serialize_room_snapshot(game, {"s1": "p1"}, [])
    restored, _, _ = deserialize_room_snapshot(payload)
    restored_floor = restored.floors[2]
    assert (door_x, door_y) in restored_floor.pending_unlocks
    assert restored_floor.pending_unlocks[(door_x, door_y)]["ready_at"] == 0.0

    restored._process_pending_unlocks(restored_floor, 2)
    assert (door_x, door_y) not in restored_floor.pending_unlocks
    assert restored_floor.grid[door_y][door_x] == TileType.DOOR


def test_load_saved_rooms_skips_and_deletes_corrupt_expires_at(isolated_room_store):
    async def scenario():
        now = datetime.now(timezone.utc).replace(microsecond=0)
        bad_meta = SavedRoomMeta(
            room_id="bad-ts-room",
            name="Bad TS",
            max_depth=3,
            created_at=format_utc_iso(now),
            last_played_at=format_utc_iso(now),
            expires_at="not-an-iso-timestamp",
            snapshot_id="s1",
            chunk_count=1,
            payload_bytes=5,
        )
        good_meta = SavedRoomMeta(
            room_id="good-ts-room",
            name="Good TS",
            max_depth=3,
            created_at=format_utc_iso(now),
            last_played_at=format_utc_iso(now),
            expires_at=format_utc_iso(now + timedelta(days=7)),
            snapshot_id="s2",
            chunk_count=1,
            payload_bytes=5,
        )
        await isolated_room_store.save_room(bad_meta, b"12345")
        await isolated_room_store.save_room(good_meta, b"12345")

        cm = ConnectionManager()
        loaded = await cm.load_saved_rooms()
        assert loaded == 1
        assert "bad-ts-room" not in cm.rooms
        assert "good-ts-room" in cm.rooms
        remaining_ids = [m.room_id for m in await isolated_room_store.list_rooms()]
        assert remaining_ids == ["good-ts-room"]

    asyncio.run(scenario())


def test_shutdown_and_autosave_delete_finished_or_wiped_saved_rooms(isolated_room_store):
    async def scenario():
        # Case 1: Victory while player is still connected -> shutdown deletes persisted save.
        cm = ConnectionManager()
        win_id = "shutdown-win"
        cm.rooms[win_id] = RoomMeta(win_id, "Shutdown Win")
        ws_win = DummyWebSocket()
        pid_win, _ = await cm.connect(win_id, ws_win, "s-win")
        g_win = cm.game_instances[win_id]
        p_win = g_win.add_player(pid_win, "Victor")
        g_win.next_floor(pid_win)
        assert await cm.save_room_now(win_id) is True

        # Case 2: All players dead while still connected -> shutdown deletes persisted save.
        wipe_id = "shutdown-wipe"
        cm.rooms[wipe_id] = RoomMeta(wipe_id, "Shutdown Wipe")
        ws_wipe = DummyWebSocket()
        pid_wipe, _ = await cm.connect(wipe_id, ws_wipe, "s-wipe")
        g_wipe = cm.game_instances[wipe_id]
        p_wipe = g_wipe.add_player(pid_wipe, "Fallen")
        g_wipe.next_floor(pid_wipe)
        assert await cm.save_room_now(wipe_id) is True

        assert len(await isolated_room_store.list_rooms()) == 2

        g_win.end_run_victory(p_win, "won")
        p_wipe.is_alive = False
        p_wipe.death_processed = True

        saved = await cm.save_all_eligible_rooms()
        assert saved == 0
        assert cm.rooms[win_id].is_saved is False
        assert cm.rooms[wipe_id].is_saved is False
        assert await isolated_room_store.list_rooms() == []

        # Case 3: Prompt deletion during maybe_autosave_room while player views Game Over.
        live_wipe = "autosave-wipe"
        cm.rooms[live_wipe] = RoomMeta(live_wipe, "Autosave Wipe")
        ws_lw = DummyWebSocket()
        pid_lw, _ = await cm.connect(live_wipe, ws_lw, "s-lw")
        g_lw = cm.game_instances[live_wipe]
        p_lw = g_lw.add_player(pid_lw, "Doomed")
        g_lw.next_floor(pid_lw)
        assert await cm.save_room_now(live_wipe) is True
        assert len(await isolated_room_store.list_rooms()) == 1

        p_lw.is_alive = False
        cm.maybe_autosave_room(live_wipe)
        await flush_room_saves()
        assert cm.rooms[live_wipe].is_saved is False
        assert await isolated_room_store.list_rooms() == []

    asyncio.run(scenario())


def test_saved_sessions_excludes_dead_corpses(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "living-sessions"
        cm.rooms[room_id] = RoomMeta(room_id, "Living Sessions")
        ws1 = DummyWebSocket()
        ws2 = DummyWebSocket()
        p1_id, _ = await cm.connect(room_id, ws1, "sess-alive")
        p2_id, _ = await cm.connect(room_id, ws2, "sess-dead")
        game = cm.game_instances[room_id]
        game.add_player(p1_id, "Survivor")
        p2 = game.add_player(p2_id, "Corpse")
        game.next_floor(p1_id)
        game.next_floor(p2_id)

        p2.is_alive = False
        p2.death_processed = True

        assert await cm.save_room_now(room_id) is True
        assert cm.rooms[room_id].saved_sessions == {"sess-alive": p1_id}
        metas = await isolated_room_store.list_rooms()
        assert len(metas) == 1
        assert metas[0].saved_sessions == {"sess-alive": p1_id}

        # _refresh_room_meta_from_game also excludes dead sessions.
        cm._refresh_room_meta_from_game(cm.rooms[room_id], game)
        assert cm.rooms[room_id].saved_sessions == {"sess-alive": p1_id}

    asyncio.run(scenario())


def test_async_hibernation_non_blocking_and_retry_backoff(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "async-hib"
        cm.rooms[room_id] = RoomMeta(room_id, "Async Hib")
        ws = DummyWebSocket()
        pid, _ = await cm.connect(room_id, ws, "sess-1")
        game = cm.game_instances[room_id]
        game.add_player(pid, "Sleeper")
        game.next_floor(pid)
        cm.disconnect(room_id, ws)
        await flush_room_saves()

        # Simulate transient store failure -> sets retry backoff and blocks 40 Hz retries.
        save_attempts = 0
        orig_save = isolated_room_store.save_room

        async def _failing_save(meta, payload):
            nonlocal save_attempts
            save_attempts += 1
            raise RuntimeError("transient firestore error")

        isolated_room_store.save_room = _failing_save
        cm.rooms[room_id].idle_since = time.monotonic() - (ROOM_HIBERNATE_IDLE_SECONDS + 5.0)
        assert cm.maybe_hibernate_room(room_id) is True
        await flush_room_saves()
        assert save_attempts == 1
        assert cm.rooms[room_id].save_retry_after > time.monotonic()
        # Room stays in memory because save failed.
        assert room_id in cm.game_instances

        # Immediate subsequent calls in the 40 Hz loop must NOT schedule more saves.
        assert cm.maybe_hibernate_room(room_id) is False
        cm.rooms[room_id].last_saved_at = 0.0
        cm.maybe_autosave_room(room_id)
        await flush_room_saves()
        assert save_attempts == 1

        # Once backoff expires and store recovers, hibernation runs asynchronously (non-blocking).
        started = asyncio.Event()
        release = asyncio.Event()

        async def _slow_save(meta, payload):
            started.set()
            await release.wait()
            await orig_save(meta, payload)

        isolated_room_store.save_room = _slow_save
        cm.rooms[room_id].save_retry_after = 0.0

        t0 = time.monotonic()
        scheduled = cm.maybe_hibernate_room(room_id)
        elapsed = time.monotonic() - t0
        assert scheduled is True
        assert elapsed < 0.1
        # Duplicate call while in-flight is ignored.
        assert cm.maybe_hibernate_room(room_id) is False

        await started.wait()
        # Still in memory until background save completes.
        assert room_id in cm.game_instances
        release.set()
        await flush_room_saves()
        assert room_id not in cm.game_instances
        assert room_id in cm.rooms
        assert cm.rooms[room_id].is_saved is True

    asyncio.run(scenario())


def test_connect_hydrates_under_lock_and_rejects_missing_or_expired_room(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "locked-hydrate"
        cm.rooms[room_id] = RoomMeta(room_id, "Locked Hydrate")
        ws1 = DummyWebSocket()
        pid1, _ = await cm.connect(room_id, ws1, "sess-1", require_room=True)
        game = cm.game_instances[room_id]
        p1 = game.add_player(pid1, "Explorer")
        p1.gold = 555
        game.next_floor(pid1)
        cm.disconnect(room_id, ws1)
        await flush_room_saves()

        # Hibernate the room.
        cm.rooms[room_id].idle_since = time.monotonic() - (ROOM_HIBERNATE_IDLE_SECONDS + 5.0)
        assert cm.maybe_hibernate_room(room_id) is True
        await flush_room_saves()
        assert room_id not in cm.game_instances

        # Calling connect() directly (without pre-calling ensure_room_loaded) hydrates under lock.
        ws2 = DummyWebSocket()
        pid2, is_new = await cm.connect(room_id, ws2, "sess-1", require_room=True)
        assert is_new is False
        assert pid2 == pid1
        assert cm.game_instances[room_id].players[pid1].gold == 555

        # Missing room raises RoomUnavailableError when require_room=True.
        with pytest.raises(RoomUnavailableError):
            await cm.connect("nonexistent-room", DummyWebSocket(), "s-x", require_room=True)

        # Expired room raises RoomUnavailableError and evicts.
        cm.disconnect(room_id, ws2)
        cm.rooms[room_id].expires_at = format_utc_iso(
            datetime.now(timezone.utc) - timedelta(seconds=10)
        )
        with pytest.raises(RoomUnavailableError):
            await cm.connect(room_id, DummyWebSocket(), "sess-1", require_room=True)
        await flush_room_saves()
        assert room_id not in cm.rooms
        assert await isolated_room_store.list_rooms() == []

    asyncio.run(scenario())


def test_store_lock_prevents_inflight_save_from_resurrecting_deleted_room(isolated_room_store):
    async def scenario():
        cm = ConnectionManager()
        room_id = "race-save-del"
        cm.rooms[room_id] = RoomMeta(room_id, "Race Save Del")
        ws = DummyWebSocket()
        pid, _ = await cm.connect(room_id, ws, "sess-1")
        game = cm.game_instances[room_id]
        p = game.add_player(pid, "Racer")
        game.next_floor(pid)
        assert await cm.save_room_now(room_id) is True

        save_started = asyncio.Event()
        allow_save_finish = asyncio.Event()
        orig_save = isolated_room_store.save_room

        async def _slow_save(meta, payload):
            save_started.set()
            await allow_save_finish.wait()
            await orig_save(meta, payload)

        isolated_room_store.save_room = _slow_save

        save_task = asyncio.create_task(cm.save_room_now(room_id))
        await save_started.wait()

        # While save is in flight, hero wins and room is invalidated + cleaned up.
        game.end_run_victory(p, "won")
        cm.disconnect(room_id, ws)
        cm.cleanup_if_empty(room_id)

        allow_save_finish.set()
        save_result = await save_task
        await flush_room_saves()

        assert save_result is False
        assert room_id not in cm.rooms
        assert await isolated_room_store.list_rooms() == []

    asyncio.run(scenario())
