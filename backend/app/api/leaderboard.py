import asyncio
from datetime import datetime, timedelta, timezone
import logging
import os
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel

logger = logging.getLogger(__name__)

COLLECTION_NAME = "leaderboard"
DEFAULT_CACHE_TTL_SECONDS = 30.0
IN_MEMORY_MAX_ENTRIES = 500
WEEK_QUERY_LIMIT = 500


def utc_now_iso() -> str:
    return format_utc_iso(datetime.now(timezone.utc).replace(microsecond=0))


def format_utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def parse_utc_iso(value: Any) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    raw = str(value).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class LeaderboardEntry(BaseModel):
    id: str
    player_name: str
    class_type: str
    subclass: Optional[str] = None
    armor_tier: int = 0
    score: int
    depth: int
    level: int
    kills: int
    gold: int
    difficulty: str
    challenges: int = 0
    victory: bool = False
    victory_kind: Optional[str] = None
    death_cause: Optional[str] = None
    game_mode: str = "realtime"
    respawns_used: int = 0
    created_at: str


class LeaderboardStore:
    async def record(self, entry: LeaderboardEntry) -> None:
        raise NotImplementedError

    async def query(
        self,
        *,
        period: str = "all",
        difficulty: str = "all",
        limit: int = 50,
    ) -> List[LeaderboardEntry]:
        raise NotImplementedError


class DisabledLeaderboardStore(LeaderboardStore):
    async def record(self, entry: LeaderboardEntry) -> None:
        return

    async def query(
        self,
        *,
        period: str = "all",
        difficulty: str = "all",
        limit: int = 50,
    ) -> List[LeaderboardEntry]:
        return []


class InMemoryLeaderboardStore(LeaderboardStore):
    def __init__(self, max_entries: int = IN_MEMORY_MAX_ENTRIES):
        self._max_entries = max_entries
        self._entries: List[LeaderboardEntry] = []

    def record_sync(self, entry: LeaderboardEntry) -> None:
        self._entries = [e for e in self._entries if e.id != entry.id]
        self._entries.append(entry)
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries:]

    async def record(self, entry: LeaderboardEntry) -> None:
        self.record_sync(entry)

    async def query(
        self,
        *,
        period: str = "all",
        difficulty: str = "all",
        limit: int = 50,
    ) -> List[LeaderboardEntry]:
        entries = list(self._entries)
        if period == "week":
            cutoff = datetime.now(timezone.utc) - timedelta(days=7)
            entries = [e for e in entries if parse_utc_iso(e.created_at) >= cutoff]
        if difficulty != "all":
            entries = [e for e in entries if e.difficulty == difficulty]
        entries.sort(key=lambda e: (-e.score, -parse_utc_iso(e.created_at).timestamp()))
        return entries[:limit]


class FirestoreLeaderboardStore(LeaderboardStore):
    def __init__(
        self,
        client: Any = None,
        *,
        collection_name: str = COLLECTION_NAME,
        cache_ttl: float = DEFAULT_CACHE_TTL_SECONDS,
    ):
        self._client = client
        self._collection_name = collection_name
        self._cache_ttl = cache_ttl
        self._cache: Dict[Tuple[str, str, int], Tuple[float, List[LeaderboardEntry]]] = {}

    def _get_client(self) -> Any:
        if self._client is None:
            from google.cloud import firestore

            self._client = firestore.AsyncClient()
        return self._client

    def _doc_to_entry(self, doc: Any) -> Optional[LeaderboardEntry]:
        raw = doc.to_dict()
        if not raw:
            return None
        data = dict(raw)
        if not data.get("id"):
            data["id"] = doc.id
        created_at = data.get("created_at")
        if isinstance(created_at, datetime):
            data["created_at"] = format_utc_iso(created_at)
        try:
            return LeaderboardEntry(**data)
        except Exception as exc:
            logger.warning("Skipping invalid leaderboard doc id=%s: %s", getattr(doc, "id", None), exc)
            return None

    async def record(self, entry: LeaderboardEntry) -> None:
        try:
            client = self._get_client()
            data = entry.model_dump()
            data["created_at"] = parse_utc_iso(entry.created_at)
            await client.collection(self._collection_name).document(entry.id).set(data)
            self._cache.clear()
        except Exception:
            logger.exception("Failed to record leaderboard entry id=%s", entry.id)

    async def query(
        self,
        *,
        period: str = "all",
        difficulty: str = "all",
        limit: int = 50,
    ) -> List[LeaderboardEntry]:
        cache_key = (period, difficulty, limit)
        now = time.monotonic()
        cached = self._cache.get(cache_key)
        if cached is not None and (now - cached[0]) < self._cache_ttl:
            return list(cached[1])

        try:
            from google.cloud.firestore import FieldFilter, Query

            client = self._get_client()
            col = client.collection(self._collection_name)

            if period == "week":
                cutoff_dt = datetime.now(timezone.utc) - timedelta(days=7)
                q = (
                    col.where(filter=FieldFilter("created_at", ">=", cutoff_dt))
                    .order_by("created_at", direction=Query.DESCENDING)
                    .limit(WEEK_QUERY_LIMIT)
                )
            elif difficulty != "all":
                q = (
                    col.where(filter=FieldFilter("difficulty", "==", difficulty))
                    .order_by("score", direction=Query.DESCENDING)
                    .limit(limit)
                )
            else:
                q = col.order_by("score", direction=Query.DESCENDING).limit(limit)

            entries: List[LeaderboardEntry] = []
            async for doc in q.stream():
                parsed = self._doc_to_entry(doc)
                if parsed is not None:
                    entries.append(parsed)

            if period == "week":
                if difficulty != "all":
                    entries = [e for e in entries if e.difficulty == difficulty]
                entries.sort(key=lambda e: (-e.score, -parse_utc_iso(e.created_at).timestamp()))
                entries = entries[:limit]

            self._cache[cache_key] = (time.monotonic(), list(entries))
            return entries
        except Exception:
            logger.exception(
                "Failed to query leaderboard (period=%s, difficulty=%s, limit=%s)",
                period,
                difficulty,
                limit,
            )
            return []


_store: Optional[LeaderboardStore] = None
_background_tasks: Set[asyncio.Task] = set()


def create_leaderboard_store() -> LeaderboardStore:
    backend = os.environ.get("LEADERBOARD_BACKEND", "auto").strip().lower() or "auto"
    if backend == "disabled":
        return DisabledLeaderboardStore()
    if backend == "memory":
        return InMemoryLeaderboardStore()
    if backend == "firestore":
        return FirestoreLeaderboardStore()
    if backend == "auto":
        if os.environ.get("K_SERVICE") or os.environ.get("FIRESTORE_EMULATOR_HOST"):
            return FirestoreLeaderboardStore()
        return InMemoryLeaderboardStore()
    logger.warning("Unknown LEADERBOARD_BACKEND=%r, falling back to memory", backend)
    return InMemoryLeaderboardStore()


def get_leaderboard_store() -> LeaderboardStore:
    global _store
    if _store is None:
        _store = create_leaderboard_store()
    return _store


def set_leaderboard_store(store: Optional[LeaderboardStore]) -> None:
    global _store
    _store = store


def _on_record_task_done(task: asyncio.Task) -> None:
    _background_tasks.discard(task)
    try:
        exc = task.exception()
    except asyncio.CancelledError:
        return
    if exc is not None:
        logger.error("Leaderboard record task failed: %s", exc, exc_info=exc)


def schedule_record_run(entry: LeaderboardEntry) -> None:
    store = get_leaderboard_store()
    if isinstance(store, DisabledLeaderboardStore):
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is not None and loop.is_running():
        task = loop.create_task(store.record(entry))
        _background_tasks.add(task)
        task.add_done_callback(_on_record_task_done)
        return
    if isinstance(store, InMemoryLeaderboardStore):
        store.record_sync(entry)
        return
    logger.warning(
        "No running asyncio loop to record leaderboard entry id=%s on %s",
        entry.id,
        type(store).__name__,
    )


async def flush_leaderboard_writes(timeout: float = 5.0) -> None:
    tasks = list(_background_tasks)
    if not tasks:
        return
    await asyncio.wait(tasks, timeout=timeout)
