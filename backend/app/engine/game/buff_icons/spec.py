# Copyright (C) 2026 ArtemNikov
#
"""Data model for SPD buff indicator icons (`ui/BuffIndicator`, `Buff.icon`,
`tintIcon`, `iconFadePercent`, `iconTextDisplay`, `buffType`).

A spec describes how one SPD buff renders. Its callables receive the entity
the buff is on and the source object (a port `Buff`, or whatever a field
extractor returns for state that lives in entity fields).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence, Union

from app.engine.entities.player import Effect, EffectDescPart, IconTint

POSITIVE = "positive"
NEGATIVE = "negative"
NEUTRAL = "neutral"


class BI:
    """SPD `BuffIndicator` icon indices."""
    NONE = 127
    MIND_VISION = 0
    LEVITATION = 1
    FIRE = 2
    POISON = 3
    PARALYSIS = 4
    HUNGER = 5
    STARVATION = 6
    TIME = 7
    OOZE = 8
    AMOK = 9
    TERROR = 10
    ROOTS = 11
    INVISIBLE = 12
    SHADOWS = 13
    WEAKNESS = 14
    FROST = 15
    BLINDNESS = 16
    COMBO = 17
    FURY = 18
    HERB_HEALING = 19
    ARMOR = 20
    HEART = 21
    LIGHT = 22
    CRIPPLE = 23
    BARKSKIN = 24
    IMMUNITY = 25
    BLEEDING = 26
    MARK = 27
    DEFERRED = 28
    DROWSY = 29
    MAGIC_SLEEP = 30
    THORNS = 31
    FORESIGHT = 32
    VERTIGO = 33
    RECHARGING = 34
    LOCKED_FLOOR = 35
    CORRUPT = 36
    BLESS = 37
    RAGE = 38
    SACRIFICE = 39
    BERSERK = 40
    HASTE = 41
    PREPARATION = 42
    WELL_FED = 43
    HEALING = 44
    WEAPON = 45
    VULNERABLE = 46
    HEX = 47
    DEGRADE = 48
    PINCUSHION = 49
    UPGRADE = 50
    MOMENTUM = 51
    ANKH = 52
    NOINV = 53
    TARGETED = 54
    IMBUE = 55
    ENDURE = 56
    INVERT_MARK = 57
    NATURE_POWER = 58
    AMULET = 59
    DUEL_CLEAVE = 60
    DUEL_GUARD = 61
    DUEL_SPIN = 62
    DUEL_EVASIVE = 63
    DUEL_DANCE = 64
    DUEL_BRAWL = 65
    DUEL_XBOW = 66
    CHALLENGE = 67
    MONK_ENERGY = 68
    DUEL_COMBO = 69
    DAZE = 70
    DISGUISE = 71
    WAND = 72
    HOLY_WEAPON = 73
    HOLY_ARMOR = 74
    SPELL_FOOD = 75
    LIGHT_SHIELD = 76
    HOLY_SIGHT = 77
    GLYPH_RECALL = 78
    ASCEND = 79
    PROT_AURA = 80
    ILLUMINATED = 81
    TRINITY_FORM = 82
    MANY_POWER = 83
    SEAL_SHIELD = 84
    THROWN_WEP = 85


# --- noosa Visual colour transforms ----------------------------------------

def hardlight(r: float, g: float, b: float) -> IconTint:
    return IconTint(rm=r, gm=g, bm=b)


def hardlight_rgb(color: int) -> IconTint:
    return hardlight(((color >> 16) & 0xFF) / 255.0, ((color >> 8) & 0xFF) / 255.0, (color & 0xFF) / 255.0)


def brightness(v: float) -> IconTint:
    return IconTint(rm=v, gm=v, bm=v)


def tint(color: int, strength: float) -> IconTint:
    r, g, b = ((color >> 16) & 0xFF) / 255.0, ((color >> 8) & 0xFF) / 255.0, (color & 0xFF) / 255.0
    m = 1.0 - strength
    return IconTint(rm=m, gm=m, bm=m, ra=r * strength, ga=g * strength, ba=b * strength)


def invert() -> IconTint:
    return IconTint(rm=-1.0, gm=-1.0, bm=-1.0, ra=1.0, ga=1.0, ba=1.0)


# --- time helpers -------------------------------------------------------------

def vc(src: Any) -> float:
    """SPD `visualcooldown()` / `left` for a port buff: turns until expiry."""
    return max(0.0, float(getattr(src, "remaining", 0.0)))


def turns(value: float) -> int:
    """Whole turns shown for a remaining time (SPD shows cooldown()+1 while a
    flavour buff waits for its act; continuous time rounds up)."""
    return max(0, int(math.ceil(value - 1e-6)))


def gate(value: float) -> float:
    return max(0.0, min(1.0, value))


def std_fade(duration: float) -> Callable[[Any, Any], float]:
    """`Math.max(0, (DURATION - visualcooldown()) / DURATION)`."""
    return lambda e, b: max(0.0, (duration - vc(b)) / duration)


def turns_text(e: Any, b: Any) -> str:
    """FlavourBuff.iconTextDisplay: `(int) visualcooldown()`."""
    return str(turns(vc(b)))


def turns_arg(e: Any, b: Any) -> List[Any]:
    """FlavourBuff.desc: `Messages.get(this, "desc", dispTurns())`."""
    return [turns(vc(b))]


Value = Union[Any, Callable[[Any, Any], Any]]


def _resolve(value: Value, entity: Any, src: Any) -> Any:
    return value(entity, src) if callable(value) else value


@dataclass
class IconSpec:
    key: str
    name: str
    icon: Value
    kind: str = NEUTRAL
    tint: Optional[Value] = None
    fade: Optional[Callable[[Any, Any], float]] = None
    text: Optional[Callable[[Any, Any], Any]] = None
    desc_args: Optional[Callable[[Any, Any], Sequence[Any]]] = None
    level: Optional[Callable[[Any, Any], int]] = None
    # SPD message namespace for name/desc (e.g. "actors.buffs.haste").
    msg: str = ""
    # Buff.name() message key when it depends on state (Hunger, Berserk...).
    name_key: Optional[Callable[[Any, Any], str]] = None
    # Multi-part desc(): returns [(key, args, sep), ...]; overrides desc_args.
    desc: Optional[Callable[[Any, Any], Sequence[tuple]]] = None

    def build(self, entity: Any, src: Any) -> Optional[Effect]:
        icon = int(_resolve(self.icon, entity, src))
        if icon == BI.NONE:
            return None
        tint_val = _resolve(self.tint, entity, src) if self.tint is not None else None
        fade = gate(float(self.fade(entity, src))) if self.fade is not None else 0.0
        text = self.text(entity, src) if self.text is not None else ""
        if self.desc is not None:
            parts = [EffectDescPart(key=k, args=list(a), sep=sep) for k, a, sep in self.desc(entity, src)]
        else:
            args = list(self.desc_args(entity, src)) if self.desc_args is not None else []
            parts = [EffectDescPart(key="desc", args=args)]
        level = self.level(entity, src) if self.level is not None else None
        return Effect(
            key=self.key,
            name=self.name,
            icon=icon,
            remaining=float(getattr(src, "remaining", 0.0) or 0.0),
            duration=float(getattr(src, "duration", 0.0) or 0.0),
            level=level,
            fade=fade,
            text="" if text is None else str(text),
            tint=tint_val,
            kind=self.kind,
            msg=self.msg,
            name_key=self.name_key(entity, src) if self.name_key is not None else "name",
            desc=parts,
        )


def flavour(key: str, name: str, icon: int, duration: Optional[float], kind: str = NEUTRAL,
            tint: Optional[Value] = None, msg: str = "", fade: Optional[Callable] = None,
            desc_args: Optional[Callable] = None, text: Optional[Callable] = turns_text) -> IconSpec:
    """A SPD FlavourBuff: std fade over DURATION, turns text, turns desc arg."""
    if fade is None and duration is not None:
        fade = std_fade(duration)
    return IconSpec(key=key, name=name, icon=icon, kind=kind, tint=tint, fade=fade,
                    text=text, desc_args=desc_args or turns_arg, msg=msg)
