"""Lobby layer: rooms, WS connection bookkeeping, and the per-tick broadcast.

Deliberately kept out of GameInstance/engine, which stays a pure
dungeon-simulation concern (see `RoomMeta` below).
"""

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import os
import re
import secrets
import time
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import WebSocket

from pydantic import ValidationError

from app.api.dispatcher import dispatcher
from app.api.leaderboard import format_utc_iso, parse_utc_iso, utc_now_iso
from app.api.room_snapshot import (
    SNAPSHOT_SCHEMA_VERSION,
    deserialize_room_snapshot,
    extract_saved_heroes,
    room_max_depth,
    serialize_room_snapshot,
)
from app.api.room_store import (
    CHUNK_SIZE_BYTES,
    DisabledRoomStore,
    SavedRoomMeta,
    get_room_store,
    schedule_room_store_task,
)
import app.api.ws_handlers  # noqa: F401 - Register handlers
from app.engine.manager import GameInstance
from app.engine.game.visited_cells import pack_visited
from app.engine.game.constants import (
    DEFAULT_TURN_TIMER_SECONDS,
    GAME_MODE_REALTIME,
    GAME_MODE_TURNBASED,
    PARTY_LOOT_MAX_PLAYERS,
    PUBLIC_ROOM_ID,
    ROOM_AUTOSAVE_INTERVAL_SECONDS,
    ROOM_HIBERNATE_IDLE_SECONDS,
    ROOM_SAVE_RETRY_BACKOFF_SECONDS,
    SAVED_ROOM_MIN_DEPTH,
    SAVED_ROOM_TTL_SECONDS,
    floor_depth,
)
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import CLIENT_MESSAGE_ADAPTER, InitMessage, MoveResultMessage, StateUpdateMessage

logger = logging.getLogger(__name__)

# How long a disconnected player's hero is kept alive in the world so the client
# can reconnect (same session) and resume the same run. After this, the reaper
# removes the orphaned player.
DISCONNECT_GRACE_SECONDS = 60.0

# Dead heroes are kept in game.players after their grace window so a reconnect
# on the same session rebinds to the corpse and shows the death screen. But a
# run that's truly abandoned (the session never returns) would otherwise pin
# its corpse -- and the whole floor it died on -- in memory forever. Cap the
# number of retained corpses per game; past this the oldest ones are dropped
# (their sessions then just start a fresh hero on reconnect).
MAX_RETAINED_CORPSES = 20

# Optional fixed seed for the public room (deploy-time config). When unset the
# room falls back to manager.py's crc32(game_id) deterministic seed. The public
# room deliberately ignores any per-player `seed` query param so its dungeon
# doesn't depend on whichever player happens to connect first.
PUBLIC_ROOM_SEED_ENV = "PUBLIC_ROOM_SEED"

# Rooms: one permanent public room (uncapped) plus player-created private
# groups (name + optional password), capped at the same party size the loot
# scaling tops out at (see engine/game/constants.party_loot_multiplier).
PRIVATE_ROOM_MAX_PLAYERS = PARTY_LOOT_MAX_PLAYERS

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(name: str) -> str:
    slug = _SLUG_RE.sub("-", name.strip().lower()).strip("-")
    return slug or "group"


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


_GAME_MODE_CLASSES: Dict[str, type] = {GAME_MODE_REALTIME: GameInstance}


def register_game_mode(mode: str, cls: type) -> None:
    _GAME_MODE_CLASSES[mode] = cls


register_game_mode(GAME_MODE_TURNBASED, TurnBasedGameInstance)


def _strip_transient_player_fields(p_dict: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not p_dict:
        return None
    res = dict(p_dict)
    for key in ("pos", "action_until", "stationary_ticks", "last_auto_move_time", "path_queue", "step_queue", "_cooldown_until", "last_processed_seq", "step_duration_ms"):
        res.pop(key, None)
    return res


class RoomUnavailableError(Exception):
    pass


class RoomMeta:
    """Lobby-layer room record — deliberately kept out of GameInstance/engine,
    which stays a pure dungeon-simulation concern. `room_id` doubles as the
    `game_id` used to route WS connections and look up GameInstance/
    active_connections/sessions."""

    def __init__(self, room_id: str, name: str, is_public: bool = False,
                 password: Optional[str] = None, max_players: Optional[int] = None,
                 allow_dungeon_faction: bool = True, game_mode: str = GAME_MODE_REALTIME,
                 turn_timer_seconds: float = DEFAULT_TURN_TIMER_SECONDS,
                 difficulty: str = "normal", challenges: str = "",
                 password_salt: Optional[str] = None, password_hash: Optional[str] = None,
                 is_saved: bool = False, max_depth: int = 1,
                 saved_heroes: Optional[List[Dict[str, Any]]] = None,
                 saved_sessions: Optional[Dict[str, str]] = None,
                 created_at_utc: Optional[str] = None,
                 last_played_at: Optional[str] = None,
                 expires_at: Optional[str] = None,
                 snapshot_id: Optional[str] = None,
                 chunk_count: int = 0,
                 idle_since: Optional[float] = None,
                 last_saved_at: float = 0.0,
                 save_retry_after: float = 0.0):
        self.room_id = room_id
        self.name = name
        self.is_public = is_public
        self.max_players = max_players
        self.created_at = time.monotonic()
        self.allow_dungeon_faction = allow_dungeon_faction
        self.game_mode = game_mode
        self.turn_timer_seconds = turn_timer_seconds
        self.difficulty = difficulty
        self.challenges = challenges
        if password:
            self.password_salt: Optional[str] = secrets.token_hex(8)
            self.password_hash: Optional[str] = _hash_password(password, self.password_salt)
        elif password_hash is not None:
            self.password_salt = password_salt
            self.password_hash = password_hash
        else:
            self.password_salt = None
            self.password_hash = None
        now_iso = utc_now_iso()
        self.is_saved: bool = is_saved
        self.max_depth: int = max_depth
        self.saved_heroes: List[Dict[str, Any]] = list(saved_heroes) if saved_heroes is not None else []
        self.saved_sessions: Dict[str, str] = dict(saved_sessions) if saved_sessions is not None else {}
        self.created_at_utc: str = created_at_utc or now_iso
        self.last_played_at: str = last_played_at or self.created_at_utc
        self.expires_at: Optional[str] = expires_at
        self.snapshot_id: Optional[str] = snapshot_id
        self.chunk_count: int = chunk_count
        self.idle_since: Optional[float] = idle_since
        self.last_saved_at: float = last_saved_at
        self.save_retry_after: float = save_retry_after

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None

    def check_password(self, password: str) -> bool:
        if self.password_hash is None:
            return True
        if self.password_salt is None:
            return False
        return hmac.compare_digest(_hash_password(password, self.password_salt), self.password_hash)

    def is_expired(self, now_utc: Optional[datetime] = None) -> bool:
        if self.is_public or not self.expires_at:
            return False
        now = now_utc or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return now >= parse_utc_iso(self.expires_at)


class ConnectionManager:
    def __init__(self):
        # game_id -> {websocket: player_id}
        self.active_connections: Dict[str, Dict[WebSocket, str]] = {}
        self.game_instances: Dict[str, GameInstance] = {}
        self.last_sent_floor: Dict[str, Dict[str, Tuple[int, int]]] = {}
        self.last_sent_items: Dict[str, Dict[str, List[Any]]] = {}
        self.last_sent_traps: Dict[str, Dict[str, List[Any]]] = {}
        self.last_sent_plants: Dict[str, Dict[str, List[Any]]] = {}
        self.last_sent_player: Dict[str, Dict[str, Dict[str, Any]]] = {}
        # Per-player FOV diff cache: the frame omits visible_tiles/mapped_tiles
        # when they haven't changed since the last send (see send_to_client).
        self.last_sent_visible: Dict[str, Dict[str, List[Any]]] = {}
        self.last_sent_mapped: Dict[str, Dict[str, List[Any]]] = {}
        self.last_sent_amulet: Dict[str, Dict[str, Dict[str, Any]]] = {}
        # game_id -> {session_id: player_id} — stable identity across reconnects.
        self.sessions: Dict[str, Dict[str, str]] = {}
        # game_id -> {player_id: monotonic deadline} — players awaiting reconnect.
        self.disconnect_deadline: Dict[str, Dict[str, float]] = {}
        # game_id -> [player_id, ...] — reaped corpses in reap order, bounded by
        # MAX_RETAINED_CORPSES (oldest dropped once the cap is exceeded).
        self.retained_corpses: Dict[str, List[str]] = {}
        # room_id -> RoomMeta. Public room is permanent; private groups are
        # added by POST /api/rooms and dropped in cleanup_if_empty.
        self.rooms: Dict[str, RoomMeta] = {
            PUBLIC_ROOM_ID: RoomMeta(PUBLIC_ROOM_ID, "Public", is_public=True),
        }
        self._room_locks: Dict[str, asyncio.Lock] = {}
        self._store_locks: Dict[str, asyncio.Lock] = {}
        self._save_in_flight: Set[str] = set()
        self._last_sweep_at: float = time.monotonic()

    def _get_room_lock(self, game_id: str) -> asyncio.Lock:
        lock = self._room_locks.get(game_id)
        if lock is None:
            lock = asyncio.Lock()
            self._room_locks[game_id] = lock
        return lock

    def _get_store_lock(self, game_id: str) -> asyncio.Lock:
        lock = self._store_locks.get(game_id)
        if lock is None:
            lock = asyncio.Lock()
            self._store_locks[game_id] = lock
        return lock

    def is_room_save_eligible(self, room: Optional[RoomMeta], game: Optional[GameInstance]) -> bool:
        if isinstance(get_room_store(), DisabledRoomStore):
            return False
        if room is None or room.is_public or room.room_id == PUBLIC_ROOM_ID:
            return False
        if game is None or getattr(game, "run_over", False):
            return False
        if not any(p.is_alive for p in game.players.values()):
            return False
        return room_max_depth(game) >= SAVED_ROOM_MIN_DEPTH

    def is_room_expired(self, game_id: str, now_utc: Optional[datetime] = None) -> bool:
        room = self.rooms.get(game_id)
        if room is None:
            return False
        return room.is_expired(now_utc=now_utc)

    def _refresh_room_meta_from_game(
        self, room: RoomMeta, game: GameInstance, *, refresh_ttl: bool = False
    ) -> None:
        room.max_depth = max(room.max_depth, room_max_depth(game))
        room.saved_heroes = extract_saved_heroes(game)
        sessions = self.sessions.get(room.room_id, {})
        room.saved_sessions = {
            sid: pid
            for sid, pid in sessions.items()
            if pid in game.players and game.players[pid].is_alive
        }
        if refresh_ttl:
            now_dt = datetime.now(timezone.utc).replace(microsecond=0)
            room.last_played_at = format_utc_iso(now_dt)
            room.expires_at = format_utc_iso(now_dt + timedelta(seconds=SAVED_ROOM_TTL_SECONDS))

    def _drop_room_memory(self, game_id: str) -> None:
        self.active_connections.pop(game_id, None)
        self.game_instances.pop(game_id, None)
        self.last_sent_floor.pop(game_id, None)
        self.last_sent_items.pop(game_id, None)
        self.last_sent_traps.pop(game_id, None)
        self.last_sent_plants.pop(game_id, None)
        self.last_sent_player.pop(game_id, None)
        self.last_sent_visible.pop(game_id, None)
        self.last_sent_mapped.pop(game_id, None)
        self.last_sent_amulet.pop(game_id, None)
        self.sessions.pop(game_id, None)
        self.disconnect_deadline.pop(game_id, None)
        self.retained_corpses.pop(game_id, None)

    async def _delete_room_from_store_async(self, game_id: str) -> None:
        lock = self._get_store_lock(game_id)
        async with lock:
            current = self.rooms.get(game_id)
            if current is not None and current.is_saved:
                return
            await get_room_store().delete_room(game_id)
        if game_id not in self.rooms and game_id not in self._save_in_flight and not lock.locked():
            self._store_locks.pop(game_id, None)

    def _invalidate_saved_room(self, room: RoomMeta) -> None:
        if not room.is_saved:
            return
        room.is_saved = False
        schedule_room_store_task(self._delete_room_from_store_async(room.room_id))

    def _evict_expired_room(self, game_id: str) -> None:
        room = self.rooms.pop(game_id, None)
        self._drop_room_memory(game_id)
        self._room_locks.pop(game_id, None)
        if room is not None and room.is_saved:
            room.is_saved = False
            schedule_room_store_task(self._delete_room_from_store_async(game_id))

    async def load_saved_rooms(self) -> int:
        store = get_room_store()
        metas = await store.list_rooms()
        now_utc = datetime.now(timezone.utc)
        loaded = 0
        for meta in metas:
            if meta.room_id == PUBLIC_ROOM_ID:
                continue
            try:
                expires_dt = parse_utc_iso(meta.expires_at)
                parse_utc_iso(meta.created_at)
                parse_utc_iso(meta.last_played_at)
            except Exception as exc:
                logger.warning(
                    "Corrupt timestamp metadata for saved room_id=%s (%s); removing room",
                    meta.room_id,
                    exc,
                )
                await store.delete_room(meta.room_id)
                continue
            if now_utc >= expires_dt:
                await store.delete_room(meta.room_id)
                continue
            if meta.room_id in self.game_instances:
                continue
            self.rooms[meta.room_id] = RoomMeta(
                room_id=meta.room_id,
                name=meta.name,
                is_public=False,
                max_players=meta.max_players,
                allow_dungeon_faction=meta.allow_dungeon_faction,
                game_mode=meta.game_mode,
                turn_timer_seconds=meta.turn_timer_seconds,
                difficulty=meta.difficulty,
                challenges=meta.challenges,
                password_salt=meta.password_salt,
                password_hash=meta.password_hash,
                is_saved=True,
                max_depth=meta.max_depth,
                saved_heroes=meta.saved_heroes,
                saved_sessions=meta.saved_sessions,
                created_at_utc=meta.created_at,
                last_played_at=meta.last_played_at,
                expires_at=meta.expires_at,
                snapshot_id=meta.snapshot_id,
                chunk_count=meta.chunk_count,
                idle_since=None,
                last_saved_at=time.monotonic(),
            )
            loaded += 1
        return loaded

    async def _hydrate_room_locked(self, game_id: str) -> bool:
        room = self.rooms.get(game_id)
        if room is None:
            return False
        if room.is_expired():
            self._evict_expired_room(game_id)
            return False
        if game_id in self.game_instances:
            return True
        if not room.is_saved:
            return True

        store = get_room_store()
        payload = await store.load_snapshot(
            game_id,
            snapshot_id=room.snapshot_id,
            chunk_count=room.chunk_count or None,
        )
        if self.rooms.get(game_id) is not room:
            return False
        if payload is None:
            logger.warning("Saved snapshot missing for room_id=%s; removing room", game_id)
            room.is_saved = False
            self.rooms.pop(game_id, None)
            self._drop_room_memory(game_id)
            await self._delete_room_from_store_async(game_id)
            return False

        try:
            game, sessions, retained_corpses = deserialize_room_snapshot(payload)
        except Exception:
            logger.exception("Corrupt saved snapshot for room_id=%s; removing room", game_id)
            room.is_saved = False
            self.rooms.pop(game_id, None)
            self._drop_room_memory(game_id)
            await self._delete_room_from_store_async(game_id)
            return False

        self.game_instances[game_id] = game
        self.active_connections.setdefault(game_id, {})
        for cache in (
            self.last_sent_floor,
            self.last_sent_items,
            self.last_sent_traps,
            self.last_sent_plants,
            self.last_sent_player,
            self.last_sent_visible,
            self.last_sent_mapped,
            self.last_sent_amulet,
        ):
            cache[game_id] = {}
        self.sessions[game_id] = dict(sessions)
        self.disconnect_deadline[game_id] = {}
        self.retained_corpses[game_id] = list(retained_corpses)
        self._refresh_room_meta_from_game(room, game, refresh_ttl=False)
        room.idle_since = None
        return True

    async def ensure_room_loaded(self, game_id: str) -> bool:
        async with self._get_room_lock(game_id):
            return await self._hydrate_room_locked(game_id)

    async def save_room_now(self, game_id: str) -> bool:
        async with self._get_room_lock(game_id):
            room = self.rooms.get(game_id)
            game = self.game_instances.get(game_id)
            if not self.is_room_save_eligible(room, game):
                return False
            store = get_room_store()
            if isinstance(store, DisabledRoomStore):
                return False

            game._preserve_afk_players = True
            now_dt = datetime.now(timezone.utc).replace(microsecond=0)
            last_played_iso = format_utc_iso(now_dt)
            expires_iso = format_utc_iso(now_dt + timedelta(seconds=SAVED_ROOM_TTL_SECONDS))
            snapshot_id = uuid.uuid4().hex
            sessions = dict(self.sessions.get(game_id, {}))
            retained = list(self.retained_corpses.get(game_id, []))

            try:
                payload = serialize_room_snapshot(game, sessions, retained)
                max_depth = max(room.max_depth, room_max_depth(game))
                saved_heroes = extract_saved_heroes(game)
                saved_sessions = {
                    sid: pid
                    for sid, pid in sessions.items()
                    if pid in game.players and game.players[pid].is_alive
                }
                chunk_size = getattr(store, "_chunk_size", CHUNK_SIZE_BYTES)
                chunk_count = max(1, (len(payload) + chunk_size - 1) // chunk_size)
                meta = SavedRoomMeta(
                    room_id=room.room_id,
                    name=room.name,
                    password_salt=room.password_salt,
                    password_hash=room.password_hash,
                    max_players=room.max_players,
                    allow_dungeon_faction=room.allow_dungeon_faction,
                    game_mode=room.game_mode,
                    turn_timer_seconds=room.turn_timer_seconds,
                    difficulty=room.difficulty,
                    challenges=room.challenges,
                    max_depth=max_depth,
                    saved_heroes=saved_heroes,
                    saved_sessions=saved_sessions,
                    created_at=room.created_at_utc,
                    last_played_at=last_played_iso,
                    expires_at=expires_iso,
                    schema_version=SNAPSHOT_SCHEMA_VERSION,
                    snapshot_id=snapshot_id,
                    chunk_count=chunk_count,
                    payload_bytes=len(payload),
                )
            except Exception:
                logger.exception("Failed serializing room snapshot room_id=%s", game_id)
                room.save_retry_after = time.monotonic() + ROOM_SAVE_RETRY_BACKOFF_SECONDS
                return False

        async with self._get_store_lock(game_id):
            if self.rooms.get(game_id) is not room or not self.is_room_save_eligible(
                room, self.game_instances.get(game_id)
            ):
                return False
            try:
                await store.save_room(meta, payload)
            except Exception:
                logger.exception("Failed saving room snapshot room_id=%s", game_id)
                room.save_retry_after = time.monotonic() + ROOM_SAVE_RETRY_BACKOFF_SECONDS
                return False

            if self.rooms.get(game_id) is not room or not self.is_room_save_eligible(
                room, self.game_instances.get(game_id)
            ):
                try:
                    await store.delete_room(game_id)
                except Exception:
                    logger.exception("Failed rolling back stale save for room_id=%s", game_id)
                return False

            room.is_saved = True
            room.max_depth = max_depth
            room.saved_heroes = saved_heroes
            room.saved_sessions = saved_sessions
            room.last_played_at = last_played_iso
            room.expires_at = expires_iso
            room.snapshot_id = snapshot_id
            room.chunk_count = chunk_count
            room.last_saved_at = time.monotonic()
            room.save_retry_after = 0.0
            return True

    def schedule_room_save(self, game_id: str) -> None:
        if game_id in self._save_in_flight:
            return
        room = self.rooms.get(game_id)
        game = self.game_instances.get(game_id)
        if not self.is_room_save_eligible(room, game):
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if not loop.is_running():
            return

        self._save_in_flight.add(game_id)

        async def _run() -> None:
            try:
                await self.save_room_now(game_id)
            finally:
                self._save_in_flight.discard(game_id)

        task = schedule_room_store_task(_run())
        if task is None:
            self._save_in_flight.discard(game_id)

    def maybe_autosave_room(self, game_id: str) -> None:
        room = self.rooms.get(game_id)
        game = self.game_instances.get(game_id)
        if not self.is_room_save_eligible(room, game):
            if room is not None and room.is_saved and game is not None:
                self._invalidate_saved_room(room)
            return
        game._preserve_afk_players = True
        if not self.active_connections.get(game_id) and room.is_saved:
            return
        now = time.monotonic()
        if now < room.save_retry_after:
            return
        if room.last_saved_at == 0.0 or (now - room.last_saved_at) >= ROOM_AUTOSAVE_INTERVAL_SECONDS:
            self.schedule_room_save(game_id)

    async def _hibernate_room_async(self, game_id: str) -> bool:
        room = self.rooms.get(game_id)
        if room is None:
            return False
        saved = await self.save_room_now(game_id)
        if not saved:
            return False

        async with self._get_room_lock(game_id):
            if self.rooms.get(game_id) is not room:
                return False
            if self.active_connections.get(game_id):
                room.idle_since = None
                return False
            self._drop_room_memory(game_id)
            room.idle_since = None
            return True

    def maybe_hibernate_room(self, game_id: str) -> bool:
        room = self.rooms.get(game_id)
        game = self.game_instances.get(game_id)
        if not self.is_room_save_eligible(room, game):
            return False
        if self.active_connections.get(game_id):
            room.idle_since = None
            return False
        now = time.monotonic()
        if room.idle_since is None:
            room.idle_since = now
            return False
        if (now - room.idle_since) < ROOM_HIBERNATE_IDLE_SECONDS:
            return False
        if now < room.save_retry_after:
            return False
        if game_id in self._save_in_flight:
            return False

        self._save_in_flight.add(game_id)

        async def _run() -> None:
            try:
                await self._hibernate_room_async(game_id)
            finally:
                self._save_in_flight.discard(game_id)

        task = schedule_room_store_task(_run())
        if task is None:
            self._save_in_flight.discard(game_id)
            return False
        return True

    def sweep_expired_rooms(self, now_utc: Optional[datetime] = None) -> List[str]:
        now = now_utc or datetime.now(timezone.utc)
        expired: List[str] = []
        for room_id, room in list(self.rooms.items()):
            if room.is_public or self.active_connections.get(room_id):
                continue
            lock = self._room_locks.get(room_id)
            if lock is not None and lock.locked():
                continue
            if room.is_expired(now):
                self._evict_expired_room(room_id)
                expired.append(room_id)
        self._last_sweep_at = time.monotonic()
        return expired

    async def save_all_eligible_rooms(self) -> int:
        saved = 0
        for game_id in list(self.game_instances.keys()):
            room = self.rooms.get(game_id)
            game = self.game_instances.get(game_id)
            if self.is_room_save_eligible(room, game):
                if await self.save_room_now(game_id):
                    saved += 1
            elif room is not None and room.is_saved:
                room.is_saved = False
                await self._delete_room_from_store_async(game_id)
        return saved

    def get_saved_heroes_for_room(
        self, room_id: str, password: str = "", session_id: str = ""
    ) -> Tuple[Optional[str], List[Dict[str, Any]]]:
        room = self.rooms.get(room_id)
        if room is None or room.is_public:
            return "room not found", []
        if room.is_expired():
            self._evict_expired_room(room_id)
            return "room not found", []

        is_known_session = bool(session_id) and (
            session_id in self.sessions.get(room_id, {})
            or (room.is_saved and session_id in room.saved_sessions)
        )
        if password != "":
            if not room.check_password(password):
                return "wrong password", []
        elif not is_known_session and not room.check_password(""):
            return "wrong password", []

        my_pid: Optional[str] = None
        if session_id:
            my_pid = self.sessions.get(room_id, {}).get(session_id) or (
                room.saved_sessions.get(session_id) if room.is_saved else None
            )

        game = self.game_instances.get(room_id)
        if game is not None:
            if not room.is_saved and not self.is_room_save_eligible(room, game):
                return None, []
            online_ids = set(self.active_connections.get(room_id, {}).values())
            heroes = [
                {
                    **h,
                    "online": h["player_id"] in online_ids,
                    "is_mine": h["player_id"] == my_pid,
                }
                for h in extract_saved_heroes(game)
            ]
            return None, heroes

        if room.is_saved:
            heroes = [
                {
                    **h,
                    "faction": str(h.get("faction") or "player"),
                    "online": False,
                    "is_mine": h.get("player_id") == my_pid,
                }
                for h in room.saved_heroes
            ]
            return None, heroes
        return None, []

    def _unique_room(self, requested_name: str) -> Tuple[str, str]:
        """Resolves a user-requested group name to a unique (room_id, name),
        auto-suffixing -1, -2, ... on collision (including against the
        public room's id/name)."""
        base_name = requested_name.strip()[:30] or "Group"
        slug = _slugify(base_name)
        room_id, name = slug, base_name
        n = 1
        while room_id in self.rooms:
            room_id, name = f"{slug}-{n}", f"{base_name}-{n}"
            n += 1
        return room_id, name

    def check_room_join(self, game_id: str, session_id: str, room_password: str, faction: str = "player") -> Optional[str]:
        """Returns a rejection reason, or None if the join should proceed."""
        room = self.rooms.get(game_id)
        if room is None:
            return "room not found"
        if room.is_expired():
            self._evict_expired_room(game_id)
            return "room not found"

        existing_player_id = self.sessions.get(game_id, {}).get(session_id)
        game = self.game_instances.get(game_id)
        if existing_player_id and game and existing_player_id in game.players:
            return None  # reconnect: already a member, no re-check

        if room.is_saved and session_id and session_id in room.saved_sessions:
            if room.max_players is not None:
                if len(self.active_connections.get(game_id, {})) >= room.max_players:
                    return "room full"
            return None

        if not room.check_password(room_password):
            return "wrong password"
        if not room.is_public and not getattr(room, "allow_dungeon_faction", True) and faction == "dungeon":
            return "dungeon faction disabled"
        if room.max_players is not None:
            if len(self.active_connections.get(game_id, {})) >= room.max_players:
                return "room full"
        return None

    def _create_game_instance(self, game_id: str, seed) -> GameInstance:
        room = self.rooms.get(game_id)
        game_mode = getattr(room, "game_mode", GAME_MODE_REALTIME) if room else GAME_MODE_REALTIME
        cls = _GAME_MODE_CLASSES.get(game_mode, GameInstance)
        turn_timer = getattr(room, "turn_timer_seconds", DEFAULT_TURN_TIMER_SECONDS)
        game = cls(game_id, seed=seed, turn_timer_seconds=turn_timer)
        if room:
            game.change_difficulty(getattr(room, "difficulty", "normal"))
            game.set_challenges(getattr(room, "challenges", ""))
        return game

    def _start_fresh_game(self, game_id: str, seed) -> None:
        # A finished run (SPD Dungeon.win) is frozen; the next newcomer starts a
        # new instance. Sockets still showing the old result screen stay
        # registered but map to player ids the new instance doesn't know.
        self.game_instances[game_id] = self._create_game_instance(
            game_id,
            seed=(os.environ.get(PUBLIC_ROOM_SEED_ENV) if game_id == PUBLIC_ROOM_ID else (seed or None)),
        )
        for cache in (self.last_sent_floor, self.last_sent_items, self.last_sent_traps,
                      self.last_sent_plants, self.last_sent_player, self.last_sent_visible,
                      self.last_sent_mapped, self.last_sent_amulet):
            cache[game_id] = {}
        self.sessions[game_id] = {}
        self.disconnect_deadline[game_id] = {}
        self.retained_corpses.pop(game_id, None)

    async def connect(
        self,
        game_id: str,
        websocket: WebSocket,
        session_id: str,
        seed: str = "",
        claim_player_id: str = "",
        require_room: bool = False,
    ) -> Tuple[str, bool]:
        """Accept a connection and resolve its player identity.

        Returns (player_id, is_new). When the session already maps to a player
        still present in the game, we rebind to that existing hero (preserving
        inventory/HP/depth/position) instead of spawning a fresh one.
        """
        await websocket.accept()
        stale: List[WebSocket] = []
        async with self._get_room_lock(game_id):
            room = self.rooms.get(game_id)
            if room is None:
                if require_room:
                    raise RoomUnavailableError("room not found")
            elif room.is_expired():
                self._evict_expired_room(game_id)
                raise RoomUnavailableError("room not found")

            if game_id not in self.game_instances:
                if room is not None and room.is_saved:
                    loaded = await self._hydrate_room_locked(game_id)
                    if not loaded:
                        raise RoomUnavailableError("room not found")
                else:
                    self.active_connections[game_id] = {}
                    self._start_fresh_game(game_id, seed)
            else:
                finished = self.game_instances[game_id]
                if getattr(finished, "run_over", False) and session_id not in self.sessions.get(game_id, {}):
                    self._start_fresh_game(game_id, finished.seed_text)

            game = self.game_instances[game_id]
            self.active_connections.setdefault(game_id, {})
            self.sessions.setdefault(game_id, {})
            self.disconnect_deadline.setdefault(game_id, {})
            self.last_sent_floor.setdefault(game_id, {})

            existing_player_id = self.sessions[game_id].get(session_id)
            rebind_player_id: Optional[str] = None
            can_claim = (
                room is not None
                and not room.is_public
                and (room.is_saved or self.is_room_save_eligible(room, game))
            )
            if can_claim and claim_player_id and claim_player_id != existing_player_id:
                online_ids = set(self.active_connections[game_id].values())
                claimed = game.players.get(claim_player_id)
                if claimed is not None and claimed.is_alive and claim_player_id not in online_ids:
                    for old_sid in [
                        sid for sid, pid in list(self.sessions[game_id].items()) if pid == claim_player_id
                    ]:
                        self.sessions[game_id].pop(old_sid, None)
                    self.sessions[game_id][session_id] = claim_player_id
                    rebind_player_id = claim_player_id
            elif existing_player_id and existing_player_id in game.players:
                rebind_player_id = existing_player_id

            if rebind_player_id is not None:
                # Reconnect: rebind to the live hero and cancel its removal.
                player_id = rebind_player_id
                self.disconnect_deadline[game_id].pop(player_id, None)
                getattr(game, "_reaped_players", set()).discard(player_id)
                game.players[player_id].is_afk = False
                game.players[player_id].movement.stop()
                game.players[player_id].movement.last_processed_seq = 0
                if hasattr(game, "on_player_reconnect"):
                    game.on_player_reconnect(player_id)
                if hasattr(game, "mark_dirty"):
                    game.mark_dirty()
                # Re-open any subclass / armor-ability choice window that was up
                # when the player dropped (the choice isn't consumed by wearing
                # the mask/crown, so it survives the reconnect).
                game.reemit_pending_choices(player_id)
                # Force a fresh INIT (full grid/depth) on the next broadcast.
                self.last_sent_floor[game_id].pop(player_id, None)

                # Remove any stale WebSocket connections for this player before
                # registering the new one. If we don't, broadcast_state will try
                # to send state updates on the old socket (which may already be
                # closed or closing), causing RuntimeError: "Unexpected ASGI message
                # 'websocket.send', after sending 'websocket.close'".
                stale = [
                    ws
                    for ws in list(self.active_connections[game_id].keys())
                    if ws is not websocket and self.active_connections[game_id][ws] == player_id
                ]
                for ws in stale:
                    self.active_connections[game_id].pop(ws, None)

                self.active_connections[game_id][websocket] = player_id
                if room is not None:
                    room.idle_since = None
                    if room.is_saved:
                        self._refresh_room_meta_from_game(room, game, refresh_ttl=True)
                is_new = False
            else:
                player_id = str(uuid.uuid4())
                self.sessions[game_id][session_id] = player_id
                self.active_connections[game_id][websocket] = player_id
                if room is not None:
                    room.idle_since = None
                    if room.is_saved:
                        now_dt = datetime.now(timezone.utc).replace(microsecond=0)
                        room.last_played_at = format_utc_iso(now_dt)
                        room.expires_at = format_utc_iso(now_dt + timedelta(seconds=SAVED_ROOM_TTL_SECONDS))
                is_new = True

        for ws in stale:
            try:
                await ws.close(code=1000, reason="Replaced by new connection")
            except Exception:
                pass

        return player_id, is_new

    async def send_player_init(self, game_id: str, websocket: WebSocket, player_id: str, is_new: bool = True):
        game = self.game_instances[game_id]
        state = game.get_state(player_id)
        player = game.players.get(player_id)
        player_floor_id = player.floor_id if player is not None else game.depth
        floor = game._get_or_create_floor(player_floor_id)
        map_version = getattr(floor, "map_version", 0)
        items = state.get("items", [])
        self_player = state.get("self_player")

        init = InitMessage(
            player_id=player_id,
            is_new=is_new,
            depth=state.get("depth", floor_depth(player_floor_id)),
            branch=state.get("branch", getattr(floor, "branch", 0)),
            region=state.get("region", getattr(floor, "region", None)),
            grid=state["grid"],
            width=state["width"],
            height=state["height"],
            traps=state.get("traps", []),
            plants=state.get("plants", []),
            items=items,
            difficulty=game.difficulty,  # type: ignore[arg-type]
            custom_tiles=state.get("custom_tiles", []),
            custom_walls=state.get("custom_walls", []),
            torches=state.get("torches", []),
            entrance_pos=getattr(floor, 'entrance_pos', None),
            exit_pos=getattr(floor, 'exit_pos', None),
            branch_exit_pos=getattr(floor, 'branch_exit_pos', None),
            branch_entrance_pos=getattr(floor, 'branch_entrance_pos', None),
            self_player=self_player,
            game_mode=getattr(game, "game_mode", None),
            turn=game.turn_state_for(player_id),
            visited=pack_visited(floor, player_id),
        )
        game.mark_dirty()
        try:
            await websocket.send_json(init.model_dump(exclude_none=True))
            self.last_sent_floor.setdefault(game_id, {})[player_id] = (player_floor_id, map_version)
            self.last_sent_items.setdefault(game_id, {})[player_id] = items
            self.last_sent_traps.setdefault(game_id, {})[player_id] = state.get("traps", [])
            self.last_sent_plants.setdefault(game_id, {})[player_id] = state.get("plants", [])
            # Reset the FOV diff cursors: this INIT resets the client's fog
            # (initFloor wipes `discovered`), so the next STATE_UPDATE must ship
            # a full visible/mapped snapshot regardless of whether the FOV is
            # unchanged since the last connection (reconnect at the same spot).
            self.last_sent_visible.get(game_id, {}).pop(player_id, None)
            self.last_sent_mapped.get(game_id, {}).pop(player_id, None)
            self.last_sent_amulet.get(game_id, {}).pop(player_id, None)
            stripped_sp = _strip_transient_player_fields(self_player)
            if stripped_sp is not None:
                self.last_sent_player.setdefault(game_id, {})[player_id] = stripped_sp
        except Exception as e:
            logger.debug("Failed to send init message to player_id=%s: %s", player_id, e)

    async def listen_events(self, game_id: str, websocket: WebSocket, player_id: str):
        game = self.game_instances.get(game_id)
        if not game:
            return

        while True:
            data = await websocket.receive_text()
            try:
                message = CLIENT_MESSAGE_ADAPTER.validate_json(data)
            except ValidationError as e:
                logger.warning("Invalid WS message from %s: %s", player_id, e)
                continue

            await dispatcher.dispatch(game, player_id, message, websocket)


    def _mark_disconnected(self, game_id: str, player_id: str) -> None:
        """Mark a player's hero AFK with a reconnect-grace deadline so
        reap_expired_players eventually removes it. Safe to call from
        disconnect() (normal WebSocketDisconnect) or directly after the
        broadcast loop drops a dead connection that is no longer present in
        active_connections (abnormal close, e.g. a crashed tab)."""
        # A newer connection for this same hero may already be live -- e.g.
        # React StrictMode double-invokes the connect effect once in dev, so
        # a stale first socket's disconnect can arrive after a second socket
        # for the same session already rebound. Don't let that stale close
        # mark a still-connected hero AFK ("stuck as a ghost").
        if player_id in self.active_connections.get(game_id, {}).values():
            return
        # Keep the hero in the world during a grace window so the client can
        # reconnect (same session) and resume. The reaper removes it if not.
        game = self.game_instances.get(game_id)
        room = self.rooms.get(game_id)
        if game and player_id in game.players:
            player = game.players[player_id]
            player.movement.stop()
            # Ghost mode: non-solid, un-targetable, "(AFK)" tag client-side.
            player.is_afk = True
            if hasattr(game, "mark_dirty"):
                game.mark_dirty()
            if self.is_room_save_eligible(room, game):
                game._preserve_afk_players = True
                self.disconnect_deadline.get(game_id, {}).pop(player_id, None)
                if room is not None:
                    self._refresh_room_meta_from_game(room, game, refresh_ttl=False)
                    if not self.active_connections.get(game_id):
                        room.idle_since = time.monotonic()
                self.schedule_room_save(game_id)
            elif getattr(game, "run_over", False):
                self.disconnect_deadline.get(game_id, {}).pop(player_id, None)
            else:
                self.disconnect_deadline.setdefault(game_id, {})[player_id] = (
                    time.monotonic() + DISCONNECT_GRACE_SECONDS
                )

    def disconnect(self, game_id: str, websocket: WebSocket):
        if game_id not in self.active_connections:
            return
        if websocket in self.active_connections[game_id]:
            player_id = self.active_connections[game_id][websocket]
            del self.active_connections[game_id][websocket]
            self._mark_disconnected(game_id, player_id)

    def reap_expired_players(self, game_id: str):
        """Kill heroes whose reconnect grace window has elapsed."""
        deadlines = self.disconnect_deadline.get(game_id)
        if not deadlines:
            return
        room = self.rooms.get(game_id)
        game = self.game_instances.get(game_id)
        if self.is_room_save_eligible(room, game):
            game._preserve_afk_players = True
            deadlines.clear()
            return
        connected = set(self.active_connections.get(game_id, {}).values())
        now = time.monotonic()
        for player_id, deadline in list(deadlines.items()):
            if player_id in connected:
                # Reconnected since the deadline was set; clear it.
                deadlines.pop(player_id, None)
                continue
            if now < deadline:
                continue
            deadlines.pop(player_id, None)
            self.last_sent_floor.get(game_id, {}).pop(player_id, None)
            self.last_sent_items.get(game_id, {}).pop(player_id, None)
            self.last_sent_traps.get(game_id, {}).pop(player_id, None)
            self.last_sent_plants.get(game_id, {}).pop(player_id, None)
            self.last_sent_player.get(game_id, {}).pop(player_id, None)
            self.last_sent_visible.get(game_id, {}).pop(player_id, None)
            self.last_sent_mapped.get(game_id, {}).pop(player_id, None)
            self.last_sent_amulet.get(game_id, {}).pop(player_id, None)
            if game and player_id in game.players:
                player = game.players[player_id]
                # Didn't reconnect in time -- die for real (gear scatter, grave,
                # DEATH event) via the normal death path: the next update_tick()
                # (called right after this from broadcast_state) picks up
                # is_alive=False and not death_processed and runs _kill_player.
                # Leave the entity in game.players so a later reconnect on this
                # session rebinds to the dead hero and sees the death/score screen.
                if player.is_alive:
                    reaped = getattr(game, "_reaped_players", None)
                    if reaped is None:
                        reaped = set()
                        game._reaped_players = reaped
                    reaped.add(player_id)
                    player.hp = 0
                    player.is_downed = True
                    player.is_alive = False
                else:
                    game.record_leaderboard_run(
                        player,
                        victory=False,
                        armor_tier=getattr(game, "_death_armor_tier", {}).get(player.id),
                    )
                # Bound the corpses each game retains; drop the oldest beyond the
                # cap so abandoned runs can't pin their floors in memory forever.
                retained = self.retained_corpses.setdefault(game_id, [])
                retained.append(player_id)
                while len(retained) > MAX_RETAINED_CORPSES:
                    evicted_id = retained.pop(0)
                    evicted = game.players.pop(evicted_id, None)
                    if evicted is not None and not evicted.is_alive:
                        game.record_leaderboard_run(
                            evicted,
                            victory=False,
                            armor_tier=getattr(game, "_death_armor_tier", {}).get(evicted_id),
                        )

    def cleanup_if_empty(self, game_id: str):
        """Tear down a game once nobody is connected and no hero awaits reconnect."""
        if self.active_connections.get(game_id):
            return
        room = self.rooms.get(game_id)
        game = self.game_instances.get(game_id)
        if game is None and room and room.is_saved:
            return
        if self.is_room_save_eligible(room, game):
            return
        if self.disconnect_deadline.get(game_id):
            return
        # Dead heroes (AFK-reaped or otherwise) no longer get deleted from
        # game.players -- a corpse alone shouldn't keep an abandoned game
        # alive forever, so only a still-living hero blocks teardown here.
        if game and not getattr(game, "run_over", False) and any(p.is_alive for p in game.players.values()):
            return
        if game:
            death_tiers = getattr(game, "_death_armor_tier", {})
            for p in game.players.values():
                if not p.is_alive:
                    game.record_leaderboard_run(
                        p,
                        victory=False,
                        armor_tier=death_tiers.get(p.id),
                    )
        self._drop_room_memory(game_id)
        self._room_locks.pop(game_id, None)
        if game_id != PUBLIC_ROOM_ID:
            self.rooms.pop(game_id, None)
            if room and room.is_saved:
                room.is_saved = False
                schedule_room_store_task(self._delete_room_from_store_async(game_id))

    async def broadcast_state(self, game_id: str):
        if game_id in self.active_connections and game_id in self.game_instances:
            game = self.game_instances[game_id]
            room = self.rooms.get(game_id)
            if self.is_room_save_eligible(room, game) and not self.active_connections.get(game_id):
                return
            if not getattr(game, "run_over", False):
                game.update_tick()
            if room is not None and room.is_saved and not self.is_room_save_eligible(room, game):
                self._invalidate_saved_room(room)
            if not game.should_broadcast():
                return
            events = game.flush_events()

            connections_snapshot = list(self.active_connections[game_id].items())
            if not connections_snapshot:
                return

            import asyncio

            async def send_to_client(connection: WebSocket, player_id: str):
                if player_id not in game.players:
                    return None

                state = game.get_state(player_id)
                player_floor_id = game.players[player_id].floor_id
                floor = game._get_or_create_floor(player_floor_id)
                map_version = getattr(floor, "map_version", 0)
                previous = self.last_sent_floor.setdefault(game_id, {}).get(player_id)

                try:
                    if previous != (player_floor_id, map_version):
                        floor = game._get_or_create_floor(player_floor_id)
                        items = state.get("items", [])
                        self_player_init = state.get("self_player")
                        init = InitMessage(
                            depth=state.get("depth", floor_depth(player_floor_id)),
                            branch=state.get("branch", getattr(floor, "branch", 0)),
                            region=state.get("region", getattr(floor, "region", None)),
                            grid=state["grid"],
                            width=state["width"],
                            height=state["height"],
                            traps=state.get("traps", []),
                            plants=state.get("plants", []),
                            items=items,
                            difficulty=game.difficulty,  # type: ignore[arg-type]
                            custom_tiles=state.get("custom_tiles", []),
                            custom_walls=state.get("custom_walls", []),
                            torches=state.get("torches", []),
                            entrance_pos=getattr(floor, 'entrance_pos', None),
                            exit_pos=getattr(floor, 'exit_pos', None),
                            branch_exit_pos=getattr(floor, 'branch_exit_pos', None),
                            branch_entrance_pos=getattr(floor, 'branch_entrance_pos', None),
                            self_player=self_player_init,
                            game_mode=getattr(game, "game_mode", None),
                            visited=pack_visited(floor, player_id),
                        )
                        await connection.send_json(init.model_dump(exclude_none=True))
                        self.last_sent_floor[game_id][player_id] = (player_floor_id, map_version)
                        self.last_sent_items.setdefault(game_id, {})[player_id] = items
                        self.last_sent_traps.setdefault(game_id, {})[player_id] = state.get("traps", [])
                        self.last_sent_plants.setdefault(game_id, {})[player_id] = state.get("plants", [])
                        # Reset the FOV diff cursor so the next frame definitely
                        # ships a fresh visible/mapped snapshot (the client's fog
                        # is reset by initFloor on connect/floor change).
                        self.last_sent_visible.get(game_id, {}).pop(player_id, None)
                        self.last_sent_mapped.get(game_id, {}).pop(player_id, None)
                        stripped_sp_init = _strip_transient_player_fields(self_player_init)
                        if stripped_sp_init is not None:
                            self.last_sent_player.setdefault(game_id, {})[player_id] = stripped_sp_init

                    current_items = state.get("items", [])
                    last_items = self.last_sent_items.setdefault(game_id, {}).get(player_id)
                    if last_items is None or current_items != last_items:
                        items_payload = current_items
                        self.last_sent_items[game_id][player_id] = current_items
                    else:
                        items_payload = None

                    current_traps = state.get("traps", [])
                    last_traps = self.last_sent_traps.setdefault(game_id, {}).get(player_id)
                    if last_traps is None or current_traps != last_traps:
                        traps_payload = current_traps
                        self.last_sent_traps[game_id][player_id] = current_traps
                    else:
                        traps_payload = None

                    current_plants = state.get("plants", [])
                    last_plants = self.last_sent_plants.setdefault(game_id, {}).get(player_id)
                    if last_plants is None or current_plants != last_plants:
                        plants_payload = current_plants
                        self.last_sent_plants[game_id][player_id] = current_plants
                    else:
                        plants_payload = None

                    current_self_player = state.get("self_player")
                    stripped_current_sp = _strip_transient_player_fields(current_self_player)
                    last_sp = self.last_sent_player.setdefault(game_id, {}).get(player_id)

                    if stripped_current_sp is not None and (last_sp is None or stripped_current_sp != last_sp):
                        self_player_payload = current_self_player
                        self.last_sent_player[game_id][player_id] = stripped_current_sp
                    else:
                        self_player_payload = None

                    # Per-player event filter once; movement acks then split out.
                    filtered_events = game.filter_events_for_player(events, player_id)

                    # MOVE_RESULT fast lane: each player's own step confirmations
                    # go out as compact top-level messages ahead of the bulk
                    # frame (and are excluded from the frame's events, so the
                    # client never processes them twice). Step acks are then
                    # bounded by RTT instead of full-frame serialization -- the
                    # client's predictor notches one ack per step in real time
                    # instead of stalling its step buffer on frame latency.
                    move_acks = [e for e in filtered_events if e.get("type") == "MOVE_RESULT"]
                    frame_events = [e for e in filtered_events if e.get("type") != "MOVE_RESULT"]
                    for ack in move_acks:
                        await connection.send_json(MoveResultMessage(data=ack["data"]).model_dump(exclude_none=True))

                    # FOV diff: visible_tiles/mapped_tiles only change when the
                    # player moves (or a scroll/burst affects vision). Omitting
                    # them when unchanged turns a static screen into ~0 FOV bytes
                    # instead of re-serializing ~200 cells at 40Hz.
                    current_visible = state.get("visible_tiles", [])
                    last_visible = self.last_sent_visible.setdefault(game_id, {}).get(player_id)
                    if last_visible is None or current_visible != last_visible:
                        visible_payload = current_visible
                        self.last_sent_visible[game_id][player_id] = current_visible
                    else:
                        visible_payload = None

                    current_mapped = state.get("mapped_tiles", [])
                    last_mapped = self.last_sent_mapped.setdefault(game_id, {}).get(player_id)
                    if last_mapped is None or current_mapped != last_mapped:
                        mapped_payload = current_mapped
                        self.last_sent_mapped[game_id][player_id] = current_mapped
                    else:
                        mapped_payload = None

                    current_amulet = game.amulet_state_payload()
                    last_amulet = self.last_sent_amulet.setdefault(game_id, {}).get(player_id)
                    if last_amulet != current_amulet:
                        amulet_payload = current_amulet
                        self.last_sent_amulet[game_id][player_id] = current_amulet
                    else:
                        amulet_payload = None

                    update = StateUpdateMessage(
                        players=state["players"],
                        mobs=state["mobs"],
                        items=items_payload,
                        traps=traps_payload,
                        plants=plants_payload,
                        visible_tiles=visible_payload,
                        mapped_tiles=mapped_payload,
                        events=frame_events,
                        self_player=self_player_payload,
                        has_amulet=amulet_payload,
                        turn=game.turn_state_for(player_id),
                    )
                    await connection.send_json(update.model_dump(exclude_none=True))
                except (RuntimeError, Exception) as err:
                    # WebSocket is closed, closing, or encountered a transport error.
                    logger.debug("Failed broadcast send to player_id=%s: %s", player_id, err)
                    raise err
                return None

            tasks = [send_to_client(conn, pid) for conn, pid in connections_snapshot]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            dead_connections = []
            for (conn, pid), res in zip(connections_snapshot, results):
                if isinstance(res, Exception):
                    logger.debug("Cleanly dropping closed connection for player_id=%s", pid)
                    dead_connections.append((conn, pid))

            for conn, pid in dead_connections:
                if game_id in self.active_connections and conn in self.active_connections[game_id]:
                    del self.active_connections[game_id][conn]
                # The socket is already gone from active_connections here, so a
                # plain disconnect() call would no-op and the hero would stay
                # alive forever. Mark AFK directly so the normal grace window +
                # reaper apply to abnormal closes too.
                self._mark_disconnected(game_id, pid)

            game.on_broadcast_complete()


manager = ConnectionManager()
