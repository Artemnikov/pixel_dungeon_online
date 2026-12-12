import asyncio
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import uuid
from typing import Any, Coroutine, Dict, List, Optional, Set, Union

from pydantic import BaseModel, Field

from app.api.leaderboard import format_utc_iso, parse_utc_iso, utc_now_iso
from app.engine.game.constants import DEFAULT_TURN_TIMER_SECONDS, GAME_MODE_REALTIME

logger = logging.getLogger(__name__)

COLLECTION_NAME = "saved_rooms"
CHUNK_SIZE_BYTES = 700_000

_DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / ".saved_rooms"
_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]")


def _safe_filename(room_id: str) -> str:
    return _SAFE_NAME_RE.sub("_", room_id)


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


class SavedRoomMeta(BaseModel):
    room_id: str
    name: str
    password_salt: Optional[str] = None
    password_hash: Optional[str] = None
    max_players: Optional[int] = None
    allow_dungeon_faction: bool = True
    game_mode: str = GAME_MODE_REALTIME
    turn_timer_seconds: float = DEFAULT_TURN_TIMER_SECONDS
    difficulty: str = "normal"
    challenges: str = ""
    max_depth: int = 1
    saved_heroes: List[Dict[str, Any]] = Field(default_factory=list)
    saved_sessions: Dict[str, str] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)
    last_played_at: str = Field(default_factory=utc_now_iso)
    expires_at: str = Field(default_factory=utc_now_iso)
    schema_version: int = 1
    snapshot_id: str = ""
    chunk_count: int = 0
    payload_bytes: int = 0


class RoomStore:
    async def save_room(self, meta: SavedRoomMeta, payload: bytes) -> None:
        raise NotImplementedError

    async def list_rooms(self) -> List[SavedRoomMeta]:
        raise NotImplementedError

    async def load_snapshot(
        self,
        room_id: str,
        *,
        snapshot_id: Optional[str] = None,
        chunk_count: Optional[int] = None,
    ) -> Optional[bytes]:
        raise NotImplementedError

    async def delete_room(self, room_id: str) -> None:
        raise NotImplementedError


class DisabledRoomStore(RoomStore):
    async def save_room(self, meta: SavedRoomMeta, payload: bytes) -> None:
        return

    async def list_rooms(self) -> List[SavedRoomMeta]:
        return []

    async def load_snapshot(
        self,
        room_id: str,
        *,
        snapshot_id: Optional[str] = None,
        chunk_count: Optional[int] = None,
    ) -> Optional[bytes]:
        return None

    async def delete_room(self, room_id: str) -> None:
        return


class InMemoryRoomStore(RoomStore):
    def __init__(self) -> None:
        self._metas: Dict[str, SavedRoomMeta] = {}
        self._payloads: Dict[str, bytes] = {}

    async def save_room(self, meta: SavedRoomMeta, payload: bytes) -> None:
        self._metas[meta.room_id] = meta.model_copy(deep=True)
        self._payloads[meta.room_id] = bytes(payload)

    async def list_rooms(self) -> List[SavedRoomMeta]:
        return [m.model_copy(deep=True) for m in self._metas.values()]

    async def load_snapshot(
        self,
        room_id: str,
        *,
        snapshot_id: Optional[str] = None,
        chunk_count: Optional[int] = None,
    ) -> Optional[bytes]:
        return self._payloads.get(room_id)

    async def delete_room(self, room_id: str) -> None:
        self._metas.pop(room_id, None)
        self._payloads.pop(room_id, None)


class LocalFileRoomStore(RoomStore):
    def __init__(self, directory: Optional[Union[str, Path]] = None) -> None:
        if directory is not None:
            self._dir = Path(directory)
        else:
            env_dir = os.environ.get("ROOM_STORE_DIR", "").strip()
            self._dir = Path(env_dir) if env_dir else _DEFAULT_STORE_DIR

    def _meta_path(self, room_id: str) -> Path:
        return self._dir / f"{_safe_filename(room_id)}.meta.json"

    def _snap_path(self, room_id: str) -> Path:
        return self._dir / f"{_safe_filename(room_id)}.snap.zlib"

    def _save_sync(self, meta: SavedRoomMeta, payload: bytes) -> None:
        _atomic_write_bytes(self._snap_path(meta.room_id), payload)
        meta_bytes = json.dumps(meta.model_dump(), ensure_ascii=False).encode("utf-8")
        _atomic_write_bytes(self._meta_path(meta.room_id), meta_bytes)

    async def save_room(self, meta: SavedRoomMeta, payload: bytes) -> None:
        await asyncio.to_thread(self._save_sync, meta, payload)

    def _list_sync(self) -> List[SavedRoomMeta]:
        if not self._dir.exists():
            return []
        result: List[SavedRoomMeta] = []
        for path in sorted(self._dir.glob("*.meta.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                result.append(SavedRoomMeta(**raw))
            except Exception as exc:
                logger.warning("Skipping invalid room metadata file %s: %s", path, exc)
        return result

    async def list_rooms(self) -> List[SavedRoomMeta]:
        return await asyncio.to_thread(self._list_sync)

    def _load_sync(self, room_id: str) -> Optional[bytes]:
        path = self._snap_path(room_id)
        if not path.exists():
            return None
        try:
            return path.read_bytes()
        except OSError as exc:
            logger.warning("Failed reading room snapshot %s: %s", path, exc)
            return None

    async def load_snapshot(
        self,
        room_id: str,
        *,
        snapshot_id: Optional[str] = None,
        chunk_count: Optional[int] = None,
    ) -> Optional[bytes]:
        return await asyncio.to_thread(self._load_sync, room_id)

    def _delete_sync(self, room_id: str) -> None:
        for path in (self._meta_path(room_id), self._snap_path(room_id)):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Failed deleting room file %s: %s", path, exc)

    async def delete_room(self, room_id: str) -> None:
        await asyncio.to_thread(self._delete_sync, room_id)


class FirestoreRoomStore(RoomStore):
    def __init__(
        self,
        client: Any = None,
        *,
        collection_name: str = COLLECTION_NAME,
        chunk_size: int = CHUNK_SIZE_BYTES,
    ) -> None:
        self._client = client
        self._collection_name = collection_name
        self._chunk_size = chunk_size

    def _get_client(self) -> Any:
        if self._client is None:
            from google.cloud import firestore

            self._client = firestore.AsyncClient()
        return self._client

    def _doc_to_meta(self, doc: Any) -> Optional[SavedRoomMeta]:
        raw = doc.to_dict()
        if not raw:
            return None
        data = dict(raw)
        if not data.get("room_id"):
            data["room_id"] = doc.id
        for ts_field in ("created_at", "last_played_at", "expires_at"):
            val = data.get(ts_field)
            if isinstance(val, datetime):
                data[ts_field] = format_utc_iso(val)
        try:
            return SavedRoomMeta(**data)
        except Exception as exc:
            logger.warning("Skipping invalid saved room doc id=%s: %s", getattr(doc, "id", None), exc)
            return None

    async def save_room(self, meta: SavedRoomMeta, payload: bytes) -> None:
        client = self._get_client()
        snapshot_id = meta.snapshot_id or uuid.uuid4().hex
        chunks = [
            payload[i : i + self._chunk_size]
            for i in range(0, len(payload), self._chunk_size)
        ] or [b""]
        chunk_count = len(chunks)

        doc_ref = client.collection(self._collection_name).document(meta.room_id)
        chunks_col = doc_ref.collection("chunks")

        for idx, chunk in enumerate(chunks):
            await chunks_col.document(f"{snapshot_id}_{idx}").set(
                {
                    "snapshot_id": snapshot_id,
                    "index": idx,
                    "data": chunk,
                }
            )

        updated_meta = meta.model_copy(
            update={
                "snapshot_id": snapshot_id,
                "chunk_count": chunk_count,
                "payload_bytes": len(payload),
            }
        )
        data = updated_meta.model_dump()
        for ts_field in ("created_at", "last_played_at", "expires_at"):
            data[ts_field] = parse_utc_iso(data[ts_field])
        await doc_ref.set(data)

        prefix = f"{snapshot_id}_"
        try:
            chunk_query = chunks_col.select([]) if hasattr(chunks_col, "select") else chunks_col
            async for old_doc in chunk_query.stream():
                if not old_doc.id.startswith(prefix):
                    await chunks_col.document(old_doc.id).delete()
        except Exception:
            logger.exception("Failed cleaning up old chunks for room_id=%s", meta.room_id)

    async def list_rooms(self) -> List[SavedRoomMeta]:
        try:
            client = self._get_client()
            col = client.collection(self._collection_name)
            rooms: List[SavedRoomMeta] = []
            async for doc in col.stream():
                parsed = self._doc_to_meta(doc)
                if parsed is not None:
                    rooms.append(parsed)
            return rooms
        except Exception:
            logger.exception("Failed listing saved rooms from Firestore")
            return []

    async def load_snapshot(
        self,
        room_id: str,
        *,
        snapshot_id: Optional[str] = None,
        chunk_count: Optional[int] = None,
    ) -> Optional[bytes]:
        try:
            client = self._get_client()
            doc_ref = client.collection(self._collection_name).document(room_id)
            if not snapshot_id or not chunk_count:
                meta_doc = await doc_ref.get()
                if not getattr(meta_doc, "exists", True):
                    return None
                raw = meta_doc.to_dict()
                if not raw:
                    return None
                snapshot_id = raw.get("snapshot_id")
                chunk_count = int(raw.get("chunk_count") or 0)
            if not snapshot_id or chunk_count <= 0:
                return None

            chunks_col = doc_ref.collection("chunks")
            parts: List[bytes] = []
            for idx in range(chunk_count):
                chunk_doc = await chunks_col.document(f"{snapshot_id}_{idx}").get()
                if not getattr(chunk_doc, "exists", True):
                    logger.warning(
                        "Missing chunk %s_%d for room_id=%s", snapshot_id, idx, room_id
                    )
                    return None
                chunk_raw = chunk_doc.to_dict()
                if not chunk_raw or "data" not in chunk_raw:
                    logger.warning(
                        "Malformed chunk %s_%d for room_id=%s", snapshot_id, idx, room_id
                    )
                    return None
                parts.append(bytes(chunk_raw["data"]))
            return b"".join(parts)
        except Exception:
            logger.exception("Failed loading snapshot for room_id=%s", room_id)
            return None

    async def delete_room(self, room_id: str) -> None:
        try:
            client = self._get_client()
            doc_ref = client.collection(self._collection_name).document(room_id)
            chunks_col = doc_ref.collection("chunks")
            chunk_query = chunks_col.select([]) if hasattr(chunks_col, "select") else chunks_col
            async for chunk_doc in chunk_query.stream():
                await chunks_col.document(chunk_doc.id).delete()
            await doc_ref.delete()
        except Exception:
            logger.exception("Failed deleting saved room room_id=%s", room_id)


_store: Optional[RoomStore] = None
_background_tasks: Set[asyncio.Task] = set()


def create_room_store() -> RoomStore:
    backend = os.environ.get("ROOM_STORE_BACKEND", "auto").strip().lower() or "auto"
    if backend == "disabled":
        return DisabledRoomStore()
    if backend == "memory":
        return InMemoryRoomStore()
    if backend == "file":
        return LocalFileRoomStore()
    if backend == "firestore":
        return FirestoreRoomStore()
    if backend == "auto":
        if os.environ.get("K_SERVICE") or os.environ.get("FIRESTORE_EMULATOR_HOST"):
            return FirestoreRoomStore()
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return InMemoryRoomStore()
        return LocalFileRoomStore()
    logger.warning("Unknown ROOM_STORE_BACKEND=%r, falling back to file", backend)
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return InMemoryRoomStore()
    return LocalFileRoomStore()


def get_room_store() -> RoomStore:
    global _store
    if _store is None:
        _store = create_room_store()
    return _store


def set_room_store(store: Optional[RoomStore]) -> None:
    global _store
    _store = store


def _on_task_done(task: asyncio.Task) -> None:
    _background_tasks.discard(task)
    try:
        exc = task.exception()
    except asyncio.CancelledError:
        return
    if exc is not None:
        logger.error("Room store background task failed: %s", exc, exc_info=exc)


def schedule_room_store_task(coro: Coroutine[Any, Any, Any]) -> Optional[asyncio.Task]:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is None or not loop.is_running():
        coro.close()
        return None
    task = loop.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_on_task_done)
    return task


async def flush_room_saves(timeout: float = 10.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while _background_tasks:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            break
        tasks = list(_background_tasks)
        await asyncio.wait(tasks, timeout=remaining)
