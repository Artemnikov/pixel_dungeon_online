from app.engine.entities.base import factions_hostile


def hero_sees_hostile(game, player) -> bool:
    floor = game._get_or_create_floor(player.floor_id)
    if floor is None or not floor.mobs:
        return False
    hostiles = [
        mob
        for mob in floor.mobs.values()
        if mob.is_alive
        and getattr(mob, "invisible", 0) <= 0
        and factions_hostile(mob.faction, player.faction)
    ]
    if not hostiles:
        return False
    visible = set(
        game.get_visible_tiles(
            player.pos,
            radius=game._view_distance(player),
            floor_id=player.floor_id,
            viewer_id=player.id,
        )
    )
    return any((mob.pos.x, mob.pos.y) in visible for mob in hostiles)
