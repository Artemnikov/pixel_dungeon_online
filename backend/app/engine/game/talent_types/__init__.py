"""Talent behaviours (SPD `Talent` call sites), one `TalentType` per talent.

Importing this package registers every behaviour with
`app.engine.entities.talent_type`.
"""

from app.engine.game.talent_types import (  # noqa: F401
    cleric,
    duelist,
    huntress,
    mage,
    rogue,
    warrior,
)
