# Copyright (C) 2026 ArtemNikov
#
"""Per-mob AI entry points for the Troll Blacksmith MiningLevel mobs."""

from __future__ import annotations

from app.engine.entities.blacksmith_quest import (
    CrystalGuardian,
    CrystalSpire,
    CrystalWisp,
    GnollGeomancer,
    GnollGuard,
    GnollSapper,
)
from app.engine.game.ai_crystal_guardian import update_crystal_guardian
from app.engine.game.ai_crystal_spire import update_crystal_spire
from app.engine.game.ai_crystal_wisp import update_crystal_wisp
from app.engine.game.ai_gnoll_geomancer import update_gnoll_geomancer
from app.engine.game.ai_gnoll_guard import update_gnoll_guard
from app.engine.game.ai_gnoll_sapper import update_gnoll_sapper
from app.engine.game.floor_state import FloorState

MINING_MOB_AI = (
    (CrystalSpire, update_crystal_spire),
    (CrystalGuardian, update_crystal_guardian),
    (CrystalWisp, update_crystal_wisp),
    (GnollGeomancer, update_gnoll_geomancer),
    (GnollSapper, update_gnoll_sapper),
    (GnollGuard, update_gnoll_guard),
)


def update_mining_mob(game, mob, floor: FloorState, floor_id: int) -> bool:
    """True when the mob's AI consumed its tick; False to fall through to the generic AI."""
    for mob_cls, update in MINING_MOB_AI:
        if isinstance(mob, mob_cls):
            return update(game, mob, floor, floor_id)
    return False
