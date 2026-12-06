# Copyright (C) 2026 ArtemNikov
#
"""SPD `Artifact.artifactProc`: what a hero's artifact does to a character it reaches."""
from typing import Any


def artifact_proc(game: Any, hero: Any, target: Any) -> None:
    """A Priest detonates an Illuminated `target`; Searing Light and Sunray of a metamorphosed hero proc."""
    from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
    get_cleric_subclass_strategy(hero).detonate_illuminated(game, hero, target)
    hero.talents.fire("on_artifact_proc", game, target)
