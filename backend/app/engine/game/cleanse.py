# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `PotionOfCleansing.cleanse(ch, duration)` and its `Cleanse`
buff: every negative buff is removed, hunger is satisfied, and for the
duration no negative buff can be applied."""

from functools import lru_cache

from app.engine.entities.buff_type import known_types
from app.engine.entities.buffs import add_buff

CLEANSE_DURATION = 5.0


# AllyBuffs (corruption) and LostInventory are never cleansed.
_NEVER_CLEANSED = frozenset({"lost_inventory", "corruption"})


@lru_cache(maxsize=1)
def negative_buff_types() -> frozenset:
    import app.engine.game.buff_icons  # noqa: F401  (attaches icon kinds)
    return frozenset(bt.key for bt in known_types().values()
                     if bt.negative and bt.key not in _NEVER_CLEANSED)


def cleanse(entity, duration: float = CLEANSE_DURATION) -> None:
    negative = negative_buff_types()
    entity.cleanse([b.type for b in entity.buffs if b.type in negative])
    if hasattr(entity, "hunger"):
        entity.hunger = max(0.0, entity.hunger - 450.0)
    add_buff(entity.buffs, "cleanse", duration=duration, level=1, stack_mode="extend")
