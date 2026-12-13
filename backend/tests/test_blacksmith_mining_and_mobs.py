# Copyright (C) 2026 ArtemNikov
#
"""Phase 3 tests for the Troll Blacksmith MiningLevel quest:
Pickaxe mining & restrictions, GnollRockfallTrap, MiningLevel respawning,
and combat/AI for CrystalSpire, CrystalGuardian, CrystalWisp,
GnollGeomancer, GnollSapper, and GnollGuard."""

import random

from app.engine.dungeon.constants import TileType, TrapType
from app.engine.dungeon.models import TrapInfo
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState
from app.engine.entities.base import Faction, Position
from app.engine.entities.blacksmith_quest import (
    CrystalGuardian,
    CrystalSpire,
    CrystalWisp,
    GnollGeomancer,
    GnollGuard,
    GnollSapper,
)
from app.engine.entities.buffs import add_buff
from app.engine.entities.items.actions import action_drop, action_throw
from app.engine.entities.items.catalog import make_catalog_item
from app.engine.entities.items.consumables import DarkGold
from app.engine.entities.items.equip import PlateArmor, make_named_melee_weapon
from app.engine.entities.player import Player
from app.engine.entities.scroll_actions import action_read, apply_scroll_target
from app.engine.game.constants import (
    GAME_LOOP_HZ,
    GAME_TURN_TICKS,
    MINING_RESPAWN_MULTIPLIER,
    RESPAWN_TURNS,
    RESPAWN_TURNS_FLOOR_SCALE,
    mining_floor_id,
)
from app.engine.game.run_score import QUEST_BLACKSMITH
from app.schemas.events import EVENT_MODELS, TargetedCellsData
from tests.conftest import make_game_with_floors, make_open_floor


def _make_mining_game(
    w: int = 18,
    h: int = 18,
    depth: int = 12,
    quest_type: int = BlacksmithQuestState.CRYSTAL,
):
    fid = mining_floor_id(depth)
    floor = make_open_floor(floor_id=fid, w=w, h=h, region="caves_crystal")
    # Paint 1-tile outer border walls like a real floor.
    for x in range(w):
        floor.grid[0][x] = TileType.WALL
        floor.grid[h - 1][x] = TileType.WALL
    for y in range(h):
        floor.grid[y][0] = TileType.WALL
        floor.grid[y][w - 1] = TileType.WALL
    floor.rebuild_flags()

    game = make_game_with_floors(floor)
    game.run_state.blacksmith_quest.quest_type = quest_type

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


# ---------------------------------------------------------------------------
# 1. Telegraphed Cell Event Schema
# ---------------------------------------------------------------------------

def test_targeted_cells_event_registered_and_validates():
    assert "TARGETED_CELLS" in EVENT_MODELS
    assert EVENT_MODELS["TARGETED_CELLS"] is TargetedCellsData
    parsed = TargetedCellsData.model_validate({
        "cells": [[3, 4], [4, 4]],
        "color": "#FF0000",
        "duration": 1.0,
    })
    assert parsed.cells == [[3, 4], [4, 4]]
    assert parsed.color == "#FF0000"
    assert parsed.duration == 1.0


# ---------------------------------------------------------------------------
# 2. Pickaxe Mining & Restrictions
# ---------------------------------------------------------------------------

def test_mining_wall_costs_4_hunger_shatters_adjacent_crystals_and_alerts_mobs():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)  # in backpack only

    floor.grid[4][5] = TileType.WALL
    floor.grid[3][5] = TileType.MINE_CRYSTAL
    floor.grid[5][6] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    wisp = CrystalWisp(id="wisp-1", pos=Position(x=7, y=4), floor_id=fid, ai_state="sleeping")
    guardian = CrystalGuardian(id="guard-1", pos=Position(x=8, y=4), floor_id=fid, ai_state="sleeping")
    floor.mobs[wisp.id] = wisp
    floor.mobs[guardian.id] = guardian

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
    assert wisp.ai_state == "wandering"
    assert guardian.ai_state == "wandering"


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


def test_mining_wall_deco_grants_stacking_dark_gold_1_hunger_no_crystal_shatter_and_logs_5():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, equipped=False)

    # Seed 4 existing dark gold ore so the next mined ore hits 5.
    player.belongings.backpack.collect(DarkGold(id="dg-0", quantity=4))

    floor.grid[4][5] = TileType.WALL_DECO
    floor.grid[3][5] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    player.hunger = 0.0
    game.events.clear()
    game.move_entity(player.id, 1, 0)

    assert floor.grid[4][5] == TileType.EMPTY_DECO
    assert floor.grid[3][5] == TileType.MINE_CRYSTAL  # NOT shattered by gold mining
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

    # Fill backpack to capacity with distinct non-stackable items.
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

    # Without pickaxe, cannot mine.
    floor.grid[4][5] = TileType.MINE_CRYSTAL
    floor.grid[5][4] = TileType.MINE_BOULDER
    floor.rebuild_flags()
    game.move_entity(player.id, 1, 0)
    assert floor.grid[4][5] == TileType.MINE_CRYSTAL

    # With pickaxe, can mine crystal and boulder (1 hunger each).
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

    # Border wall cannot be mined.
    player.pos = Position(x=1, y=1)
    player.action_until = 0.0
    game.move_entity(player.id, -1, 0)
    assert floor.grid[1][0] == TileType.WALL


def test_pickaxe_drop_throw_and_transmute_blocked_on_mining_floor():
    game, floor, player, fid = _make_mining_game()
    pick = _give_pickaxe(player, equipped=False)
    scroll = make_catalog_item("scroll_of_transmutation")
    scroll.id = "scroll-trans-1"
    player.belongings.backpack.collect(scroll)

    # Actions list omits DROP and THROW on mining floor.
    actions = pick.actions(player)
    assert "DROP" not in actions
    assert "THROW" not in actions

    # Direct drop blocked.
    action_drop(game, player, pick)
    assert game.player_has_pickaxe(player) is not None
    assert pick.id not in floor.items

    # Direct throw & ranged throw blocked.
    action_throw(game, player, pick, 6, 4)
    assert game.player_has_pickaxe(player) is not None
    res = game.perform_ranged_attack(player.id, pick.id, 6, 4)
    assert res is None
    assert game.player_has_pickaxe(player) is not None

    # Transmutation candidate list excludes Pickaxe on mining floor, and direct apply blocked.
    game.identified_kinds.add("scroll_of_transmutation")
    game.events.clear()
    action_read(game, player, scroll)
    select_events = [e for e in game.events if e["type"] == "SCROLL_SELECT_TARGET"]
    assert select_events
    assert pick.id not in select_events[-1]["data"]["candidates"]

    apply_scroll_target(game, player, scroll, pick)
    assert game.player_has_pickaxe(player) is not None
    assert player.belongings.get_item(scroll.id) is not None


# ---------------------------------------------------------------------------
# 3. CrystalSpire
# ---------------------------------------------------------------------------

def test_crystal_spire_invulnerable_to_non_pickaxe_and_buffs():
    game, floor, player, fid = _make_mining_game()
    spire = CrystalSpire(id="spire-1", pos=Position(x=6, y=4), floor_id=fid)
    floor.mobs[spire.id] = spire

    assert spire.take_damage(50) == 0
    assert spire.hp == 300
    assert spire.add_buff("burning", 10.0) is None
    assert add_buff(spire.buffs, "poison", 10.0) is None
    assert not spire.has_buff("burning")
    assert not spire.has_buff("poison")


def test_crystal_spire_pickaxe_hits_1_to_3_wakeup_and_guardian_pacing():
    game, floor, player, fid = _make_mining_game(w=26, h=14)
    _give_pickaxe(player, level=0, equipped=False)
    player.pos = Position(x=4, y=6)
    player.invisible = 5

    spire = CrystalSpire(id="spire-1", pos=Position(x=5, y=6), floor_id=fid)
    close_sleeping = CrystalGuardian(id="cg-close", pos=Position(x=10, y=6), floor_id=fid, ai_state="sleeping")
    far_awake = CrystalGuardian(id="cg-far", pos=Position(x=20, y=6), floor_id=fid, ai_state="wandering")
    wisp = CrystalWisp(id="cw-1", pos=Position(x=14, y=6), floor_id=fid, ai_state="sleeping")
    for m in (spire, close_sleeping, far_awake, wisp):
        floor.mobs[m.id] = m

    # Hit 1 while NEUTRAL: deals pickaxe dmg, dispels invisibility, warns, stays NEUTRAL.
    player.last_attack_time = 0.0
    game.events.clear()
    game.move_entity(player.id, 1, 0)
    assert spire.hits == 1
    assert spire.hp < 300
    assert player.invisible == 0
    assert spire.faction == Faction.NEUTRAL
    assert any(e["type"] == "MESSAGE" for e in game.events)

    # Hit 2
    player.last_attack_time = 0.0
    game.move_entity(player.id, 1, 0)
    assert spire.hits == 2
    assert spire.faction == Faction.NEUTRAL

    # Hit 3: awakens Spire, wakes & paces guardians, beckons wisp.
    player.last_attack_time = 0.0
    game.events.clear()
    game.move_entity(player.id, 1, 0)
    assert spire.hits == 3
    assert spire.faction == Faction.DUNGEON
    assert spire.ai_state == "hunting"
    assert spire.ability_cooldown == 1.0
    assert close_sleeping.ai_state == "hunting"
    assert close_sleeping.has_buff("paralysis")
    assert far_awake.ai_state == "hunting"
    assert far_awake.has_buff("haste")
    assert wisp.ai_state == "wandering"


def test_crystal_spire_telegraphed_waves_damage_knockback_score_and_guardian_bonus():
    random.seed(42)
    game, floor, player, fid = _make_mining_game()
    player.pos = Position(x=8, y=8)
    player.hp = 200
    player.max_hp = 200

    spire = CrystalSpire(
        id="spire-1",
        pos=Position(x=5, y=8),
        floor_id=fid,
        faction=Faction.DUNGEON,
        ai_state="hunting",
        hits=3,
        hp=90,  # < 100 -> 3 waves!
        ability_cooldown=0.0,
    )
    guardian = CrystalGuardian(id="cg-1", pos=Position(x=8, y=7), floor_id=fid, ai_state="hunting")
    wisp = CrystalWisp(id="cw-1", pos=Position(x=8, y=9), floor_id=fid, ai_state="hunting")
    for m in (spire, guardian, wisp):
        floor.mobs[m.id] = m

    # Force diamond AOE by mocking randint or checking wave behavior
    orig_randint = random.randint
    random.randint = lambda a, b: 0 if (a, b) == (0, 1) else orig_randint(a, b)
    try:
        game.events.clear()
        game._tick_mob(spire, floor, fid)
    finally:
        random.randint = orig_randint

    # Telegraph emitted and 3 waves queued.
    tg_events = [e for e in game.events if e["type"] == "TARGETED_CELLS"]
    assert len(tg_events) == 1
    TargetedCellsData.model_validate(tg_events[0]["data"])
    assert len(spire.targeted_cells) == 3

    # Advance through telegraph delay to resolve wave 1.
    score_before = game.quest_scores.get(QUEST_BLACKSMITH, 0)
    p_hp_before = player.hp
    g_hp_before = guardian.hp
    w_hp_before = wisp.hp

    ticks = int(round(1.0 * GAME_LOOP_HZ)) + 2
    for _ in range(ticks):
        game._tick_mob(spire, floor, fid)

    # Wave 1 resolved -> cells became MINE_CRYSTAL, player took 6..15 + -100 score + knockback,
    # guardian took 18..27 + 30s cripple, wisp untouched.
    assert floor.grid[8][8] == TileType.MINE_CRYSTAL
    assert 6 <= (p_hp_before - player.hp) <= 15
    assert game.quest_scores[QUEST_BLACKSMITH] == score_before - 100
    assert (player.pos.x, player.pos.y) != (8, 8)
    assert 18 <= (g_hp_before - guardian.hp) <= 27
    assert guardian.has_buff("cripple")
    assert guardian.get_buff("cripple").remaining >= 29.0
    assert wisp.hp == w_hp_before
    # Next wave (wave 2) telegraphed!
    assert len(spire.targeted_cells) == 2


def test_crystal_spire_death_sets_boss_beaten_shatters_crystals_kills_guardians_blinds_wisps():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player, level=5, equipped=True)
    player.pos = Position(x=7, y=8)

    spire = CrystalSpire(id="spire-1", pos=Position(x=8, y=8), floor_id=fid, hp=2, hits=3, faction=Faction.DUNGEON)
    guardian = CrystalGuardian(id="cg-1", pos=Position(x=10, y=8), floor_id=fid, ai_state="hunting")
    wisp = CrystalWisp(id="cw-1", pos=Position(x=11, y=8), floor_id=fid, ai_state="hunting")
    for m in (spire, guardian, wisp):
        floor.mobs[m.id] = m

    floor.grid[8][9] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    player.last_attack_time = 0.0
    game.move_entity(player.id, 1, 0)

    assert not spire.is_alive
    assert game.run_state.blacksmith_quest.boss_beaten is True
    assert floor.grid[8][9] == TileType.FLOOR
    assert not guardian.is_alive  # truly killed despite crumple!
    assert wisp.is_alive
    assert wisp.has_buff("blindness")
    assert wisp.get_buff("blindness").remaining >= 4.5


# ---------------------------------------------------------------------------
# 4. CrystalGuardian & CrystalWisp
# ---------------------------------------------------------------------------

def test_crystal_guardian_crumple_recover_corridor_speed_and_crystal_smash():
    game, floor, player, fid = _make_mining_game()
    guardian = CrystalGuardian(id="cg-1", pos=Position(x=8, y=8), floor_id=fid, ai_state="hunting")
    floor.mobs[guardian.id] = guardian

    # Normal fatal damage crumples at 1 HP instead of dying.
    guardian.take_damage(999)
    assert guardian.is_alive is True
    assert guardian.hp == 1
    assert guardian.recovering is True
    assert guardian.get_effective_defense_skill() == 0

    # Hitting while recovering keeps HP >= 1.
    guardian.take_damage(50)
    assert guardian.hp == 1
    assert guardian.is_alive is True

    # Regenerates +5 HP per turn (GAME_TURN_TICKS) until max_hp, then recovers.
    for _ in range(GAME_TURN_TICKS):
        game._tick_mob(guardian, floor, fid)
    assert guardian.hp == 6
    assert guardian.recovering is True

    for _ in range(GAME_TURN_TICKS * 20):
        game._tick_mob(guardian, floor, fid)
    assert guardian.hp == guardian.max_hp
    assert guardian.recovering is False

    # Narrow 1-tile corridor slows speed to 0.25.
    guardian.pos = Position(x=8, y=8)
    for x in (7, 8, 9):
        floor.grid[7][x] = TileType.WALL
        floor.grid[9][x] = TileType.WALL
    floor.rebuild_flags()
    assert floor.flags.open_space[8][8] is False
    game._tick_mob(guardian, floor, fid)
    assert guardian.speed == 0.25

    # Hunting guardian smashes MINE_CRYSTAL when stepping into it.
    guardian.pos = Position(x=8, y=8)
    floor.grid[8][7] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()
    game.events.clear()
    game.move_entity(guardian.id, -1, 0)
    assert (guardian.pos.x, guardian.pos.y) == (7, 8)
    assert floor.grid[8][7] == TileType.FLOOR
    assert any(e["type"] == "PLAY_SOUND" and e["data"]["sound"] == "SHATTER" for e in game.events)


def test_crystal_guardian_does_not_wake_without_passable_path_and_score_penalty():
    game, floor, player, fid = _make_mining_game()
    player.pos = Position(x=3, y=5)

    # Seal column 5 with MINE_CRYSTAL so guardian sees player (crystals don't block LOS)
    # but has no passable path.
    for y in range(1, floor.height - 1):
        floor.grid[y][5] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    guardian = CrystalGuardian(id="cg-1", pos=Position(x=7, y=5), floor_id=fid, ai_state="sleeping")
    floor.mobs[guardian.id] = guardian
    game._tick_mob(guardian, floor, fid)
    assert guardian.ai_state == "sleeping"

    # Score penalty when attacking hero without a damaged CrystalSpire within 8 tiles.
    score_before = game.quest_scores.get(QUEST_BLACKSMITH, 0)
    game.quest_penalty_on_attack(guardian, player)
    assert game.quest_scores[QUEST_BLACKSMITH] == score_before - 100

    # No penalty when a damaged CrystalSpire is within 8 tiles.
    spire = CrystalSpire(id="spire-1", pos=Position(x=9, y=5), floor_id=fid, hp=250)
    floor.mobs[spire.id] = spire
    score_mid = game.quest_scores[QUEST_BLACKSMITH]
    game.quest_penalty_on_attack(guardian, player)
    assert game.quest_scores[QUEST_BLACKSMITH] == score_mid


def test_crystal_wisp_phases_through_crystals_and_fires_light_beam():
    game, floor, player, fid = _make_mining_game()
    player.pos = Position(x=4, y=4)
    player.defense_skill = 0

    wisp = CrystalWisp(id="cw-1", pos=Position(x=8, y=4), floor_id=fid, ai_state="hunting")
    floor.mobs[wisp.id] = wisp

    # CrystalWisp phases through MINE_CRYSTAL without breaking it.
    floor.grid[4][7] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()
    game.move_entity(wisp.id, -1, 0)
    assert (wisp.pos.x, wisp.pos.y) == (7, 4)
    assert floor.grid[4][7] == TileType.MINE_CRYSTAL

    # Ranged LightBeam zap hits player at distance.
    floor.grid[4][7] = TileType.FLOOR
    floor.rebuild_flags()
    wisp.last_attack_time = 0.0
    hp_before = player.hp
    game.events.clear()
    game._tick_mob(wisp, floor, fid)
    assert any(
        e["type"] == "RANGED_ATTACK" and e["data"].get("beam_type") == "light_beam"
        for e in game.events
    )
    assert 5 <= (hp_before - player.hp) <= 10


# ---------------------------------------------------------------------------
# 5. GnollGeomancer, GnollSapper, GnollGuard
# ---------------------------------------------------------------------------

def test_gnoll_geomancer_rock_armor_wakeup_sapper_invuln_brackets_and_death():
    random.seed(7)
    game, floor, player, fid = _make_mining_game(w=22, h=22, quest_type=BlacksmithQuestState.GNOLL)
    _give_pickaxe(player, level=0, equipped=False)
    player.pos = Position(x=4, y=5)

    # Put a WALL_DECO on the path so carve_rock_and_dash drops DarkGold.
    floor.grid[5][8] = TileType.WALL_DECO
    floor.grid[5][7] = TileType.WALL
    floor.rebuild_flags()

    geo = GnollGeomancer(id="geo-1", pos=Position(x=5, y=5), floor_id=fid, rock_armor=50, ai_state="sleeping")
    sapper = GnollSapper(id="sap-1", pos=Position(x=12, y=5), floor_id=fid, spawn_pos=(12, 5), ai_state="sleeping")
    guard = GnollGuard(id="grd-1", pos=Position(x=13, y=5), floor_id=fid, partner_id=sapper.id, ai_state="sleeping")
    sapper.partner_id = guard.id
    for m in (geo, sapper, guard):
        floor.mobs[m.id] = m

    # Immune to non-pickaxe damage & buffs while sleeping/armored.
    assert geo.take_damage(40) == 0
    assert geo.add_buff("burning", 5.0) is None
    assert not geo.has_buff("burning")

    # 3 Pickaxe hits wake Geomancer, execute carve_rock_and_dash, link sapper, wake guards/sappers.
    for expected_hit in (1, 2, 3):
        player.last_attack_time = 0.0
        game.move_entity(player.id, 1, 0)
        assert geo.hits == expected_hit
        if expected_hit < 3:
            assert geo.ai_state == "sleeping"

    assert geo.ai_state == "hunting"
    assert geo.rock_armor < 50
    assert (geo.pos.x, geo.pos.y) != (5, 5)
    assert geo.partner_id == sapper.id
    assert sapper.partner_id == geo.id
    assert guard.partner_id is None  # sapper unlinked from guard when linked to geo
    assert guard.ai_state == "hunting"
    assert sapper.ai_state == "hunting"
    # Carve dropped DarkGold from WALL_DECO!
    assert any(isinstance(it, DarkGold) for it in floor.items.values())

    # While linked to living Sapper, Geomancer is invulnerable even to Pickaxe & HP damage.
    armor_before = geo.rock_armor
    assert geo.take_pickaxe_damage(15) == 0
    assert geo.rock_armor == armor_before

    # Kill Sapper -> clears partner_id on Geomancer!
    sapper.hp = 0
    sapper.is_alive = False
    sapper.die(floor_mobs=floor.mobs)
    game.handle_mob_death(sapper, floor, fid)
    assert geo.partner_id is None

    # Strip remaining rock_armor with Pickaxe.
    geo.take_pickaxe_damage(100)
    assert geo.rock_armor == 0

    # Add a 2nd sapper spawn so bracket dash has a destination.
    sapper2 = GnollSapper(id="sap-2", pos=Position(x=5, y=14), floor_id=fid, spawn_pos=(5, 14), ai_state="hunting")
    floor.mobs[sapper2.id] = sapper2
    geo.sapper_spawns.append((5, 14))

    # Massive hit from bracket 2 (150 HP) clamps at 51 HP, re-shields 25, queues dash!
    geo.take_damage(500)
    assert geo.is_alive is True
    assert geo.hp == 51
    assert geo.rock_armor == 25
    assert geo.pending_dash is True
    game._tick_mob(geo, floor, fid)
    assert geo.pending_dash is False

    # Unlink sapper2 and strip armor, then massive hit from bracket 1 (51 HP) clamps at 1 HP!
    geo.partner_id = None
    geo.rock_armor = 0
    geo.take_damage(500)
    assert geo.is_alive is True
    assert geo.hp == 1
    assert geo.rock_armor == 25

    # In final bracket (hp == 1 < 50), stripping armor & hitting kills Geomancer!
    geo.rock_armor = 0
    geo.partner_id = None
    near_boulder = (min(floor.width - 2, geo.pos.x + 2), geo.pos.y)
    far_boulder = (min(floor.width - 2, geo.pos.x + 10), min(floor.height - 2, geo.pos.y + 10))
    floor.grid[near_boulder[1]][near_boulder[0]] = TileType.MINE_BOULDER
    floor.grid[far_boulder[1]][far_boulder[0]] = TileType.MINE_BOULDER
    floor.rebuild_flags()

    geo.take_damage(10)
    assert not geo.is_alive
    game.handle_mob_death(geo, floor, fid)
    assert game.run_state.blacksmith_quest.boss_beaten is True
    assert floor.grid[near_boulder[1]][near_boulder[0]] == TileType.EMPTY_DECO
    assert floor.grid[far_boulder[1]][far_boulder[0]] == TileType.MINE_BOULDER


def test_gnoll_geomancer_boulder_toss_and_rockfall_respect_barricade():
    random.seed(11)
    game, floor, player, fid = _make_mining_game(quest_type=BlacksmithQuestState.GNOLL)
    player.pos = Position(x=8, y=8)
    player.hp = 200
    player.max_hp = 200

    # Place a barricade next to (6, 8) and test rockfall avoids cells adjacent to BARRICADE.
    floor.grid[8][5] = TileType.BARRICADE
    floor.rebuild_flags()

    geo = GnollGeomancer(
        id="geo-1",
        pos=Position(x=12, y=8),
        floor_id=fid,
        ai_state="hunting",
        rock_armor=0,
        ability_cooldown=0.0,
        last_was_rockfall=False,
    )
    floor.mobs[geo.id] = geo

    # No boulders around -> forces Rockfall AOE.
    game.events.clear()
    game._tick_mob(geo, floor, fid)
    tg = [e for e in game.events if e["type"] == "TARGETED_CELLS"]
    assert len(tg) == 1
    warned_cells = {tuple(c) for c in tg[0]["data"]["cells"]}
    # No cell within Chebyshev 1 of the BARRICADE at (5, 8) should be targeted.
    for cx, cy in warned_cells:
        assert max(abs(cx - 5), abs(cy - 8)) > 1

    # Now test Boulder Toss: place boulders in FOV, force boulder toss, verify boulder removed & player damaged + paralyzed.
    geo.pending_rockfall = None
    geo.last_was_rockfall = True
    geo.ability_cooldown = 0.0
    floor.grid[8][10] = TileType.MINE_BOULDER
    floor.rebuild_flags()

    game.events.clear()
    game._tick_mob(geo, floor, fid)
    assert geo.pending_boulders is not None
    assert any(e["type"] == "TARGETED_CELLS" for e in game.events)

    score_before = game.quest_scores.get(QUEST_BLACKSMITH, 0)
    hp_before = player.hp
    ticks = int(round(1.0 * GAME_LOOP_HZ)) + 2
    for _ in range(ticks):
        game._tick_mob(geo, floor, fid)

    assert floor.grid[8][10] == TileType.FLOOR
    assert 6 <= (hp_before - player.hp) <= 12
    assert game.quest_scores[QUEST_BLACKSMITH] == score_before - 100
    assert player.has_buff("paralysis")


def test_gnoll_sapper_dr_and_gnoll_guard_spear_reach_2_and_paralysis():
    game, floor, player, fid = _make_mining_game(quest_type=BlacksmithQuestState.GNOLL)
    player.pos = Position(x=6, y=6)
    player.defense_skill = 0
    player.dr_min = 0
    player.dr_max = 0

    sapper = GnollSapper(id="sap-1", pos=Position(x=10, y=6), floor_id=fid, spawn_pos=(10, 6), ai_state="hunting")
    guard = GnollGuard(id="grd-1", pos=Position(x=8, y=6), floor_id=fid, partner_id=sapper.id, ai_state="hunting")
    sapper.partner_id = guard.id
    floor.mobs[sapper.id] = sapper
    floor.mobs[guard.id] = guard

    # Partner 75% DR: 20 -> 5 dmg.
    assert guard.take_damage(20) == 5

    # Killing sapper clears partner_id and removes 75% DR.
    sapper.hp = 0
    sapper.is_alive = False
    sapper.die(floor_mobs=floor.mobs)
    game.handle_mob_death(sapper, floor, fid)
    assert guard.partner_id is None
    assert guard.take_damage(20) == 20

    # Spear reach-2 attack deals 16..22 dmg at distance 2.
    guard.hp = 35
    guard.last_attack_time = 0.0
    hp_before = player.hp
    game._tick_mob(guard, floor, fid)
    dealt_reach = hp_before - player.hp
    assert 16 <= dealt_reach <= 22

    # Adjacent attack deals 6..12 dmg.
    guard.pos = Position(x=7, y=6)
    guard.last_attack_time = 0.0
    hp_before = player.hp
    game.move_entity(guard.id, -1, 0)
    dealt_adj = hp_before - player.hp
    assert 6 <= dealt_adj <= 12

    # Loot table contains 10% Spear drop.
    assert any(d.item_kind == "spear" and abs(d.chance - 0.1) < 1e-6 for d in guard.loot_table)


# ---------------------------------------------------------------------------
# 6. GnollRockfallTrap
# ---------------------------------------------------------------------------

def test_gnoll_rockfall_trap_aoe_barricade_armor_ignore_paralysis_and_boulders():
    random.seed(123)
    game, floor, player, fid = _make_mining_game(quest_type=BlacksmithQuestState.GNOLL)
    # Give hero heavy armor to verify damage ignores armor DR.
    armor = PlateArmor(id="plate-1", level=5)
    player.belongings.armor = armor
    player.pos = Position(x=8, y=8)

    guard = GnollGuard(id="grd-1", pos=Position(x=9, y=8), floor_id=fid, ai_state="hunting")
    geo = GnollGeomancer(id="geo-1", pos=Position(x=8, y=9), floor_id=fid, rock_armor=0, ai_state="hunting")
    # Put another guard next to a BARRICADE at (6, 8) -> protected!
    floor.grid[8][6] = TileType.BARRICADE
    protected_guard = GnollGuard(id="grd-prot", pos=Position(x=7, y=8), floor_id=fid, ai_state="hunting")
    for m in (guard, geo, protected_guard):
        floor.mobs[m.id] = m
    floor.rebuild_flags()

    floor.grid[8][8] = TileType.TRAP
    floor.traps[(8, 8)] = TrapInfo(x=8, y=8, trap_type=TrapType.GNOLL_ROCKFALL_TRAP, hidden=False, active=True)

    p_hp_before = player.hp
    g_hp_before = guard.hp
    geo_hp_before = geo.hp
    prot_hp_before = protected_guard.hp

    game.events.clear()
    game.trigger_trap_at(floor, 8, 8, fid)

    # Player took 6..12 armor-ignoring damage + 3s paralysis.
    assert 6 <= (p_hp_before - player.hp) <= 12
    assert player.has_buff("paralysis")
    assert player.get_buff("paralysis").remaining <= 3.5

    # GnollGuard took 6..12 damage + 10s paralysis.
    assert 6 <= (g_hp_before - guard.hp) <= 12
    assert guard.has_buff("paralysis")
    assert guard.get_buff("paralysis").remaining >= 9.5

    # GnollGeomancer skipped.
    assert geo.hp == geo_hp_before
    assert not geo.has_buff("paralysis")

    # Protected guard next to BARRICADE skipped.
    assert protected_guard.hp == prot_hp_before
    assert not protected_guard.has_buff("paralysis")

    # At least one unoccupied non-trap cell in 5x5 became MINE_BOULDER.
    boulders = [
        (x, y)
        for y in range(6, 11)
        for x in range(6, 11)
        if floor.grid[y][x] == TileType.MINE_BOULDER
    ]
    assert len(boulders) >= 1
    assert (8, 8) not in boulders  # trap's own cell never becomes boulder


# ---------------------------------------------------------------------------
# 7. MiningLevel Mob Respawning
# ---------------------------------------------------------------------------

def test_mining_level_respawning_3x_slower_limit_minus_1_and_quest_mob_type():
    # Crystal quest spawns CrystalWisp, respects mob_limit - 1, and takes 3x cooldown.
    game, floor, player, fid = _make_mining_game(depth=12, quest_type=BlacksmithQuestState.CRYSTAL)
    floor.mob_limit = 3  # effective limit on mining floor = 2

    # 2 alive mobs -> already at limit (3 - 1 = 2), should NOT respawn.
    floor.mobs["m1"] = CrystalWisp(id="m1", pos=Position(x=10, y=10), floor_id=fid)
    floor.mobs["m2"] = CrystalWisp(id="m2", pos=Position(x=11, y=10), floor_id=fid)
    base_ticks = RESPAWN_TURNS + 12 * RESPAWN_TURNS_FLOOR_SCALE
    floor.respawn_counter = base_ticks * MINING_RESPAWN_MULTIPLIER + 10
    game._process_respawns(fid, floor, [player])
    assert len(floor.mobs) == 2

    # Drop to 1 alive mob -> below limit; 1x base_ticks is NOT enough (3x required).
    del floor.mobs["m2"]
    floor.respawn_counter = base_ticks
    game._process_respawns(fid, floor, [player])
    assert len(floor.mobs) == 1

    # At 3x base_ticks -> spawns a CrystalWisp!
    floor.respawn_counter = base_ticks * MINING_RESPAWN_MULTIPLIER
    game._process_respawns(fid, floor, [player])
    assert len(floor.mobs) == 2
    new_mobs = [m for k, m in floor.mobs.items() if k != "m1"]
    assert len(new_mobs) == 1
    assert isinstance(new_mobs[0], CrystalWisp)

    # Gnoll quest spawns GnollGuard!
    game2, floor2, player2, fid2 = _make_mining_game(depth=12, quest_type=BlacksmithQuestState.GNOLL)
    floor2.mob_limit = 2  # effective limit = 1
    floor2.respawn_counter = base_ticks * MINING_RESPAWN_MULTIPLIER
    game2._process_respawns(fid2, floor2, [player2])
    assert len(floor2.mobs) == 1
    spawned = next(iter(floor2.mobs.values()))
    assert isinstance(spawned, GnollGuard)


def test_gnoll_sapper_wakes_partner_and_leashes_within_3_tiles_of_spawn():
    game, floor, player, fid = _make_mining_game(quest_type=BlacksmithQuestState.GNOLL)
    player.pos = Position(x=7, y=6)

    sapper = GnollSapper(
        id="sap-1", pos=Position(x=9, y=6), floor_id=fid,
        spawn_pos=(9, 6), ai_state="hunting", ability_cooldown=10.0,
    )
    guard = GnollGuard(
        id="grd-1", pos=Position(x=10, y=6), floor_id=fid,
        partner_id=sapper.id, ai_state="sleeping",
    )
    sapper.partner_id = guard.id
    floor.mobs[sapper.id] = sapper
    floor.mobs[guard.id] = guard

    # Player within 3 tiles wakes partner guard.
    game._tick_mob(sapper, floor, fid)
    assert guard.ai_state == "hunting"
    assert guard.aggro_target_id == player.id

    # When out of sight and > 3 tiles from spawn_pos, sapper steps back toward spawn_pos.
    player.pos = Position(x=1, y=1)
    floor.grid[2][1] = TileType.WALL
    floor.grid[2][2] = TileType.WALL
    floor.grid[1][2] = TileType.WALL
    floor.rebuild_flags()
    sapper.pos = Position(x=14, y=6)
    game._tick_mob(sapper, floor, fid)
    assert sapper.pos.x < 14


# ---------------------------------------------------------------------------
# 8. Regression Tests: Scaling Depth, Inter-Floor Teleports, Turn-Based
#    Mining & CrystalSpire Bump, and Branch Entrance Protection
# ---------------------------------------------------------------------------

def test_scaling_depth_on_mining_floor_uses_floor_depth_and_respects_ascension():
    from app.engine.game.constants import ASCENSION_SCALING_DEPTH

    game, _floor, _player, fid = _make_mining_game(depth=12)
    assert game.scaling_depth(fid) == 12
    assert game.scaling_depth(mining_floor_id(14)) == 14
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
    mine_fid = mining_floor_id(12)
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

    # interfloor_teleport_allowed is False on MiningLevel and True on normal caves floor.
    assert game.interfloor_teleport_allowed(mage) is False
    mage.floor_id = 12
    assert game.interfloor_teleport_allowed(mage) is True
    mage.floor_id = mine_fid

    # Scroll of Passage blocked on mining floor.
    from app.engine.entities.items.scrolls import ScrollOfPassage
    passage = ScrollOfPassage(id="scroll-pass-1")
    mage.belongings.backpack.collect(passage)
    action_read(game, mage, passage)
    assert mage.floor_id == mine_fid

    # Lloyd's Beacon: SET blocked on mining floor.
    beacon = LloydsBeacon(id="lb-1", charge=3, charge_cap=3)
    action_beacon_set(game, mage, beacon)
    assert beacon.beacon_floor is None

    # Lloyd's Beacon: RETURN from mining floor to caves blocked (no charge spent).
    beacon.beacon_floor = 12
    beacon.beacon_x = 4
    beacon.beacon_y = 4
    action_beacon_return(game, mage, beacon)
    assert mage.floor_id == mine_fid
    assert beacon.charge == 3

    # Lloyd's Beacon: RETURN from caves to mining floor blocked (no charge spent).
    mage.floor_id = 12
    beacon.beacon_floor = mine_fid
    beacon.beacon_x = 4
    beacon.beacon_y = 4
    action_beacon_return(game, mage, beacon)
    assert mage.floor_id == 12
    assert beacon.charge == 3

    # Mage Warp Beacon: PLACE blocked on mining floor (no charge spent).
    ability = WarpBeaconArmorAbility()
    mage.floor_id = mine_fid
    assert ability.use_with_option(game, mage, 5, 5, None) is False
    assert mage.warp_beacon is None
    assert mage.armor_charge == 100.0

    # Mage Warp Beacon: TELEPORT from mining floor to caves blocked (no charge spent).
    mage.warp_beacon = WarpBeaconPlacement(x=4, y=4, floor_id=12)
    assert ability.use_with_option(game, mage, None, None, "teleport") is False
    assert mage.floor_id == mine_fid
    assert mage.armor_charge == 100.0
    # Direct _warp_to_floor also refuses from mining floor.
    ability._warp_to_floor(game, mage, mage.warp_beacon)
    assert mage.floor_id == mine_fid

    # Mage Warp Beacon: TELEPORT from caves to mining floor blocked (no charge spent).
    mage.floor_id = 12
    mage.warp_beacon = WarpBeaconPlacement(x=4, y=4, floor_id=mine_fid)
    assert ability.use_with_option(game, mage, None, None, "teleport") is False
    assert mage.floor_id == 12
    assert mage.armor_charge == 100.0
    # Direct _warp_to_floor also refuses destination mining floor.
    ability._warp_to_floor(game, mage, mage.warp_beacon)
    assert mage.floor_id == 12


def test_turn_based_mining_and_crystal_spire_bump():
    from app.engine.turn.actions import build_turn_action
    from app.engine.turn.instance import TurnBasedGameInstance
    from app.schemas import messages as msg

    fid = mining_floor_id(12)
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

    # Without pickaxe: bumping interior wall is NOT actionable.
    assert build_turn_action(game, player, msg.Move(type="MOVE", direction="RIGHT")) is None

    # With pickaxe: interior mineable tiles are actionable, border walls are not.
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

    # DarkGold collected from WALL_DECO at (4, 3).
    assert sum(it.quantity for it in player.belongings.all_items() if isinstance(it, DarkGold)) == 1

    # Neutral CrystalSpire bump strikes cleanly in turn-based mode and awakens on 3rd hit.
    spire = CrystalSpire(id="tb-spire", pos=Position(x=8, y=8), floor_id=fid)
    floor.mobs[spire.id] = spire
    player.pos = Position(x=7, y=8)
    game._reconcile_actors()

    assert spire.faction == Faction.NEUTRAL
    for expected_hits in (1, 2, 3):
        t_before = actor.scheduled_time
        hp_before = spire.hp
        assert game.submit_turn_action(player.id, msg.Move(type="MOVE", direction="RIGHT")) is True
        game.update_tick()
        assert spire.hits == expected_hits
        assert spire.hp < hp_before
        assert actor.scheduled_time > t_before

    assert spire.faction == Faction.DUNGEON


def test_crystal_spire_wave_preserves_branch_entrance_tile_and_still_damages_hero():
    from app.engine.game.ai_crystal_spire import _resolve_spire_wave

    game, floor, player, fid = _make_mining_game()
    floor.branch_entrance_pos = (8, 8)
    floor.grid[8][8] = TileType.STAIRS_UP
    floor.grid[7][8] = TileType.FLOOR
    floor.rebuild_flags()

    player.pos = Position(x=8, y=8)
    player.hp = 200
    player.max_hp = 200
    spire = CrystalSpire(
        id="spire-ent",
        pos=Position(x=5, y=8),
        floor_id=fid,
        faction=Faction.DUNGEON,
        hits=3,
    )
    floor.mobs[spire.id] = spire

    hp_before = player.hp
    score_before = game.quest_scores.get(QUEST_BLACKSMITH, 0)
    _resolve_spire_wave(game, spire, [(8, 8), (8, 7)], floor, fid)

    assert floor.grid[8][8] == TileType.STAIRS_UP
    assert floor.grid[7][8] == TileType.MINE_CRYSTAL
    assert 6 <= (hp_before - player.hp) <= 15
    assert game.quest_scores[QUEST_BLACKSMITH] == score_before - 100


