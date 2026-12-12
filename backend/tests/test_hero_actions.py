"""SPD `HeroAction` far taps: `TAP_CELL` is resolved once into a stored intent (`Hero.handle`) that every
hero step carries out (`Hero.act`), re-pathing toward the target (`Hero.getCloser`), in both game modes."""

import pytest

from app.api import ws_handlers  # noqa: F401  (registers dispatcher handlers)
from app.api.dispatcher import dispatcher
from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.items.union import Chest
from app.engine.entities.mobs.sewers import Rat
from app.engine.entities.quest_bosses import Ghost
from app.engine.game.constants import PATH_BLOCKED_GIVE_UP_TICKS, TIME_TO_MOVE_BASE, TURN_MOVE_TIME_SCALE
from app.engine.game.hero_action import (
    HeroActionResult,
    hero_action_step,
    hero_step_toward,
    resolve_hero_action,
)
from app.engine.game.movement.controller import ALCHEMY, ATTACK, INTERACT, MOVE
from app.engine.manager import GameInstance
from app.engine.mechanics.spd_pathfinder import find_path_to_goals
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg

SIZE = 20


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g = request.param("hero-actions")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * SIZE for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    hero = g.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    if _is_turn(g):
        g.update_tick()
    return g, floor, hero


def _is_turn(game):
    return isinstance(game, TurnBasedGameInstance)


def _tap(game, hero, x, y):
    message = msg.TapCell(type="TAP_CELL", x=x, y=y)
    if _is_turn(game):
        return game.submit_turn_action(hero.id, message)
    dispatcher._handlers[msg.TapCell](game, hero.id, message)
    return hero.movement.hero_action is not None


def _log(game):
    return game.__dict__.setdefault("hero_events", [])


def _tick(game, ticks=1):
    for _ in range(ticks):
        for p in game.players.values():
            p.movement._cooldown_until = 0.0
            p.action_until = 0.0
            if _is_turn(game) and p.id != "p1":
                game.submit_turn_action(p.id, msg.Wait(type="WAIT"))
        game.update_tick()
        _log(game).extend(game.flush_events())


def _run_until_idle(game, hero, limit=40):
    for _ in range(limit):
        _tick(game)
        if hero.movement.hero_action is None:
            return
    raise AssertionError("hero action never finished")


def _events(game, kind):
    return [e for e in _log(game) if e["type"] == kind]


def _cheb(a, b):
    return max(abs(a.pos.x - b.pos.x), abs(a.pos.y - b.pos.y))


def _ghost(game, floor, x, y):
    game.run_state.ghost_quest.quest_type = 1
    ghost = Ghost(id="ghost", pos=Position(x=x, y=y))
    ghost.floor_id = 1
    floor.mobs[ghost.id] = ghost
    return ghost


def _rat(game, floor, x, y):
    rat = game._spawn_mob_at(Rat, x, y)
    rat.pos = Position(x=x, y=y)
    rat.floor_id = 1
    floor.mobs[rat.id] = rat
    return rat


def _paint(floor, x, y, tile):
    floor.grid[y][x] = tile
    floor.rebuild_flags()


# --- resolve --------------------------------------------------------------


def test_resolve_picks_the_intent_from_what_is_on_the_cell(room):
    game, floor, hero = room
    ghost = _ghost(game, floor, 9, 5)
    rat = _rat(game, floor, 5, 9)
    _paint(floor, 12, 5, TileType.ALCHEMY)

    assert resolve_hero_action(game, hero, 9, 5).kind == INTERACT
    assert resolve_hero_action(game, hero, 9, 5).target_id == ghost.id
    assert resolve_hero_action(game, hero, 5, 9).kind == ATTACK
    assert resolve_hero_action(game, hero, 5, 9).target_id == rat.id
    assert resolve_hero_action(game, hero, 12, 5).kind == ALCHEMY
    assert resolve_hero_action(game, hero, 7, 7).kind == MOVE


def test_resolve_ignores_own_cell_out_of_bounds_and_bare_walls(room):
    game, floor, hero = room
    _paint(floor, 8, 5, TileType.WALL)

    assert resolve_hero_action(game, hero, 5, 5) is None
    assert resolve_hero_action(game, hero, -1, 5) is None
    assert resolve_hero_action(game, hero, 5, SIZE) is None
    assert resolve_hero_action(game, hero, 8, 5) is None


def test_a_mob_outside_the_field_of_view_is_a_plain_move(room):
    game, floor, hero = room
    _paint(floor, 7, 5, TileType.WALL)
    _paint(floor, 7, 4, TileType.WALL)
    _paint(floor, 7, 6, TileType.WALL)
    _rat(game, floor, 12, 5)

    assert resolve_hero_action(game, hero, 12, 5).kind == MOVE


# --- NPC ------------------------------------------------------------------


def test_far_tap_on_the_ghost_walks_up_and_talks(room):
    game, floor, hero = room
    ghost = _ghost(game, floor, 11, 5)

    assert _tap(game, hero, 11, 5) is True
    _run_until_idle(game, hero)

    dialogue = _events(game, "GHOST_DIALOGUE")
    assert len(dialogue) == 1
    assert dialogue[0]["_player_id"] == hero.id
    assert _cheb(hero, ghost) <= 1


def test_the_hero_follows_a_ghost_that_wanders_off(room):
    game, floor, hero = room
    ghost = _ghost(game, floor, 11, 5)
    ghost.ai_state = "sleeping"
    _tap(game, hero, 11, 5)
    _tick(game, 2)
    assert hero.movement.hero_action is not None

    ghost.pos = Position(x=11, y=11)
    _run_until_idle(game, hero)

    assert len(_events(game, "GHOST_DIALOGUE")) == 1
    assert _cheb(hero, ghost) <= 1
    assert hero.pos.y > 5


def test_the_talk_happens_in_the_step_that_arrives_and_costs_only_that_step(room):
    game, floor, hero = room
    _ghost(game, floor, 8, 5).ai_state = "sleeping"
    _tap(game, hero, 8, 5)
    _tick(game)
    assert (hero.pos.x, hero.pos.y) == (6, 5)
    assert not _events(game, "GHOST_DIALOGUE")

    hero.movement._cooldown_until = 0.0
    before = game._player_actors["p1"].scheduled_time if _is_turn(game) else None
    _tick(game)

    assert (hero.pos.x, hero.pos.y) == (7, 5)
    assert len(_events(game, "GHOST_DIALOGUE")) == 1
    assert hero.movement.hero_action is None
    if before is not None:
        assert game._player_actors["p1"].scheduled_time - before == pytest.approx(TIME_TO_MOVE_BASE * TURN_MOVE_TIME_SCALE)


def test_tapping_an_adjacent_npc_in_a_turn_room_costs_no_turn():
    game = TurnBasedGameInstance("adjacent-npc")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * SIZE for _ in range(SIZE)]
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    _ghost(game, floor, 6, 5)
    game.update_tick()
    actor = game._player_actors[hero.id]
    due = actor.scheduled_time
    game.events.clear()

    assert build_turn_action(game, hero, msg.TapCell(type="TAP_CELL", x=6, y=5)).cost == 0.0
    assert _tap(game, hero, 6, 5) is True

    assert [e["type"] for e in game.events if e["type"] == "GHOST_DIALOGUE"] == ["GHOST_DIALOGUE"]
    assert actor.pending_action is None
    assert actor.scheduled_time == due
    assert game.scheduler.now == 0.0
    assert hero.movement.hero_action is None


def test_tapping_an_adjacent_npc_in_realtime_talks_at_once():
    game = GameInstance("adjacent-npc-rt")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * SIZE for _ in range(SIZE)]
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    _ghost(game, floor, 6, 5)
    game.events.clear()

    _tap(game, hero, 6, 5)

    assert len([e for e in game.events if e["type"] == "GHOST_DIALOGUE"]) == 1
    assert hero.movement.hero_action is None


# --- attack ---------------------------------------------------------------


def test_far_tap_on_a_hostile_walks_up_and_attacks_once(room):
    game, floor, hero = room
    rat = _rat(game, floor, 5, 10)
    rat.ai_state = "sleeping"
    rat.hp = rat.max_hp = 500
    _tap(game, hero, 5, 10)
    _run_until_idle(game, hero)

    assert _cheb(hero, rat) <= 1
    _tick(game, 3)
    attacks = [e for e in _log(game)
               if e["type"] == "ATTACK" and e["data"].get("source") == hero.id]
    assert len(attacks) == 1
    assert hero.movement.hero_action is None


def test_the_attack_turn_is_charged_the_attack_delay():
    game = TurnBasedGameInstance("attack-cost")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * SIZE for _ in range(SIZE)]
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    rat = _rat(game, floor, 5, 7)
    rat.ai_state = "sleeping"
    rat.hp = rat.max_hp = 500
    game.update_tick()
    actor = game._player_actors[hero.id]

    assert _tap(game, hero, 5, 7) is True
    charged = None
    for _ in range(6):
        before = actor.scheduled_time
        had_action = hero.movement.hero_action is not None
        hero.movement._cooldown_until = 0.0
        game.update_tick()
        if had_action and hero.movement.hero_action is None:
            charged = actor.scheduled_time - before
            break

    assert charged == pytest.approx(hero.get_attack_delay())


def test_a_realtime_attack_waits_out_the_cooldown_instead_of_cancelling():
    game = GameInstance("attack-wait")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * SIZE for _ in range(SIZE)]
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    rat = _rat(game, floor, 6, 5)
    rat.hp = rat.max_hp = 500
    hero.movement.set_hero_action(resolve_hero_action(game, hero, 6, 5))
    hero.last_attack_time = __import__("time").time()

    assert hero_action_step(game, hero) == HeroActionResult.WAITING
    assert hero.movement.hero_action is not None
    assert rat.hp == 500


# --- bump targets ---------------------------------------------------------


def test_far_tap_on_a_chest_opens_it(room):
    game, floor, hero = room
    chest = Chest(id="chest", pos=Position(x=10, y=5), chest_type="CHEST")
    floor.items[chest.id] = chest

    _tap(game, hero, 10, 5)
    _run_until_idle(game, hero)

    assert _events(game, "OPEN_CHEST")
    assert chest.id not in floor.items
    assert (hero.pos.x, hero.pos.y) == (9, 5)


def test_far_tap_on_a_locked_door_with_a_key_starts_unlocking(room):
    game, floor, hero = room
    _paint(floor, 10, 5, TileType.LOCKED_DOOR)
    floor.locked_doors[(10, 5)] = "iron"
    hero.add_key("iron", 1)

    _tap(game, hero, 10, 5)
    _run_until_idle(game, hero)

    assert _events(game, "UNLOCK")
    assert (hero.pos.x, hero.pos.y) == (9, 5)


def test_far_tap_on_a_well_drinks_from_it(room):
    game, floor, hero = room
    _paint(floor, 10, 5, TileType.WELL)
    well = {"pos": (10, 5), "water_type": "health", "used": False}
    floor.generation_meta["magic_wells"] = [well]

    _tap(game, hero, 10, 5)
    _run_until_idle(game, hero)

    assert well["used"] is True


def test_far_tap_on_the_stairs_changes_floor(room):
    game, floor, hero = room
    _paint(floor, 10, 5, TileType.STAIRS_DOWN)

    _tap(game, hero, 10, 5)
    _run_until_idle(game, hero)

    assert hero.floor_id == 2
    assert hero.movement.hero_action is None
    assert _events(game, "STAIRS_DOWN")


# --- alchemy --------------------------------------------------------------


def test_far_tap_on_a_pot_walks_next_to_it_and_opens_alchemy_for_that_player_only(room):
    game, floor, hero = room
    other = game.add_player("p2", "Other", "mage")
    other.floor_id = 1
    other.pos = Position(x=1, y=1)
    _paint(floor, 11, 5, TileType.ALCHEMY)

    _tap(game, hero, 11, 5)
    _run_until_idle(game, hero)

    opened = _events(game, "OPEN_ALCHEMY")
    assert len(opened) == 1
    assert opened[0]["data"] == {"player": hero.id}
    assert opened[0]["_player_id"] == hero.id
    assert abs(hero.pos.x - 11) + abs(hero.pos.y - 5) == 1


def test_a_pot_tapped_from_the_next_cell_opens_without_a_turn_in_a_turn_room():
    game = TurnBasedGameInstance("pot-adjacent")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * SIZE for _ in range(SIZE)]
    floor.mobs.clear()
    floor.grid[5][6] = TileType.ALCHEMY
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    game.update_tick()
    game.events.clear()

    assert _tap(game, hero, 6, 5) is True

    assert [e["type"] for e in game.events] == ["OPEN_ALCHEMY"]
    assert game.scheduler.now == 0.0


# --- routing --------------------------------------------------------------


def test_find_path_reaches_a_goal_cell_that_is_not_passable():
    width = 6
    passable = [True] * (width * 3)
    goal = 4 + 1 * width
    passable[goal] = False

    path = find_path_to_goals(width, 3, 0 + 1 * width, [goal], passable)

    assert path is not None and path[-1] == goal


def test_a_mob_in_the_way_is_routed_around(room):
    game, floor, hero = room
    _rat(game, floor, 6, 5)

    step = hero_step_toward(game, hero, floor, [(9, 5)])

    assert step is not None
    assert (hero.pos.x + step[0], hero.pos.y + step[1]) != (6, 5)
    assert step[0] == 1


def test_a_blocked_corridor_has_no_route(room):
    game, floor, hero = room
    for y in range(SIZE):
        for x in range(SIZE):
            if y != 5:
                floor.grid[y][x] = TileType.WALL
    floor.rebuild_flags()
    rat = _rat(game, floor, 6, 5)
    rat.ai_state = "sleeping"

    assert hero_step_toward(game, hero, floor, [(9, 5)]) is None


def test_a_blocked_walk_is_cleared_in_a_turn_room_without_spending_a_turn():
    game = TurnBasedGameInstance("blocked-turn")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.WALL] * SIZE for _ in range(SIZE)]
    for x in range(SIZE):
        floor.grid[5][x] = TileType.FLOOR
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    _rat(game, floor, 6, 5).ai_state = "sleeping"
    game.update_tick()

    assert _tap(game, hero, 9, 5) is True
    hero.movement._cooldown_until = 0.0
    game.update_tick()

    assert (hero.pos.x, hero.pos.y) == (5, 5)
    assert hero.movement.hero_action is None
    assert game._player_actors[hero.id].scheduled_time == 0.0


def test_a_blocked_walk_is_given_up_in_realtime_after_the_patience_runs_out():
    game = GameInstance("blocked-rt")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.WALL] * SIZE for _ in range(SIZE)]
    for x in range(SIZE):
        floor.grid[5][x] = TileType.FLOOR
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    _rat(game, floor, 6, 5).ai_state = "sleeping"

    _tap(game, hero, 9, 5)
    for _ in range(PATH_BLOCKED_GIVE_UP_TICKS):
        _tick(game)
        assert hero.movement.hero_action is not None
    _tick(game)

    assert hero.movement.hero_action is None
    assert (hero.pos.x, hero.pos.y) == (5, 5)


def test_cells_the_hero_has_not_seen_are_not_routed_through(room):
    game, floor, hero = room
    hero.pos = Position(x=1, y=10)

    assert hero_step_toward(game, hero, floor, [(18, 10)]) is None

    floor.mapped = True
    floor.mapped_tiles = [(x, y) for x in range(SIZE) for y in range(SIZE)]
    assert hero_step_toward(game, hero, floor, [(18, 10)]) == (1, 0)


def test_the_route_is_cached_between_steps(room):
    game, floor, hero = room

    first = hero_step_toward(game, hero, floor, [(5, 9)])
    assert first == (0, 1)
    assert list(hero.movement.path_queue) == [(0, 1)] * 3

    hero.pos = Position(x=5, y=6)
    def boom(*a, **k):
        raise AssertionError("re-planned although the cached route was valid")
    import app.engine.game.hero_action as module
    original = module.find_path_to_goals
    module.find_path_to_goals = boom
    try:
        assert hero_step_toward(game, hero, floor, [(5, 9)]) == (0, 1)
    finally:
        module.find_path_to_goals = original
    assert list(hero.movement.path_queue) == [(0, 1)] * 2


def test_a_realtime_keyboard_step_cancels_the_stored_action():
    game = GameInstance("keyboard-cancel")
    game.players = {}
    floor = game._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * SIZE for _ in range(SIZE)]
    floor.mobs.clear()
    floor.rebuild_flags()
    hero = game.add_player("p1", "Hero", "warrior")
    hero.floor_id = 1
    hero.pos = Position(x=5, y=5)
    _tap(game, hero, 9, 5)
    assert hero.movement.hero_action is not None

    game.queue_move_step(hero.id, 1, 0, 1)

    assert hero.movement.hero_action is None
    assert not hero.movement.path_queue
