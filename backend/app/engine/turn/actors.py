import itertools
from typing import TYPE_CHECKING, FrozenSet, Optional

from app.engine.game.constants import HERO_PRIO, MOB_PRIO, TIME_TO_WAIT
from app.engine.turn.mob_actors import create_mob_actor

if TYPE_CHECKING:
    from app.engine.turn.actions import TurnAction


_ACTOR_SEQ = itertools.count()


class ActorRef:
    def __init__(self, entity_id: str, act_priority: int) -> None:
        self.entity_id = entity_id
        self.act_priority = act_priority
        self.scheduled_time = 0.0
        # Creation order, the tie-break SPD's actor list gives on equal time.
        self.seq = next(_ACTOR_SEQ)
        # Set when the actor leaves the room (died, downed, disconnected).
        # The scheduler drops flagged entries lazily instead of deleting them
        # from the middle of its heap.
        self.cancelled = False

    def take_turn(self, game) -> float:
        raise NotImplementedError

    def requires_input(self) -> bool:
        return False


class PlayerActor(ActorRef):
    def __init__(self, player) -> None:
        super().__init__(player.id, HERO_PRIO)
        self.player = player
        self.pending_action: Optional["TurnAction"] = None
        # SPD `Hero.spend` accumulator for the action in progress; None when
        # the action did not spend, so its listed cost applies.
        self.spent: Optional[float] = None
        # Floor the stored intent was made on. An intent that outlives a change
        # of floor points at cells of another layout, so it is dropped rather
        # than carried out against the new one.
        self.walk_floor_id: Optional[int] = None
        # SPD's `Hero.visibleEnemies`: what the hero could see last time this
        # was refreshed, so a walk can tell a new arrival from a mob that was
        # always in view. See `turn/walk.py`.
        self.visible_enemies: FrozenSet[str] = frozenset()

    def __getstate__(self) -> dict:
        state = self.__dict__.copy()
        state["pending_action"] = None
        return state

    def is_auto_walking(self) -> bool:
        # Deliberately not a floor check: an intent made on another floor is
        # stale, and `_player_hero_action_turn` is what notices and drops it.
        # Testing the floor here would let the hero fall back to waiting for
        # input and leave the stale intent in place forever.
        return self.walk_floor_id is not None and self.player.movement.has_hero_action()

    def clear_walk(self) -> None:
        self.walk_floor_id = None
        self.player.movement.clear_hero_action()

    def requires_input(self) -> bool:
        return (
            self.player.is_active
            and self.pending_action is None
            and not self.is_auto_walking()
        )

    def take_turn(self, game) -> float:
        from app.engine.turn.walk import refresh_visible_enemies

        action = self.pending_action
        pre = (self.player.pos.x, self.player.pos.y)
        self.player._moved_this_turn = False
        self.spent = None
        try:
            if action is not None:
                self.pending_action = None
                cost = action.execute(game, self.player)
            elif self.is_auto_walking():
                cost = game._player_hero_action_turn(self)
            else:
                cost = TIME_TO_WAIT
            return self.spent if self.spent is not None else cost
        finally:
            self.player._moved_this_turn = (self.player.pos.x, self.player.pos.y) != pre
            refresh_visible_enemies(game, self)


class MobActor(ActorRef):
    def __init__(self, mob, floor_id: int) -> None:
        super().__init__(mob.id, MOB_PRIO)
        self.mob = mob
        # Floor the scheduler last saw this mob on. The floor iteration that
        # owns the mob is the authority here, not `mob.floor_id`: a mob that
        # was summoned, re-parented, or spawned by a path that never stamped
        # the field would otherwise be looked up on the wrong floor and have
        # its turn dropped before the AI ran.
        self.floor_id = floor_id
        # The pacing brain for this mob. `create_mob_actor` picks a subclass by
        # mob type so bosses and casters carry their own turn cadence; the
        # registry, the mob id and the priority all stay here.
        self.brain = create_mob_actor(mob, floor_id)
        # Time the mob last acted, so a brain can tell how much SPD time
        # passed since -- one turn normally, more after a long spend.
        self.last_act_time: Optional[float] = None

    def retarget(self, mob, floor_id: int) -> None:
        """Point the actor at a fresh mob/floor without losing turn cooldown."""
        self.mob = mob
        self.floor_id = floor_id
        self.brain.mob = mob
        self.brain.floor_id = floor_id

    def take_turn(self, game) -> float:
        if self.last_act_time is None:
            self.brain.elapsed = 1.0
        else:
            self.brain.elapsed = max(0.0, self.scheduled_time - self.last_act_time)
        self.last_act_time = self.scheduled_time
        return self.brain.take_turn(game)
