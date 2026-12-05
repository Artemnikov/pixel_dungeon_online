# Copyright (C) 2026 ArtemNikov
#
"""Port of `SpiritForm.applyActiveArtifactEffect`: what Trinity does with a borrowed artifact.

Returns whether the effect took the hero's time (SPD `spendAndNext` happens inside the effect).
Artifacts without an effect in SPD (Cape of Thorns, Cloak of Shadows, Lloyd's Beacon) do nothing.
"""
from __future__ import annotations

import random
from typing import Any, Callable, Dict

from app.engine.entities.base import Faction
from app.engine.game.buff_types.cleric_trinity import artifact_level
from app.engine.game.constants import (
    ACTOR_TICK,
    PERMANENT_BUFF_DURATION,
    TRINITY_WRAITH_BASE_HP,
    TRINITY_WRAITH_HP_PER_LEVEL,
)

HORN_SATIETY_PER_CHARGE = 90.0


def _dried_rose(game: Any, hero: Any) -> bool:
    from app.engine.entities.mobs import Wraith
    from app.engine.game.world import _free_neighbour_cells, _spawn_mob_at

    floor = game._get_or_create_floor(hero.floor_id)
    occupied = {(p.pos.x, p.pos.y) for p in game._players_on_floor(hero.floor_id) if p.is_alive}
    cells = [c for c in _free_neighbour_cells(floor, hero.pos.x, hero.pos.y) if c not in occupied]
    if cells:
        x, y = random.choice(cells)
        wraith = _spawn_mob_at(game, floor, hero.floor_id, Wraith, x, y,
                               faction=Faction.PLAYER, ai_state="hunting", owner_id=hero.id)
        wraith.max_hp = wraith.hp = TRINITY_WRAITH_BASE_HP + TRINITY_WRAITH_HP_PER_LEVEL * artifact_level(hero)
        wraith.add_buff("corruption", duration=PERMANENT_BUFF_DURATION, level=1)
    game.add_event("ARTIFACT_USED", {"player": hero.id}, floor_id=hero.floor_id, source_player_id=hero.id)
    hero.talents.fire("on_artifact_used", game)
    game.spend_hero(hero, ACTOR_TICK)
    return True


def _hourglass(game: Any, hero: Any) -> bool:
    hero.add_buff("time_bubble", duration=float(artifact_level(hero) + 1), level=1)
    game.spend_hero(hero, ACTOR_TICK)
    return True


def _horn(game: Any, hero: Any) -> bool:
    hero.hunger = max(0.0, hero.hunger - HORN_SATIETY_PER_CHARGE)
    hero.talents.fire("on_artifact_used", game)
    game.add_event("PLAY_SOUND", {"sound": "EAT"}, floor_id=hero.floor_id)
    game.spend_hero(hero, game.eating_time(hero, None))
    hero.talents.fire("on_food_eaten", game, None)
    return True


def _nothing(game: Any, hero: Any) -> bool:
    return False


ARTIFACT_EFFECTS: Dict[str, Callable[[Any, Any], bool]] = {
    "dried_rose": _dried_rose,
    "timekeepers_hourglass": _hourglass,
    "horn_of_plenty": _horn,
    "cape_of_thorns": _nothing,
    "cloak_of_shadows": _nothing,
    "lloyds_beacon": _nothing,
}

PASSIVE_ARTIFACTS = frozenset({"chalice_of_blood"})
