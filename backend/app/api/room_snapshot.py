import copy
import pickle
import zlib
from typing import Any, Dict, Iterable, List, Tuple

from app.engine.game.constants import GAME_MODE_TURNBASED
from app.engine.game.floor_ids import floor_depth

SNAPSHOT_SCHEMA_VERSION = 1


def room_max_depth(game: Any) -> int:
    if game is None:
        return 1
    depths = [1, int(getattr(game, "max_depth_reached", 1) or 1)]
    for player in getattr(game, "players", {}).values():
        depths.append(int(getattr(player, "floors_explored", 1) or 1))
    for fid in getattr(game, "floors", {}).keys():
        depths.append(floor_depth(int(fid)))
    for fid in getattr(game, "floor_cache", {}).keys():
        depths.append(floor_depth(int(fid)))
    return max(depths)


def extract_saved_heroes(game: Any) -> List[Dict[str, Any]]:
    if game is None:
        return []
    heroes: List[Dict[str, Any]] = []
    for player in getattr(game, "players", {}).values():
        if not getattr(player, "is_alive", False):
            continue
        subclass_info = getattr(player, "subclass_info", None)
        subclass = getattr(subclass_info, "subclass", None) if subclass_info is not None else None
        if hasattr(subclass, "value"):
            subclass = subclass.value
        class_type = getattr(player, "class_type", "warrior")
        if hasattr(class_type, "value"):
            class_type = class_type.value
        faction = getattr(player, "faction", "player")
        faction_str = str(getattr(faction, "value", faction) or "player")
        heroes.append(
            {
                "player_id": player.id,
                "name": player.name,
                "class_type": str(class_type),
                "subclass": str(subclass) if subclass else None,
                "level": int(getattr(player, "level", 1) or 1),
                "floor_id": int(getattr(player, "floor_id", 1) or 1),
                "faction": faction_str,
            }
        )
    return heroes


def serialize_room_snapshot(
    game: Any,
    sessions: Dict[str, str],
    retained_corpses: Iterable[str],
) -> bytes:
    snap_game = copy.copy(game)
    snap_game.events = []
    snap_game._fov_cache = {}
    snap_game._blocking_cache = {}
    snap_game._mob_effects = {}
    snap_game.chat_windows = {}

    for attr in (
        "_mob_move_times",
        "_ally_move_times",
        "_mob_wander_targets",
        "_mob_wander_pause_until",
    ):
        if hasattr(snap_game, attr):
            setattr(snap_game, attr, {})

    if hasattr(snap_game, "_turn_deadline") or getattr(snap_game, "game_mode", None) == GAME_MODE_TURNBASED:
        snap_game._turn_deadline = None
        snap_game._forced_wait_pending = False
        snap_game._broadcast_dirty = True

    bundle = {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "game": snap_game,
        "sessions": dict(sessions),
        "retained_corpses": list(retained_corpses),
    }
    return zlib.compress(pickle.dumps(bundle, protocol=pickle.HIGHEST_PROTOCOL), level=6)


def deserialize_room_snapshot(payload: bytes) -> Tuple[Any, Dict[str, str], List[str]]:
    raw = zlib.decompress(payload)
    bundle = pickle.loads(raw)
    if not isinstance(bundle, dict):
        raise ValueError("Invalid room snapshot payload")
    version = bundle.get("schema_version")
    if version != SNAPSHOT_SCHEMA_VERSION:
        raise ValueError(f"Unsupported snapshot schema_version: {version}")
    if "game" not in bundle or bundle["game"] is None:
        raise ValueError("Snapshot missing game object")

    game = bundle["game"]
    sessions = dict(bundle.get("sessions") or {})
    retained_corpses = list(bundle.get("retained_corpses") or [])

    game.events = []
    game._fov_cache = {}
    game._blocking_cache = {}
    game._mob_effects = {}
    game.chat_windows = {}
    game._preserve_afk_players = True
    game.max_depth_reached = room_max_depth(game)

    for attr in (
        "_mob_move_times",
        "_ally_move_times",
        "_mob_wander_targets",
        "_mob_wander_pause_until",
    ):
        if hasattr(game, attr):
            setattr(game, attr, {})

    for player in getattr(game, "players", {}).values():
        player.is_afk = True
        player.movement.stop()
        player.movement.clear_hero_action()
        player.movement.last_processed_seq = 0
        player.movement._cooldown_until = 0.0
        player.action_until = 0.0

    for floor in getattr(game, "floors", {}).values():
        if floor.flags is None:
            floor.rebuild_flags()
        if hasattr(floor, "pending_unlocks") and floor.pending_unlocks:
            for entry in floor.pending_unlocks.values():
                if isinstance(entry, dict):
                    entry["ready_at"] = 0.0

    if hasattr(game, "_turn_deadline") or getattr(game, "game_mode", None) == GAME_MODE_TURNBASED:
        game._turn_deadline = None
        game._forced_wait_pending = False
        game._broadcast_dirty = True

    return game, sessions, retained_corpses
