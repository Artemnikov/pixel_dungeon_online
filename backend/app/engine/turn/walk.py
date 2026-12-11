"""Tap-to-travel for turn-based rooms: one step per hero turn, SPD-style.

A far tap sends the cell, not a route. `resolve_hero_action` (`Hero.handle`)
turns it once into a stored intent -- move, interact, attack or alchemy -- and
`hero_action_step` (`Hero.act`) carries it out one step per hero turn, re-pathing
toward the target as `Hero.getCloser` does, so a mob that wanders into the
corridor is routed around and a target that moves is followed. On arrival the
intent is performed: the Ghost talks, the hostile is attacked once, the chest
opens, the stairs are taken.

A real-time room runs the same intent from `PlayerTickMixin._process_player_movement`.
A turn room has no such pump -- it never calls `_tick_player` -- so
`TurnBasedGameInstance._player_hero_action_turn` runs it on the hero's own turn
and charges what the step spent (the SPD move cost, the attack delay, nothing
for a free interaction): one click, one step now, one step per following turn.

A hostile that becomes visible interrupts the trip (`Hero.checkVisibleMobs`,
`walk_interrupted`) and the intent is dropped; an enemy already in view when the
tap was made does not.
"""

from typing import FrozenSet

def visible_hostiles(game, player) -> FrozenSet[str]:
    """Living non-allied mobs the player can currently see, by id.

    Uses the player's own sight radius so a Light or Farsight buff widens the
    same way it does for every other FOV consumer (`VisionMixin._view_distance`).
    Alignment is the engine's faction test, as in `TurnBasedGameInstance._mob_can_strike`.
    """
    floor = game._get_or_create_floor(player.floor_id)
    if floor is None or not floor.mobs:
        return frozenset()

    visible = set(
        game.get_visible_tiles(
            player.pos,
            radius=game._view_distance(player),
            floor_id=player.floor_id,
            viewer_id=player.id,
        )
    )
    if not visible:
        return frozenset()

    return frozenset(
        mob.id
        for mob in floor.mobs.values()
        if mob.is_alive
        and mob.faction != player.faction
        and (mob.pos.x, mob.pos.y) in visible
    )


def refresh_visible_enemies(game, actor) -> None:
    """Record what the hero can see, so the next call can spot a new arrival.

    SPD keeps this list on the hero and rewrites it on every `act`, which makes
    the interrupt edge-triggered: an enemy already in view does not stop you
    again. A hero parked waiting for input takes no turns, so this is also
    called when a walk starts -- otherwise a rat that has been sitting in view
    for three turns would read as newly visible and kill the trip on step one.
    """
    if actor.cancelled or not actor.player.is_active:
        return
    actor.visible_enemies = visible_hostiles(game, actor.player)


def walk_interrupted(game, actor) -> bool:
    """Whether a hostile has come into view since the last check.

    The comparison is against `refresh_visible_enemies`, so it fires on the turn
    a mob steps into the FOV and never fires again for a mob that was already
    there when the trip started.
    """
    return bool(visible_hostiles(game, actor.player) - actor.visible_enemies)
