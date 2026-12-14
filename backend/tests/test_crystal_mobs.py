"""Troll Blacksmith MiningLevel crystal-quest mobs: Crystal Spire, Crystal
Guardian and Crystal Wisp, their Mob hooks and the TARGETED_CELLS event."""

import random

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import add_buff
from app.engine.entities.mobs import CrystalGuardian, CrystalSpire, CrystalWisp
from app.engine.entities.player import Player
from app.engine.game.constants import GAME_LOOP_HZ, GAME_TURN_TICKS
from app.engine.game.floor_ids import MiningBranch
from app.engine.game.run_score import QUEST_BLACKSMITH
from app.schemas.events import EVENT_MODELS, TargetedCellsData
from tests.conftest import make_open_floor
from tests.test_mining import _give_pickaxe, _make_mining_game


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



def test_mining_wall_shatter_wakes_crystal_mobs_in_range_but_not_a_recovering_guardian():
    game, floor, player, fid = _make_mining_game(w=24)
    _give_pickaxe(player)
    floor.grid[4][5] = TileType.WALL
    floor.grid[3][5] = TileType.MINE_CRYSTAL
    floor.rebuild_flags()

    wisp = CrystalWisp(id="wisp-1", pos=Position(x=7, y=4), floor_id=fid, ai_state="sleeping")
    guardian = CrystalGuardian(id="guard-1", pos=Position(x=8, y=4), floor_id=fid, ai_state="sleeping")
    recovering = CrystalGuardian(
        id="guard-2", pos=Position(x=9, y=4), floor_id=fid, ai_state="sleeping", recovering=True,
    )
    far = CrystalWisp(id="wisp-far", pos=Position(x=20, y=4), floor_id=fid, ai_state="sleeping")
    for m in (wisp, guardian, recovering, far):
        floor.mobs[m.id] = m

    game.move_entity(player.id, 1, 0)

    assert wisp.ai_state == "wandering"
    assert guardian.ai_state == "wandering"
    assert wisp.last_known_target_pos == Position(x=5, y=4)
    assert recovering.ai_state == "sleeping"
    assert far.ai_state == "sleeping"


def test_mining_a_wall_without_adjacent_crystal_does_not_wake_crystal_mobs():
    game, floor, player, fid = _make_mining_game()
    _give_pickaxe(player)
    floor.grid[4][5] = TileType.WALL
    floor.rebuild_flags()
    wisp = CrystalWisp(id="wisp-1", pos=Position(x=7, y=4), floor_id=fid, ai_state="sleeping")
    floor.mobs[wisp.id] = wisp

    game.move_entity(player.id, 1, 0)

    assert wisp.ai_state == "sleeping"


def test_mob_hook_data_defaults_and_overrides():
    wisp, guardian, spire = CrystalWisp(), CrystalGuardian(), CrystalSpire()
    assert (spire.pickaxe_only, wisp.pickaxe_only, guardian.pickaxe_only) == (True, False, False)
    assert (spire.accepts_buffs, wisp.accepts_buffs, guardian.accepts_buffs) == (False, True, True)
    assert wisp.passable_tiles == frozenset({TileType.MINE_CRYSTAL})
    assert guardian.passable_tiles == frozenset()
    guardian.ai_state = "hunting"
    assert guardian.passable_tiles == frozenset({TileType.MINE_CRYSTAL})
    assert guardian.surprisable is True
    guardian.recovering = True
    assert guardian.surprisable is False


def test_pickaxe_strike_on_spire_needs_a_pickaxe():
    game, floor, player, fid = _make_mining_game()
    spire = CrystalSpire(id="spire-1", pos=Position(x=5, y=4), floor_id=fid)
    floor.mobs[spire.id] = spire
    player.last_attack_time = 0.0
    game.events.clear()

    game.move_entity(player.id, 1, 0)

    assert spire.hits == 0 and spire.hp == 300
    assert any(e["type"] == "MESSAGE" and "pickaxe" in e["data"]["text"] for e in game.events)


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


def test_wounded_recovering_guardian_cannot_be_sneak_attacked():
    from app.engine.systems.combat import _is_surprise_attack

    game, floor, player, fid = _make_mining_game()
    guardian = CrystalGuardian(id="cg-1", pos=Position(x=8, y=8), floor_id=fid, ai_state="sleeping")
    assert _is_surprise_attack(player, guardian, None) is True
    guardian.recovering = True
    assert _is_surprise_attack(player, guardian, None) is False


def test_turn_based_crystal_spire_bump():
    from app.engine.turn.instance import TurnBasedGameInstance
    from app.schemas import messages as msg

    fid = MiningBranch().floor_id(12)
    floor = make_open_floor(floor_id=fid, w=14, h=14, region="caves_crystal")
    for x in range(14):
        floor.grid[0][x] = TileType.WALL
        floor.grid[13][x] = TileType.WALL
    for y in range(14):
        floor.grid[y][0] = TileType.WALL
        floor.grid[y][13] = TileType.WALL
    floor.rebuild_flags()

    game = TurnBasedGameInstance("tb-mine")
    game.floors[fid] = floor
    game.current_floor_id = fid

    player = Player(
        id="tb-hero",
        name="TurnHero",
        pos=Position(x=7, y=8),
        floor_id=fid,
        hp=200,
        max_hp=200,
        strength=12,
    )
    game.players[player.id] = player
    _give_pickaxe(player, level=0, equipped=False)
    spire = CrystalSpire(id="tb-spire", pos=Position(x=8, y=8), floor_id=fid)
    floor.mobs[spire.id] = spire
    game._reconcile_actors()
    actor = game._player_actors[player.id]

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
