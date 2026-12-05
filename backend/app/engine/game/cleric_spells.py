# Copyright (C) 2026 ArtemNikov
#
"""Every Holy Tome spell (SPD `actors/hero/spells/`), registered on import."""

from app.engine.game import (  # noqa: F401
    cleric_spells_ascended,
    cleric_spells_power,
    cleric_spells_t1,
    cleric_spells_t2,
    cleric_spells_t3,
    cleric_spells_trinity,
)
from app.engine.game.cleric_spell_base import (  # noqa: F401
    SPELLS,
    ClericSpell,
    get_cleric_spell,
    get_spell_list,
    known_spells,
)
