# Copyright (C) 2026 ArtemNikov
#
"""SPD `ArtifactRecharge.chargeArtifacts`: turns of charging for every artifact
the hero carries (`Artifact.charge(Hero, float)`)."""

from app.engine.entities.items.equip import Artifact


def charge_artifacts(game, hero, amount: float, ignore_kind: str = "") -> None:
    """`ignore_kind` skips one artifact, as `ArtifactRecharge.ignoreHornOfPlenty` does."""
    magic_immune = hero.has_buff("magic_immune")
    for item in tuple(hero.belongings.all_items()):
        if isinstance(item, Artifact) and item.kind != ignore_kind and (magic_immune or not item.cursed):
            item.recharge(hero, amount, game)
