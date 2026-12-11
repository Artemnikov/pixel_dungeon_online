# Copyright (C) 2026 ArtemNikov
#
"""INIT carries the hero's explored cells (`FloorState.visited`) for its floor.

Guards the explored map surviving a tab refresh / socket reconnect and a
return to an earlier floor: the client seeds its fog from INIT's `visited`.
"""

import asyncio
import base64

from app.api.connection_manager import ConnectionManager
from app.engine.dungeon.constants import TileType
from app.engine.game.visited_cells import pack_visited


class DummyWebSocket:
    def __init__(self):
        self.accepted = False
        self.messages = []

    async def accept(self):
        self.accepted = True

    async def send_json(self, payload):
        self.messages.append(payload)


def _unpack(b64, width, height):
    data = base64.b64decode(b64)
    return {
        (i % width, i // width)
        for i in range(width * height)
        if data[i >> 3] >> (i & 7) & 1
    }


def _visited_cells(floor, player_id):
    visited = floor.visited[player_id]
    return {(i % floor.width, i // floor.width) for i, v in enumerate(visited) if v}


def _inits(ws):
    return [m for m in ws.messages if m.get("type") == "INIT"]


async def _connected(game):
    manager = ConnectionManager()
    game_id = "test-game"
    ws = DummyWebSocket()
    pid, _ = await manager.connect(game_id, ws, "sess-1")
    manager.game_instances[game_id] = game
    player = game.add_player(pid, "Hero")
    return manager, game_id, ws, pid, player


def test_pack_visited_round_trips(game):
    game.add_player("p1", "Hero")
    floor = game._get_or_create_floor(1)
    w, h = floor.width, floor.height
    cells = {(0, 0), (w - 1, 0), (3, 1), (0, h - 1), (w - 1, h - 1)}
    visited = bytearray(w * h)
    for x, y in cells:
        visited[y * w + x] = 1
    floor.visited["p1"] = visited

    packed = pack_visited(floor, "p1")

    assert packed is not None
    assert len(base64.b64decode(packed)) == (w * h + 7) // 8
    assert _unpack(packed, w, h) == cells


def test_pack_visited_none_without_entry_or_wrong_size(game):
    floor = game._get_or_create_floor(1)
    assert pack_visited(floor, "nobody") is None
    floor.visited["p1"] = bytearray(3)
    assert pack_visited(floor, "p1") is None


def test_reconnect_init_carries_explored_cells(game):
    async def scenario():
        manager, game_id, ws, pid, player = await _connected(game)
        game.get_state(pid)
        floor = game._get_or_create_floor(1)
        explored = _visited_cells(floor, pid)
        assert (player.pos.x, player.pos.y) in explored

        manager.disconnect(game_id, ws)
        ws2 = DummyWebSocket()
        rejoin_id, is_new = await manager.connect(game_id, ws2, "sess-1")
        assert rejoin_id == pid and is_new is False
        await manager.send_player_init(game_id, ws2, rejoin_id, is_new=False)

        init = _inits(ws2)[-1]
        assert init["depth"] == 1
        assert len(init["grid"]) == init["height"] and len(init["grid"][0]) == init["width"]
        assert _unpack(init["visited"], init["width"], init["height"]) == explored

    asyncio.run(scenario())


def test_floor_change_init_restores_earlier_floor(game):
    async def scenario():
        manager, game_id, ws, pid, player = await _connected(game)
        await manager.send_player_init(game_id, ws, pid)
        floor1 = game._get_or_create_floor(1)
        depth1_explored = _visited_cells(floor1, pid)
        assert depth1_explored

        game._move_player_to_floor(player, 2, TileType.STAIRS_UP)
        await manager.broadcast_state(game_id)
        down = _inits(ws)[-1]
        assert down["depth"] == 2
        assert (player.pos.x, player.pos.y) in _unpack(down["visited"], down["width"], down["height"])

        game._move_player_to_floor(player, 1, TileType.STAIRS_DOWN)
        await manager.broadcast_state(game_id)
        up = _inits(ws)[-1]
        assert up["depth"] == 1
        restored = _unpack(up["visited"], up["width"], up["height"])
        assert depth1_explored <= restored
        assert (player.pos.x, player.pos.y) in restored

    asyncio.run(scenario())
