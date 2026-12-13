"""Troll Blacksmith MiningLevel pickaxe mining: mined-tile registry, hunger,
Pickaxe restrictions in the mines, teleport blocks and the mining branch data."""

import pickle

import pytest
from pydantic import TypeAdapter

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen import terrain as spd_terrain
from app.engine.dungeon.terrain_flags import build_flag_maps
from app.engine.entities.base import Position
from app.engine.entities.buffs import add_buff
from app.engine.entities.items.actions import action_drop, action_throw
from app.engine.entities.items.catalog import make_catalog_item
from app.engine.entities.items.consumables import DarkGold
from app.engine.entities.items.equip import Pickaxe, make_named_melee_weapon
from app.engine.entities.items.union import AnyItem
from app.engine.entities.player import Player
from app.engine.entities.scroll_actions import action_read, apply_scroll_target
from app.engine.game.constants import ASCENSION_SCALING_DEPTH, HUNGER_CAP
from app.engine.game.floor_ids import MainBranch, MiningBranch, branch_of
from app.engine.game.floor_state import FloorState
from app.engine.game.mining import MINED_TILES
from app.engine.game.player_regen import add_hunger
from app.engine.game.spd_adapter import _SPD_TO_TILE
from tests.conftest import make_game_with_floors, make_open_floor


def _mining_floor_id(depth: int) -> int:
    return MiningBranch().floor_id(depth)


def _make_mining_game(w: int = 18, h: int = 18, depth: int = 12):
    fid = _mining_floor_id(depth)
    floor = make_open_floor(floor_id=fid, w=w, h=h, region="caves_crystal")
    for x in range(w):
        floor.grid[0][x] = TileType.WALL
        floor.grid[h - 1][x] = TileType.WALL
    for y in range(h):
        floor.grid[y][0] = TileType.WALL
        floor.grid[y][w - 1] = TileType.WALL
    floor.rebuild_flags()

    game = make_game_with_floors(floor)
    player = Player(
        id="hero-1",
        name="Hero",
        pos=Position(x=4, y=4),
        floor_id=fid,
        hp=200,
        max_hp=200,
        strength=12,
    )
    game.players[player.id] = player
    return game, floor, player, fid


def _give_pickaxe(player: Player, level: int = 0, equipped: bool = False):
    pick = make_named_melee_weapon("Pickaxe", level=level, id="pickaxe-1")
    if equipped:
        player.belongings.weapon = pick
    else:
        player.belongings.backpack.collect(pick)
    return pick


def test_mining_branch_data_and_floor_ids():
    mining, main = branch_of(_mining_floor_id(12)), branch_of(12)
    assert isinstance(mining, MiningBranch) and isinstance(main, MainBranch)
    assert _mining_floor_id(12) == 1012
    assert mining.clamp(1012) == 1012
    assert (mining.mineable, mining.allows_teleport, mining.keeps_pickaxe, mining.counts_toward_exploration) == (
        True, False, True, False,
    )
    assert (main.mineable, main.allows_teleport, main.keeps_pickaxe, main.counts_toward_exploration) == (
        False, True, False, True,
    )
    floor = FloorState(floor_id=1012, grid=[[0]], rooms=[], mobs={}, items={})
    assert floor.dungeon_branch.mineable is True
    assert FloorState(floor_id=7, grid=[[0]], rooms=[], mobs={}, items={}).dungeon_branch.mineable is False


def test_pickaxe_is_its_own_item_class():
    pick = make_named_melee_weapon("Pickaxe", level=1, id="pick")
    assert isinstance(pick, Pickaxe)
    assert pick.kind == "pickaxe"
    assert (pick.tier, pick.strength_requirement, pick.dmg_min(0), pick.dmg_max(0)) == (2, 14, 2, 15)
    loaded = TypeAdapter(AnyItem).validate_python(pick.model_dump())
    assert isinstance(loaded, Pickaxe) and loaded.level == 1
    assert isinstance(pickle.loads(pickle.dumps(pick)), Pickaxe)


def test_mined_tile_registry_keys_are_the_mineable_tiles():
    assert set(MINED_TILES) == {
        TileType.WALL, TileType.WALL_DECO, TileType.MINE_CRYSTAL, TileType.MINE_BOULDER,
    }


def test_mining_wall_costs_4_hunger_and_shatters_adjacent_crystals():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)

    floor.grid[4][5] = TileType.WALL
    floor.grid[3][5] = TileType.MINE_CRYSTAL
    floor.grid[5][6] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    player.hunger = 10.0
    game.events.clear()
    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.EMPTY_DECO
    assert floor.grid[3][5] == TileType.FLOOR
    assert floor.grid[5][6] == TileType.FLOOR
    assert player.hunger == 14.0
    assert floor.flags.passable[4][5] is True

    sounds = [e["data"]["sound"] for e in game.events if e["type"] == "PLAY_SOUND"]
    assert "MINE" in sounds
    assert "SHATTER" in sounds
    patches = [t for e in game.events if e["type"] == "MAP_PATCH" for t in e["data"]["tiles"]]
    assert {"x": 5, "y": 4, "tile": TileType.EMPTY_DECO} in patches
    assert {"x": 5, "y": 3, "tile": TileType.FLOOR} in patches


def test_mining_wall_while_well_fed_drains_well_fed_not_hunger():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)
    floor.grid[4][5] = TileType.WALL
    floor.rebuild_flags()
    add_buff(player.buffs, "well_fed", duration=450.0, level=1)
    player.hunger = 10.0

    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.EMPTY_DECO
    assert player.hunger == 10.0
    assert player.buffs.get("well_fed").remaining == 446.0


def test_mining_wall_exhausts_short_well_fed_without_touching_hunger():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)
    floor.grid[4][5] = TileType.WALL
    floor.rebuild_flags()
    add_buff(player.buffs, "well_fed", duration=3.0, level=1)
    player.hunger = 10.0

    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.EMPTY_DECO
    assert player.hunger == 10.0
    assert player.buffs.get("well_fed") is None


def test_add_hunger_is_capped_and_negative_amounts_ignore_well_fed():
    _game, _floor, player, _fid = _make_mining_game()
    add_hunger(player, HUNGER_CAP * 2)
    assert player.hunger == HUNGER_CAP

    add_buff(player.buffs, "well_fed", duration=450.0, level=1)
    player.hunger = 100.0
    add_hunger(player, -40.0)
    assert player.hunger == 60.0
    assert player.buffs.get("well_fed").remaining == 450.0


def test_mining_wall_deco_grants_stacking_dark_gold_1_hunger_no_crystal_shatter_and_logs_5():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)
    player.belongings.backpack.collect(DarkGold(id="dg-0", quantity=4))

    floor.grid[4][5] = TileType.WALL_DECO
    floor.grid[3][5] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    player.hunger = 0.0
    game.events.clear()
    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.EMPTY_DECO
    assert floor.grid[3][5] == TileType.MINE_CRYSTAL
    assert player.hunger == 1.0

    gold_items = [it for it in player.belongings.all_items() if isinstance(it, DarkGold)]
    assert len(gold_items) == 1
    assert gold_items[0].quantity == 5

    sounds = [e["data"]["sound"] for e in game.events if e["type"] == "PLAY_SOUND"]
    assert "EVOKE" in sounds
    msgs = [e["data"]["text"] for e in game.events if e["type"] == "MESSAGE"]
    assert any("5" in m and "dark gold" in m.lower() for m in msgs)


def test_mining_crystal_shatters_adjacent_crystal():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)

    floor.grid[4][5] = TileType.MINE_CRYSTAL
    floor.grid[3][6] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    game.events.clear()
    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.FLOOR
    assert floor.grid[3][6] == TileType.FLOOR
    patches = [t for e in game.events if e["type"] == "MAP_PATCH" for t in e["data"]["tiles"]]
    assert {"x": 6, "y": 3, "tile": TileType.FLOOR} in patches


def test_mining_boulder_shatters_adjacent_crystal():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)

    floor.grid[4][5] = TileType.MINE_BOULDER
    floor.grid[5][5] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    game.events.clear()
    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.EMPTY_DECO
    assert floor.grid[5][5] == TileType.FLOOR
    sounds = [e["data"]["sound"] for e in game.events if e["type"] == "PLAY_SOUND"]
    assert "MINE" in sounds
    assert "SHATTER" in sounds


def test_fadeleaf_ascend_on_mining_floor_teleports_in_floor():
    game, floor, player, fid = _make_mining_game()
    player.subclass_info.subclass = "warden"

    game._apply_fadeleaf_ascend(player, player.id, fid)

    assert player.floor_id == fid
    assert floor.flags.passable[player.pos.y][player.pos.x]


def test_mining_wall_deco_drops_dark_gold_when_backpack_full():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=True)

    for i in range(player.belongings.backpack.capacity):
        player.belongings.backpack.collect(make_named_melee_weapon("Shortsword", id=f"sw-{i}"))

    floor.grid[4][5] = TileType.WALL_DECO
    floor.rebuild_flags()
    game.move_entity(player.id, 1, 0)

    dropped = [it for it in floor.items.values() if isinstance(it, DarkGold)]
    assert len(dropped) == 1
    assert (dropped[0].pos.x, dropped[0].pos.y) == (player.pos.x, player.pos.y)


def test_mining_crystal_and_boulder_border_and_no_pickaxe():
    game, floor, player, fid = _make_mining_game()

    floor.grid[4][5] = TileType.MINE_CRYSTAL
    floor.grid[5][4] = TileType.MINE_BOULDER
    floor.rebuild_flags()
    game.move_entity(player.id, 1, 0)
    assert floor.grid[4][5] == TileType.MINE_CRYSTAL

    _give_pickaxe(player, equipped=False)
    player.hunger = 0.0
    player.action_until = 0.0
    game.events.clear()
    game.move_entity(player.id, 1, 0)
    assert floor.grid[4][5] == TileType.FLOOR
    assert player.hunger == 1.0
    assert any(e["type"] == "PLAY_SOUND" and e["data"]["sound"] == "SHATTER" for e in game.events)

    player.action_until = 0.0
    game.events.clear()
    game.move_entity(player.id, 0, 1)
    assert floor.grid[5][4] == TileType.EMPTY_DECO
    assert player.hunger == 2.0
    assert any(e["type"] == "PLAY_SOUND" and e["data"]["sound"] == "MINE" for e in game.events)

    player.pos = Position(x=1, y=1)
    player.action_until = 0.0
    game.move_entity(player.id, -1, 0)
    assert floor.grid[1][0] == TileType.WALL


def test_mining_requires_a_mineable_branch():
    fid = 12
    floor = make_open_floor(floor_id=fid, w=12, h=12)
    floor.grid[4][5] = TileType.WALL
    floor.rebuild_flags()
    game = make_game_with_floors(floor)
    player = Player(id="hero-1", name="Hero", pos=Position(x=4, y=4), floor_id=fid, hp=100, max_hp=100)
    game.players[player.id] = player
    _give_pickaxe(player)

    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.WALL


def test_pickaxe_drop_throw_and_transmute_blocked_on_mining_floor():
    game, floor, player, fid = _make_mining_game()
    pick = _give_pickaxe(player, equipped=False)
    scroll = make_catalog_item("scroll_of_transmutation")
    scroll.id = "scroll-trans-1"
    player.belongings.backpack.collect(scroll)

    actions = pick.actions(player)
    assert "DROP" not in actions
    assert "THROW" not in actions

    action_drop(game, player, pick)
    assert game.player_has_pickaxe(player) is not None
    assert pick.id not in floor.items

    action_throw(game, player, pick, 6, 4)
    assert game.player_has_pickaxe(player) is not None
    res = game.perform_ranged_attack(player.id, pick.id, 6, 4)
    assert res is None
    assert game.player_has_pickaxe(player) is not None

    game.identified_kinds.add("scroll_of_transmutation")
    game.events.clear()
    action_read(game, player, scroll)
    select_events = [e for e in game.events if e["type"] == "SCROLL_SELECT_TARGET"]
    assert select_events
    assert pick.id not in select_events[-1]["data"]["candidates"]

    apply_scroll_target(game, player, scroll, pick)
    assert game.player_has_pickaxe(player) is not None
    assert player.belongings.get_item(scroll.id) is not None


def test_pickaxe_can_be_dropped_and_listed_outside_the_mines():
    game, floor, player, _fid = _make_mining_game()
    player.floor_id = 1
    game.floors[1] = make_open_floor(floor_id=1, w=12, h=12)
    pick = _give_pickaxe(player, equipped=False)

    actions = pick.actions(player)
    assert "DROP" in actions and "THROW" in actions
    action_drop(game, player, pick)
    assert game.player_has_pickaxe(player) is None


def test_scaling_depth_on_mining_floor_uses_floor_depth_and_respects_ascension():
    game, _floor, _player, fid = _make_mining_game(depth=12)
    assert game.scaling_depth(fid) == 12
    assert game.scaling_depth(_mining_floor_id(14)) == 14
    assert game.scaling_depth(12) == 12

    game.ascending = True
    assert game.scaling_depth(fid) == ASCENSION_SCALING_DEPTH


def test_interfloor_teleports_blocked_on_and_to_mining_floor():
    from app.engine.entities.artifact_actions import action_beacon_return, action_beacon_set
    from app.engine.entities.items.artifacts import LloydsBeacon
    from app.engine.entities.player import CharacterClass, WarpBeaconPlacement
    from app.engine.entities.talent_enum import ArmorAbilityType, Talent
    from app.engine.game.warp_beacon import WarpBeaconArmorAbility

    caves = make_open_floor(floor_id=12, w=12, h=12, region="caves")
    mine_fid = _mining_floor_id(12)
    mine = make_open_floor(floor_id=mine_fid, w=12, h=12, region="caves_crystal")
    caves.mapped = True
    caves.mapped_tiles = [(x, y) for x in range(12) for y in range(12)]
    mine.mapped = True
    mine.mapped_tiles = [(x, y) for x in range(12) for y in range(12)]

    game = make_game_with_floors(caves, mine)
    mage = Player(
        id="mage-1",
        name="Mage",
        class_type=CharacterClass.MAGE,
        pos=Position(x=5, y=5),
        floor_id=mine_fid,
        hp=100,
        max_hp=100,
        armor_ability=ArmorAbilityType.WARP_BEACON,
        armor_charge=100.0,
    )
    mage.talent_info.talents[Talent.LONGRANGE_WARP] = 4
    mage.talent_info.talents[Talent.REMOTE_BEACON] = 2
    game.players[mage.id] = mage

    assert game.interfloor_teleport_allowed(mage) is False
    mage.floor_id = 12
    assert game.interfloor_teleport_allowed(mage) is True
    mage.floor_id = mine_fid

    from app.engine.entities.items.scrolls import ScrollOfPassage
    passage = ScrollOfPassage(id="scroll-pass-1")
    mage.belongings.backpack.collect(passage)
    action_read(game, mage, passage)
    assert mage.floor_id == mine_fid

    beacon = LloydsBeacon(id="lb-1", charge=3, charge_cap=3)
    action_beacon_set(game, mage, beacon)
    assert beacon.beacon_floor is None

    beacon.beacon_floor = 12
    beacon.beacon_x = 4
    beacon.beacon_y = 4
    action_beacon_return(game, mage, beacon)
    assert mage.floor_id == mine_fid
    assert beacon.charge == 3

    mage.floor_id = 12
    beacon.beacon_floor = mine_fid
    beacon.beacon_x = 4
    beacon.beacon_y = 4
    action_beacon_return(game, mage, beacon)
    assert mage.floor_id == 12
    assert beacon.charge == 3

    ability = WarpBeaconArmorAbility()
    mage.floor_id = mine_fid
    assert ability.use_with_option(game, mage, 5, 5, None) is False
    assert mage.warp_beacon is None
    assert mage.armor_charge == 100.0

    mage.warp_beacon = WarpBeaconPlacement(x=4, y=4, floor_id=12)
    assert ability.use_with_option(game, mage, None, None, "teleport") is False
    assert mage.floor_id == mine_fid
    assert mage.armor_charge == 100.0
    ability._warp_to_floor(game, mage, mage.warp_beacon)
    assert mage.floor_id == mine_fid

    mage.floor_id = 12
    mage.warp_beacon = WarpBeaconPlacement(x=4, y=4, floor_id=mine_fid)
    assert ability.use_with_option(game, mage, None, None, "teleport") is False
    assert mage.floor_id == 12
    assert mage.armor_charge == 100.0


def test_turn_based_mining_is_actionable_and_costs_a_turn():
    from app.engine.turn.actions import build_turn_action
    from app.engine.turn.instance import TurnBasedGameInstance
    from app.schemas import messages as msg

    fid = _mining_floor_id(12)
    floor = make_open_floor(floor_id=fid, w=14, h=14, region="caves_crystal")
    for x in range(14):
        floor.grid[0][x] = TileType.WALL
        floor.grid[13][x] = TileType.WALL
    for y in range(14):
        floor.grid[y][0] = TileType.WALL
        floor.grid[y][13] = TileType.WALL

    floor.grid[4][5] = TileType.WALL
    floor.grid[3][4] = TileType.WALL_DECO
    floor.grid[4][3] = TileType.MINE_CRYSTAL
    floor.grid[5][4] = TileType.MINE_BOULDER
    floor.rebuild_flags()

    game = TurnBasedGameInstance("tb-mine")
    game.floors[fid] = floor
    game.current_floor_id = fid

    player = Player(
        id="tb-hero",
        name="TurnHero",
        pos=Position(x=4, y=4),
        floor_id=fid,
        hp=200,
        max_hp=200,
        strength=12,
    )
    game.players[player.id] = player
    game._reconcile_actors()

    assert build_turn_action(game, player, msg.Move(type="MOVE", direction="RIGHT")) is None

    _give_pickaxe(player, level=0, equipped=False)
    player.pos = Position(x=1, y=1)
    assert build_turn_action(game, player, msg.Move(type="MOVE", direction="LEFT")) is None

    player.pos = Position(x=4, y=4)
    actor = game._player_actors[player.id]

    for direction, (tx, ty), expected_tile in [
        ("RIGHT", (5, 4), TileType.EMPTY_DECO),
        ("UP", (4, 3), TileType.EMPTY_DECO),
        ("LEFT", (3, 4), TileType.FLOOR),
        ("DOWN", (4, 5), TileType.EMPTY_DECO),
    ]:
        t_before = actor.scheduled_time
        assert game.submit_turn_action(player.id, msg.Move(type="MOVE", direction=direction)) is True
        game.update_tick()
        assert floor.grid[ty][tx] == expected_tile
        assert actor.scheduled_time > t_before

    assert sum(it.quantity for it in player.belongings.all_items() if isinstance(it, DarkGold)) == 1


def test_mine_tiles_flags_and_adapter_mapping():
    assert TileType.MINE_CRYSTAL == 36
    assert TileType.MINE_BOULDER == 37
    assert _SPD_TO_TILE[spd_terrain.MINE_CRYSTAL] == TileType.MINE_CRYSTAL
    assert _SPD_TO_TILE[spd_terrain.MINE_BOULDER] == TileType.MINE_BOULDER

    grid = [
        [TileType.WALL, TileType.WALL, TileType.WALL, TileType.WALL],
        [TileType.WALL, TileType.MINE_CRYSTAL, TileType.MINE_BOULDER, TileType.WALL],
        [TileType.WALL, TileType.FLOOR, TileType.FLOOR, TileType.WALL],
        [TileType.WALL, TileType.WALL, TileType.WALL, TileType.WALL],
    ]
    flags = build_flag_maps(grid)
    for x in (1, 2):
        assert flags.solid[1][x] is True
        assert flags.passable[1][x] is False
        assert flags.los_blocking[1][x] is False
