# Copyright (C) 2026 ArtemNikov
#
"""SPD `Potion.drink(hero)` as a template method: one `PotionEffect` per
`Potion.effect` key.

`drink()` is the shared flow (identify, apply, consume, DRINK feedback, talent
hooks); subclasses override only `apply()`, which may return extra DRINK
payload fields. Effects without a registered class (reviving potion, brews)
fall back to `InertPotion`.
"""

from __future__ import annotations

from typing import Any, ClassVar, Dict, Optional

from app.engine.entities.base import consume_backpack_item as _consume_item


class PotionEffect:
    key: ClassVar[str] = ""

    def drink(self, game: Any, player: Any, item: Any, tx: Optional[int] = None, ty: Optional[int] = None) -> None:
        game.identify_kind(item, player)
        extra = self.apply(game, player, item, tx, ty) or {}
        _consume_item(player, item)
        game.emit_drink(player, self.key, **extra)
        game.on_potion_drunk(player, item)

    def apply(self, game: Any, player: Any, item: Any, tx: Optional[int], ty: Optional[int]) -> Optional[Dict[str, Any]]:
        return None


class InertPotion(PotionEffect):
    def drink(self, game: Any, player: Any, item: Any, tx: Optional[int] = None, ty: Optional[int] = None) -> None:
        game.identify_kind(item, player)
        game.on_potion_drunk(player, item)


_EFFECTS: Dict[str, PotionEffect] = {}
_INERT = InertPotion()


def register(cls: type) -> type:
    _EFFECTS[cls.key] = cls()
    return cls


def potion_effect(key: str) -> PotionEffect:
    return _EFFECTS.get(key, _INERT)
