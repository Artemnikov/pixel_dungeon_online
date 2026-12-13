from __future__ import annotations

import itertools
from bisect import insort
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, SupportsIndex, Tuple

from pydantic import BaseModel, PrivateAttr
from pydantic_core import core_schema

from app.engine.entities.buff_type import BuffType, buff_type, canonical_buff  # noqa: F401

_buff_ids = itertools.count(1)


class Buff(BaseModel):
    id: str
    type: str
    remaining: float = 0.0
    # Applied duration (max remaining since attach), for icon fade formulas
    # that SPD derives from the instance rather than a class DURATION.
    duration: float = 0.0
    level: int = 0
    source_id: Optional[str] = None
    interval: float = 1.0
    stack_mode: str = "replace"  # "replace" | "extend" | "stack"
    mnemonic_extended: bool = False
    _state: Any = PrivateAttr(default=None)

    @property
    def state(self) -> Any:
        """The SPD buff's own fields (`BuffType.State`), server-side only."""
        if self._state is None:
            self._state = buff_type(self.type).new_state()
        return self._state


class Stacking:
    """How `add_buff` folds a re-application into an already attached buff."""

    def merge(self, existing: Buff, duration: float, level: int, source_id: Optional[str]) -> None:
        raise NotImplementedError


class ReplaceStacking(Stacking):
    def merge(self, existing, duration, level, source_id):
        existing.remaining = duration
        existing.duration = duration
        existing.level = level
        existing.source_id = source_id


class ExtendStacking(Stacking):
    def merge(self, existing, duration, level, source_id):
        existing.remaining = max(existing.remaining, duration)
        existing.duration = max(existing.duration, existing.remaining)
        existing.level = max(existing.level, level)


class AccumulateStacking(Stacking):
    def merge(self, existing, duration, level, source_id):
        existing.remaining += duration
        existing.duration = max(existing.duration, existing.remaining)
        existing.level += level


STACKING: Dict[str, Stacking] = {
    "replace": ReplaceStacking(),
    "extend": ExtendStacking(),
    "stack": AccumulateStacking(),
}

HookEntry = Tuple[int, int, BuffType, "Buff"]
_NO_HOOKED: Tuple[HookEntry, ...] = ()
_NO_EXPIRED: Tuple[Buff, ...] = ()


def _hook_order(entry: HookEntry) -> Tuple[int, int]:
    return entry[0], entry[1]


class BuffList(list):
    """`Char.buffs`: attached buffs in attach order, indexed by canonical key
    and by hook. Every attach/detach (add, remove, cleanse, expiry) runs the
    type's `on_attach`/`on_detach` against `owner`."""

    __slots__ = ("owner", "_index", "_hooked", "_seq")

    def __init__(self, items: Iterable[Buff] = ()) -> None:
        super().__init__()
        self.owner: Any = None
        self._index: Dict[str, Buff] = {}
        self._hooked: Dict[str, List[HookEntry]] = {}
        self._seq = 0
        for b in items:
            self._attach(b)

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: Callable) -> core_schema.CoreSchema:
        return core_schema.no_info_after_validator_function(
            cls._coerce, handler(List[Buff]),
        )

    @classmethod
    def _coerce(cls, value: Any) -> "BuffList":
        return value if isinstance(value, BuffList) else cls(value)

    def __reduce_ex__(self, protocol: Any):
        return (BuffList, (list(self),))

    def _attach(self, b: Buff) -> None:
        b.type = canonical_buff(b.type)
        list.append(self, b)
        self._index[b.type] = b
        bt = buff_type(b.type)
        if bt.hooks:
            self._seq += 1
            for hook in bt.hooks:
                entry = (bt.hook_priority.get(hook, bt.priority), self._seq, bt, b)
                insort(self._hooked.setdefault(hook, []), entry, key=_hook_order)

    def _detach_at(self, i: int) -> Buff:
        b = list.pop(self, i)
        del self._index[b.type]
        bt = buff_type(b.type)
        for hook in bt.hooks:
            entries = self._hooked[hook]
            for j, entry in enumerate(entries):
                if entry[3] is b:
                    del entries[j]
                    break
        return b

    def get(self, key: str) -> Optional[Buff]:
        return self._index.get(canonical_buff(key))

    def hooked(self, hook: str) -> Sequence[HookEntry]:
        return self._hooked.get(hook) or _NO_HOOKED

    def add(self, key: str, duration: float, level: int = 0, source_id: Optional[str] = None,
            stack_mode: str = "replace") -> Optional[Buff]:
        stacking = STACKING.get(stack_mode)
        if stacking is None:
            raise ValueError(f"unknown buff stack_mode {stack_mode!r}")
        bt = buff_type(key)
        key = bt.key
        owner = self.owner
        if owner is not None:
            allow_fn = getattr(owner, "allows_buff", None)
            if allow_fn is not None and not allow_fn(key):
                return None
        for _p, _s, active, _b in self.hooked("blocks"):
            if active.blocks(key):
                return None
        for opposed in bt.cleanses:
            self.discard(opposed)
        existing = self._index.get(key)
        if existing is not None:
            stacking.merge(existing, duration, level, source_id)
            return existing
        buff = Buff(id=str(next(_buff_ids)), type=key, remaining=duration, duration=duration,
                    level=level, source_id=source_id, stack_mode=stack_mode)
        self._attach(buff)
        if self.owner is not None:
            bt.on_attach(self.owner, buff)
        return buff

    def discard(self, key: str) -> Optional[Buff]:
        b = self._index.get(canonical_buff(key))
        if b is None:
            return None
        self._detach_at(self.index(b))
        if self.owner is not None:
            buff_type(b.type).on_detach(self.owner, b)
        return b

    def tick(self, dt: float) -> Sequence[Buff]:
        """Spend `dt` from every buff; detach and return the ones that ran out."""
        expired: Optional[List[Buff]] = None
        for b in self:
            b.remaining -= dt
            if b.remaining <= 0:
                if expired is None:
                    expired = []
                expired.append(b)
        if expired is None:
            return _NO_EXPIRED
        for b in expired:
            if self._index.get(b.type) is b:
                self._detach_at(self.index(b))
                if self.owner is not None:
                    buff_type(b.type).on_detach(self.owner, b)
        return expired

    def append(self, b: Buff) -> None:
        if b.type in self._index or canonical_buff(b.type) in self._index:
            raise ValueError(f"buff {b.type!r} already attached")
        self._attach(b)

    def remove(self, b: Buff) -> None:
        self._detach_at(self.index(b))

    def pop(self, i: SupportsIndex = -1) -> Buff:
        return self._detach_at(int(i))

    def clear(self) -> None:
        while self:
            self._detach_at(len(self) - 1)

    def extend(self, items: Iterable[Buff]) -> None:
        for b in items:
            self.append(b)

    def insert(self, i: SupportsIndex, b: Buff) -> None:
        raise TypeError("BuffList keeps attach order; use add_buff")

    def __setitem__(self, i: Any, b: Any) -> None:
        raise TypeError("BuffList is mutated through add_buff/remove_buff")

    def __delitem__(self, i: Any) -> None:
        raise TypeError("BuffList is mutated through add_buff/remove_buff")

    def __iadd__(self, items: Iterable[Buff]) -> "BuffList":
        self.extend(items)
        return self


def add_buff(buffs: list, buff_type: str, duration: float, level: int = 0, source_id: Optional[str] = None,
             stack_mode: str = "replace") -> Optional[Buff]:
    if not isinstance(buffs, BuffList):
        raise TypeError("add_buff needs a BuffList (Entity.buffs)")
    return buffs.add(buff_type, duration, level, source_id, stack_mode)


def remove_buff(buffs: list, buff_type: str) -> Optional[Buff]:
    if not isinstance(buffs, BuffList):
        raise TypeError("remove_buff needs a BuffList (Entity.buffs)")
    return buffs.discard(buff_type)


def get_buff(buffs: Optional[list], buff_type: str) -> Optional[Buff]:
    if isinstance(buffs, BuffList):
        return buffs.get(buff_type)
    if not buffs:
        return None
    key = canonical_buff(buff_type)
    return next((b for b in buffs if b.type == key), None)


def has_buff(buffs: Optional[list], buff_type: str) -> bool:
    return get_buff(buffs, buff_type) is not None


def buff_hooks(entity: Any, hook: str) -> Sequence[HookEntry]:
    buffs = getattr(entity, "buffs", None)
    return buffs.hooked(hook) if isinstance(buffs, BuffList) else _NO_HOOKED


def fold_buffs(entity: Any, hook: str, value: Any, *args: Any) -> Any:
    """Thread `value` through every attached buff implementing `hook`, in
    priority order: `value = BuffType.<hook>(entity, buff, value, *args)`."""
    for _p, _s, bt, buff in buff_hooks(entity, hook):
        value = getattr(bt, hook)(entity, buff, value, *args)
    return value


def is_frozen(buffs: Optional[list]) -> bool:
    """SPD Frost = full paralysis (Frost.paralysed++)."""
    return has_buff(buffs, "frost")


def is_rooted(entity: Any) -> bool:
    """SPD `Char.rooted` (Roots buff)."""
    return has_buff(getattr(entity, "buffs", None), "roots")


def remove_roots(entity: Any) -> None:
    remove_buff(entity.buffs, "roots")


def is_immobilized(entity: Any) -> bool:
    return bool(buff_hooks(entity, "immobilizes"))


def process_buffs(buffs: BuffList, dt: float) -> Sequence[Buff]:
    return buffs.tick(dt)


def break_stationary_plant_buffs(entity) -> None:
    """SPD Sungrass/Earthroot effects last only while standing on the plant tile.
    Breaks any stationary plant buffs (stamped with source_id 'x,y') if the entity
    is no longer on that tile (due to movement, knockback, or teleportation)."""
    buffs = getattr(entity, "buffs", None)
    pos = getattr(entity, "pos", None)
    if not buffs or pos is None:
        return
    for key in ("sungrass_health", "earthroot_armor"):
        buff = get_buff(buffs, key)
        if buff is not None and buff.source_id:
            try:
                parts = buff.source_id.split(",")
                if len(parts) == 2:
                    sx, sy = int(parts[0]), int(parts[1])
                    if (pos.x, pos.y) != (sx, sy):
                        remove_buff(buffs, key)
            except (ValueError, AttributeError):
                continue
