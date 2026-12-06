# Copyright (C) 2026 ArtemNikov
#
"""A hero's talents as the engine sees them (SPD `Hero.talents`).

`TalentList` is built from the hero's tree (class, subclass, armor ability,
metamorphosis replacements) and points. It indexes every talent the hero has
points in under the hooks its `TalentType` implements, so `fold`/`fire` only
touch talents that take part. It is rebuilt when any of its inputs change
(see `Player.talents`); `TalentPoints` counts its own mutations so in-place
edits of the points dict are noticed too.
"""

from __future__ import annotations

from bisect import insort
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from pydantic_core import core_schema

from app.engine.entities.talent_data.tree import (
    SPD_ORDER,
    TIER_MAX_POINTS,
    Tree,
    base_class,
    build_tree,
)
from app.engine.entities.talent_type import TalentType, talent_impl

HookEntry = Tuple[Callable[..., Any], int]
_NO_ENTRIES: Tuple[HookEntry, ...] = ()
_EMPTY_TREE: Tree = ((), (), (), ())


class TalentPoints(dict):
    """`{talent_id: points}` that bumps `version` on every mutation."""

    __slots__ = ("version",)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.version = 0

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: Callable) -> core_schema.CoreSchema:
        return core_schema.no_info_after_validator_function(cls._coerce, handler(Dict[str, int]))

    @classmethod
    def _coerce(cls, value: Any) -> "TalentPoints":
        return value if isinstance(value, cls) else cls(value)

    def __reduce_ex__(self, protocol: Any):
        return (type(self), (dict(self),))

    def __setitem__(self, key: Any, value: Any) -> None:
        super().__setitem__(key, value)
        self.version += 1

    def __delitem__(self, key: Any) -> None:
        super().__delitem__(key)
        self.version += 1

    def __ior__(self, other: Any) -> "TalentPoints":
        super().__ior__(other)
        self.version += 1
        return self

    def update(self, *args: Any, **kwargs: Any) -> None:
        super().update(*args, **kwargs)
        self.version += 1

    def pop(self, *args: Any) -> Any:
        value = super().pop(*args)
        self.version += 1
        return value

    def popitem(self) -> Any:
        item = super().popitem()
        self.version += 1
        return item

    def setdefault(self, key: Any, default: Any = None) -> Any:
        value = super().setdefault(key, default)
        self.version += 1
        return value

    def clear(self) -> None:
        super().clear()
        self.version += 1


class ReplacementMap(TalentPoints):
    """`{original_talent: replacement}` from Scroll of Metamorphosis."""

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: Callable) -> core_schema.CoreSchema:
        return core_schema.no_info_after_validator_function(cls._coerce, handler(Dict[str, str]))


def _order(tid: str) -> int:
    return SPD_ORDER.get(tid, len(SPD_ORDER))


class TalentList:
    __slots__ = ("hero", "base_class", "_points", "_tree", "_tier_of", "_hooked")

    def __init__(self, hero: Any, base: str, tree: Tree, points: Mapping[str, int]) -> None:
        self.hero = hero
        self.base_class = base
        self._points = points
        self._tree = tree
        self._tier_of = {tid: t for t, talents in enumerate(tree, start=1) for tid in talents}
        hooked: Dict[str, List[Tuple[int, int, HookEntry]]] = {}
        for tid, pts in points.items():
            if pts <= 0:
                continue
            impl = talent_impl(tid, base)
            for hook in impl.hooks:
                prio = impl.hook_priority.get(hook, impl.priority)
                insort(hooked.setdefault(hook, []), (prio, _order(tid), (getattr(impl, hook), pts)),
                       key=lambda e: (e[0], e[1]))
        self._hooked: Dict[str, Tuple[HookEntry, ...]] = {
            hook: tuple(e[2] for e in entries) for hook, entries in hooked.items()
        }

    @classmethod
    def for_hero(cls, hero: Any, class_type: str, subclass: Optional[str],
                 armor_ability: Optional[str], replacements: Mapping[str, str],
                 points: Mapping[str, int]) -> "TalentList":
        return cls(hero, base_class(class_type),
                   build_tree(class_type, subclass, armor_ability, replacements), points)

    def points(self, tid: str) -> int:
        return self._points.get(tid, 0)

    def has(self, tid: str) -> bool:
        return self._points.get(tid, 0) > 0

    def impl(self, tid: str) -> TalentType:
        return talent_impl(tid, self.base_class)

    def tiers(self) -> Tree:
        return self._tree

    def tier_of(self, tid: str) -> int:
        """The tier slot `tid` occupies in this hero's tree, 0 if absent."""
        return self._tier_of.get(tid, 0)

    def upgrade(self, tid: str) -> Optional[int]:
        """SPD `Hero.upgradeTalent`: one more point in a talent of the tree
        that is below its maximum; its new points, or None."""
        tier = self._tier_of.get(tid, 0)
        pts = self._points.get(tid, 0)
        if tier == 0 or pts >= TIER_MAX_POINTS[tier]:
            return None
        self._points[tid] = pts + 1
        return pts + 1

    def points_spent(self, tier: int) -> int:
        if not 1 <= tier <= len(self._tree):
            return 0
        pts = self._points
        return sum(pts.get(tid, 0) for tid in self._tree[tier - 1])

    def hooked(self, hook: str) -> Tuple[HookEntry, ...]:
        return self._hooked.get(hook, _NO_ENTRIES)

    def fold(self, hook: str, value: Any, *args: Any) -> Any:
        for fn, pts in self._hooked.get(hook, _NO_ENTRIES):
            value = fn(self.hero, pts, value, *args)
        return value

    def fire(self, hook: str, *args: Any) -> None:
        for fn, pts in self._hooked.get(hook, _NO_ENTRIES):
            fn(self.hero, pts, *args)


class _NoTalents(TalentList):
    """Talents of a character that has none (mobs, allies)."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__(None, "", _EMPTY_TREE, {})

    def fold(self, hook: str, value: Any, *args: Any) -> Any:
        return value

    def fire(self, hook: str, *args: Any) -> None:
        return None


NO_TALENTS = _NoTalents()
