# Copyright (C) 2026 ArtemNikov
#
"""Buff icon registry and SPD `BuffIndicator.layout` ordering."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional

from app.engine.entities.buff_type import buff_type
from app.engine.entities.player import Effect
from app.engine.game.buff_icons.spec import IconSpec

BUFF_SPECS: Dict[str, IconSpec] = {}


@dataclass
class FieldSpec:
    extract: Callable[[Any], Any]
    spec: IconSpec
    players_only: bool = True


FIELD_SPECS: List[FieldSpec] = []


def register_buff(spec: IconSpec, *buff_types: str) -> IconSpec:
    """Attach `spec` as the icon of each buff key's `BuffType`."""
    for key in buff_types or (spec.key,):
        BUFF_SPECS[key] = spec
        buff_type(key).icon = spec
    return spec


def register_field(extract: Callable[[Any], Any], spec: IconSpec, players_only: bool = True) -> IconSpec:
    FIELD_SPECS.append(FieldSpec(extract, spec, players_only))
    return spec


def _is_player(entity: Any) -> bool:
    return getattr(entity, "type", None) == "player"


def collect_effects(entity: Any, previous: Optional[Iterable[Effect]] = None) -> List[Effect]:
    """Visible icons for `entity`, in SPD indicator order: icons already shown
    keep their slot, newly visible ones are appended in attach order."""
    effects: List[Effect] = []
    seen: set = set()
    for buff in list(getattr(entity, "buffs", None) or []):
        spec = buff_type(buff.type).icon
        if spec is None or spec.key in seen:
            continue
        effect = spec.build(entity, buff)
        if effect is not None:
            seen.add(effect.key)
            effects.append(effect)
    is_player = _is_player(entity)
    for field in FIELD_SPECS:
        if field.players_only and not is_player:
            continue
        if field.spec.key in seen:
            continue
        src = field.extract(entity)
        if src is None:
            continue
        effect = field.spec.build(entity, src)
        if effect is not None:
            seen.add(effect.key)
            effects.append(effect)
    if previous:
        slot = {e.key: i for i, e in enumerate(previous)}
        tail = len(slot)
        effects.sort(key=lambda e: slot.get(e.key, tail))
    return effects
