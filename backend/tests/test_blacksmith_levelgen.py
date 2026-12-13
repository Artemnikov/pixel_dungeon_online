import asyncio
from collections import deque

from app.api.connection_manager import ConnectionManager
from app.api.room_snapshot import room_max_depth
from app.engine.dungeon.constants import TileType, TrapType
from app.engine.dungeon.dungeon_seed import seed_for_depth
from app.engine.dungeon.spd_levelgen import terrain as spd_terrain
from app.engine.dungeon.spd_levelgen.blacksmith_room import BlacksmithRoom
from app.engine.dungeon.spd_levelgen.mining_level import (
    MineEntrance,
    MineGiantRoom,
    MineLargeRoom,
    MineSecretRoom,
    MineSmallRoom,
    build_mining_level,
)
from app.engine.dungeon.spd_levelgen.regular_level import build_floor
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState, RunState
from app.engine.dungeon.spd_random import SPDRandom
from app.engine.entities.armors.armor_glyphs import GLYPH_RARITY
from app.engine.entities.base import Faction
from app.engine.entities.blacksmith_quest import (
    Blacksmith,
    CrystalGuardian,
    CrystalSpire,
    CrystalWisp,
    GnollGeomancer,
    GnollGuard,
    GnollSapper,
)
from app.engine.entities.items.consumables import DarkGold, Food
from app.engine.entities.items.union import Chest
from app.engine.entities.weapons.weapon_defs import WEP_TIER_ORDER
from app.engine.entities.weapons.weapon_enchants import ENCHANT_RARITY
from app.engine.game.constants import (
    BRANCH_FLOOR_OFFSET,
    floor_branch,
    floor_depth,
    is_mining_floor,
    mining_floor_id,
)
from app.engine.game.spd_adapter import gen_level_to_floor_state
from app.engine.manager import GameInstance


def _make_run_state(master_seed: int) -> RunState:
    rs = RunState()
    init_rng = SPDRandom()
    init_rng.push_generator(master_seed + 1)
    rs.init_for_run(init_rng)
    init_rng.pop_generator()
    return rs


# ---------------------------------------------------------------------------
# 1. Branch Floor Helpers
# ---------------------------------------------------------------------------

def test_branch_floor_helpers():
    assert BRANCH_FLOOR_OFFSET == 1000
    assert not is_mining_floor(1)
    assert not is_mining_floor(12)
    assert not is_mining_floor(26)
    assert is_mining_floor(1012)
    assert is_mining_floor(1014)

    assert floor_depth(12) == 12
    assert floor_depth(1012) == 12
    assert floor_depth(1014) == 14

    assert floor_branch(12) == 0
    assert floor_branch(1012) == 1
    assert mining_floor_id(12) == 1012
    assert mining_floor_id(14) == 1014

    assert not is_mining_floor(2012)
    assert not is_mining_floor(5000)
    assert floor_branch(2012) == 2
    assert floor_depth(2012) == 12
    assert floor_depth(5000) == 0
    for depth in (11, 12, 13, 14):
        fid = mining_floor_id(depth)
        assert is_mining_floor(fid)
        assert floor_branch(fid) == 1
        assert floor_depth(fid) == depth


# ---------------------------------------------------------------------------
# 2. BlacksmithQuestState.maybe_spawn & smith rewards
# ---------------------------------------------------------------------------

def test_blacksmith_quest_maybe_spawn_once_across_caves_and_guaranteed_by_14():
    for seed in range(1, 40):
        rng = SPDRandom()
        rng.push_generator(seed * 7919)
        q = BlacksmithQuestState()
        spawned_depths = []

        # Should never spawn outside depths 12-14
        assert not q.maybe_spawn(rng, 11, [])
        assert not q.maybe_spawn(rng, 15, [])

        for d in (12, 13, 14):
            rooms = []
            if q.maybe_spawn(rng, d, rooms):
                spawned_depths.append(d)
                assert len(rooms) == 1
                assert isinstance(rooms[0], BlacksmithRoom)

        rng.pop_generator()

        assert len(spawned_depths) == 1
        assert spawned_depths[0] in (12, 13, 14)
        assert q.spawned is True
        assert q.depth == spawned_depths[0]
        assert q.quest_type in (BlacksmithQuestState.CRYSTAL, BlacksmithQuestState.GNOLL)

        # Verify 4 pre-rolled distinct tier-4 smith rewards
        assert q.smith_rewards is not None
        assert len(q.smith_rewards) == 4
        categories = [r.category for r in q.smith_rewards]
        assert categories == ["weapon", "weapon", "missile", "armor"]

        names = [r.name for r in q.smith_rewards]
        assert len(set(names)) == 4
        assert names[0] in WEP_TIER_ORDER["WEP_T4"]
        assert names[1] in WEP_TIER_ORDER["WEP_T4"]
        assert names[0] != names[1]
        assert names[2] in ("Javelin", "Tomahawk", "Heavy Boomerang")
        assert names[3] == "Scale Armor"

        levels = {r.level for r in q.smith_rewards}
        assert len(levels) == 1
        assert next(iter(levels)) in (0, 1, 2, 3)
        assert all(r.tier == 4 for r in q.smith_rewards)

        if q.smith_enchant is not None:
            assert q.smith_enchant in ENCHANT_RARITY
            assert q.smith_glyph in GLYPH_RARITY
        else:
            assert q.smith_glyph is None


# ---------------------------------------------------------------------------
# 3. BlacksmithRoom on Caves floors 12-14
# ---------------------------------------------------------------------------

def test_blacksmith_room_spawns_on_caves_and_has_expected_contents():
    seed = 54321
    rs = _make_run_state(seed)

    bs_floor = None
    bs_gen = None
    for depth in (12, 13, 14):
        rng = SPDRandom()
        rng.push_generator(seed_for_depth(seed, depth, 0))
        gen_level, rooms = build_floor(rng, depth, rs)
        rng.pop_generator()
        if any(isinstance(r, BlacksmithRoom) for r in rooms):
            bs_gen = gen_level
            bs_floor = gen_level_to_floor_state(gen_level, depth)
            break

    assert bs_gen is not None
    assert bs_floor is not None
    assert rs.blacksmith_quest.spawned is True
    assert bs_floor.branch == 0
    assert bs_floor.region == "caves"

    # BlacksmithRoom instance dimensions 6..10
    bs_rooms = [r for r in bs_gen.rooms if isinstance(r, BlacksmithRoom)]
    assert len(bs_rooms) == 1
    bs_room = bs_rooms[0]
    assert 6 <= bs_room.width() <= 10
    assert 6 <= bs_room.height() <= 10

    # Blacksmith NPC present inside room
    smiths = [m for m in bs_floor.mobs.values() if isinstance(m, Blacksmith)]
    assert len(smiths) == 1
    smith = smiths[0]
    assert smith.name == "Troll Blacksmith"
    assert smith.faction == Faction.PLAYER
    assert "IMMOVABLE" in smith.properties
    assert smith.take_damage(50) == 0
    assert smith.get_effective_defense_skill() >= 10 ** 9
    assert bs_room.left < smith.pos.x < bs_room.right
    assert bs_room.top < smith.pos.y < bs_room.bottom

    # branch_exit_pos set, distinct from main floor exit_pos, has caves_quest custom tile
    assert bs_floor.branch_exit_pos is not None
    assert bs_floor.exit_pos is not None
    assert bs_floor.branch_exit_pos != bs_floor.exit_pos
    bx, by = bs_floor.branch_exit_pos
    assert bs_room.left < bx < bs_room.right
    assert bs_room.top < by < bs_room.bottom
    assert bs_floor.grid[by][bx] == TileType.STAIRS_DOWN

    quest_tiles = [
        ct for ct in bs_floor.custom_tiles
        if ct.get("texture") == "caves_quest" and ct.get("x") == bx and ct.get("y") == by
    ]
    assert len(quest_tiles) == 1
    assert quest_tiles[0]["tiles"] == [[0]]

    # Burning traps inside room (at least 2 revealed)
    room_burning = [
        t for (tx, ty), t in bs_floor.traps.items()
        if bs_room.left < tx < bs_room.right
        and bs_room.top < ty < bs_room.bottom
        and t.trap_type == TrapType.BURNING_TRAP
        and not t.hidden
    ]
    assert len(room_burning) >= 2

    # At least 2 items inside room
    room_items = [
        it for it in bs_floor.items.values()
        if it.pos is not None
        and bs_room.left < it.pos.x < bs_room.right
        and bs_room.top < it.pos.y < bs_room.bottom
    ]
    assert len(room_items) >= 2


# ---------------------------------------------------------------------------
# 4. MiningLevel — Crystal & Gnoll variants
# ---------------------------------------------------------------------------

def _assert_mining_connectivity(floor) -> None:
    """Verify MineEntrance branch_entrance_pos is passable and connected to
    the boss room via diggable mine terrain (non-border tiles)."""
    assert floor.branch_entrance_pos is not None
    ex, ey = floor.branch_entrance_pos
    assert floor.flags is not None
    assert floor.flags.passable[ey][ex]

    boss = next(
        m for m in floor.mobs.values()
        if isinstance(m, (CrystalSpire, GnollGeomancer))
    )
    target = (boss.pos.x, boss.pos.y)

    w, h = floor.width, floor.height
    visited = {(ex, ey)}
    queue = deque([(ex, ey)])
    reached = False
    while queue:
        cx, cy = queue.popleft()
        if (cx, cy) == target:
            reached = True
            break
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx + dx, cy + dy
            if not (1 <= nx < w - 1 and 1 <= ny < h - 1):
                continue
            if (nx, ny) in visited:
                continue
            # All interior tiles (including diggable WALL/WALL_DECO/MINE_CRYSTAL/MINE_BOULDER) are traversable with Pickaxe
            visited.add((nx, ny))
            queue.append((nx, ny))
    assert reached


def test_mining_level_crystal_variant():
    for seed in (101, 202, 303):
        rs = _make_run_state(seed)
        rng = SPDRandom()
        rng.push_generator(seed_for_depth(seed, 12, 1))
        gen_level, rooms = build_mining_level(rng, 12, rs, quest_type=BlacksmithQuestState.CRYSTAL)
        rng.pop_generator()

        assert any(isinstance(r, MineEntrance) for r in rooms)
        assert sum(1 for r in rooms if isinstance(r, MineGiantRoom)) == 1
        assert sum(1 for r in rooms if isinstance(r, MineLargeRoom)) == 3
        assert 6 <= sum(1 for r in rooms if isinstance(r, MineSmallRoom)) <= 8
        assert sum(1 for r in rooms if isinstance(r, MineSecretRoom)) == 2
        assert spd_terrain.CHASM not in gen_level.map

        floor = gen_level_to_floor_state(gen_level, mining_floor_id(12))
        assert floor.floor_id == 1012
        assert floor.branch == 1
        assert floor.region == "caves_crystal"
        assert floor.branch_entrance_pos is not None

        # 45-47 Dark Gold veins (WALL_DECO)
        gold_veins = sum(
            1 for row in floor.grid for tile in row if tile == TileType.WALL_DECO
        )
        assert 45 <= gold_veins <= 47

        # MINE_CRYSTAL formations present
        crystals = sum(
            1 for row in floor.grid for tile in row if tile == TileType.MINE_CRYSTAL
        )
        assert crystals > 0

        # Mobs: 1 CrystalSpire, 3 CrystalGuardians, >=1 CrystalWisp
        spires = [m for m in floor.mobs.values() if isinstance(m, CrystalSpire)]
        guardians = [m for m in floor.mobs.values() if isinstance(m, CrystalGuardian)]
        wisps = [m for m in floor.mobs.values() if isinstance(m, CrystalWisp)]
        assert len(spires) == 1
        assert spires[0].hp == 300 and spires[0].max_hp == 300
        assert spires[0].faction == Faction.NEUTRAL
        assert set(["BOSS", "IMMOVABLE", "INORGANIC", "STATIC"]).issubset(spires[0].properties)
        assert len(guardians) == 3
        assert all(g.hp == 100 and g.ai_state == "sleeping" for g in guardians)
        assert len(wisps) >= 1
        assert all(w.hp == 30 and w.flying for w in wisps)

        # 1 food ration
        foods = [it for it in floor.items.values() if isinstance(it, Food)]
        assert len(foods) == 1

        # QuestExit 3x3 custom tile + border darkening
        quest_exits = [
            ct for ct in floor.custom_tiles
            if ct.get("texture") == "caves_quest" and ct.get("w") == 3 and ct.get("h") == 3
        ]
        assert len(quest_exits) == 1
        assert quest_exits[0]["tiles"] == [[8, 9, 10], [16, 17, 18], [24, 25, 26]]
        assert any(
            ct.get("texture") == "caves_quest" and ct.get("h") == 1 and ct.get("w") == floor.width
            for ct in floor.custom_tiles
        )
        assert any(
            cw.get("texture") == "caves_quest" and cw.get("w") == floor.width and cw.get("h") == floor.height
            for cw in floor.custom_walls
        )

        _assert_mining_connectivity(floor)


def test_mining_level_gnoll_variant():
    for seed in (404, 505, 606):
        rs = _make_run_state(seed)
        rng = SPDRandom()
        rng.push_generator(seed_for_depth(seed, 13, 1))
        gen_level, rooms = build_mining_level(rng, 13, rs, quest_type=BlacksmithQuestState.GNOLL)
        rng.pop_generator()

        assert spd_terrain.CHASM not in gen_level.map
        floor = gen_level_to_floor_state(gen_level, mining_floor_id(13))
        assert floor.floor_id == 1013
        assert floor.branch == 1
        assert floor.region == "caves_gnoll"
        assert floor.branch_entrance_pos is not None

        # Total Dark Gold = WALL_DECO veins + secret room chests with 4-5 DarkGold
        gold_veins = sum(
            1 for row in floor.grid for tile in row if tile == TileType.WALL_DECO
        )
        chest_gold = 0
        gold_chests = 0
        for it in floor.items.values():
            if isinstance(it, Chest) and it.chest_type == "CHEST":
                for c in it.contents:
                    if isinstance(c, DarkGold):
                        assert 4 <= c.quantity <= 5
                        chest_gold += c.quantity
                        gold_chests += 1
        assert gold_chests == 2
        assert 45 <= gold_veins + chest_gold <= 47

        # MINE_BOULDER and BARRICADE tiles present
        boulders = sum(1 for row in floor.grid for tile in row if tile == TileType.MINE_BOULDER)
        barricades = sum(1 for row in floor.grid for tile in row if tile == TileType.BARRICADE)
        assert boulders > 0
        assert 3 <= barricades <= 6

        # GnollRockfallTraps (2-3 per MineLargeRoom => 6-9 total, revealed)
        rockfall_traps = [
            t for t in floor.traps.values()
            if t.trap_type == TrapType.GNOLL_ROCKFALL_TRAP and not t.hidden
        ]
        assert 6 <= len(rockfall_traps) <= 9

        # Mobs: 1 GnollGeomancer (rock_armor=50), 3 GnollSappers linked to GnollGuards
        geos = [m for m in floor.mobs.values() if isinstance(m, GnollGeomancer)]
        sappers = [m for m in floor.mobs.values() if isinstance(m, GnollSapper)]
        guards = [m for m in floor.mobs.values() if isinstance(m, GnollGuard)]
        assert len(geos) == 1
        assert geos[0].hp == 150 and geos[0].max_hp == 150
        assert geos[0].rock_armor == 50
        assert geos[0].ai_state == "sleeping"
        assert len(sappers) == 3
        assert len(guards) >= 3

        guard_by_id = {g.id: g for g in guards}
        for s in sappers:
            assert s.hp == 45 and s.ai_state == "sleeping"
            assert s.spawn_pos is not None
            assert s.partner_id is not None
            assert s.partner_id in guard_by_id
            assert guard_by_id[s.partner_id].partner_id == s.id

        # 2 food rations
        foods = [it for it in floor.items.values() if isinstance(it, Food)]
        assert len(foods) == 2

        _assert_mining_connectivity(floor)


# ---------------------------------------------------------------------------
# 5. GameInstance integration: caching, state serialization, floor transitions
# ---------------------------------------------------------------------------

def test_game_instance_mining_floor_caching_and_get_state():
    g = GameInstance("bs-mining-test", seed="12345")
    p = g.add_player("p1", "Hero")
    g.run_state.blacksmith_quest.quest_type = BlacksmithQuestState.CRYSTAL

    mfloor = g._get_or_create_floor(1012)
    assert mfloor.floor_id == 1012
    assert mfloor.branch == 1
    assert mfloor.region == "caves_crystal"
    assert g._get_or_create_floor(1012) is mfloor

    # Move player onto mining floor 1012
    g._move_player_to_floor(p, 1012, TileType.STAIRS_UP)
    assert p.floor_id == 1012
    assert (p.pos.x, p.pos.y) == mfloor.branch_entrance_pos
    assert p.floors_explored == 12
    assert room_max_depth(g) == 12

    state = g.get_state("p1")
    assert state["depth"] == 12
    assert state["branch"] == 1
    assert state["region"] == "caves_crystal"
    assert "branch_entrance_pos" not in state
    assert "branch_exit_pos" not in state

    # Move back to floor 12 with explicit spawn_pos
    f12 = g._get_or_create_floor(12)
    target_pos = f12.branch_exit_pos or f12.entrance_pos or (1, 1)
    g._move_player_to_floor(p, 12, TileType.STAIRS_DOWN, spawn_pos=target_pos)
    assert p.floor_id == 12
    assert (p.pos.x, p.pos.y) == target_pos
    state12 = g.get_state("p1")
    assert state12["depth"] == 12
    assert state12["branch"] == 0
    assert state12["region"] == "caves"


def test_game_instance_mining_floor_gnoll_state():
    g = GameInstance("bs-mining-gnoll", seed="67890")
    p = g.add_player("p1", "Hero")
    g.run_state.blacksmith_quest.quest_type = BlacksmithQuestState.GNOLL

    mfloor = g._get_or_create_floor(1013)
    assert mfloor.floor_id == 1013
    assert mfloor.branch == 1
    assert mfloor.region == "caves_gnoll"

    g._move_player_to_floor(p, 1013, TileType.STAIRS_UP)
    state = g.get_state("p1")
    assert state["depth"] == 13
    assert state["branch"] == 1
    assert state["region"] == "caves_gnoll"


def test_connection_manager_emits_init_on_branch_transition():
    class DummyWebSocket:
        def __init__(self):
            self.sent = []

        async def send_json(self, payload):
            self.sent.append(payload)

    cm = ConnectionManager()
    game = GameInstance("bs-ws-test", seed="54321")
    game.run_state.blacksmith_quest.quest_type = BlacksmithQuestState.CRYSTAL
    player = game.add_player("p1", "Hero")
    game._move_player_to_floor(player, 12, TileType.STAIRS_UP)

    ws = DummyWebSocket()
    cm.game_instances["bs-ws-test"] = game
    cm.active_connections["bs-ws-test"] = {ws: "p1"}

    async def run():
        await cm.send_player_init("bs-ws-test", ws, "p1", is_new=True)
        init1 = ws.sent[-1]
        assert init1["type"] == "INIT"
        assert init1["depth"] == 12
        assert init1["branch"] == 0
        assert init1["region"] == "caves"
        assert cm.last_sent_floor["bs-ws-test"]["p1"][0] == 12

        # Move to mining floor 1012 (same display depth 12, branch 1)
        game._move_player_to_floor(player, 1012, TileType.STAIRS_UP)
        game.mark_dirty()
        ws.sent.clear()
        await cm.broadcast_state("bs-ws-test")
        inits = [m for m in ws.sent if m["type"] == "INIT"]
        assert len(inits) == 1
        assert inits[0]["depth"] == 12
        assert inits[0]["branch"] == 1
        assert inits[0]["region"] == "caves_crystal"
        assert "branch_entrance_pos" not in inits[0]
        assert "branch_exit_pos" not in inits[0]
        assert cm.last_sent_floor["bs-ws-test"]["p1"][0] == 1012

        # Return to caves floor 12 (same display depth 12, branch 0)
        game._move_player_to_floor(player, 12, TileType.STAIRS_UP)
        game.mark_dirty()
        ws.sent.clear()
        await cm.broadcast_state("bs-ws-test")
        inits_back = [m for m in ws.sent if m["type"] == "INIT"]
        assert len(inits_back) == 1
        assert inits_back[0]["depth"] == 12
        assert inits_back[0]["branch"] == 0
        assert inits_back[0]["region"] == "caves"
        assert cm.last_sent_floor["bs-ws-test"]["p1"][0] == 12

    asyncio.run(run())
