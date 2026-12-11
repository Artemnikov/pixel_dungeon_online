# Copyright (C) 2026 ArtemNikov
#
"""SPD `ArtifactRecharge`: charges the hero's artifacts every turn."""

from app.engine.entities.buff_type import BuffType, register
from app.engine.game.artifact_charge import charge_artifacts


@register
class ArtifactRecharge(BuffType):
    """Each turn charges every artifact by one turn, the last one by what is left."""

    key = "artifact_recharge"

    def player_turn(self, game, player, buff):
        charge_artifacts(game, player, min(1.0, buff.remaining))
