# Copyright (C) 2026 ArtemNikov
#
from __future__ import annotations

import math
import uuid as _uuid
import random as _random
from typing import Annotated, ClassVar, Literal, Optional, List, Dict, Tuple, Union

from pydantic import BaseModel, Field, PrivateAttr, computed_field, model_validator, SerializeAsAny

from app.engine.entities.degrade import degraded_level
from app.engine.entities.buffs import Buff, add_buff, remove_buff, has_buff, get_buff
from app.engine.entities.subclasses import SubclassInfo, TalentInfo, Talent
from app.engine.entities.weapons.weapon_defs import WEAPON_DEFS

from app.engine.entities.base import *  # noqa: F401,F403
from app.engine.entities.items.wands import Wand
from app.engine.entities.items.broken_seal import BrokenSeal
from app.engine.game.floor_ids import branch_of
from app.engine.game.constants import (
    ARMOR_GLYPH_LOSS_START, EXPLOSIVE_CURSE_DURABILITY, EXPLOSIVE_CURSE_HOT_DURABILITY,
    EXPLOSIVE_CURSE_WARM_DURABILITY, MISSILE_BASE_USES, MISSILE_DEFAULT_BASE_USES,
    MISSILE_MAX_DURABILITY, MISSILE_STR_REQ_DISCOUNT, MISSILE_USES_TO_ID, THROWING_KNIFE_SURPRISE_FLOOR,
)
from app.engine.entities.base import _tiered_value, _charm_value


class EquipableItem(ItemBase):
    strength_requirement: int = 10

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        base = super().actions(player)
        equipped = bool(player and player.belongings.is_equipped(self.id))
        return [Action.UNEQUIP if equipped else Action.EQUIP] + base

    def default_action(self) -> Optional[str]:
        return Action.EQUIP

    def on_equip(self, player: "Player") -> None:
        """Hook called after the item is placed in an equip slot (SPD activate)."""

    def on_unequip(self, player: "Player") -> None:
        """Hook called before the item is removed from an equip slot (SPD doUnequip)."""

    def _info_lines(self, player: Optional["Player"] = None) -> List[str]:
        lines: List[str] = []
        req = f"It requires {self.strength_requirement} points of strength."
        if player is not None and player.strength < self.strength_requirement:
            req += f" Which is more than your {player.strength} points."
        lines.append(req)
        if self.level_known and self.level != 0:
            sign = "+" if self.level > 0 else ""
            lines.append(f"It is currently upgraded to {sign}{self.level}.")
        if self.cursed_known and self.cursed:
            lines.append("It is cursed, and you can't remove it.")
        return lines


def _wear_hardening(weapon: "KindOfWeapon") -> None:
    if weapon.level >= 6 and _random.random() * 10 < 2 ** (weapon.level - 6):
        weapon.enchant_hardened = False


def _lift_curse(weapon: "KindOfWeapon") -> None:
    if _random.randint(0, 2) == 0:
        weapon.enchantment = None


def _wear_enchant(weapon: "KindOfWeapon") -> None:
    if weapon.level >= 4 and _random.random() * 10 < 2 ** (weapon.level - 4):
        weapon.enchantment = None


_ENCHANT_UPGRADE_WEAR = {
    (True, True): _wear_hardening,
    (True, False): _wear_hardening,
    (False, True): _lift_curse,
    (False, False): _wear_enchant,
}


class KindOfWeapon(EquipableItem):
    type: str = "weapon"
    damage: int = 1
    range: int = 1
    attack_cooldown: float = 1.0
    enchantment: Optional[str] = None
    enchant_hardened: bool = False
    augment: Optional[str] = None
    projectile_type: Optional[str] = None
    # On surprise attacks, damage floor is raised by this fraction of the range
    surprise_damage_floor: float = 0.0
    # Accuracy multiplier (e.g. Cudgel 1.40, Sickle 0.68)
    acc_factor: float = 1.0
    # Flat DR bonus while wielded: dr_bonus_base + dr_bonus_per_lvl * level
    dr_bonus_base: int = 0
    dr_bonus_per_lvl: int = 0
    # Sound + pitch played on a successful melee hit (mirrors SPD's
    # KindOfWeapon.hitSound / hitSoundPitch). Defaults match SPD's HIT / 1.0.
    hit_sound: str = "HIT_BODY"
    hit_sound_pitch: float = 1.0
    # Hit-to-ID (SPD Weapon.usesToID / usesLeftToID / availableUsesToID)
    uses_to_id: int = Field(default=20, exclude=True)
    uses_left_to_id: float = Field(default=20.0, exclude=True)
    available_uses_to_id: float = Field(default=10.0, exclude=True)
    _explosive_durability: int = PrivateAttr(default=EXPLOSIVE_CURSE_DURABILITY)

    @computed_field
    @property
    def explosive_heat(self) -> Optional[Literal["cool", "warm", "hot"]]:
        """`Explosive.desc`: how close a known Explosive curse is to going off."""
        if self.enchantment != "explosive" or not self.cursed_known:
            return None
        if self._explosive_durability > EXPLOSIVE_CURSE_WARM_DURABILITY:
            return "cool"
        return "warm" if self._explosive_durability > EXPLOSIVE_CURSE_HOT_DURABILITY else "hot"

    def buffed_lvl(self) -> int:
        # SPD's weapon.buffedLvl(): proc formulas never see a negative
        # (cursed/degraded) level.
        return max(0, degraded_level(self, self.level))

    def get_reach(self) -> int:
        # Projecting enchant: +1 to missile throw range / melee reach.
        bonus = 1 if self.enchantment == "projecting" else 0
        return self.range + bonus

    def upgrade(self, hero=None, preserve_enchant: bool = False) -> "KindOfWeapon":
        if self.enchantment and not preserve_enchant:
            from app.engine.entities.weapons.weapon_enchants import CURSES
            _ENCHANT_UPGRADE_WEAR[(self.enchant_hardened, self.enchantment in CURSES)](self)
        self.cursed = False
        self.level += 1
        return self

    def _info_lines(self, player: Optional["Player"] = None) -> List[str]:
        lines: List[str] = []
        if isinstance(self, MeleeWeapon):
            lvl = self.level if self.level_known else 0
            lines.append(f"Deals {self.dmg_min(lvl)}-{self.dmg_max(lvl)} damage per hit.")
        else:
            lines.append(f"Deals {self.damage} damage per hit.")
        if self.enchantment:
            from app.engine.entities.weapons.weapon_enchants import CURSES
            is_curse = self.enchantment in CURSES or self.cursed
            if is_curse:
                # Cursed weapon enchantment name is hidden until fully identified (level_known)
                if self.level_known:
                    label = self.enchantment.replace("_", " ").title()
                    lines.append(f"It is cursed with {label}.")
            elif self.cursed_known or self.level_known:
                label = self.enchantment.replace("_", " ").title()
                lines.append(f"It is enchanted with {label}.")
        lines += super()._info_lines(player)
        return lines


class MeleeWeapon(KindOfWeapon):
    kind: Literal["melee_weapon"] = "melee_weapon"
    tier: int = 1
    DESC: ClassVar[str] = "A reliable melee weapon. Equip it to strike enemies in close combat."

    def dmg_min(self, lvl: int = 0) -> int:
        return self.tier + lvl

    def dmg_max(self, lvl: int = 0) -> int:
        defn = WEAPON_DEFS.get(self.name)
        if defn is not None:
            return defn.max0 + defn.max_per_lvl * lvl
        return 5 * (self.tier + 1) + lvl * (self.tier + 1)

    def value(self, identified: bool = False) -> int:
        return _tiered_value(self.tier, self.level, self.level_known, self.cursed, self.cursed_known)


class Dagger(MeleeWeapon):
    kind: Literal["dagger"] = "dagger"
    name: str = "Dagger"
    attack_cooldown: float = 0.84
    strength_requirement: int = 9
    surprise_damage_floor: float = 0.75
    hit_sound: str = "HIT_STAB"
    hit_sound_pitch: float = 1.1
    DESC: ClassVar[str] = "A quick dagger. Surprise attacks deal more consistent damage."

    def dmg_max(self, lvl: int = 0) -> int:
        return 4 * (self.tier + 1) + lvl * (self.tier + 1)


class Pickaxe(MeleeWeapon):
    kind: Literal["pickaxe"] = "pickaxe"
    name: str = "Pickaxe"
    tier: int = 2
    strength_requirement: int = 14
    acc_factor: float = 1.0
    hit_sound: str = "HIT_STAB"
    DESC: ClassVar[str] = "A sturdy pickaxe. Walk into rock, crystal and boulders to mine through them."

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        actions = super().actions(player)
        if player is None or not branch_of(player.floor_id).keeps_pickaxe:
            return actions
        return [a for a in actions if a not in (Action.DROP, Action.THROW)]


def pickaxe_locked(item, floor_id: int) -> bool:
    return isinstance(item, Pickaxe) and branch_of(floor_id).keeps_pickaxe


def refuse_locked_pickaxe(game, player, item, verb: str) -> bool:
    if not pickaxe_locked(item, player.floor_id):
        return False
    game.add_event(
        "MESSAGE",
        {"text": f"You can't {verb} your pickaxe while in the mines!"},
        floor_id=player.floor_id,
        player_id=player.id,
    )
    return True


class WornShortsword(MeleeWeapon):
    kind: Literal["worn_shortsword"] = "worn_shortsword"
    name: str = "Worn Shortsword"
    attack_cooldown: float = 1.0
    strength_requirement: int = 10
    hit_sound: str = "HIT_SLASH"
    hit_sound_pitch: float = 1.1
    DESC: ClassVar[str] = "A basic shortsword, somewhat the worse for wear. All warriors start with one."


def make_named_melee_weapon(name: str, level: int = 0, **kwargs) -> MeleeWeapon:
    if name == "Worn Shortsword":
        return WornShortsword(level=level, **kwargs)
    if name == "Dagger":
        return Dagger(level=level, **kwargs)
    if name == "Pickaxe":
        return Pickaxe(level=level, **kwargs)
    defn = WEAPON_DEFS[name]
    return MeleeWeapon(
        name=name, tier=defn.tier, level=level,
        strength_requirement=defn.str_req, attack_cooldown=defn.dly_factor,
        range=defn.reach, acc_factor=defn.acc_factor,
        dr_bonus_base=defn.dr_bonus_base, dr_bonus_per_lvl=defn.dr_bonus_per_lvl,
        hit_sound=defn.hit_sound, hit_sound_pitch=defn.hit_sound_pitch,
        **kwargs,
    )


class Bow(KindOfWeapon):
    kind: Literal["bow"] = "bow"
    name: str = "Bow"
    projectile_type: str = "arrow"
    DESC: ClassVar[str] = "A ranged weapon that fires arrows at distant foes. Equip it, then target an enemy to shoot."


class SpiritBow(KindOfWeapon):
    kind: Literal["spirit_bow"] = "spirit_bow"
    name: str = "Spirit Bow"
    unique: bool = True
    bones: bool = False
    upgradable: ClassVar[bool] = False
    projectile_type: str = "spirit_arrow"
    attack_cooldown: float = 1.0
    acc_factor: float = 1.0
    strength_requirement: int = 10
    hit_sound: str = "HIT_ARROW"
    DESC: ClassVar[str] = "The spirit bow of the Huntress. Its magic arrows grow stronger as you delve deeper."

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        return [Action.SHOOT, Action.DROP, Action.INFO]

    def default_action(self) -> Optional[str]:
        return Action.SHOOT

    def uses_targeting(self, action: str) -> bool:
        return action == Action.SHOOT

    def dmg_min(self, hero_level: int) -> int:
        return 1 + hero_level // 5

    def dmg_max(self, hero_level: int) -> int:
        return 6 + int(hero_level / 2.5)

    def _info_lines(self, player: Optional["Player"] = None) -> List[str]:
        lines = []
        if player is not None:
            hero_lvl = player.level
            lines.append(f"Deals {self.dmg_min(hero_lvl)}-{self.dmg_max(hero_lvl)} magic damage.")
        else:
            lines.append("Deals magic damage that scales with the wielder.")
        return lines

    def value(self, identified: bool = False) -> int:
        return 0


class Staff(MeleeWeapon):
    kind: Literal["staff"] = "staff"
    name: str = "Mage's Staff"
    magic_damage: int = 0
    projectile_type: str = "magic_bolt"
    imbued_wand: Optional[SerializeAsAny["Wand"]] = None
    unique: bool = True
    bones: bool = False
    tier: int = 1
    strength_requirement: int = 10
    attack_cooldown: float = 1.0
    acc_factor: float = 1.0
    hit_sound: str = "HIT_BODY"
    hit_sound_pitch: float = 1.1
    DESC: ClassVar[str] = "A magical staff that hurls bolts of energy at a distance."

    @model_validator(mode='after')
    def _sync_imbued_wand(self):
        if self.imbued_wand is not None:
            self.name = self.imbued_wand.staff_name
            self.projectile_type = self.imbued_wand.projectile_type
        return self

    def dmg_min(self, lvl: int = 0) -> int:
        return 1

    def dmg_max(self, lvl: int = 0) -> int:
        return 6 + 2 * lvl

    @computed_field
    @property
    def charges(self) -> int:
        return self.imbued_wand.charges if self.imbued_wand else 0

    @computed_field
    @property
    def max_charges(self) -> int:
        return self.imbued_wand.max_charges if self.imbued_wand else 0

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        actions = [Action.IMBUE] + super().actions(player)
        if self.imbued_wand is not None and self.imbued_wand.charges > 0:
            actions.append(Action.ZAP)
        return actions

    def default_action(self) -> Optional[str]:
        if self.imbued_wand is not None and self.imbued_wand.charges > 0:
            return Action.ZAP
        return Action.IMBUE

    def update_wand(self, levelled: bool = False):
        """Sync wand level/staff level. SPD MagesStaff.updateWand."""
        if self.imbued_wand is None:
            return
        cur_charges = self.imbued_wand.charges
        self.imbued_wand.level = self.level
        base = self.imbued_wand.initial_charges()
        self.imbued_wand.max_charges = min(base + self.level, 10)
        self.imbued_wand.charges = min(
            cur_charges + (1 if levelled else 0),
            self.imbued_wand.max_charges,
        )
        self.imbued_wand.recharge_scale = 0.75

    def upgrade(self, hero=None, preserve_enchant: bool = False) -> "Staff":
        super().upgrade(hero, preserve_enchant=preserve_enchant)
        self.update_wand(True)
        return self

    def degrade(self) -> "Staff":
        self.level -= 1
        self.update_wand(False)
        return self

    def imbue_wand(self, wand: "Wand", owner=None) -> Optional["Wand"]:
        """SPD MagesStaff.imbueWand — full level/charge sync.

        Returns the displaced old wand if Wand Preservation triggered but
        the backpack had no room to hold it (caller should drop it on the
        floor instead of losing it); otherwise None.
        """
        old_charges = self.imbued_wand.charges if self.imbued_wand else 0
        old_wand = self.imbued_wand
        displaced_wand: Optional["Wand"] = None

        target_level = max(self.level, wand.level)
        if wand.level >= self.level and self.level > 0:
            target_level += 1

        self.level = target_level
        self.imbued_wand = wand
        wand.level_known = True
        wand.cursed_known = True
        wand.cur_charge_known = True
        self.name = wand.staff_name
        self.update_wand(False)
        self.imbued_wand.charges = min(
            self.imbued_wand.max_charges,
            self.imbued_wand.charges + old_charges,
        )

        if owner is not None:
            self._apply_wand_charge_buff(owner)

        if wand.cursed and (not self.cursed or not self._has_curse_enchant()):
            self.cursed = True
            self.cursed_known = True

        if old_wand is not None and owner is not None:
            if owner.talents.fold("staff_wand_preserved", False, old_wand):
                if not owner.belongings.backpack.collect(old_wand):
                    displaced_wand = old_wand

        return displaced_wand

    def _apply_wand_charge_buff(self, owner: "Char"):
        if self.imbued_wand is not None:
            self.imbued_wand.recharge_scale = 0.75

    def _has_curse_enchant(self) -> bool:
        from app.engine.entities.weapons.weapon_enchants import CURSES
        return self.enchantment in CURSES

    def get_reach(self) -> int:
        if self.imbued_wand is not None:
            return self.imbued_wand.get_reach()
        return super().get_reach()

    def status(self) -> str:
        if self.imbued_wand is not None:
            return self.imbued_wand.status()
        return super().status()

    def value(self, identified: bool = False) -> int:
        return 0

    def reach_factor(self, owner: Optional["Char"] = None) -> int:
        reach = super().reach_factor(owner)
        if self.imbued_wand is not None and owner is not None:
            subclass = getattr(getattr(owner, 'subclass_info', None), 'subclass', None)
            if subclass == "battlemage" and isinstance(self.imbued_wand, WandOfDisintegration):
                reach += 1
        return reach

    def targeting_pos(self, user: "Player", dst: int) -> int:
        if self.imbued_wand is not None:
            return self.imbued_wand.targeting_pos(user, dst)
        return super().targeting_pos(user, dst)

    def buffed_visibly_upgraded(self) -> int:
        if self.imbued_wand is not None:
            return max(super().buffed_visibly_upgraded(), self.imbued_wand.buffed_lvl())
        return super().buffed_visibly_upgraded()


class MissileWeapon(KindOfWeapon):
    kind: Literal["missile_weapon"] = "missile_weapon"
    tier: int = 1
    throw_behavior: str = "missile"
    stackable: ClassVar[bool] = True
    # SPD MissileWeapon.sticky: hits stick in the enemy (PinCushion).
    sticky: ClassVar[bool] = True
    # SPD TippedDart (Durable Tips): no tipped darts exist in the remake yet.
    tipped: ClassVar[bool] = False
    DESC: ClassVar[str] = "A thrown weapon. Hurl it at an enemy from afar."
    # SPD MissileWeapon.durability / usesToID: a stack wears out one weapon at a time.
    durability: float = Field(default=MISSILE_MAX_DURABILITY, exclude=True)
    uses_to_id: int = Field(default=MISSILE_USES_TO_ID, exclude=True)
    uses_left_to_id: float = Field(default=float(MISSILE_USES_TO_ID), exclude=True)
    available_uses_to_id: float = Field(default=MISSILE_USES_TO_ID / 2, exclude=True)
    _parent: Optional["MissileWeapon"] = PrivateAttr(default=None)

    def buffed_lvl(self) -> int:
        """`MissileWeapon.buffedLvl`: a weapon thrown from a stack reads the stack's level."""
        return self._parent.buffed_lvl() if self._parent is not None else super().buffed_lvl()

    def base_uses(self) -> float:
        return MISSILE_BASE_USES.get(self.name, MISSILE_DEFAULT_BASE_USES)

    def dmg_min(self, lvl: int = 0) -> int:
        return 2 * self.tier + lvl

    def dmg_max(self, lvl: int = 0) -> int:
        return 5 * self.tier + self.tier * lvl

    def str_req(self) -> int:
        """`MissileWeapon.STRReq`: one less than a melee weapon of its tier."""
        lvl = max(0, self.level)
        return 8 + 2 * self.tier - int((math.sqrt(8 * lvl + 1) - 1) / 2) - MISSILE_STR_REQ_DISCOUNT

    def split(self, amount: int) -> Optional["MissileWeapon"]:
        """SPD MissileWeapon.split: the weapon peeled off is whole, and wears down the stack it left."""
        self._parent = None
        clone = super().split(amount)
        if clone is not None:
            clone.durability = MISSILE_MAX_DURABILITY
            clone._parent = self
        return clone

    def merge(self, other: "MissileWeapon") -> "MissileWeapon":
        """SPD MissileWeapon.merge: durabilities add up, a worn-out weapon leaves the stack."""
        super().merge(other)
        self.durability += other.durability - MISSILE_MAX_DURABILITY
        while self.durability <= 0:
            self.quantity -= 1
            self.durability += MISSILE_MAX_DURABILITY
        self.level_known = self.level_known or other.level_known
        self.cursed_known = self.cursed_known or other.cursed_known
        if not self.enchantment and other.enchantment:
            self.enchantment = other.enchantment
        return self

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        """`MissileWeapon.actions`: a thrown weapon is never equipped."""
        return [a for a in super().actions(player) if a not in (Action.EQUIP, Action.UNEQUIP)]

    def default_action(self) -> Optional[str]:
        return Action.THROW

    def value(self, identified: bool = False) -> int:
        price = 5 * self.tier * self.quantity
        if self.cursed_known and self.cursed:
            price /= 2
        if self.level_known and self.level > 0:
            price *= (self.level + 1)
        return max(1, round(price))



class Shuriken(MissileWeapon):
    """SPD Shuriken: tier 2, max 8 + 2/level; the first throw in 20 turns is
    instant (ShurikenInstantTracker)."""
    kind: Literal["shuriken"] = "shuriken"
    name: str = "Shuriken"
    tier: int = 2
    hit_sound: str = "HIT_STAB"
    hit_sound_pitch: float = 1.2
    DESC: ClassVar[str] = "Star-shaped pieces of metal with razor-sharp blades. They are lightweight and easy to use on the move. A single shuriken can be thrown instantly after moving."

    def dmg_max(self, lvl: int = 0) -> int:
        return 4 * self.tier + (2 * lvl if self.tier == 1 else self.tier * lvl)


class ThrowingKnife(MissileWeapon):
    """SPD ThrowingKnife: tier 1, max 6 + 2/level, surprise rolls the top quarter of its range."""
    kind: Literal["throwing_knife"] = "throwing_knife"
    name: str = "Throwing Knife"
    tier: int = 1
    projectile_type: str = "dagger"
    hit_sound: str = "HIT_SLASH"
    hit_sound_pitch: float = 1.2
    surprise_damage_floor: float = THROWING_KNIFE_SURPRISE_FLOOR
    DESC: ClassVar[str] = "These simple metal spikes are weighted to fly true and sting their prey with a flick of the wrist."

    def dmg_max(self, lvl: int = 0) -> int:
        return 6 * self.tier + (2 * lvl if self.tier == 1 else self.tier * lvl)

class ArmorEnchantment(BaseModel):
    type: str = "none"
    level: int = 0


class Armor(EquipableItem):
    kind: Literal["armor"] = "armor"
    type: str = "wearable"
    tier: int = 1
    enchantment: ArmorEnchantment = Field(default_factory=ArmorEnchantment)
    augment: Optional[str] = None
    DESC: ClassVar[str] = "Worn armor that absorbs a portion of incoming damage. Equip it for protection."
    # Hit-to-ID (SPD Armor.USES_TO_ID / usesLeftToID / availableUsesToID)
    uses_to_id: int = Field(default=10, exclude=True)
    uses_left_to_id: float = Field(default=10.0, exclude=True)
    available_uses_to_id: float = Field(default=5.0, exclude=True)
    glyph_hardened: bool = False
    seal: Optional[BrokenSeal] = None

    def buffed_lvl(self) -> int:
        return max(0, degraded_level(self, self.level))

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        base = super().actions(player)
        return base + [Action.DETACH_SEAL] if self.seal is not None else base

    def on_equip(self, player: "Player") -> None:
        """SPD `Armor.activate`: a sealed armor brings the warrior shield along."""
        if self.seal is not None:
            from app.engine.game.buff_types.warrior import affect_warrior_shield
            affect_warrior_shield(player)

    def has_curse_glyph(self) -> bool:
        from app.engine.entities.armors.armor_glyphs import CURSE_GLYPHS
        return self.enchantment.type in CURSE_GLYPHS

    def check_seal(self) -> Optional[BrokenSeal]:
        return self.seal

    def affix_seal(self, seal: BrokenSeal) -> None:
        """SPD `Armor.affixSeal`: a seal's upgrade and glyph move onto the armor."""
        self.seal = seal
        if seal.level > 0:
            self.level += 1
        if seal.has_glyph():
            self.enchantment = ArmorEnchantment(type=seal.glyph)

    def detach_seal(self, hero) -> Optional[BrokenSeal]:
        """SPD `Armor.detachSeal`: the seal takes its upgrade back, and its
        glyph too when Runic Transference lets it carry one."""
        seal = self.seal
        if seal is None:
            return None
        self.seal = None
        if seal.level > 0:
            self.level -= 1
        if seal.can_transfer_glyph(hero):
            self.enchantment = ArmorEnchantment()
        else:
            seal.glyph = "none"
        return seal

    def upgrade(self, hero=None, preserve_glyph: bool = False) -> "Armor":
        """SPD `Armor.upgrade`: upgrading may cost the glyph (10/20/40/80/100%
        from +4, +6 once hardened), or lift a curse glyph one time in three."""
        if self.enchantment.type != "none" and not preserve_glyph:
            if self.glyph_hardened:
                if self.level >= 6 and _random.random() * 10 < 2 ** (self.level - 6):
                    self.glyph_hardened = False
            elif self.has_curse_glyph():
                if _random.randint(0, 2) == 0:
                    self.enchantment = ArmorEnchantment()
            else:
                loss_start = ARMOR_GLYPH_LOSS_START
                if hero is not None:
                    loss_start = hero.talents.fold("armor_glyph_loss_start", loss_start)
                if self.level >= loss_start and _random.random() * 10 < 2 ** (self.level - 4):
                    self.enchantment = ArmorEnchantment()
        self.cursed = False
        if self.seal is not None and self.seal.level == 0:
            self.seal.upgrade()
        self.level += 1
        return self

    def dr_min(self, upgrade_level: int = 0) -> int:
        return upgrade_level

    def dr_max(self, upgrade_level: int = 0) -> int:
        return self.tier * (2 + upgrade_level)

    def value(self, identified: bool = False) -> int:
        return _tiered_value(self.tier, self.level, self.level_known, self.cursed, self.cursed_known)

    def _info_lines(self, player=None) -> List[str]:
        glyph = self.enchantment.type
        if not glyph or glyph == "none":
            return []
        from app.engine.entities.armors.armor_glyphs import GLYPH_DESC, CURSE_GLYPHS
        # Cursed armor glyphs are hidden until fully identified (level_known)
        if (glyph in CURSE_GLYPHS or self.cursed) and not self.level_known:
            return []
        desc = GLYPH_DESC.get(glyph)
        if not desc:
            return []
        label = glyph.replace("_", " ").title()
        return [f"Glyph of {label}: {desc}"]


class ClothArmor(Armor):
    kind: Literal["cloth_armor"] = "cloth_armor"; name: str = "Cloth Armor"; tier: int = 1; strength_requirement: int = 10

class LeatherArmor(Armor):
    kind: Literal["leather_armor"] = "leather_armor"; name: str = "Leather Armor"; tier: int = 2; strength_requirement: int = 12

class MailArmor(Armor):
    kind: Literal["mail_armor"] = "mail_armor"; name: str = "Mail Armor"; tier: int = 3; strength_requirement: int = 14

class ScaleArmor(Armor):
    kind: Literal["scale_armor"] = "scale_armor"; name: str = "Scale Armor"; tier: int = 4; strength_requirement: int = 16

class PlateArmor(Armor):
    kind: Literal["plate_armor"] = "plate_armor"; name: str = "Plate Armor"; tier: int = 5; strength_requirement: int = 18


class KindofMisc(EquipableItem):
    pass


class Ring(KindofMisc):
    kind: Literal["ring"] = "ring"
    type: str = "ring"
    # Identifies which RingBuff subclass this ring grants (e.g. "accuracy",
    # "haste"). Used by ring_bonus() to find matching rings across both slots.
    buff_class: Optional[str] = None
    # Per-run gem appearance (SPD ItemStatusHandler): assigned by serialization
    # layer. Unidentified rings display as "Ring of {gem}".
    gem: str = "garnet"
    # SPD: rings ID via hero XP while equipped. Starts at 1.0; decremented by
    # levelPercent per hero level gained. At <=0 the ring auto-identifies.
    levels_to_id: float = 1.0
    DESC: ClassVar[str] = "A magical ring that grants a passive bonus while worn."

    def upgrade(self, hero=None) -> "Ring":
        self.level += 1
        if _random.randint(0, 2) == 0:
            self.cursed = False
        return self

    def value(self, identified: bool = False) -> int:
        return _charm_value(self.level, self.level_known, self.cursed, self.cursed_known)


class Artifact(KindofMisc):
    kind: Literal["artifact"] = "artifact"
    type: str = "artifact"
    charge: int = 0
    charge_cap: int = 100
    partial_charge: float = Field(default=0.0, exclude=True)
    DESC: ClassVar[str] = "A unique artifact with a special power that grows as you use it."

    def recharge(self, hero, amount: float, game=None) -> None:
        """SPD `Artifact.charge(Hero, float)`: `amount` turns of charging;
        an artifact with no charge to speak of ignores it."""

    def _recharge_blocked(self, hero) -> bool:
        return self.cursed or hero.has_buff("magic_immune")

    def _charge_up(self, amount: float) -> None:
        """The shared body of `charge(Hero, float)`: fractional charge turns
        into whole charges until the artifact is full."""
        if self.charge >= self.charge_cap:
            return
        self.partial_charge += amount
        while self.partial_charge >= 1.0:
            self.partial_charge -= 1.0
            self.charge += 1
        if self.charge >= self.charge_cap:
            self.partial_charge = 0.0
            self.charge = self.charge_cap
