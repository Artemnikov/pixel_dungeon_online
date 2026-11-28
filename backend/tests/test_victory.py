import asyncio

import pytest

from app.api.connection_manager import ConnectionManager
from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.items.consumables import Amulet
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance


GAME_CLASSES = [GameInstance, TurnBasedGameInstance]


def _first_tile(floor, tile_type):
    return next(
        (x, y)
        for y, row in enumerate(floor.grid)
        for x, tile in enumerate(row)
        if tile == tile_type
    )


def _player_at_surface_entrance(game, pid="p-victory"):
    floor = game._get_or_create_floor(1)
    floor.mobs = {}
    entrance = _first_tile(floor, TileType.STAIRS_UP)
    player = game.add_player(pid, "Ascender")
    player.pos = Position(x=entrance[0], y=entrance[1])
    return floor, player


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_leaving_depth_1_without_amulet_is_blocked(cls):
    game = cls("victory-test-blocked")
    floor, player = _player_at_surface_entrance(game)

    game.flush_events()
    game.move_entity(player.id, 0, 0)

    events = game.flush_events()
    messages = [e for e in events if e["type"] == "MESSAGE"]
    assert any("leave yet" in e["data"]["text"] for e in messages)
    assert player.is_alive
    assert not game.run_over


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_leaving_depth_1_with_amulet_is_party_ascension_victory(cls):
    game = cls("victory-test-wins")
    floor, player = _player_at_surface_entrance(game)
    mate = game.add_player("p-mate", "Mate")
    mate.floor_id = 5
    dead = game.add_player("p-dead", "Dead")
    dead.is_alive = False
    dead.death_processed = True
    dead.respawns_used = 99
    player.add_to_inventory(Amulet(id="amulet-1"))

    game.flush_events()
    game.move_entity(player.id, 0, 0)

    events = game.flush_events()
    victories = {e["_player_id"]: e for e in events if e["type"] == "VICTORY"}
    ended = {e["_player_id"]: e for e in events if e["type"] == "RUN_ENDED"}
    assert set(victories) == {player.id, mate.id}
    assert set(ended) == {dead.id}
    assert victories[player.id]["data"]["kind"] == "ascended"
    assert victories[mate.id]["data"]["holder_id"] == player.id
    assert not any(e["type"] == "DEATH" for e in events)

    assert game.run_over and game.game_won and game.ascended
    assert all(not p.is_alive for p in game.players.values())
    assert any(isinstance(it, Amulet) for it in player.belongings.all_items())
    assert not any(getattr(i, "type", "") == "grave" for i in floor.items.values())


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_arriving_on_depth_1_from_below_with_amulet_does_not_win(cls):
    game = cls("victory-test-arrive")
    floor2 = game._get_or_create_floor(2)
    floor2.mobs = {}
    up = _first_tile(floor2, TileType.STAIRS_UP)
    player = game.add_player("p-arrive", "Climber")
    player.floor_id = 2
    player.pos = Position(x=up[0], y=up[1])
    player.add_to_inventory(Amulet(id="amulet-3"))

    game.flush_events()
    game.move_entity(player.id, 0, 0)

    assert player.floor_id == 1
    assert player.is_alive
    assert not game.run_over


def test_has_amulet_payload_tracks_holder():
    game = GameInstance("victory-test-has-amulet")
    player = game.add_player("p-has-amulet", "Carrier")
    assert game.amulet_state_payload()["player_id"] is None

    player.add_to_inventory(Amulet(id="amulet-2"))
    payload = game.amulet_state_payload()
    assert payload["player_id"] == player.id
    assert payload["depth"] == player.floor_id


class _DummyWebSocket:
    def __init__(self):
        self.messages = []

    async def accept(self):
        pass

    async def send_json(self, payload):
        self.messages.append(payload)


def test_new_join_after_victory_starts_fresh_run_but_winner_reconnect_rebinds():
    async def scenario():
        manager = ConnectionManager()
        gid = "victory-room"
        await manager.connect(gid, _DummyWebSocket(), "sess-winner")
        old = manager.game_instances[gid]
        winner_id = manager.sessions[gid]["sess-winner"]
        winner = old.add_player(winner_id, "Winner")
        old.end_run_victory(winner, "won")

        pid, is_new = await manager.connect(gid, _DummyWebSocket(), "sess-winner")
        assert (pid, is_new) == (winner_id, False)
        assert manager.game_instances[gid] is old

        pid2, is_new2 = await manager.connect(gid, _DummyWebSocket(), "sess-new")
        fresh = manager.game_instances[gid]
        assert is_new2 and fresh is not old
        assert not fresh.run_over
        assert manager.sessions[gid] == {"sess-new": pid2}

    asyncio.run(scenario())


def test_run_over_freezes_dispatch():
    from app.api.dispatcher import dispatcher
    from app.schemas import messages as msg

    game = GameInstance("victory-freeze")
    player = game.add_player("p-freeze", "Frozen")
    game.end_run_victory(player, "won")
    pos = (player.pos.x, player.pos.y)

    asyncio.run(dispatcher.dispatch(game, player.id, msg.MoveIntent(type="MOVE_INTENT", dx=1, dy=0), None))
    assert (player.pos.x, player.pos.y) == pos
