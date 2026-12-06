# Copyright (C) 2026 ArtemNikov
#
"""Death bookkeeping for a mob killed by damage that has no attacker
(bleeding, deferred damage): the same steps every DoT path runs."""

from app.engine.entities.items.consumables import Gold
from app.engine.systems.loot import roll_drops


DOT_KEYS = ("burning", "poison", "bleeding", "corrosion", "ooze", "deferred_damage")


def tag_dot_source(entity, hero_id, *keys: str) -> None:
    """Record the hero who applied the damage-over-time buffs `keys`, so a kill they cause is credited to her."""
    if hero_id is None:
        return
    for key in keys:
        buff = entity.buffs.get(key)
        if buff is not None:
            buff.source_id = hero_id


def _dot_killer(game, mob, floor, source_id=None):
    """The hero a DoT kill is credited to: the owner of the recorded source (a hero, or the owner of her ally)."""
    sources = [source_id] + [getattr(mob.buffs.get(k), "source_id", None) for k in DOT_KEYS]
    for source in sources:
        if not source:
            continue
        source = source.split(":")[-1]
        hero = game.players.get(source)
        if hero is None:
            ally = floor.mobs.get(source)
            hero = game.players.get(getattr(ally, "owner_id", None) or "")
        if hero is not None:
            return hero
    return None


def finish_dot_kill(game, mob, floor_id: int, source_id=None, award_exp: bool = False) -> None:
    """The death of a mob an environmental source killed. `award_exp` also pays the credited hero the mob's
    exp (`Mob.destroy`), shared with the party as for a melee kill."""
    floor = game._get_or_create_floor(floor_id)
    if mob.id not in floor.mobs:
        return
    mob.hp = 0
    mob.is_alive = False
    players = list(game._players_on_floor(floor_id))
    mob.die(floor_mobs=floor.mobs, tile_x=mob.pos.x, tile_y=mob.pos.y, players=players)
    game.add_event("DEATH", {"target": mob.id}, floor_id=floor_id)
    game.handle_mob_death(mob, floor, floor_id)
    killer = _dot_killer(game, mob, floor, source_id)
    if award_exp and killer is not None:
        game._award_kill_xp(killer, mob, floor_id)
    drops = roll_drops(mob, game.drop_counters, mob.pos.x, mob.pos.y, players=players, run_state=game.run_state,
                       killer=killer)
    for item in drops:
        floor.items[item.id] = item
    if any(isinstance(d, Gold) for d in drops):
        game.add_event("GOLD_DROP", {"x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
