"""Turn-based `GameInstance`: every hero runs on its own SPD time.

Real-time rooms run `TickMixin.update_tick` at GAME_LOOP_HZ and let every
entity act continuously. A turn room keeps SPD time instead:

* Each hero has its own `scheduled_time`, the time of its next act. A hero is
  *due* once the world clock reaches it, and then owes input (or an auto-walk
  step). A costed action is queued as pending, executed by the pump, and
  pushes the hero's `scheduled_time` by the time it spent (SPD `Hero.spend`).
* The world clock advances only while no active hero is due, to the earlier of
  the next hero's time and the next whole unit. Mobs act strictly before that
  point, then whole-unit upkeep runs, then heroes due at that instant act.
* The turn timer force-waits only the heroes that are due.

Differences from the real-time path:
* `clock()` returns the turn time, so the engine's existing `action_until` /
  surprise-window / loot-window comparisons read SPD time units instead of
  wall-clock seconds.
* Mob AI is driven per dungeon turn in `_mob_take_turn`.
* World upkeep runs per whole SPD time unit in `turn/world.py`.
* Continuous held-key movement is dropped; discrete actions are processed.
* A far tap stores a hero action that is carried out one step per hero turn.
"""

import math
import time
from typing import Dict, List, Optional

from app.engine.entities.player import Player
from app.engine.entities.buffs import has_buff
from app.engine.game.constants import (
    GAME_MODE_TURNBASED,
    MAX_MOB_PASSES_PER_ROUND,
    MAX_TURN_STEPS_PER_TICK,
    MIN_MOB_TURN_COST,
    TICKS_PER_TURN,
    TURN_TIME_EPSILON,
    TIME_TO_WAIT,
    TURN_BASED_WALK_SPEED_MULTIPLIER,
    TURN_ORDER_PREVIEW,
)
from app.engine.manager import GameInstance
from app.engine.game.hero_action import HeroActionResult, hero_action_step
from app.engine.turn.actions import build_turn_action, hero_action_time
from app.engine.turn.actors import MobActor, PlayerActor
from app.engine.turn.exploration import hero_sees_hostile
from app.engine.turn.scheduler import TurnScheduler
from app.engine.turn.step_budget import step_budget
from app.engine.turn.walk import walk_interrupted
from app.engine.turn.world import pending_upkeep_units, run_turn_upkeep


class TurnBasedGameInstance(GameInstance):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.game_mode = GAME_MODE_TURNBASED

        self.sim_unit = 1.0
        self.sim_ticks = TICKS_PER_TURN

        self.scheduler = TurnScheduler()

        # entity_id -> ActorRef.
        self._player_actors: Dict[str, PlayerActor] = {}
        self._mob_actors: Dict[str, MobActor] = {}

        # Whole SPD time units the world has been kept up to.
        self._upkeep_units: int = 0

        # Set while any hero is due for input, so the turn timer knows when to start
        # counting, and None while no input is needed.
        self._turn_deadline: Optional[float] = None
        self._forced_wait_pending: bool = False

        # Wall-clock pacing left over from the real-time mob AI. Zeroed before
        # each mob turn to disable the wall-clock gate inside _tick_mob.
        self._mob_move_times: Dict[str, float] = {}
        self._ally_move_times: Dict[str, float] = {}

        self._broadcast_dirty: bool = True

    # --- clock & movement hooks --------------------------------------------

    def clock(self) -> float:
        return self.scheduler.now

    def action_blocked(self, entity) -> bool:
        return False

    def attack_ready(self, entity, cooldown: float) -> bool:
        return True

    def _gate_steps_on_wall_clock(self) -> bool:
        return False

    def _get_step_duration_multiplier(self) -> float:
        return TURN_BASED_WALK_SPEED_MULTIPLIER

    def add_player(self, *args, **kwargs) -> Player:
        player = super().add_player(*args, **kwargs)
        self._broadcast_dirty = True
        return player

    def on_player_reconnect(self, player_id: str) -> None:
        actor = self._player_actors.get(player_id)
        if actor is not None:
            actor.scheduled_time = max(actor.scheduled_time, self.scheduler.now)
        self._broadcast_dirty = True

    # --- active player queries ---------------------------------------------

    def _active_players(self) -> Dict[str, Player]:
        return {pid: p for pid, p in self.players.items() if p.is_active}

    def _hero_due(self, actor: PlayerActor) -> bool:
        return actor.scheduled_time <= self.scheduler.now + TURN_TIME_EPSILON

    def _hero_parked(self, actor: PlayerActor) -> bool:
        """An idle hero who sees no hostile: due, owes nothing, and never holds the clock."""
        return (
            actor.player.is_active
            and self._hero_due(actor)
            and actor.pending_action is None
            and not actor.is_auto_walking()
            and not hero_sees_hostile(self, actor.player)
        )

    # --- the 40Hz pump -----------------------------------------------------

    def update_tick(self, dt: float = 0.0) -> None:
        self._invalidate_fov_cache()
        self._mob_effects.clear()
        self._reconcile_actors()

        self._run_due_heroes()

        if self._turn_deadline is not None and time.monotonic() >= self._turn_deadline:
            self._force_wait_due_heroes()

        self._advance_world()

        self._run_due_upkeep()
        self._update_turn_timer()
        self._emit_state_effects()

    def _run_due_heroes(self) -> None:
        """Run the queued action or auto-walk step of every due hero."""
        for pid, actor in list(self._player_actors.items()):
            player = actor.player
            if not player.is_active or not self._hero_due(actor):
                continue
            if actor.pending_action is None:
                if not actor.is_auto_walking():
                    continue
                if actor.walk_floor_id == player.floor_id and not player.movement.is_ready_for_step():
                    continue
            start = max(actor.scheduled_time, self.scheduler.now)
            cost = actor.take_turn(self)
            actor.scheduled_time = TurnScheduler._snap(start + max(0.0, float(cost)))
            self._broadcast_dirty = True

    def _advance_world(self) -> None:
        """Move the world clock forward while no active hero is due."""
        for _ in range(MAX_TURN_STEPS_PER_TICK):
            heroes = [a for a in self._player_actors.values() if a.player.is_active]
            parked = [a for a in heroes if self._hero_parked(a)]
            counted = [a for a in heroes if a not in parked]
            if not counted or any(self._hero_due(a) for a in counted):
                return
            next_unit = math.floor(self.scheduler.now + TURN_TIME_EPSILON) + 1.0
            target = min(min(a.scheduled_time for a in counted), next_unit)
            self._advance_world_to(target)
            for actor in parked:
                actor.scheduled_time = max(actor.scheduled_time, self.scheduler.now)

    def _advance_world_to(self, target: float) -> None:
        """Run the dungeon up to `target`, then move the clock there.

        The clock moves in a `finally`: a mob-AI failure must not leave the
        hero due forever, which would lock the room. Upkeep that did not run
        is caught up from `pending_upkeep_units` on the next tick.
        """
        try:
            self._flush_boss_damage_effects()
            self._run_mobs_until(target)
        finally:
            self.scheduler.now = max(self.scheduler.now, TurnScheduler._snap(target))
            self._turn_deadline = None
            self._broadcast_dirty = True
        self._run_due_upkeep()

    def _resolve_dungeon_phase(self) -> None:
        """Advance the world one SPD time unit regardless of the heroes (test seam)."""
        self._advance_world_to(self.scheduler.now + 1.0)

    def _run_mobs_until(self, end: float) -> None:
        """Every mob acts as often as its SPD time allows before `end`.

        A mob's `scheduled_time` is when it is next due. The window covers
        `[now, end)`: each pass runs the mobs due before `end`, in time order,
        and charges each the time its turn spent -- so a speed-2 mob acts
        twice a unit and one that spent two turns sits the next unit out
        (SPD `Actor.spend`). A mob is never due earlier than the window start,
        so time spent idle off-floor or asleep is never banked.
        """
        start = self.scheduler.now
        for floor_id in list(self.active_floor_ids):
            if self._floor_time_bubbled(floor_id):
                continue
            for _ in range(MAX_MOB_PASSES_PER_ROUND):
                floor = self.floors.get(floor_id)
                if floor is None:
                    break
                due = []
                for mob in list(floor.mobs.values()):
                    if not mob.is_alive:
                        continue
                    actor = self._ensure_mob_actor(mob, floor_id)
                    if actor.scheduled_time < end - TURN_TIME_EPSILON:
                        due.append(actor)
                if not due:
                    break
                due.sort(key=lambda a: (a.scheduled_time, -a.act_priority, a.seq))
                for actor in due:
                    if not actor.mob.is_alive or actor.mob.id not in floor.mobs:
                        continue
                    actor.scheduled_time = max(actor.scheduled_time, start)
                    cost = actor.take_turn(self)
                    actor.scheduled_time = TurnScheduler._snap(
                        actor.scheduled_time + max(float(cost), MIN_MOB_TURN_COST))

    def _floor_time_bubbled(self, floor_id: int) -> bool:
        """Swiftthistle's TimeBubble: mobs on the floor stand still, as in
        the real-time loop (game/tick.py)."""
        return any(has_buff(p.buffs, "time_bubble") for p in self._players_on_floor(floor_id)
                   if p.is_alive and not p.is_downed)

    def _flush_boss_damage_effects(self) -> None:
        from app.engine.game.yog_arena import flush_floor
        for floor_id in list(self.active_floor_ids):
            floor = self.floors.get(floor_id)
            if floor is not None:
                flush_floor(self, floor, floor_id)

    def _ensure_mob_actor(self, mob, floor_id: int) -> MobActor:
        actor = self._mob_actors.get(mob.id)
        if actor is None:
            actor = self._new_mob_actor(mob, floor_id)
        else:
            actor.retarget(mob, floor_id)
        return actor

    def _new_mob_actor(self, mob, floor_id: int) -> MobActor:
        """SPD `GameScene.add(mob, delay)`: the first act waits `delay` turns,
        rounded up to a whole turn."""
        actor = MobActor(mob, floor_id)
        delay = float(getattr(mob, "spawn_delay", 0.0) or 0.0)
        actor.scheduled_time = float(math.ceil(self.scheduler.now + delay - TURN_TIME_EPSILON))
        if delay:
            mob.spawn_delay = 0.0
        self._mob_actors[mob.id] = actor
        self.scheduler.push_back(actor)
        return actor

    def _clear_mob_ai_pacing(self, entity) -> None:
        if hasattr(entity, "id"):
            self._mob_move_times[entity.id] = 0.0
            self._ally_move_times[entity.id] = 0.0

    def _run_due_upkeep(self) -> None:
        units = pending_upkeep_units(self)
        if units <= 0:
            return
        self._broadcast_dirty = True
        for _ in range(units):
            self._upkeep_units += 1
            run_turn_upkeep(self)

    # --- turn timer --------------------------------------------------------

    def _update_turn_timer(self) -> None:
        has_waiting_player = any(
            actor.player.is_active and self._hero_due(actor) and actor.requires_input()
            and not self._hero_parked(actor)
            for actor in self._player_actors.values()
        )
        if has_waiting_player:
            if self._turn_deadline is None:
                self._turn_deadline = time.monotonic() + self.turn_timer_seconds
        else:
            self._turn_deadline = None

    def _force_wait_due_heroes(self) -> None:
        """Auto-wait every active hero that is due; busy heroes are untouched."""
        self._turn_deadline = None
        for pid, actor in list(self._player_actors.items()):
            if not actor.player.is_active or not self._hero_due(actor) or self._hero_parked(actor):
                continue
            actor.clear_walk()
            actor.pending_action = None
            self.wait(pid)
            actor.scheduled_time = TurnScheduler._snap(self.scheduler.now + TIME_TO_WAIT)
            self._broadcast_dirty = True

    def turn_timer_remaining(self) -> Optional[float]:
        if self._turn_deadline is None:
            return None
        return max(0.0, self._turn_deadline - time.monotonic())

    # --- mob turns ---------------------------------------------------------

    def _mob_take_turn(self, mob, floor_id: Optional[int] = None) -> float:
        """Run one mob's dungeon turn and return the SPD time it charges.

        A thin facade over the actor registry so a direct call (tests, summons
        that have not been reconciled yet) gets the same brain the scheduler
        would have used. `floor_id` is the floor the caller is already
        iterating, which is the only trustworthy source: a mob's own
        `floor_id` is a default that any spawn path can leave unstamped, and
        looking the mob up on the wrong floor silently drops its turn before
        the AI ever runs. The fallback scans for a call with no floor context.
        """
        if not mob.is_alive:
            return TIME_TO_WAIT

        if floor_id is None:
            floor_id = self._find_mob_floor(mob.id)
        if floor_id is None:
            return TIME_TO_WAIT

        return self._ensure_mob_actor(mob, floor_id).take_turn(self)

    def _mob_can_strike(self, mob, floor, floor_id: int) -> bool:
        for other in floor.mobs.values():
            if other.id == mob.id or not other.is_alive:
                continue
            if other.faction == mob.faction:
                continue
            if abs(other.pos.x - mob.pos.x) <= 1 and abs(other.pos.y - mob.pos.y) <= 1:
                return True
        for player in self._players_on_floor(floor_id):
            if not player.is_active or player.invisible > 0 or player.faction == mob.faction:
                continue
            if abs(player.pos.x - mob.pos.x) <= 1 and abs(player.pos.y - mob.pos.y) <= 1:
                return True
        return False

    # --- hero walking -------------------------------------------------------

    def _player_hero_action_turn(self, actor: PlayerActor) -> float:
        player = actor.player
        if actor.walk_floor_id != player.floor_id or walk_interrupted(self, actor):
            actor.clear_walk()
            return TIME_TO_WAIT

        result = hero_action_step(self, player)
        if not player.movement.has_hero_action():
            actor.walk_floor_id = None
        if result in (HeroActionResult.BLOCKED, HeroActionResult.REJECTED,
                      HeroActionResult.CANCELLED, HeroActionResult.WAITING):
            actor.clear_walk()
            return TIME_TO_WAIT
        return hero_action_time(self, player, result)

    # --- actor registry ----------------------------------------------------

    def _reconcile_actors(self) -> None:
        live_players = {pid: p for pid, p in self.players.items() if p.is_active}
        for pid, actor in list(self._player_actors.items()):
            if pid not in live_players:
                actor.cancelled = True
                del self._player_actors[pid]
        for pid, player in live_players.items():
            if pid not in self._player_actors:
                player.movement.clear_hero_action()
                actor = PlayerActor(player)
                actor.scheduled_time = self.scheduler.now
                self._player_actors[pid] = actor
                self.scheduler.push_back(actor)
                self._broadcast_dirty = True

        live_mobs: Dict[str, tuple] = {}
        for floor_id in self.active_floor_ids:
            floor = self.floors.get(floor_id)
            if floor is None:
                continue
            for mob in floor.mobs.values():
                if mob.is_alive:
                    live_mobs[mob.id] = (mob, floor_id)
        for mob_id, actor in list(self._mob_actors.items()):
            if mob_id not in live_mobs:
                actor.cancelled = True
                del self._mob_actors[mob_id]
        for mob_id, (mob, floor_id) in live_mobs.items():
            self._ensure_mob_actor(mob, floor_id)

    # --- broadcast gating --------------------------------------------------

    def should_broadcast(self) -> bool:
        if not self._broadcast_dirty:
            return False
        self._broadcast_dirty = False
        return True

    def mark_dirty(self) -> None:
        self._broadcast_dirty = True

    def on_broadcast_complete(self) -> None:
        return None

    # --- hero time ----------------------------------------------------------

    def spend_hero(self, player, turns: float) -> None:
        actor = self._player_actors.get(player.id)
        if actor is not None:
            actor.spent = (actor.spent or 0.0) + turns

    def refund_hero_turn(self, player) -> None:
        actor = self._player_actors.get(player.id)
        if actor is not None:
            actor.spent = 0.0

    def hero_cooldown(self, player) -> float:
        actor = self._player_actors.get(player.id)
        if actor is None:
            return 1.0
        return max(0.0, actor.scheduled_time - self.scheduler.now)

    # --- client action intake ---------------------------------------------

    def submit_turn_action(self, player_id: str, message) -> bool:
        """Apply `message` as the given player's action.

        Free actions (0 cost) run immediately, at any time, and do not spend
        hero time. Costed actions queue as pending and only a due hero may
        submit one; the pump runs it and advances the hero's own time by what
        it spent.
        """
        player = self.players.get(player_id)
        if player is None or not player.is_active:
            return False

        action = build_turn_action(self, player, message)
        if action is None:
            # A no-op (e.g. bumping a bare wall) spends no turn, but the client
            # locked its input on send and only a fresh turn state re-arms it.
            self._broadcast_dirty = True
            return False

        if action.cost <= 0.0:
            action.run(self, player, action.message)
            self._broadcast_dirty = True
            return True

        actor = self._player_actors.get(player_id)
        if actor is None or not self._hero_due(actor) or actor.pending_action is not None:
            self._broadcast_dirty = True
            return False

        if action.label != "TAP_CELL":
            actor.clear_walk()

        actor.pending_action = action
        self._broadcast_dirty = True
        return True

    # --- per-viewer payload ------------------------------------------------

    def turn_state_for(self, player_id: str) -> Optional[dict]:
        """The `turn` block of this player's STATE_UPDATE view."""
        now = self.scheduler.now
        player = self.players.get(player_id)
        if player is None or not player.is_active:
            return {
                "game_mode": self.game_mode,
                "is_my_turn": False,
                "turn": int(now),
                "time": now,
                "my_time": None,
                "busy_turns": 0.0,
                "order": [],
                "timer": None,
                "exploring": False,
                "steps_left": 0,
                "steps_per_turn": 0,
            }

        actor = self._player_actors.get(player_id)
        due = actor is not None and self._hero_due(actor)
        is_walking = actor is not None and actor.is_auto_walking()
        has_pending = actor is not None and actor.pending_action is not None

        is_my_turn = (due or is_walking) and not has_pending

        order: List[dict] = []
        for pid, p in self.players.items():
            if p.is_active:
                p_actor = self._player_actors.get(pid)
                p_due = p_actor is not None and self._hero_due(p_actor)
                p_sees_hostile = hero_sees_hostile(self, p)
                p_steps_left, p_steps_per_turn = step_budget(self, p_actor) if p_actor is not None else (0, 0)
                needs_input = p_due and p_actor.requires_input() and p_sees_hostile
                order.append(
                    {
                        "id": pid,
                        "kind": "player",
                        "name": p.name,
                        "class_type": p.class_type,
                        "needs_input": bool(needs_input),
                        "exploring": not p_sees_hostile,
                        "has_acted": not p_due,
                        "due": bool(p_due),
                        "ready_in": round(max(0.0, p_actor.scheduled_time - now), 3) if p_actor is not None else 0.0,
                        "steps_left": p_steps_left,
                        "steps_per_turn": p_steps_per_turn,
                    }
                )

        for floor_id in self.active_floor_ids:
            floor = self.floors.get(floor_id)
            if floor is None:
                continue
            for mob in floor.mobs.values():
                if mob.is_alive:
                    order.append(
                        {
                            "id": mob.id,
                            "kind": "mob",
                            "name": getattr(mob, "name", getattr(mob, "type", "Mob")),
                            "needs_input": False,
                        }
                    )
                    if len(order) >= TURN_ORDER_PREVIEW:
                        break
            if len(order) >= TURN_ORDER_PREVIEW:
                break

        sees_hostile = hero_sees_hostile(self, player)
        timer = self.turn_timer_remaining() if (due and actor.requires_input() and sees_hostile) else None
        my_time = round(actor.scheduled_time, 3) if actor is not None else None
        steps_left, steps_per_turn = step_budget(self, actor) if actor is not None else (0, 0)

        return {
            "game_mode": self.game_mode,
            "is_my_turn": bool(is_my_turn),
            "turn": int(now),
            "time": round(now, 3),
            "my_time": my_time,
            "busy_turns": round(max(0.0, my_time - now), 3) if my_time is not None else 0.0,
            "order": order[:TURN_ORDER_PREVIEW],
            "timer": timer,
            "exploring": not sees_hostile,
            "steps_left": steps_left,
            "steps_per_turn": steps_per_turn,
        }

    def active_actor(self) -> Optional[PlayerActor]:
        for actor in self._player_actors.values():
            if self._hero_due(actor) and actor.requires_input():
                return actor
        return None
