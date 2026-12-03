# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `PinCushion`: thrown weapons stuck in a character, dropped on
its cell when it dies (or the buff otherwise ends)."""

from app.engine.entities.base import Position
from app.engine.entities.buffs import add_buff, remove_buff

PIN_CUSHION_DURATION = 1.0e9


def stick(entity, item) -> None:
    """`PinCushion.stick`: similar items merge into one stack."""
    for stuck in entity.pin_cushion:
        if getattr(stuck, "kind", None) == getattr(item, "kind", None) \
                and getattr(stuck, "level", 0) == getattr(item, "level", 0):
            stuck.quantity = getattr(stuck, "quantity", 1) + getattr(item, "quantity", 1)
            break
    else:
        entity.pin_cushion.append(item)
    add_buff(entity.buffs, "pin_cushion", duration=PIN_CUSHION_DURATION, level=len(entity.pin_cushion))


def drop_stuck_items(entity, floor) -> None:
    """`PinCushion.detach`: drop every stuck item at the character's cell."""
    for item in entity.pin_cushion:
        item.pos = Position(x=entity.pos.x, y=entity.pos.y)
        floor.items[item.id] = item
    entity.pin_cushion = []
    remove_buff(entity.buffs, "pin_cushion")
