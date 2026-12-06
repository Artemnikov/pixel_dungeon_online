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
    "view_distance",
    "movement_speed",
    "weapon_id_speed",
    "armor_id_speed",
    "wand_id_speed",
    "unequipped_recharge",
    "on_food_eaten",
    "on_potion_used",
    "on_kill",
    "on_death_mark_kill",
    "on_step",
    "eating_time",
    "on_rest",
    "charge_use",
    "on_attack_proc",
    "before_weapon_proc",
    "on_item_thrown",
    "on_item_equipped",
    "seal_max_shield",
    "seal_glyph_transfer",
    "armor_glyph_loss_start",
    "on_shield_broken",
    "on_scroll_used",
    "wand_buffed_lvl",
    "before_wand_zap",
    "wand_self_target",
    "on_wand_used",
    "on_wand_proc",
    "staff_proc",
    "staff_wand_preserved",
    "on_level_gained",
    "ally_interact_range",
    "ring_id_speed",
    "on_item_collected",
    "on_artifact_used",
    "search_distance",
    "search_circular",
    "mob_notice_chance",
    "on_floor_entered",
    "on_hero_act",
    "on_cell_occupied",
    "on_high_grass_trampled",
    "on_plant_triggered",
    "mind_vision_range",
    "missile_id_speed",
    "missile_instant_id",
    "wand_instant_id",
    "missile_uses",
    "tipped_dart_uses",
    "missile_adjacent_accuracy",
    "missile_projecting",
    "on_missile_hit",
    "on_bow_cast",
    "on_missile_landed",
    "dew_shield_fraction",
    "snipers_mark_level_bonus",
    "weapon_buffed_lvl",
    "hero_accuracy",
    "hero_damage_roll",
    "on_attack_started",
    "before_ability_used",
    "after_ability_used",
    "on_ability_kill",
    "equip_time",
    "spell_list",
    "on_spell_cast",
    "on_scroll_item_used",
    "on_runestone_item_used",
    "wand_charge_multiplier",
    "illuminated_hit_bonus",
    "equip_refused",
    "allied_hit_factor",
    "hit_taken_reduction",
    "on_artifact_proc",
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

    def view_distance(self, hero: Any, pts: int, value: int) -> int:
        """Fold: the hero's view distance, given the running value."""
        return value

    def movement_speed(self, hero: Any, pts: int, mult: float) -> float:
        """Fold: the hero's movement speed multiplier."""
        return mult

    def weapon_id_speed(self, hero: Any, pts: int, mult: float) -> float:
        """Fold: how many uses a hit counts toward identifying the weapon."""
        return mult

    def armor_id_speed(self, hero: Any, pts: int, mult: float) -> float:
        """Fold: how many uses a hit counts toward identifying the armor."""
        return mult

    def wand_id_speed(self, hero: Any, pts: int, mult: float) -> float:
        """Fold: how many uses a zap counts toward identifying the wand."""
        return mult

    def unequipped_recharge(self, hero: Any, pts: int, factor: float, artifact: Any) -> float:
        """Fold: how fast a carried, unequipped artifact charges (from 0)."""
        return factor

    def on_food_eaten(self, hero: Any, pts: int, game: Any, food_item: Any) -> None:
        """Fire: the hero ate `food_item` (SPD Talent.onFoodEaten)."""

    def ring_id_speed(self, hero: Any, pts: int, mult: float) -> float:
        """Fold: how many levels' worth of experience a level counts toward identifying a worn ring."""
        return mult

    def on_item_collected(self, hero: Any, pts: int, item: Any) -> None:
        """Fire: the hero picked `item` up (SPD Talent.onItemCollected)."""

    def on_floor_entered(self, hero: Any, pts: int, game: Any, floor_id: int) -> None:
        """Fire: the hero arrived on `floor_id` (SPD GameScene.create)."""

    def on_hero_act(self, hero: Any, pts: int, game: Any) -> None:
        """Fire: the hero finished a turn's action (SPD Hero.act)."""

    def on_cell_occupied(self, hero: Any, pts: int, game: Any, floor: Any) -> None:
        """Fire: the hero stepped onto a cell, before it is pressed (SPD Level.occupyCell)."""

    def on_high_grass_trampled(self, hero: Any, pts: int, floor: Any, pos: Any) -> None:
        """Fire: `hero` trampled high grass at `pos` (SPD HighGrass.trample)."""

    def on_plant_triggered(self, hero: Any, pts: int, floor: Any, pos: Any) -> None:
        """Fire: a plant at `pos`, within `hero`'s sight, was triggered (SPD Plant.trigger)."""

    def mind_vision_range(self, hero: Any, pts: int, value: int) -> int:
        """Fold: how far the hero senses mobs through walls (SPD Level.updateFieldOfView)."""
        return value

    def missile_id_speed(self, hero: Any, pts: int, mult: float) -> float:
        """Fold: how many uses a hit counts toward identifying a thrown weapon (SPD Talent.itemIDSpeedFactor)."""
        return mult

    def wand_instant_id(self, hero: Any, pts: int, value: bool) -> bool:
        """Fold: whether a zap identifies the wand at once (SPD Wand.wandUsed)."""
        return value

    def missile_instant_id(self, hero: Any, pts: int, value: bool) -> bool:
        """Fold: whether a thrown weapon's hit identifies it at once (SPD MissileWeapon.proc)."""
        return value

    def missile_uses(self, hero: Any, pts: int, usages: float) -> float:
        """Fold: how many uses a thrown weapon lasts (SPD MissileWeapon.durabilityPerUse)."""
        return usages

    def tipped_dart_uses(self, hero: Any, pts: int, per_use: float) -> float:
        """Fold: the durability a tipped dart loses per use (SPD TippedDart.durabilityPerUse)."""
        return per_use

    def missile_adjacent_accuracy(self, hero: Any, pts: int, factor: float) -> float:
        """Fold: a thrown weapon's accuracy factor against an adjacent foe (SPD MissileWeapon.adjacentAccFactor)."""
        return factor

    def missile_projecting(self, hero: Any, pts: int, bonus: int) -> int:
        """Fold: extra Projecting range for a thrown weapon (SPD MissileWeapon.throwPos)."""
        return bonus

    def on_missile_hit(self, hero: Any, pts: int, damage: int, game: Any, item: Any, defender: Any, ctx: Any) -> int:
        """Fold: the damage of a thrown weapon of the hero about to hit `defender` (SPD MissileWeapon.proc)."""
        return damage

    def on_bow_cast(self, hero: Any, pts: int, game: Any, cell: Any, target: Any) -> None:
        """Fire: the hero shoots the Spirit Bow at `cell`, where `target` may stand (SPD SpiritArrow.cast)."""

    def on_missile_landed(self, hero: Any, pts: int, game: Any, cell: Any) -> None:
        """Fire: a thrown weapon landed on an empty `cell` (SPD MissileWeapon.onThrow)."""

    def dew_shield_fraction(self, hero: Any, pts: int, value: float) -> float:
        """Fold: the share of the hero's health Dewdrops can shield (SPD Dewdrop.consumeDew)."""
        return value

    def snipers_mark_level_bonus(self, hero: Any, pts: int, bonus: int, weapon: Any) -> int:
        """Fold: the weapon levels a Sniper's Mark carries (SPD Hero.attackProc)."""
        return bonus

    def on_artifact_used(self, hero: Any, pts: int, game: Any) -> None:
        """Fire: an artifact's active ability was used (SPD Talent.onArtifactUsed)."""

    def search_distance(self, hero: Any, pts: int, distance: int) -> int:
        """Fold: how far the hero's search reaches (SPD Hero.search)."""
        return distance

    def search_circular(self, hero: Any, pts: int, circular: bool) -> bool:
        """Fold: whether the hero's search is circular rather than square (SPD Hero.search)."""
        return circular

    def mob_notice_chance(self, hero: Any, pts: int, chance: float, distance: int) -> float:
        """Fold: the chance a sleeping mob `distance` away notices the hero (SPD Mob.Sleeping.act)."""
        return chance

    def on_potion_used(self, hero: Any, pts: int, game: Any, potion_item: Any, cell: Any, factor: float) -> None:
        """Fire: the hero drank (or threw, shattering at `cell`) `potion_item`; `factor` is its
        talent factor (SPD Talent.onPotionUsed)."""

    def on_kill(self, hero: Any, pts: int, game: Any, target: Any, floor_id: int) -> None:
        """Fire: the hero killed `target` on `floor_id`."""

    def on_death_mark_kill(self, hero: Any, pts: int, game: Any, mob: Any, floor: Any, floor_id: int) -> None:
        """Fire: the hero killed a Death-Marked `mob` (SPD DeathMark.processFearTheReaper)."""

    def on_step(self, hero: Any, pts: int, game: Any, floor_id: int) -> None:
        """Fire: the hero finished a step on `floor_id`."""

    def eating_time(self, hero: Any, pts: int, value: float, food_item: Any) -> float:
        """Fold: SPD Food.eatingTime, in turns."""
        return value

    def on_rest(self, hero: Any, pts: int, game: Any) -> None:
        """Fire: the hero rested or waited (SPD Hero.rest)."""

    def charge_use(self, hero: Any, pts: int, value: float) -> float:
        """Fold: the armor charge an ability costs (SPD ArmorAbility.chargeUse)."""
        return value

    def on_attack_proc(self, hero: Any, pts: int, dmg: int, enemy: Any, surprise: bool = False,
                       missile: bool = False, spirit_arrow: bool = False) -> int:
        """Fold: the damage of a hero attack after armor (SPD Talent.onAttackProc); `surprise` says the foe
        was surprised, `missile` that the attack used a missile weapon, `spirit_arrow` that it was the
        Spirit Bow's."""
        return dmg

    def before_weapon_proc(self, hero: Any, pts: int, dmg: int, enemy: Any, ctx: Any) -> int:
        """Fold: the damage of a hero attack just before its weapon's enchantment procs (SPD Talent.onAttackProc
        runs ahead of `wep.proc`), given the proc context."""
        return dmg

    def weapon_buffed_lvl(self, hero: Any, pts: int, lvl: int, weapon: Any, other: Any) -> int:
        """Fold: the level a wielded melee `weapon` counts as, given the `other` one held (SPD MeleeWeapon.buffedLvl)."""
        return lvl

    def hero_accuracy(self, hero: Any, pts: int, acc: int, ranged: bool) -> int:
        """Fold: the hero's accuracy for a regular attack (SPD Hero.attackSkill)."""
        return acc

    def hero_damage_roll(self, hero: Any, pts: int, dmg: int) -> int:
        """Fold: the damage of a hero's melee roll once her buffs have added to it (SPD Hero.damageRoll)."""
        return dmg

    def on_attack_started(self, hero: Any, pts: int, game: Any, target: Any) -> None:
        """Fire: the hero swings at `target` with a regular attack (SPD Hero.actAttack)."""

    def before_ability_used(self, hero: Any, pts: int, game: Any, weapon: Any) -> None:
        """Fire: a weapon ability of `weapon` is paid for (SPD MeleeWeapon.beforeAbilityUsed)."""

    def after_ability_used(self, hero: Any, pts: int, game: Any, weapon: Any) -> None:
        """Fire: a weapon ability of `weapon` finished (SPD MeleeWeapon.afterAbilityUsed)."""

    def on_ability_kill(self, hero: Any, pts: int, game: Any, killed: Any) -> None:
        """Fire: a weapon ability killed `killed` (SPD MeleeWeapon.onAbilityKill)."""

    def equip_time(self, hero: Any, pts: int, value: float, item: Any) -> float:
        """Fold: the turns equipping the weapon `item` takes (SPD KindOfWeapon.timeToEquip)."""
        return value

    def spell_list(self, hero: Any, pts: int, spells: Any, tier: int) -> Any:
        """Fold: the ids of the Holy Tome spells of `tier` the hero knows (SPD ClericSpell.getSpellList)."""
        return spells

    def on_spell_cast(self, hero: Any, pts: int, game: Any, spell: Any) -> None:
        """Fire: the cleric cast `spell`, before the tome spends its charge (SPD ClericSpell.onSpellCast)."""

    def on_scroll_item_used(self, hero: Any, pts: int, game: Any, scroll: Any) -> None:
        """Fire: the hero used up a scroll `scroll` (SPD Talent.onScrollUsed's `cls`)."""

    def on_runestone_item_used(self, hero: Any, pts: int, game: Any, stone: Any) -> None:
        """Fire: the hero used up a runestone `stone` (SPD Talent.onRunestoneUsed)."""

    def wand_charge_multiplier(self, hero: Any, pts: int, mult: float) -> float:
        """Fold: how fast wands recharge (SPD RingOfEnergy.wandChargeMultiplier)."""
        return mult

    def illuminated_hit_bonus(self, hero: Any, pts: int, dmg: int) -> int:
        """Fold: the damage of a hero's attack on an Illuminated foe (SPD Char.attack)."""
        return dmg

    def equip_refused(self, hero: Any, pts: int, refused: bool, game: Any, item: Any) -> bool:
        """Fold: whether the hero is stopped from equipping `item` (SPD EquipableItem.doEquip)."""
        return refused

    def allied_hit_factor(self, hero: Any, pts: int, factor: float) -> float:
        """Fold: the accuracy or evasion multiplier an ally of the hero (or the hero) gets (SPD Char.hit)."""
        return factor

    def hit_taken_reduction(self, hero: Any, pts: int, damage: int, game: Any, attacker: Any) -> int:
        """Fold: the damage of a hit on the hero after her talents reduce it (SPD Char.defenseProc)."""
        return damage

    def on_artifact_proc(self, hero: Any, pts: int, game: Any, target: Any) -> None:
        """Fire: an artifact's effect reached `target` (SPD Artifact.artifactProc)."""

    def on_item_thrown(self, hero: Any, pts: int, game: Any, item: Any, target: Any) -> None:
        """Fire: the hero threw `item`, which landed on `target` (SPD Item.cast)."""

    def on_item_equipped(self, hero: Any, pts: int, item: Any) -> None:
        """Fire: the hero equipped `item` (SPD Talent.onItemEquipped)."""

    def on_shield_broken(self, hero: Any, pts: int) -> None:
        """Fire: damage used up one of the hero's shields (SPD ShieldBuff.processDamage)."""

    def seal_max_shield(self, hero: Any, pts: int, value: int) -> int:
        """Fold: the Broken Seal's shield (SPD WarriorShield.maxShield)."""
        return value

    def seal_glyph_transfer(self, hero: Any, pts: int, value: bool, glyph: str) -> bool:
        """Fold: whether the Broken Seal can carry `glyph` (SPD BrokenSeal.canTransferGlyph)."""
        return value

    def armor_glyph_loss_start(self, hero: Any, pts: int, value: int) -> int:
        """Fold: the armor level an upgrade starts risking its glyph at (SPD Armor.upgrade)."""
        return value

    def on_scroll_used(self, hero: Any, pts: int, game: Any, factor: float) -> None:
        """Fire: the hero used a scroll or spell (SPD Talent.onScrollUsed)."""

    def wand_buffed_lvl(self, hero: Any, pts: int, lvl: int, wand: Any) -> int:
        """Fold: the level the hero's `wand` zaps at (SPD Wand.buffedLvl)."""
        return lvl

    def before_wand_zap(self, hero: Any, pts: int, game: Any, wand: Any, in_staff: bool) -> None:
        """Fire: the hero is about to zap `wand` (SPD Wand.zapper, after tryToZap)."""

    def wand_self_target(self, hero: Any, pts: int, handled: bool, game: Any, wand: Any) -> bool:
        """Fold: the hero aimed `wand` at their own cell (SPD Wand.zapper)."""
        return handled

    def on_wand_used(self, hero: Any, pts: int, game: Any, wand: Any, in_staff: bool) -> None:
        """Fire: a zap of `wand` resolved, before its charge is spent (SPD Wand.wandUsed)."""

    def on_wand_proc(self, hero: Any, pts: int, game: Any, target: Any, wand_level: int, charges_used: int) -> None:
        """Fire: a wand zap reached `target` (SPD Wand.wandProc)."""

    def staff_proc(self, hero: Any, pts: int, damage: int, enemy: Any, game: Any) -> int:
        """Fold: the damage of a hero's melee hit with the Mage's Staff (SPD MagesStaff.proc)."""
        return damage

    def staff_wand_preserved(self, hero: Any, pts: int, preserved: bool, old_wand: Any) -> bool:
        """Fold: whether the wand a staff is imbued over is kept (SPD MagesStaff.imbueWand)."""
        return preserved

    def on_level_gained(self, hero: Any, pts: int) -> None:
        """Fire: the hero used up a level's experience (SPD Hero.earnExp)."""

    def ally_interact_range(self, hero: Any, pts: int, value: int) -> int:
        """Fold: how far an ally can be interacted with (SPD Char.canInteract)."""
        return value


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
