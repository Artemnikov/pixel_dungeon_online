# Copyright (C) 2026 ArtemNikov
#
"""SPD `Talent.onArtifactUsed(hero)` -- called whenever an artifact's active
ability spends charge."""


def on_artifact_used(game, player) -> None:
    player.talents.fire("on_artifact_used", game)
