# Copyright (C) 2026 ArtemNikov
#
"""SPD `Buff` class behaviour: one `BuffType` object per buff key.

A `Buff` (entities/buffs.py) is the per-character instance state (time left,
level, source). Its `BuffType` is the SPD class: aliases, stacking-independent
rules (cleanses, immunities, STATE_EFFECT particle) and the hooks the engine
pipelines call. Subclasses override only the hooks they need; `__init_subclass__`
records which ones, so a `BuffList` indexes each buff under exactly the hooks
its type implements and a pipeline touches only the buffs that take part.

Behaviour subclasses live in `app/engine/game/buff_types/` and register on
import; `buff_type()` loads them on first lookup, so every entry point (game,
tests, scripts) sees the full registry.
"""

from __future__ import annotations

import importlib
from typing import Any, ClassVar, Dict, FrozenSet, Optional, Tuple

HOOKS: Tuple[str, ...] = (
    "on_attach",
    "on_detach",
    "expire_player",
    "expire_mob",
    "blocks",
    "incoming_damage",
    "magic_damage",
    "defense_proc",
    "attack_proc",
    "speed_factor",
    "time_scale",
    "clamp_speed",
    "player_turn",
    "parry",
    "sure_hit",
    "accuracy",
    "evasion",
    "strike_landed",
    "melee_bonus",
    "damage_roll",
    "dr_bonus",
    "attack_mult",
    "attack_taken",
    "post_armor_mult",
    "damage_taken_mult",
    "damage_dealt_mult",
    "hit_taken",
    "berserking",
    "exp_gained",
    "enchant_factor",
    "attack_delay",
    "dr_roll_bonus",
    "mob_defense_proc",
    "attack_damage_roll",
    "attack_ko",
    "loot_chance",
    "armor_evasion",
    "deathmarked",
    "mob_act",
    "missile_damage_roll",
    "hero_attack_done",
    "spell_cast",
    "weapon_proc",
    "melee_reach",
)


class BuffType:
    key: str = ""
    aliases: ClassVar[Tuple[str, ...]] = ()
    cleanses: ClassVar[Tuple[str, ...]] = ()
    immunities: ClassVar[Tuple[str, ...]] = ()
    state_effect: ClassVar[Optional[str]] = None
    priority: ClassVar[int] = 0
    # Per-hook overrides of `priority` (e.g. a separate per-turn order).
    hook_priority: ClassVar[Dict[str, int]] = {}
    immobile: ClassVar[bool] = False
    hooks: ClassVar[FrozenSet[str]] = frozenset()
    State: ClassVar[Optional[type]] = None

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        found = {h for h in HOOKS if getattr(cls, h) is not getattr(BuffType, h)}
        if cls.immunities:
            found.add("blocks")
        if cls.immobile:
            found.add("immobilizes")
        cls.hooks = frozenset(found)

    def __init__(self, key: str = "") -> None:
        if key:
            self.key = key
        self.icon: Any = None

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.key}>"

    def new_state(self) -> Any:
        if self.State is None:
            raise TypeError(f"buff {self.key!r} keeps no per-instance state")
        return self.State()

    @property
    def negative(self) -> bool:
        return getattr(self.icon, "kind", None) == "negative"

    def on_attach(self, entity: Any, buff: Any) -> None:
        pass

    def on_detach(self, entity: Any, buff: Any) -> None:
        pass

    def expire_player(self, game: Any, entity: Any, buff: Any, floor: Any, floor_id: int) -> bool:
        return False

    def expire_mob(self, game: Any, entity: Any, buff: Any, floor: Any, floor_id: int) -> bool:
        return False

    def blocks(self, buff_key: str) -> bool:
        return buff_key in self.immunities

    def incoming_damage(self, entity: Any, buff: Any, amount: int, split: bool) -> Optional[int]:
        return amount

    def magic_damage(self, entity: Any, buff: Any, amount: int) -> int:
        return amount

    def defense_proc(self, entity: Any, buff: Any, damage: int, attacker: Any) -> int:
        return damage

    def attack_proc(self, attacker: Any, buff: Any, defender: Any, damage: int, **kwargs: Any) -> None:
        pass

    def speed_factor(self, entity: Any, buff: Any) -> float:
        return 1.0

    def time_scale(self, entity: Any, buff: Any) -> float:
        return 1.0

    def clamp_speed(self, entity: Any, buff: Any, speed: float) -> float:
        return speed

    def player_turn(self, game: Any, player: Any, buff: Any) -> None:
        pass

    def parry(self, defender: Any, buff: Any) -> Optional[str]:
        return None

    def sure_hit(self, attacker: Any, buff: Any) -> bool:
        return False

    def accuracy(self, attacker: Any, buff: Any, acc: int, ranged: bool) -> int:
        return acc

    def evasion(self, defender: Any, buff: Any, ev: int, ranged: bool) -> int:
        return ev

    def strike_landed(self, attacker: Any, buff: Any) -> None:
        pass

    def melee_bonus(self, attacker: Any, buff: Any, bonus: int) -> int:
        return bonus

    def damage_roll(self, attacker: Any, buff: Any, dmg: int, defender: Any) -> int:
        return dmg

    def dr_bonus(self, defender: Any, buff: Any) -> int:
        return 0

    def attack_mult(self, attacker: Any, buff: Any, dmg: int, defender: Any) -> int:
        return dmg

    def attack_taken(self, defender: Any, buff: Any, dmg: int) -> int:
        """Fold: a Char's attack on `defender`, before defense procs and armor (SPD `Char.attack`)."""
        return dmg

    def post_armor_mult(self, defender: Any, buff: Any, dmg: int) -> int:
        """Fold: a Char's attack on `defender` after armor, before `attackProc` (SPD `Char.attack`)."""
        return dmg

    def damage_taken_mult(self, defender: Any, buff: Any, dmg: int) -> int:
        return dmg

    def damage_dealt_mult(self, attacker: Any, buff: Any, dmg: int) -> int:
        return dmg

    def hit_taken(self, entity: Any, buff: Any, damage: int) -> None:
        """An attack of `damage` (before armor) landed on `entity` (SPD Hero.defenseProc)."""

    def berserking(self, entity: Any, buff: Any) -> bool:
        """Whether `entity` stays alive at 0 HP (SPD Hero.isAlive)."""
        return False

    def exp_gained(self, entity: Any, buff: Any, percent: float) -> None:
        """The hero gained `percent` of a level (SPD Hero.earnExp)."""

    def enchant_factor(self, attacker: Any, buff: Any, chance: float) -> float:
        """Fold: the weapon enchantment proc chance multiplier."""
        return chance

    def attack_delay(self, entity: Any, buff: Any, delay: float) -> float:
        """Fold: the hero's attack delay (SPD Hero.attackDelay)."""
        return delay

    def dr_roll_bonus(self, entity: Any, buff: Any) -> int:
        """Extra armor rolled on top of the DR range (SPD Hero.drRoll)."""
        return 0

    def mob_defense_proc(self, entity: Any, buff: Any, game: Any, attacker: Any, damage: int) -> None:
        """An attack of `damage` (before armor) is about to land on the mob `entity` (SPD Mob.defenseProc)."""

    def attack_damage_roll(self, attacker: Any, buff: Any, dmg: int, reroll: Any) -> int:
        """Fold: the attacker's damage roll, given `reroll()` for another (SPD Char.attack's `prep.damageRoll`)."""
        return dmg

    def attack_ko(self, attacker: Any, buff: Any, defender: Any) -> bool:
        """Whether the attack that just landed finishes `defender` off (SPD Char.attack's `prep.canKO`)."""
        return False

    def loot_chance(self, entity: Any, buff: Any, bonus: float) -> float:
        """Fold: the bonus to a mob's loot chance a hero gives (SPD Mob.lootChance)."""
        return bonus

    def armor_evasion(self, entity: Any, buff: Any, evasion: float, excess_strength: int) -> float:
        """Fold: the hero's evasion with armor, given its excess strength (SPD Armor.evasionFactor)."""
        return evasion

    def deathmarked(self, entity: Any, buff: Any) -> bool:
        """Whether `entity` stays alive at 0 HP (SPD Char.deathMarked)."""
        return False

    def missile_damage_roll(self, attacker: Any, buff: Any, dmg: int) -> int:
        """Fold: the damage roll of a hero's thrown weapon (SPD MissileWeapon.damageRoll)."""
        return dmg

    def hero_attack_done(self, attacker: Any, buff: Any) -> None:
        """A hero's melee attack finished, hit or miss (SPD Hero.attack)."""

    def spell_cast(self, entity: Any, buff: Any, game: Any, spell: Any, charge_use: float) -> None:
        """The cleric `entity` cast `spell` for `charge_use` (SPD ClericSpell.onSpellCast)."""

    def melee_reach(self, entity: Any, buff: Any, reach: int) -> int:
        """Fold: the reach of the hero's melee attacks (SPD Weapon.reachFactor / Hero.canAttack)."""
        return reach

    def weapon_proc(self, attacker: Any, buff: Any, defender: Any, became_ally: bool) -> None:
        """A hero's melee hit after the weapon enchantment procced (SPD Weapon.proc, Hero.attackProc)."""

    def mob_act(self, game: Any, mob: Any, buff: Any, floor: Any, floor_id: int) -> None:
        """Every upkeep of a mob carrying this buff (SPD Buff.act)."""


class Immobilizing(BuffType):
    immobile = True


_TYPES: Dict[str, BuffType] = {}
_BEHAVIOURS_MODULE = "app.engine.game.buff_types"
_loaded = False


def register(cls_or_type: Any) -> Any:
    """Class decorator (or direct call with an instance) adding a type under
    its key and aliases."""
    bt = cls_or_type() if isinstance(cls_or_type, type) else cls_or_type
    current = _TYPES.get(bt.key)
    if current is not None and current.icon is not None and bt.icon is None:
        bt.icon = current.icon
    for name in (bt.key, *bt.aliases):
        _TYPES[name] = bt
    return cls_or_type


def _load() -> None:
    global _loaded
    if not _loaded:
        _loaded = True
        importlib.import_module(_BEHAVIOURS_MODULE)


def buff_type(key: str) -> BuffType:
    bt = _TYPES.get(key)
    if bt is not None:
        return bt
    if not _loaded:
        _load()
        bt = _TYPES.get(key)
        if bt is not None:
            return bt
    bt = BuffType(key)
    _TYPES[key] = bt
    return bt


def canonical_buff(key: str) -> str:
    return buff_type(key).key


def known_types() -> Dict[str, BuffType]:
    _load()
    return _TYPES
