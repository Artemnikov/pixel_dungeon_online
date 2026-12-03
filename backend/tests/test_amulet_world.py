from app.engine.entities.items.artifacts import LloydsBeacon
from app.engine.entities.items.consumables import Amulet
from app.engine.entities.artifact_actions import action_beacon_return, action_beacon_set
from app.engine.game.constants import RESPAWN_TURNS, RESPAWN_TURNS_FLOOR_SCALE
from app.engine.game.spawning import SpawnTickMixin
from tests.conftest import make_open_game


def test_amulet_respawn_cooldown_formula():
    cd = SpawnTickMixin._amulet_respawn_cooldown
    assert cd(1, 0) == 0 and cd(1, 3) == 6
    assert cd(5, 0) == 5 and cd(5, 3) == 15 and cd(5, 9) == 25


def _respawn_game(floor_id, amulet):
    game = make_open_game(12, 12, depth=floor_id, game_id="amulet-world")
    game.amulet_obtained = amulet
    floor = game.floors[floor_id]
    floor.mob_limit = 5
    player = game.add_player("p", "P")
    player.floor_id = floor_id
    return game, floor, player


def test_depth1_respawns_only_after_amulet():
    game, floor, player = _respawn_game(1, amulet=False)
    for _ in range(5000):
        game._process_respawns(1, floor, [player])
    assert not floor.mobs

    game.amulet_obtained = True
    game._process_respawns(1, floor, [player])
    assert len(floor.mobs) == 1


def test_amulet_shortens_respawn_threshold():
    game, floor, player = _respawn_game(3, amulet=True)
    base = RESPAWN_TURNS + 3 * RESPAWN_TURNS_FLOOR_SCALE
    expected = int(base * 5 / 50)
    for _ in range(expected - 1):
        game._process_respawns(3, floor, [player])
    assert not floor.mobs
    game._process_respawns(3, floor, [player])
    assert len(floor.mobs) == 1


def test_beacon_blocked_while_holding_amulet():
    game, floor, player = _respawn_game(3, amulet=True)
    beacon = LloydsBeacon(id="b")
    player.add_to_inventory(Amulet(id="am"))
    action_beacon_set(game, player, beacon)
    assert beacon.beacon_floor is None

    beacon.beacon_floor, beacon.beacon_x, beacon.beacon_y, beacon.charge = 2, 1, 1, 3
    action_beacon_return(game, player, beacon)
    assert player.floor_id == 3 and beacon.charge == 3


def test_interfloor_teleport_allowed_without_amulet():
    game, floor, player = _respawn_game(3, amulet=True)
    assert game.interfloor_teleport_allowed(player)
    player.add_to_inventory(Amulet(id="am"))
    assert not game.interfloor_teleport_allowed(player)
