# Copyright (C) 2026 ArtemNikov
#
"""SPD `Talent` behaviour: one `TalentType` object per talent (and per
owner-class variant).

A hero's points live in `TalentInfo.talents`; its tree comes from
`talent_data.tree`. A `TalentType` holds what the talent *does*: the hooks
the engine pipelines fold or fire. Subclasses override only the hooks they
need; `__init_subclass__` records which, so a hero's `TalentList` indexes each
owned talent under exactly the hooks its type implements.

SPD branches many talents on `hero.heroClass` (the owner class vs a hero that
got the talent through Scroll of Metamorphosis). Those are separate variant
classes registered with `register_for(...)`, chosen once when the hero's index
is built, never an `if` at the call site.

Behaviour subclasses live in `app/engine/game/talent_types/` and register on
import; `talent_impl()` loads them on first lookup.
"""

from __future__ import annotations

import importlib
from typing import Any, Callable, ClassVar, Dict, FrozenSet, Tuple

HOOKS: Tuple[str, ...] = (
    "strength",
)


class TalentType:
    key: ClassVar[str] = ""
    priority: ClassVar[int] = 0
    hook_priority: ClassVar[Dict[str, int]] = {}
    hooks: ClassVar[FrozenSet[str]] = frozenset()

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.hooks = frozenset(
            h for h in HOOKS if getattr(cls, h) is not getattr(TalentType, h)
        )

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.key}>"

    def on_upgraded(self, hero: Any, pts: int, game: Any) -> None:
        """SPD Talent.onTalentUpgraded, for this talent only."""

    def strength(self, hero: Any, pts: int, bonus: int, base: int) -> int:
        return bonus


NULL_TALENT = TalentType()

ANY_CLASS = "*"
_IMPLS: Dict[str, Dict[str, TalentType]] = {}
_BEHAVIOURS_MODULE = "app.engine.game.talent_types"
_loaded = False


def _put(cls: type, classes: Tuple[str, ...]) -> type:
    if not cls.key:
        raise TypeError(f"{cls.__name__} has no talent key")
    impl = cls()
    by_class = _IMPLS.setdefault(cls.key, {})
    for c in classes:
        by_class[c] = impl
    return cls


def register(cls: type) -> type:
    """Class decorator: the talent's behaviour for any hero class."""
    return _put(cls, (ANY_CLASS,))


def register_for(*classes: str) -> Callable[[type], type]:
    """Class decorator: the talent's behaviour for heroes of these base
    classes (SPD `hero.heroClass == ...` branches)."""
    def deco(cls: type) -> type:
        return _put(cls, classes)
    return deco


def _load() -> None:
    global _loaded
    if not _loaded:
        _loaded = True
        importlib.import_module(_BEHAVIOURS_MODULE)


def talent_impl(tid: str, base_class: str) -> TalentType:
    if not _loaded:
        _load()
    by_class = _IMPLS.get(tid)
    if not by_class:
        return NULL_TALENT
    impl = by_class.get(base_class)
    if impl is None:
        impl = by_class.get(ANY_CLASS, NULL_TALENT)
    return impl


def known_impls() -> Dict[str, Dict[str, TalentType]]:
    _load()
    return _IMPLS
