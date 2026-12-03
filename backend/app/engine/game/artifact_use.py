# Copyright (C) 2026 ArtemNikov
#
"""SPD `Talent.onArtifactUsed(hero)` -- called whenever an artifact's active
ability spends charge."""

from app.engine.entities.buffs import add_buff


def on_artifact_used(game, player) -> None:
    pts = player.talent_info.level("enhanced_rings")
    if pts > 0:
        # Buff.prolong(hero, EnhancedRings.class, 3 * points)
        add_buff(player.buffs, "enhanced_rings", duration=3.0 * pts, level=1, stack_mode="extend")
