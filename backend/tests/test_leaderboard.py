import asyncio
from datetime import datetime, timedelta, timezone
import json
import time
from typing import Any, List, Optional

import pytest
from google.cloud.firestore import FieldFilter, Query

from app.api.connection_manager import ConnectionManager
from app.api.leaderboard import (
    DisabledLeaderboardStore,
    FirestoreLeaderboardStore,
    InMemoryLeaderboardStore,
    LeaderboardEntry,
    LeaderboardStore,
    _background_tasks,
    create_leaderboard_store,
    flush_leaderboard_writes,
    format_utc_iso,
    schedule_record_run,
    set_leaderboard_store,
)
from app.engine.entities.base import Faction
from app.engine.entities.items.consumables import Amulet, Ankh
from app.engine.entities.items.equip import PlateArmor, ScaleArmor
from app.engine.entities.player import CharacterClass, Difficulty
from app.engine.entities.subclasses import Subclass
from app.engine.game.amulet_flow import VICTORY_KIND_ASCENDED
from app.engine.game.constants import PUBLIC_ROOM_ID, RESPAWN_MAX_USES
from app.engine.manager import GameInstance
from app.main import app


def _make_entry(**overrides) -> LeaderboardEntry:
    now_iso = format_utc_iso(datetime.now(timezone.utc).replace(microsecond=0))
    base = {
        "id": "entry-1",
        "player_name": "Hero",
        "class_type": "warrior",
        "subclass": "berserker",
        "armor_tier": 3,
        "score": 5000,
        "depth": 10,
        "level": 12,
        "kills": 40,
        "gold": 1200,
        "difficulty": "normal",
        "challenges": 0,
        "victory": False,
        "victory_kind": None,
        "death_cause": "gnoll",
        "game_mode": "realtime",
        "respawns_used": 0,
        "created_at": now_iso,
    }
    base.update(overrides)
    return LeaderboardEntry(**base)


@pytest.fixture(autouse=True)
def isolated_leaderboard_store():
    store = InMemoryLeaderboardStore()
    set_leaderboard_store(store)
    yield store
    set_leaderboard_store(None)


def _asgi_get(path: str, query_string: str = ""):
    async def _call():
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": query_string.encode("ascii"),
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }
        status_code = None
        body_chunks: List[bytes] = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            elif message["type"] == "http.response.body":
                body_chunks.append(message.get("body", b""))

        await app(scope, receive, send)
        raw_body = b"".join(body_chunks)
        return status_code, json.loads(raw_body.decode("utf-8"))

    return asyncio.run(_call())


# --- Backend selection -------------------------------------------------------


def test_backend_selection(monkeypatch):
    monkeypatch.delenv("LEADERBOARD_BACKEND", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    assert isinstance(create_leaderboard_store(), InMemoryLeaderboardStore)

    monkeypatch.setenv("K_SERVICE", "opd-backend")
    assert isinstance(create_leaderboard_store(), FirestoreLeaderboardStore)

    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "localhost:8080")
    assert isinstance(create_leaderboard_store(), FirestoreLeaderboardStore)

    monkeypatch.setenv("LEADERBOARD_BACKEND", "memory")
    assert isinstance(create_leaderboard_store(), InMemoryLeaderboardStore)

    monkeypatch.setenv("LEADERBOARD_BACKEND", "disabled")
    disabled = create_leaderboard_store()
    assert isinstance(disabled, DisabledLeaderboardStore)
    asyncio.run(disabled.record(_make_entry()))
    assert asyncio.run(disabled.query()) == []

    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    monkeypatch.setenv("LEADERBOARD_BACKEND", "firestore")
    assert isinstance(create_leaderboard_store(), FirestoreLeaderboardStore)


# --- InMemoryLeaderboardStore ------------------------------------------------


def test_in_memory_store_sorting_filtering_and_limit():
    store = InMemoryLeaderboardStore()
    now = datetime.now(timezone.utc).replace(microsecond=0)

    e_old_high = _make_entry(
        id="old-high",
        score=9000,
        difficulty="hard",
        created_at=format_utc_iso(now - timedelta(days=10)),
    )
    e_recent_tie_older = _make_entry(
        id="tie-older",
        score=5000,
        difficulty="normal",
        created_at=format_utc_iso(now - timedelta(hours=5)),
    )
    e_recent_tie_newer = _make_entry(
        id="tie-newer",
        score=5000,
        difficulty="normal",
        created_at=format_utc_iso(now - timedelta(hours=1)),
    )
    e_recent_hard = _make_entry(
        id="recent-hard",
        score=7000,
        difficulty="hard",
        created_at=format_utc_iso(now - timedelta(days=2)),
    )

    for entry in (e_old_high, e_recent_tie_older, e_recent_tie_newer, e_recent_hard):
        asyncio.run(store.record(entry))

    all_entries = asyncio.run(store.query(period="all", difficulty="all", limit=50))
    assert [e.id for e in all_entries] == ["old-high", "recent-hard", "tie-newer", "tie-older"]

    week_entries = asyncio.run(store.query(period="week", difficulty="all", limit=50))
    assert [e.id for e in week_entries] == ["recent-hard", "tie-newer", "tie-older"]

    hard_entries = asyncio.run(store.query(period="all", difficulty="hard", limit=50))
    assert [e.id for e in hard_entries] == ["old-high", "recent-hard"]

    week_hard = asyncio.run(store.query(period="week", difficulty="hard", limit=50))
    assert [e.id for e in week_hard] == ["recent-hard"]

    limited = asyncio.run(store.query(period="all", difficulty="all", limit=2))
    assert [e.id for e in limited] == ["old-high", "recent-hard"]


def test_in_memory_store_caps_at_500_entries():
    store = InMemoryLeaderboardStore()
    for i in range(520):
        store.record_sync(_make_entry(id=f"e-{i}", score=i + 1))
    all_entries = asyncio.run(store.query(limit=600))
    assert len(all_entries) == 500
    assert all_entries[0].id == "e-519"


# --- FirestoreLeaderboardStore (mocked async client) -------------------------


class _FakeDocSnapshot:
    def __init__(self, doc_id: str, data: dict):
        self.id = doc_id
        self._data = data

    def to_dict(self):
        return dict(self._data)


class _FakeAsyncQuery:
    def __init__(self, parent: "_FakeCollection", ops: Optional[List[tuple]] = None):
        self._parent = parent
        self._ops = list(ops or [])

    def where(self, *, filter: Any):
        return _FakeAsyncQuery(self._parent, self._ops + [("where", filter)])

    def order_by(self, field: str, *, direction: str):
        return _FakeAsyncQuery(self._parent, self._ops + [("order_by", field, direction)])

    def limit(self, count: int):
        return _FakeAsyncQuery(self._parent, self._ops + [("limit", count)])

    def stream(self):
        self._parent.recorded_queries.append(list(self._ops))
        if self._parent.raise_on_query:
            async def _failing():
                raise RuntimeError("firestore unavailable")
                yield  # pragma: no cover

            return _failing()

        docs = list(self._parent.query_docs)

        async def _gen():
            for d in docs:
                yield d

        return _gen()


class _FakeDocRef:
    def __init__(self, parent: "_FakeCollection", doc_id: str):
        self._parent = parent
        self._doc_id = doc_id

    async def set(self, data: dict):
        if self._parent.raise_on_write:
            raise RuntimeError("firestore write failed")
        self._parent.written[self._doc_id] = dict(data)


class _FakeCollection(_FakeAsyncQuery):
    def __init__(self, name: str):
        super().__init__(self, [])
        self.name = name
        self.written: dict[str, dict] = {}
        self.recorded_queries: List[List[tuple]] = []
        self.query_docs: List[_FakeDocSnapshot] = []
        self.raise_on_query = False
        self.raise_on_write = False

    def document(self, doc_id: str) -> _FakeDocRef:
        return _FakeDocRef(self, doc_id)


class _FakeFirestoreClient:
    def __init__(self):
        self.collections: dict[str, _FakeCollection] = {}

    def collection(self, name: str) -> _FakeCollection:
        if name not in self.collections:
            self.collections[name] = _FakeCollection(name)
        return self.collections[name]


def _entry_to_firestore_doc(entry: LeaderboardEntry) -> _FakeDocSnapshot:
    data = entry.model_dump()
    dt = datetime.fromisoformat(entry.created_at.replace("Z", "+00:00"))
    data["created_at"] = dt
    return _FakeDocSnapshot(entry.id, data)


def test_firestore_store_record_and_queries(monkeypatch):
    client = _FakeFirestoreClient()
    store = FirestoreLeaderboardStore(client=client, cache_ttl=30.0)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    e1 = _make_entry(id="doc-1", score=8000, difficulty="hard", created_at=format_utc_iso(now - timedelta(hours=2)))
    e2 = _make_entry(id="doc-2", score=9500, difficulty="normal", created_at=format_utc_iso(now - timedelta(hours=1)))
    e3 = _make_entry(id="doc-3", score=8000, difficulty="hard", created_at=format_utc_iso(now - timedelta(minutes=30)))

    asyncio.run(store.record(e1))
    col = client.collections["leaderboard"]
    assert "doc-1" in col.written
    assert isinstance(col.written["doc-1"]["created_at"], datetime)
    assert col.written["doc-1"]["created_at"].tzinfo == timezone.utc
    assert col.written["doc-1"]["score"] == 8000

    # 1. period="all", difficulty="all"
    col.query_docs = [_entry_to_firestore_doc(e2), _entry_to_firestore_doc(e1)]
    res_all = asyncio.run(store.query(period="all", difficulty="all", limit=25))
    assert [e.id for e in res_all] == ["doc-2", "doc-1"]
    assert res_all[0].created_at.endswith("Z")
    assert col.recorded_queries[-1] == [
        ("order_by", "score", Query.DESCENDING),
        ("limit", 25),
    ]

    # 2. period="all", difficulty="hard"
    col.query_docs = [_entry_to_firestore_doc(e1)]
    res_all_hard = asyncio.run(store.query(period="all", difficulty="hard", limit=10))
    assert [e.id for e in res_all_hard] == ["doc-1"]
    q_ops = col.recorded_queries[-1]
    assert q_ops[0][0] == "where"
    assert isinstance(q_ops[0][1], FieldFilter)
    assert (q_ops[0][1].field_path, q_ops[0][1].op_string, q_ops[0][1].value) == ("difficulty", "==", "hard")
    assert q_ops[1] == ("order_by", "score", Query.DESCENDING)
    assert q_ops[2] == ("limit", 10)

    # 3. period="week", difficulty="all" -> sorts by (-score, -created_at) and slices
    col.query_docs = [
        _entry_to_firestore_doc(e1),
        _entry_to_firestore_doc(e2),
        _entry_to_firestore_doc(e3),
    ]
    res_week = asyncio.run(store.query(period="week", difficulty="all", limit=2))
    assert [e.id for e in res_week] == ["doc-2", "doc-3"]
    q_ops = col.recorded_queries[-1]
    assert q_ops[0][0] == "where"
    assert q_ops[0][1].field_path == "created_at"
    assert q_ops[0][1].op_string == ">="
    assert isinstance(q_ops[0][1].value, datetime)
    assert q_ops[1] == ("order_by", "created_at", Query.DESCENDING)
    assert q_ops[2] == ("limit", 500)

    # 4. period="week", difficulty="hard" -> filters difficulty in Python
    res_week_hard = asyncio.run(store.query(period="week", difficulty="hard", limit=10))
    assert [e.id for e in res_week_hard] == ["doc-3", "doc-1"]
    q_ops = col.recorded_queries[-1]
    assert len([op for op in q_ops if op[0] == "where"]) == 1
    assert q_ops[0][1].field_path == "created_at"


def test_firestore_store_cache_and_invalidation(monkeypatch):
    client = _FakeFirestoreClient()
    store = FirestoreLeaderboardStore(client=client, cache_ttl=30.0)
    col = client.collection("leaderboard")
    e1 = _make_entry(id="cached-1", score=4000)
    col.query_docs = [_entry_to_firestore_doc(e1)]

    fake_now = [100.0]
    monkeypatch.setattr("app.api.leaderboard.time.monotonic", lambda: fake_now[0])

    r1 = asyncio.run(store.query(period="all", difficulty="all", limit=10))
    assert len(r1) == 1
    assert len(col.recorded_queries) == 1

    # Within 30s -> cache hit, no new Firestore query
    fake_now[0] = 120.0
    r2 = asyncio.run(store.query(period="all", difficulty="all", limit=10))
    assert len(r2) == 1
    assert len(col.recorded_queries) == 1

    # After 30s -> cache expired, queries again
    fake_now[0] = 131.0
    r3 = asyncio.run(store.query(period="all", difficulty="all", limit=10))
    assert len(r3) == 1
    assert len(col.recorded_queries) == 2

    # record() invalidates cache immediately
    asyncio.run(store.record(_make_entry(id="cached-2", score=6000)))
    r4 = asyncio.run(store.query(period="all", difficulty="all", limit=10))
    assert len(r4) == 1
    assert len(col.recorded_queries) == 3


def test_firestore_store_graceful_errors():
    client = _FakeFirestoreClient()
    store = FirestoreLeaderboardStore(client=client)
    col = client.collection("leaderboard")
    col.raise_on_write = True
    col.raise_on_query = True

    asyncio.run(store.record(_make_entry(id="err-1")))
    assert asyncio.run(store.query()) == []


# --- GameInstance hooks & qualification -------------------------------------


def test_final_death_records_once_with_pre_scatter_armor_tier(isolated_leaderboard_store):
    game = GameInstance("hard-run")
    game.difficulty = Difficulty.HARD
    player = game.add_player("p1", "Knight", CharacterClass.WARRIOR)
    player.level = 8
    player.floors_explored = 6
    player.kills_count = 25
    player.gold_collected = 400
    player.subclass_info.subclass = Subclass.BERSERKER
    player.belongings.armor = PlateArmor(id="plate-1")
    player.death_cause = "skeleton"

    floor = game._get_or_create_floor(player.floor_id)
    player.hp = 0
    player.is_alive = False
    game._kill_player(player, floor, player.floor_id)

    # Armor was scattered on final death
    assert player.belongings.armor is None

    death_events = [e for e in game.events if e["type"] == "DEATH"]
    assert len(death_events) == 1
    expected_score = death_events[0]["data"]["score_breakdown"]["total_score"]

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    entry = entries[0]
    assert entry.player_name == "Knight"
    assert entry.class_type == "warrior"
    assert entry.subclass == "berserker"
    assert entry.armor_tier == 5
    assert entry.score == expected_score
    assert entry.depth == 6
    assert entry.level == 8
    assert entry.kills == 25
    assert entry.gold == 400
    assert entry.difficulty == "hard"
    assert entry.victory is False
    assert entry.death_cause == "skeleton"

    # Calling again does not duplicate
    assert game.record_leaderboard_run(player, victory=False) is False
    assert len(asyncio.run(isolated_leaderboard_store.query())) == 1


def test_resurrectable_death_does_not_record_until_reaped(isolated_leaderboard_store):
    cm = ConnectionManager()
    game_id = "normal-run"
    game = GameInstance(game_id)
    game.difficulty = Difficulty.NORMAL
    cm.game_instances[game_id] = game
    cm.active_connections[game_id] = {}

    player = game.add_player("p1", "Scout", CharacterClass.ROGUE)
    player.level = 5
    player.floors_explored = 4
    player.gold_collected = 200
    player.belongings.armor = ScaleArmor(id="scale-1")

    floor = game._get_or_create_floor(player.floor_id)
    player.hp = 0
    player.is_alive = False
    game._kill_player(player, floor, player.floor_id)

    # Player still has respawns remaining -> NOT recorded immediately
    assert asyncio.run(isolated_leaderboard_store.query()) == []
    assert game._death_armor_tier[player.id] == 4

    # Player disconnects and grace window expires -> reaped -> recorded once
    cm.disconnect_deadline[game_id] = {player.id: time.monotonic() - 1.0}
    cm.reap_expired_players(game_id)

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    assert entries[0].player_name == "Scout"
    assert entries[0].armor_tier == 4
    assert entries[0].difficulty == "normal"
    assert entries[0].victory is False

    # Cleanup does not double-record
    cm.cleanup_if_empty(game_id)
    assert len(asyncio.run(isolated_leaderboard_store.query())) == 1


def test_unblessed_ankh_death_records_if_reaped(isolated_leaderboard_store):
    cm = ConnectionManager()
    game_id = "ankh-run"
    game = GameInstance(game_id)
    game.difficulty = Difficulty.HARD
    cm.game_instances[game_id] = game
    cm.active_connections[game_id] = {}

    player = game.add_player("p1", "Mage", CharacterClass.MAGE)
    player.level = 6
    player.floors_explored = 5
    player.belongings.armor = PlateArmor(id="plate-2")
    player.belongings.backpack.collect(Ankh(id="ankh-1", blessed=False))

    floor = game._get_or_create_floor(player.floor_id)
    player.hp = 0
    player.is_alive = False
    game._kill_player(player, floor, player.floor_id)

    assert player.pending_ankh is True
    assert asyncio.run(isolated_leaderboard_store.query()) == []

    cm.disconnect_deadline[game_id] = {player.id: time.monotonic() - 1.0}
    cm.reap_expired_players(game_id)

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    assert entries[0].armor_tier == 5


def test_victory_records_winners_and_skips_already_recorded_dead(isolated_leaderboard_store):
    game = GameInstance("coop-victory")
    game.difficulty = Difficulty.HARD

    winner = game.add_player("p-win", "Winner", CharacterClass.HUNTRESS)
    winner.level = 20
    winner.floors_explored = 26
    winner.gold_collected = 3000
    winner.belongings.armor = PlateArmor(id="plate-w")
    winner.belongings.backpack.collect(Amulet(id="amulet-1"))

    fallen = game.add_player("p-dead", "Fallen", CharacterClass.WARRIOR)
    fallen.level = 10
    fallen.floors_explored = 12
    fallen.respawns_used = RESPAWN_MAX_USES
    fallen.belongings.armor = ScaleArmor(id="scale-f")

    floor = game._get_or_create_floor(fallen.floor_id)
    fallen.hp = 0
    fallen.is_alive = False
    game._kill_player(fallen, floor, fallen.floor_id)

    # Fallen was already recorded on final death
    assert len(asyncio.run(isolated_leaderboard_store.query())) == 1

    game.end_run_victory(winner, VICTORY_KIND_ASCENDED)

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 2
    by_name = {e.player_name: e for e in entries}
    assert by_name["Winner"].victory is True
    assert by_name["Winner"].victory_kind == VICTORY_KIND_ASCENDED
    assert by_name["Winner"].armor_tier == 5
    assert by_name["Winner"].death_cause is None
    assert by_name["Fallen"].victory is False
    assert by_name["Fallen"].armor_tier == 4


def test_qualification_rules_and_public_room_seed(isolated_leaderboard_store):
    # 1. Admin player skipped
    g_admin = GameInstance("admin-room")
    admin_p = g_admin.add_player("a1", "admin", is_admin=True)
    admin_p.level = 10
    admin_p.floors_explored = 5
    assert g_admin.record_leaderboard_run(admin_p, victory=False) is False

    # 2. Dungeon-faction player skipped
    g_dungeon = GameInstance("dungeon-room")
    mob_p = g_dungeon.add_player("d1", "GnollPlayer", CharacterClass.GNOLL, faction=Faction.DUNGEON)
    mob_p.level = 10
    mob_p.floors_explored = 5
    assert g_dungeon.record_leaderboard_run(mob_p, victory=False) is False

    # 3. Custom-seeded private room skipped
    g_seeded = GameInstance("private-seeded", seed="ABC-DEF-GHI")
    seeded_p = g_seeded.add_player("s1", "SeededHero")
    seeded_p.level = 10
    seeded_p.floors_explored = 5
    assert g_seeded.record_leaderboard_run(seeded_p, victory=False) is False

    # 4. Zero-score run skipped
    g_zero = GameInstance("zero-room")
    zero_p = g_zero.add_player("z1", "ZeroHero")
    assert g_zero.record_leaderboard_run(zero_p, victory=False, score_breakdown={"total_score": 0}) is False

    assert asyncio.run(isolated_leaderboard_store.query()) == []

    # 5. Public room WITH PUBLIC_ROOM_SEED is NOT skipped
    g_public = GameInstance(PUBLIC_ROOM_ID, seed="PUB-SEED-123")
    pub_p = g_public.add_player("pub1", "PublicHero")
    pub_p.level = 5
    pub_p.floors_explored = 3
    assert g_public.record_leaderboard_run(pub_p, victory=False) is True

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    assert entries[0].player_name == "PublicHero"


def test_level_one_player_skipped_while_level_two_recorded(isolated_leaderboard_store):
    game = GameInstance("min-level-room")

    lvl1 = game.add_player("p-lvl1", "Novice")
    lvl1.level = 1
    lvl1.floors_explored = 1
    lvl1.gold_collected = 100
    assert game.record_leaderboard_run(lvl1, victory=False, score_breakdown={"total_score": 500}) is False
    assert asyncio.run(isolated_leaderboard_store.query()) == []

    lvl2 = game.add_player("p-lvl2", "Adventurer")
    lvl2.level = 2
    lvl2.floors_explored = 1
    lvl2.gold_collected = 100
    assert game.record_leaderboard_run(lvl2, victory=False, score_breakdown={"total_score": 500}) is True

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    assert entries[0].player_name == "Adventurer"
    assert entries[0].level == 2
    assert entries[0].score == 500


def test_boss_floor_and_exhausted_respawns_record_immediately(isolated_leaderboard_store):
    game = GameInstance("normal-boss-and-cap")
    game.difficulty = Difficulty.NORMAL

    # Boss floor (floor 5) in Normal mode -> final death immediately
    p_boss = game.add_player("pb", "BossRunner", CharacterClass.WARRIOR)
    p_boss.floor_id = 5
    p_boss.floors_explored = 5
    p_boss.level = 6
    p_boss.belongings.armor = ScaleArmor(id="scale-b")
    floor5 = game._get_or_create_floor(5)
    p_boss.hp = 0
    p_boss.is_alive = False
    game._kill_player(p_boss, floor5, 5)

    # Non-boss floor with 0 respawns left -> final death immediately
    p_cap = game.add_player("pc", "OutOfLives", CharacterClass.MAGE)
    p_cap.level = 4
    p_cap.floors_explored = 3
    p_cap.respawns_used = RESPAWN_MAX_USES
    floor1 = game._get_or_create_floor(1)
    p_cap.hp = 0
    p_cap.is_alive = False
    game._kill_player(p_cap, floor1, 1)

    entries = asyncio.run(isolated_leaderboard_store.query())
    names = {e.player_name for e in entries}
    assert names == {"BossRunner", "OutOfLives"}


def test_cleanup_if_empty_records_unrecorded_dead_players(isolated_leaderboard_store):
    cm = ConnectionManager()
    game_id = "abandoned-normal"
    game = GameInstance(game_id)
    game.difficulty = Difficulty.NORMAL
    cm.game_instances[game_id] = game
    cm.active_connections[game_id] = {}

    player = game.add_player("p1", "Leaver", CharacterClass.ROGUE)
    player.level = 4
    player.floors_explored = 3
    player.belongings.armor = PlateArmor(id="plate-l")
    floor = game._get_or_create_floor(1)
    player.hp = 0
    player.is_alive = False
    game._kill_player(player, floor, 1)

    assert asyncio.run(isolated_leaderboard_store.query()) == []
    cm.cleanup_if_empty(game_id)

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    assert entries[0].player_name == "Leaver"
    assert entries[0].armor_tier == 5


def test_schedule_record_run_inside_running_event_loop():
    client = _FakeFirestoreClient()
    fs_store = FirestoreLeaderboardStore(client=client)
    set_leaderboard_store(fs_store)

    async def _run():
        schedule_record_run(_make_entry(id="async-1", score=4200))
        await asyncio.sleep(0)

    asyncio.run(_run())
    assert "async-1" in client.collections["leaderboard"].written
    assert client.collections["leaderboard"].written["async-1"]["score"] == 4200


class _FakeWebSocket:
    async def accept(self):
        return None

    async def close(self, code: int = 1000, reason: str = ""):
        return None


def test_reaped_resurrectable_hero_reconnect_resurrect_overwrites_on_final_death_and_victory(
    isolated_leaderboard_store,
):
    # Case 1: reaped while dead (can_resurrect=True) -> reconnect -> resurrect -> final death
    cm = ConnectionManager()
    game_id = "reap-then-die"
    game = GameInstance(game_id)
    game.difficulty = Difficulty.NORMAL
    cm.game_instances[game_id] = game
    cm.active_connections[game_id] = {}
    cm.sessions[game_id] = {"sess-1": "p1"}
    cm.disconnect_deadline[game_id] = {}
    cm.last_sent_floor[game_id] = {}

    player = game.add_player("p1", "Survivor", CharacterClass.WARRIOR)
    player.level = 5
    player.floors_explored = 4
    player.gold_collected = 100
    player.belongings.armor = ScaleArmor(id="scale-r1")

    floor = game._get_or_create_floor(player.floor_id)
    player.hp = 0
    player.is_alive = False
    game._kill_player(player, floor, player.floor_id)
    assert asyncio.run(isolated_leaderboard_store.query()) == []

    cm.disconnect_deadline[game_id] = {player.id: time.monotonic() - 1.0}
    cm.reap_expired_players(game_id)

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    first_entry = entries[0]
    assert first_entry.victory is False
    assert first_entry.id == f"{game._run_uid}_{player.id}"

    # Reconnect and resurrect
    pid, is_new = asyncio.run(cm.connect(game_id, _FakeWebSocket(), "sess-1"))
    assert pid == "p1"
    assert is_new is False
    assert player.id not in game._reaped_players
    assert game.resurrect_player(player.id) is True
    assert player.id not in game._leaderboard_recorded

    # Progress much further and die finally
    player.level = 16
    player.floors_explored = 15
    player.gold_collected = 2500
    player.belongings.armor = PlateArmor(id="plate-r1")
    player.respawns_used = RESPAWN_MAX_USES
    player.hp = 0
    player.is_alive = False
    game._kill_player(player, floor, player.floor_id)

    entries_after = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries_after) == 1
    assert entries_after[0].id == first_entry.id
    assert entries_after[0].score > first_entry.score
    assert entries_after[0].armor_tier == 5
    assert entries_after[0].depth == 15
    assert entries_after[0].victory is False

    # Case 2: reaped while dead (can_resurrect=True) -> reconnect -> resurrect -> victory
    store2 = InMemoryLeaderboardStore()
    set_leaderboard_store(store2)
    cm2 = ConnectionManager()
    game_id2 = "reap-then-win"
    game2 = GameInstance(game_id2)
    game2.difficulty = Difficulty.NORMAL
    cm2.game_instances[game_id2] = game2
    cm2.active_connections[game_id2] = {}
    cm2.sessions[game_id2] = {"sess-2": "p2"}
    cm2.disconnect_deadline[game_id2] = {}
    cm2.last_sent_floor[game_id2] = {}

    hero = game2.add_player("p2", "Victor", CharacterClass.HUNTRESS)
    hero.level = 6
    hero.floors_explored = 5
    floor2 = game2._get_or_create_floor(hero.floor_id)
    hero.hp = 0
    hero.is_alive = False
    game2._kill_player(hero, floor2, hero.floor_id)

    cm2.disconnect_deadline[game_id2] = {hero.id: time.monotonic() - 1.0}
    cm2.reap_expired_players(game_id2)
    pre_win = asyncio.run(store2.query())
    assert len(pre_win) == 1
    assert pre_win[0].victory is False

    asyncio.run(cm2.connect(game_id2, _FakeWebSocket(), "sess-2"))
    assert game2.resurrect_player(hero.id) is True
    hero.level = 20
    hero.floors_explored = 26
    hero.gold_collected = 3000
    hero.belongings.backpack.collect(Amulet(id="amulet-r2"))
    game2.end_run_victory(hero, VICTORY_KIND_ASCENDED)

    post_win = asyncio.run(store2.query())
    assert len(post_win) == 1
    assert post_win[0].id == pre_win[0].id
    assert post_win[0].victory is True
    assert post_win[0].victory_kind == VICTORY_KIND_ASCENDED
    assert post_win[0].score > pre_win[0].score

    # Case 3: reaped while dead (can_resurrect=True) and teammate wins before they resurrect
    store3 = InMemoryLeaderboardStore()
    set_leaderboard_store(store3)
    cm3 = ConnectionManager()
    game_id3 = "reap-teammate-wins"
    game3 = GameInstance(game_id3)
    game3.difficulty = Difficulty.NORMAL
    cm3.game_instances[game_id3] = game3
    cm3.active_connections[game_id3] = {}

    p_reaped = game3.add_player("pr", "ReapedAlly", CharacterClass.ROGUE)
    p_reaped.level = 12
    p_reaped.floors_explored = 14
    p_carrier = game3.add_player("pc", "Carrier", CharacterClass.MAGE)
    p_carrier.level = 20
    p_carrier.floors_explored = 26
    p_carrier.belongings.backpack.collect(Amulet(id="amulet-r3"))

    floor3 = game3._get_or_create_floor(p_reaped.floor_id)
    p_reaped.hp = 0
    p_reaped.is_alive = False
    game3._kill_player(p_reaped, floor3, p_reaped.floor_id)

    cm3.disconnect_deadline[game_id3] = {p_reaped.id: time.monotonic() - 1.0}
    cm3.reap_expired_players(game_id3)
    before_coop_win = asyncio.run(store3.query())
    assert len(before_coop_win) == 1
    assert before_coop_win[0].player_name == "ReapedAlly"
    assert before_coop_win[0].victory is False

    game3.end_run_victory(p_carrier, VICTORY_KIND_ASCENDED)
    after_coop_win = asyncio.run(store3.query())
    assert len(after_coop_win) == 2
    by_name = {e.player_name: e for e in after_coop_win}
    assert by_name["ReapedAlly"].id == before_coop_win[0].id
    assert by_name["ReapedAlly"].victory is True
    assert by_name["ReapedAlly"].score > before_coop_win[0].score
    assert by_name["Carrier"].victory is True


def test_alive_hero_reaped_on_normal_public_room_records_with_other_player_connected(
    isolated_leaderboard_store,
):
    cm = ConnectionManager()
    game_id = PUBLIC_ROOM_ID
    game = GameInstance(game_id)
    game.difficulty = Difficulty.NORMAL
    cm.game_instances[game_id] = game
    active_ws = _FakeWebSocket()

    p_afk = game.add_player("p-afk", "AfkHero", CharacterClass.WARRIOR)
    p_afk.level = 7
    p_afk.floors_explored = 6
    p_afk.gold_collected = 350
    p_afk.belongings.armor = PlateArmor(id="plate-afk")

    p_active = game.add_player("p-stay", "ActiveHero", CharacterClass.MAGE)
    cm.active_connections[game_id] = {active_ws: p_active.id}
    cm.disconnect_deadline[game_id] = {p_afk.id: time.monotonic() - 1.0}

    cm.reap_expired_players(game_id)
    assert p_afk.is_alive is False
    assert p_afk.id in game._reaped_players

    # Tick runs finalize_dead_players -> _kill_player even though p_active stays connected
    game.update_tick()

    death_events = [e for e in game.events if e["type"] == "DEATH" and e["data"]["target"] == p_afk.id]
    assert len(death_events) == 1
    assert death_events[0]["data"]["can_resurrect"] is True

    entries = asyncio.run(isolated_leaderboard_store.query())
    assert len(entries) == 1
    assert entries[0].player_name == "AfkHero"
    assert entries[0].armor_tier == 5
    assert entries[0].difficulty == "normal"
    assert entries[0].victory is False
    assert entries[0].id == f"{game._run_uid}_{p_afk.id}"


def test_flush_leaderboard_writes_awaits_pending_tasks():
    class _SlowStore(LeaderboardStore):
        def __init__(self):
            self.recorded: List[LeaderboardEntry] = []

        async def record(self, entry: LeaderboardEntry) -> None:
            await asyncio.sleep(0.03)
            self.recorded.append(entry)

        async def query(self, *, period: str = "all", difficulty: str = "all", limit: int = 50):
            return list(self.recorded)

    slow_store = _SlowStore()
    set_leaderboard_store(slow_store)

    async def _run():
        # Empty queue is a clean no-op
        await flush_leaderboard_writes(timeout=1.0)

        schedule_record_run(_make_entry(id="slow-1", score=1111))
        schedule_record_run(_make_entry(id="slow-2", score=2222))
        assert len(slow_store.recorded) == 0
        assert len(_background_tasks) == 2

        await flush_leaderboard_writes(timeout=2.0)
        assert [e.id for e in slow_store.recorded] == ["slow-1", "slow-2"]
        assert len(_background_tasks) == 0

    asyncio.run(_run())


# --- GET /api/leaderboard route ----------------------------------------------


def test_leaderboard_api_route_defaults_filters_and_validation(isolated_leaderboard_store):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    isolated_leaderboard_store.record_sync(
        _make_entry(id="r1", player_name="Alice", score=10000, difficulty="hard", created_at=format_utc_iso(now - timedelta(days=15)))
    )
    isolated_leaderboard_store.record_sync(
        _make_entry(id="r2", player_name="Bob", score=7500, difficulty="hard", created_at=format_utc_iso(now - timedelta(days=1)))
    )
    isolated_leaderboard_store.record_sync(
        _make_entry(id="r3", player_name="Cara", score=6000, difficulty="normal", created_at=format_utc_iso(now - timedelta(hours=3)))
    )

    status, body = _asgi_get("/api/leaderboard")
    assert status == 200
    assert body["period"] == "all"
    assert body["difficulty"] == "all"
    assert [e["id"] for e in body["entries"]] == ["r1", "r2", "r3"]

    status, body = _asgi_get("/api/leaderboard", "period=week&difficulty=hard&limit=10")
    assert status == 200
    assert body["period"] == "week"
    assert body["difficulty"] == "hard"
    assert [e["id"] for e in body["entries"]] == ["r2"]

    status, body = _asgi_get("/api/leaderboard", "limit=2")
    assert status == 200
    assert len(body["entries"]) == 2

    status, _ = _asgi_get("/api/leaderboard", "period=month")
    assert status == 422

    status, _ = _asgi_get("/api/leaderboard", "difficulty=nightmare")
    assert status == 422

    status, _ = _asgi_get("/api/leaderboard", "limit=0")
    assert status == 422

    status, _ = _asgi_get("/api/leaderboard", "limit=101")
    assert status == 422
