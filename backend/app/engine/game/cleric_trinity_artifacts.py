# Copyright (C) 2026 ArtemNikov
#
"""Port of `SpiritForm.applyActiveArtifactEffect`: what Trinity does with a borrowed artifact.

Each effect takes `(game, hero, tx, ty)` and returns whether it took the hero's time (SPD `spendAndNext`
happens inside the effect); `EffectFailed` means nothing happened (a target the artifact refuses), so no
charge is spent. Artifacts without an effect in SPD (Cape of Thorns, Cloak of Shadows, Lloyd's Beacon) do
nothing. The artifacts that SPD aims at a cell run the port's own artifact action on a fresh copy of the
artifact at the borrowed level (`Artifact.resetForTrinity`).
"""
from __future__ import annotations

import random
from contextlib import contextmanager
from typing import Any, Callable, Dict, Optional

from app.engine.entities.base import Faction
from app.engine.game.buff_types.cleric_trinity import artifact_level
from app.engine.game.constants import (
    ACTOR_TICK,
    PERMANENT_BUFF_DURATION,
    TRINITY_WRAITH_BASE_HP,
    TRINITY_WRAITH_HP_PER_LEVEL,
)

HORN_SATIETY_PER_CHARGE = 90.0
SANDALS_SEEDS = ("blindweed", "fadeleaf", "firebloom", "icecap", "sorrowmoss", "stormvine")


class EffectFailed(Exception):
    """The borrowed artifact could not act (no valid target)."""


@contextmanager
def _worn(hero: Any, item: Any):
    belongings = hero.belongings
    belongings._borrowed_id = item.id
    try:
        yield
    finally:
        belongings._borrowed_id = None


def _fresh_artifact(hero: Any, kind: str) -> Any:
    """`Artifact.resetForTrinity(artifactLevel)`: a full-charged copy at the borrowed level."""
    from app.engine.game.cleric_trinity import make_item
    item = make_item(kind)
    item.level = round(artifact_level(hero) * item.level_cap / 10)
    item.level_known = True
    item.on_upgrade()
    item.charge = item.charge_cap
    return item


def _targeted(kind: str, action_name: str, needs_charge_change: bool = True):
    def effect(game: Any, hero: Any, tx: Optional[int], ty: Optional[int]) -> bool:
        from app.engine.entities.items import actions as item_actions
        item = _fresh_artifact(hero, kind)
        if kind == "sandals_of_nature":
            item.stored_seeds = [f"{random.choice(SANDALS_SEEDS)}_seed"]
        if tx is None or ty is None:
            raise EffectFailed
        before = item.charge
        with _worn(hero, item):
            getattr(item_actions, action_name)(game, hero, item, tx, ty)
        if needs_charge_change and item.charge == before:
            raise EffectFailed
        if kind == "sandals_of_nature" and item.stored_seeds:
            raise EffectFailed
        hero.talents.fire("on_artifact_used", game)
        game.spend_hero(hero, ACTOR_TICK)
        return True
    return effect


def _toolkit(game: Any, hero: Any, tx, ty) -> bool:
    """`AlchemyScene.assignToolkit`: the alchemy pot works as with the borrowed toolkit."""
    item = _fresh_artifact(hero, "alchemists_toolkit")
    hero.talents.fire("on_artifact_used", game)
    hero.spirit_toolkit = item
    hero.spirit_toolkit_pos = (hero.pos.x, hero.pos.y)
    game.add_event("TOOLKIT_BREW", {"player": hero.id, "item_id": item.id, "charges": item.charge},
                   floor_id=hero.floor_id, player_id=hero.id)
    return False


def _spellbook(game: Any, hero: Any, tx, ty) -> bool:
    """`UnstableSpellbook.doReadEffect`: a scroll the book rolls is read (a single charge, so no exotic offer)."""
    from app.engine.entities.artifact_actions import action_book_read
    item = _fresh_artifact(hero, "unstable_spellbook")
    item.charge = 1
    with _worn(hero, item):
        action_book_read(game, hero, item)
    hero.talents.fire("on_artifact_used", game)
    game.spend_hero(hero, ACTOR_TICK)
    return True


def _dried_rose(game: Any, hero: Any, tx=None, ty=None) -> bool:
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


def _hourglass(game: Any, hero: Any, tx=None, ty=None) -> bool:
    hero.add_buff("time_bubble", duration=float(artifact_level(hero) + 1), level=1)
    game.spend_hero(hero, ACTOR_TICK)
    return True


def _horn(game: Any, hero: Any, tx=None, ty=None) -> bool:
    hero.hunger = max(0.0, hero.hunger - HORN_SATIETY_PER_CHARGE)
    hero.talents.fire("on_artifact_used", game)
    game.add_event("PLAY_SOUND", {"sound": "EAT"}, floor_id=hero.floor_id)
    game.spend_hero(hero, game.eating_time(hero, None))
    hero.talents.fire("on_food_eaten", game, None)
    return True


def _nothing(game: Any, hero: Any, tx=None, ty=None) -> bool:
    return False


ARTIFACT_EFFECTS: Dict[str, Callable[..., bool]] = {
    "dried_rose": _dried_rose,
    "timekeepers_hourglass": _hourglass,
    "horn_of_plenty": _horn,
    "cape_of_thorns": _nothing,
    "cloak_of_shadows": _nothing,
    "lloyds_beacon": _nothing,
    "alchemists_toolkit": _toolkit,
    "unstable_spellbook": _spellbook,
    "ethereal_chains": _targeted("ethereal_chains", "action_cast_chains"),
    "master_thieves_armband": _targeted("master_thieves_armband", "action_steal"),
    "sandals_of_nature": _targeted("sandals_of_nature", "action_plant_seed_from_sandals", False),
    "talisman_of_foresight": _targeted("talisman_of_foresight", "action_scry"),
    "skeleton_key": _targeted("skeleton_key", "action_unlock"),
}

TARGETED_ARTIFACTS = frozenset({
    "ethereal_chains", "master_thieves_armband", "sandals_of_nature", "talisman_of_foresight", "skeleton_key",
})

PASSIVE_ARTIFACTS = frozenset({"chalice_of_blood"})
