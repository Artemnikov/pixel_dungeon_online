import math
import random
import time
from typing import Callable, Optional, TYPE_CHECKING

from app.engine.entities.buffs import buff_hooks, fold_buffs
from app.engine.entities.items.darts import Dart
from app.engine.entities.items.equip import MeleeWeapon, MissileWeapon, SpiritBow, Staff
from app.engine.entities.talent_enum import Subclass
from app.engine.entities.weapons.weapon_enchants import CURSES, ProcContext, generic_proc_chance_multiplier
from app.engine.game.ascension import asc_mod
from app.engine.game.buff_types.cleric_trinity import body_form_armor_proc, body_form_melee_proc
from app.engine.game.constants import (
    FURY_MULT_PRIORITY, MISSILE_ADJACENT_ACCURACY, MISSILE_DISTANT_ACCURACY, STAFF_MELEE_WAND_CHARGE,
)

if TYPE_CHECKING:
    from app.engine.entities.base import Entity, Position


def apply_attack_buff_procs(attacker: "Entity", defender: "Entity", damage: int, is_ranged: bool = False, add_event: Optional[Callable] = None, **kwargs) -> None:
    if damage <= 0:
        return
    for _p, _s, bt, buff in tuple(buff_hooks(attacker, "attack_proc")):
        bt.attack_proc(attacker, buff, defender, damage, is_ranged=is_ranged, add_event=add_event, **kwargs)


def _apply_earthroot_armor(defender, amount: int, depth: int) -> int:
    """Absorbs flat damage from an `earthroot_armor` reservoir.

    A plant-earthroot buff (stamped with the plant tile in source_id) matches
    SPD Earthroot.Armor.absorb (Earthroot.java:93-101):
    - Detaches if the defender is no longer at the source position.
    - Blocks `min(damage, (scalingDepth+5)//2)` per hit and detaches once the
      reservoir is spent, even when it held less than that block.
    The Entanglement armour glyph's armor carries no source_id and drains its
    reservoir 1:1 per hit regardless of position.
    Returns the leftover damage."""
    from app.engine.entities.buffs import break_stationary_plant_buffs, get_buff, remove_buff

    if amount <= 0:
        return amount
    break_stationary_plant_buffs(defender)
    armor = get_buff(getattr(defender, "buffs", []), "earthroot_armor")
    if armor is None:
        return amount
    if armor.source_id:
        blocked = min(max(1, (depth + 5) // 2), amount)
    else:
        blocked = min(armor.level, amount)
    armor.level -= blocked
    if armor.level <= 0:
        remove_buff(getattr(defender, "buffs", []), "earthroot_armor")
    return amount - blocked


# Remake states where SPD's Mob.enemySeen would be false: the mob has not
# noticed its enemy yet, so any player attack on it counts as a sneak attack.
_UNAWARE_AI_STATES = ("idle", "sleeping", "wandering", "passive")

# Post-DR/accuracy multipliers, named so balance tuning doesn't require
# hunting through resolve_*_attack for a bare literal.
FURY_DAMAGE_MULTIPLIER = 1.5
VULNERABLE_DAMAGE_MULTIPLIER = 1.33
HEX_ACCURACY_MULTIPLIER = 0.75
DAZE_ACCURACY_MULTIPLIER = 0.5
HEX_DEFENSE_MULTIPLIER = 0.75
WEAKNESS_DAMAGE_MULTIPLIER = 0.67
BLESS_DAMAGE_MULTIPLIER = 1.2


def _can_surprise_attack(attacker: "Entity", weapon=None) -> bool:
    """SPD Hero.canSurpriseAttack: no sneak-attack bonus with a weapon whose
    STR requirement isn't met, or with a Flail. Mobs/allies are unrestricted."""
    if not hasattr(attacker, "belongings"):
        return True
    if weapon is None:
        if attacker.fighting_unarmed():
            return True
        weapon = attacker.belongings.attacking_weapon()
    if weapon is None:
        return True
    if getattr(weapon, "name", "") == "Flail":
        return False
    get_str = getattr(attacker, "get_effective_strength", None)
    if get_str is not None and getattr(weapon, "strength_requirement", 0) > get_str():
        return False
    return True


def _is_surprise_attack(attacker: "Entity", defender: "Entity", is_in_los, weapon=None) -> bool:
    """SPD Mob.surprisedBy(enemy, attacking=true): only mobs get surprised, and
    only by players. True when the attacker is invisible, the mob never noticed
    an enemy (enemySeen=false -> unaware ai_state here or enemy_seen=False),
    the attacker is outside the mob's FOV, or during the real-time surprise window."""
    if getattr(defender, "ai_state", None) is None:
        return False
    if not defender.surprisable:
        return False
    if not hasattr(attacker, "belongings"):
        return False
    if not _can_surprise_attack(attacker, weapon):
        return False
    if getattr(attacker, "invisible", 0) > 0:
        return True
    if defender.ai_state in _UNAWARE_AI_STATES:
        return True
    # SPD Piranha.surprisedBy: only sleeping, invisible or out of its FOV counts, not a stale enemySeen.
    if getattr(defender, "water_bound", False):
        return is_in_los is not None and not is_in_los(defender.pos, attacker.pos)
    # SPD Mob.surprisedBy (!enemySeen): mob lost sight of the player on its turn
    if not getattr(defender, "enemy_seen", {}).get(attacker.id, True):
        return True
    # The player recently broke LOS on this mob and reappeared in its FOV:
    # strikes land as surprise attacks while the window is open (SPD's stale
    # enemySeen, explicit for the real-time loop).
    if getattr(defender, "surprise_windows", {}).get(attacker.id, 0.0) > time.time():
        return True
    return is_in_los is not None and not is_in_los(defender.pos, attacker.pos)


def _alert_defender(defender: "Entity") -> None:
    """SPD Mob.damage(): a sleeping mob that takes a hit wakes to WANDERING —
    it starts searching but doesn't auto-locate an attacker it can't see."""
    if getattr(defender, "ai_state", None) in ("idle", "sleeping"):
        defender.ai_state = "wandering"
    defender.remove_buff("magical_sleep")


def _dispel_stealth(attacker: "Entity") -> None:
    """`Invisibility.dispel`: attacking ends every form of invisibility."""
    from app.engine.game.buff_types.rogue import dispel_invisibility
    dispel_invisibility(attacker)
    if getattr(attacker, "invisible", 0) > 0:
        attacker.invisible = 0


def _wielded_melee_weapon(attacker: "Entity"):
    """The melee weapon whose `damageRoll` the hero's swing uses (None when unarmed)."""
    belongings = getattr(attacker, "belongings", None)
    if belongings is None or attacker.has_buff("unarmed_ability_tracker"):
        return None
    weapon = belongings.attacking_weapon()
    return weapon if isinstance(weapon, MeleeWeapon) else None


def weapon_accuracy_factor(attacker: "Entity") -> float:
    """`Weapon.accuracyFactor`: the wielded weapon's ACC, cut 1.5x per point of
    strength shortfall (and to a fifth under a Wayward curse's effect); none unarmed."""
    if attacker.fighting_unarmed():
        return 1.0
    weapon = attacker.belongings.attacking_weapon()
    acc = getattr(weapon, "acc_factor", 1.0)
    if attacker.has_buff("wayward_buff") and getattr(weapon, "enchantment", None) == "wayward":
        acc /= 5
    encumbrance = getattr(weapon, "strength_requirement", 0) - attacker.get_effective_strength()
    return acc / 1.5 ** encumbrance if encumbrance > 0 else acc


def _roll_damage(attacker: "Entity", result: dict, defender: Optional["Entity"] = None, item=None) -> int:
    """Roll base damage, applying surprise damage floor if applicable. `item`
    is a thrown weapon or bow rolling its own range instead of the wielded one."""
    if item is not None:
        from app.engine.game.missile_weapons import item_damage_range
        dmg_min, dmg_max = item_damage_range(attacker, item)
    else:
        dmg_min = attacker.get_damage_min()
        dmg_max = attacker.get_damage_max()

    if result.get("surprise"):
        floor = item.surprise_damage_floor if item is not None else attacker.get_surprise_damage_floor()
        if floor > 0:
            diff = dmg_max - dmg_min
            dmg_min = dmg_min + int(diff * floor)

    from app.engine.game.buff_types.weapon_abilities import augment_damage
    weapon = item if item is not None else _wielded_melee_weapon(attacker)

    armed_bonus = 0
    if hasattr(attacker, "belongings") and (item is None or isinstance(item, SpiritBow)) and not attacker.fighting_unarmed():
        from app.engine.entities.rings.ring_mechanics import armed_damage_bonus
        armed_bonus = armed_damage_bonus(attacker)

    def reroll() -> int:
        roll = attacker.adjust_damage_roll(augment_damage(weapon, random.randint(dmg_min, dmg_max)))
        return max(0, roll + armed_bonus)

    dmg_roll = reroll()
    for _p, _s, bt, buff in tuple(buff_hooks(attacker, "attack_damage_roll")):
        dmg_roll = bt.attack_damage_roll(attacker, buff, dmg_roll, reroll)

    return dmg_roll


def _knocked_out(attacker: "Entity", defender: "Entity", ko_hooks) -> bool:
    """`Char.attack`: after the blow, a buff such as Preparation may finish a
    foe off (`prep.canKO`), whatever the foe's remaining HP."""
    if not defender.is_alive or defender.faction == attacker.faction:
        return False
    return any(bt.attack_ko(attacker, buff, defender) for _p, _s, bt, buff in ko_hooks)


def _apply_talent_multipliers(effective: int, attacker: "Entity", defender: "Entity", result: dict, is_ranged: bool = False) -> int:
    """Apply talent-based post-DR damage modifiers."""
    return attacker.talents.fold("on_attack_proc", effective, defender, result.get("surprise", False), is_ranged,
                                 result.get("spirit_arrow", False))


def _mob_defense_procs(defender: "Entity", attacker: "Entity", damage: int, game) -> None:
    """SPD `Mob.defenseProc`: the buffs a mob carries react to an attack (heroes
    run theirs in `Player.defense_proc`)."""
    if hasattr(defender, "subclass_info"):
        return
    for _p, _s, bt, buff in tuple(buff_hooks(defender, "mob_defense_proc")):
        bt.mob_defense_proc(defender, buff, game, attacker, damage)


def _aura_of_protection(defender: "Entity", dmg: int, game) -> int:
    """`dmg *= 0.9f - 0.1f * pointsInTalent(AURA_OF_PROTECTION)` for a char the Aura of Protection covers."""
    if game is None:
        return dmg
    from app.engine.game.cleric_spells_t3 import aura_of_protection_reduce
    return aura_of_protection_reduce(game, defender, dmg)


def attack_multipliers(attacker: "Entity", defender: "Entity", dmg: int, game) -> int:
    """SPD `Char.attack`: the multipliers between the damage roll and
    `enemy.defenseProc`, in its order (Berserk, Fury, PowerOfMany, the
    attacker's Endure bonus, the defender's Endure reduction, Aura of
    Protection)."""
    fury_pending = attacker.has_fury
    for priority, _s, bt, buff in tuple(buff_hooks(attacker, "attack_mult")):
        if fury_pending and priority >= FURY_MULT_PRIORITY:
            dmg = int(dmg * FURY_DAMAGE_MULTIPLIER)
            fury_pending = False
        dmg = bt.attack_mult(attacker, buff, dmg, defender)
    if fury_pending:
        dmg = int(dmg * FURY_DAMAGE_MULTIPLIER)
    for _p, _s, bt, buff in tuple(buff_hooks(defender, "attack_taken")):
        dmg = bt.attack_taken(defender, buff, dmg)
    return _aura_of_protection(defender, dmg, game)


def defense_proc_stage(defender: "Entity", attacker: "Entity", dmg: int, floor_mobs: dict, tile_x: int, tile_y: int,
                       floor=None, add_event=None, game=None) -> int:
    """SPD `enemy.defenseProc(attacker, damage)`: runs on the damage before armor
    (Hero: Berserker rage, armor glyphs, Earthroot, Shield of Light). Returns
    the damage left; 0 when a proc negated the hit."""
    _mob_defense_procs(defender, attacker, dmg, game)
    if hasattr(defender, "defense_proc") and dmg > 0:
        dmg = defender.defense_proc(dmg, attacker, floor_mobs, tile_x, tile_y, floor=floor, game=game)
        if dmg <= 0:
            return 0

    armor = getattr(getattr(defender, "belongings", None), "armor", None)
    ward = _holy_ward_active(defender)
    if armor is not None:
        g = armor.enchantment
        suppressed = ward and not _glyph_survives_ward(defender, g.type if g is not None else None)
        if g is not None and g.type not in ("none", None) and not suppressed:
            from app.engine.entities.armors.armor_glyphs import apply_glyph_proc
            dmg = apply_glyph_proc(
                g.type, defender, attacker, armor,
                dmg, floor_mobs, tile_x, tile_y, floor,
                add_event=add_event, game=game,
            )
            if dmg <= 0:
                return 0

        if hasattr(defender, "subclass_info") and not armor.level_known and dmg > 0:
            base_use = defender.talents.fold("armor_id_speed", 1.0)
            uses = min(armor.available_uses_to_id, float(base_use))
            armor.available_uses_to_id -= uses
            armor.uses_left_to_id -= uses
            if armor.uses_left_to_id <= 0:
                from app.engine.game.shard_of_oblivion import identify_or_ready
                identify_or_ready(defender, armor, _notifier(add_event, defender))

    if hasattr(defender, "belongings"):
        dmg = body_form_armor_proc(defender, attacker, dmg, floor_mobs, tile_x, tile_y, floor, add_event, game)
        if dmg <= 0:
            return 0
        if ward and (armor is None or not defender.has_buff("magic_immune")):
            dmg -= _holy_ward_block(defender, game)
        from app.engine.game.rock_armor import absorb_rock_armor
        dmg = absorb_rock_armor(defender, dmg)

    floor_depth = getattr(floor, "floor_id", 1)
    dmg = _apply_earthroot_armor(
        defender, max(0, dmg),
        game.scaling_depth(floor_depth) if game is not None else floor_depth,
    )

    if not hasattr(defender, "belongings"):
        for _p, _s, bt, buff in tuple(buff_hooks(defender, "defense_proc")):
            dmg = bt.defense_proc(defender, buff, dmg, attacker)
        if game is not None and getattr(defender, "mob_type", None) != "prismatic_image":
            from app.engine.game.cleric_spells_t3 import aura_glyph_proc, aura_holy_ward_block
            dmg = aura_glyph_proc(game, defender, attacker, dmg, floor_mobs, floor, add_event)
            dmg = max(0, dmg - aura_holy_ward_block(game, defender))
    return dmg


def allied_hit_factor(char: "Entity", game) -> float:
    """`Char.hit`: a metamorphosed Bless makes the hero and her allies hit and dodge better."""
    hero = char if hasattr(char, "belongings") else None
    if hero is None and game is not None:
        hero = game.players.get(getattr(char, "owner_id", None))
    if hero is None or char.faction != hero.faction:
        return 1.0
    return hero.talents.fold("allied_hit_factor", 1.0)


def _notifier(add_event: Optional[Callable], hero: "Entity") -> Optional[Callable[[str], None]]:
    """A GLog.p for `hero`, or None when there is nowhere to send it."""
    if add_event is None:
        return None
    return lambda text: add_event("MESSAGE", {"text": text, "color": "positive"}, player_id=hero.id)


def _holy_ward_active(defender: "Entity") -> bool:
    return hasattr(defender, "belongings") and defender.has_buff("holy_ward")


def _glyph_survives_ward(defender: "Entity", glyph: Optional[str]) -> bool:
    """`Armor.proc` under Holy Ward: the glyph only procs for a Paladin or when it is a curse; Magic Immune
    already stops every glyph."""
    from app.engine.entities.armors.armor_glyphs import CURSE_GLYPHS
    from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
    return get_cleric_subclass_strategy(defender).paladin or glyph in CURSE_GLYPHS


def _holy_ward_block(defender: "Entity", game=None) -> int:
    """`damage -= round(blocking * Glyph.genericProcChanceMultiplier(defender))`."""
    from app.engine.entities.armors.armor_glyphs import glyph_proc_chance_multiplier
    from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
    base = get_cleric_subclass_strategy(defender).holy_ward_block
    return math.floor(base * glyph_proc_chance_multiplier(defender, game) + 0.5)


def _parry(defender: "Entity") -> Optional[str]:
    for _p, _s, bt, buff in tuple(buff_hooks(defender, "parry")):
        verb = bt.parry(defender, buff)
        if verb is not None:
            return verb
    return None


def _sure_hit(attacker: "Entity") -> bool:
    return any(bt.sure_hit(attacker, buff) for _p, _s, bt, buff in buff_hooks(attacker, "sure_hit"))


def _apply_post_dr_multipliers(raw_damage: int, attacker: "Entity", defender: "Entity", result: dict, is_ranged: bool = False) -> int:
    """The damage after armor: crit bonus, Vulnerable (`Char.attack`), then the
    attacker's `attackProc` talents and the rest."""
    effective = raw_damage

    if result.get("surprise") and attacker.crit_damage_bonus > 0:
        effective = int(effective * (1 + attacker.crit_damage_bonus))

    effective = fold_buffs(defender, "post_armor_mult", effective)

    effective = _apply_talent_multipliers(effective, attacker, defender, result, is_ranged)

    # Rogue Death Mark: marked foes take 25% more damage.
    effective = fold_buffs(defender, "damage_taken_mult", effective)
    return fold_buffs(attacker, "damage_dealt_mult", effective)


def deal_attack_damage(defender: "Entity", damage: int, attacker: Optional["Entity"] = None,
                       ctx=None, result: Optional[dict] = None, char_attack: bool = True) -> int:
    """`Char.damage` for a Char's attack, whose pre-armor buff reductions
    `Char.attack` already ran (`char_attack=False` for damage dealt outside `Char.attack`, which they did not
    reach). A Grim proc's tracker (`defender.grim_max_chance`) and a Kinetic
    proc's (`ctx.kinetic_used`) are settled here, once the true damage is known."""
    defender._hit_by_attack = char_attack
    defender._damage_source = attacker
    hp_before = defender.hp
    try:
        dealt = defender.take_damage(max(0, damage))
    finally:
        defender._hit_by_attack = False
        defender._damage_source = None
    max_chance, defender.grim_max_chance = defender.grim_max_chance, 0.0
    if max_chance > 0 and defender.hp > 0:
        dealt += _grim_execution(defender, max_chance, result)
    if ctx is not None and ctx.kinetic_used is not None and attacker is not None:
        _conserve_overkill(attacker, defender, dealt, hp_before, ctx.kinetic_used)
    return dealt


def _grim_execution(defender: "Entity", max_chance: float, result: Optional[dict]) -> int:
    """`Char.damage` with a `GrimTracker`: the chance climbs with the foe's missing HP and the
    blow takes all it has left (halved for a boss or a statue)."""
    ht = _total_max_hp(defender)
    if random.random() >= max_chance * ((ht - defender.hp) / ht) ** 2:
        return 0
    resists = "BOSS" in (getattr(defender, "properties", None) or ()) or type(defender).__name__ in ("Statue", "ArmoredStatue")
    extra = math.floor(defender.hp * (0.5 if resists else 1.0) + 0.5)
    defender.hp -= extra
    if defender.hp <= 0:
        defender.hp = 0
        defender.is_alive = defender.is_deathmarked()
    if result is not None:
        result["grim_proc"] = True
    return extra


def _conserve_overkill(attacker: "Entity", defender: "Entity", dealt: int, hp_before: int, used: int) -> None:
    """`Char.damage` with a `KineticTracker`: what a blow on an enemy overkills, less the damage it already
    carried, is conserved for the next blow."""
    if defender.faction == attacker.faction:
        return
    overkill = dealt - hp_before - used
    overkill = math.floor(overkill * generic_proc_chance_multiplier(attacker) + 0.5)
    if overkill > 0:
        attacker.conserved_damage = float(overkill)


def _total_max_hp(entity: "Entity") -> int:
    return entity.get_total_max_hp() if hasattr(entity, "get_total_max_hp") else entity.max_hp


def deal_zap_damage(defender: "Entity", damage: int, source: Optional["Entity"] = None) -> int:
    """`Char.damage(dmg, wand)`: a wand is no Char, so nothing was reduced
    beforehand, and it is in `AntiMagic.RESISTS`. `source` is the hero whose wand or spell it is."""
    defender._damage_source = source
    try:
        return defender.take_magic_damage(max(0, damage))
    finally:
        defender._damage_source = None


def proc_weapon_enchantment(weapon, attacker: "Entity", defender: "Entity", damage: int, ctx) -> int:
    """`Weapon.proc` of a weapon, thrown weapon or bow: its enchantment's effect, and the damage the hit
    goes on to deal. A character under Magic Immune gets no enchantment."""
    if weapon is None or not weapon.enchantment or attacker.has_buff("magic_immune"):
        return damage
    from app.engine.entities.weapons.weapon_enchants import apply_enchant_proc
    return apply_enchant_proc(weapon.enchantment, attacker, defender, weapon, damage, ctx)


def attack_proc_weapon(attacker: "Entity"):
    """The weapon whose enchantment procs on a hero's hit (`Hero.attackProc`): none when fighting unarmed
    with a Ring of Force that lends no enchantment."""
    belongings = getattr(attacker, "belongings", None)
    weapon = belongings.attacking_weapon() if belongings is not None else None
    if hasattr(attacker, "fighting_unarmed") and attacker.fighting_unarmed() and not attacker.unarmed_gets_weapon_enchantment():
        return None
    return weapon


def _weapon_proc_extras(attacker: "Entity", defender: "Entity", was_ally: bool) -> None:
    """What a hero's buffs add to the hit once the enchantment procced (SPD `Weapon.proc`)."""
    became_ally = defender.faction == attacker.faction and not was_ally
    for _p, _s, bt, buff in tuple(buff_hooks(attacker, "weapon_proc")):
        bt.weapon_proc(attacker, buff, defender, became_ally)


def _holy_weapon_damage(attacker: "Entity", defender: "Entity") -> None:
    """`defender.damage(round(dmg * genericProcChanceMultiplier), HolyWeapon.INSTANCE)`: magic damage."""
    from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
    base = get_cleric_subclass_strategy(attacker).holy_weapon_damage
    defender.take_magic_damage(math.floor(base * generic_proc_chance_multiplier(attacker) + 0.5))


def melee_weapon_proc(weapon, attacker: "Entity", defender: "Entity", damage: int, ctx) -> int:
    """`Weapon.proc` of a melee hit (and the unarmed branches of `Hero.attackProc` / `MirrorImage.attackProc`):
    the enchantment, Body Form, then Holy Weapon's magic damage. Under Holy Weapon the hero's enchantment is
    suppressed unless it is a curse or the hero is a Paladin."""
    from app.engine.game.buff_types.cleric_trinity import _hero_of
    from app.engine.game.cleric_subclass import get_cleric_subclass_strategy
    was_ally = defender.faction == attacker.faction
    owner = _hero_of(attacker, ctx.game if ctx is not None else None)
    holy = owner is not None and owner.has_buff("holy_weapon")
    if weapon is None:
        damage = body_form_melee_proc(None, attacker, defender, damage, ctx)
        if holy and not (defender.faction == attacker.faction and not was_ally):
            _holy_weapon_damage(owner, defender)
        return damage
    suppressed = (holy and owner is attacker and not attacker.has_buff("magic_immune")
                  and not get_cleric_subclass_strategy(attacker).paladin
                  and weapon.enchantment not in CURSES)
    if not suppressed:
        damage = proc_weapon_enchantment(weapon, attacker, defender, damage, ctx)
    damage = body_form_melee_proc(weapon, attacker, defender, damage, ctx)
    if (holy and owner is attacker and not attacker.has_buff("magic_immune") and defender.is_alive
            and not (defender.faction == attacker.faction and not was_ally)):
        _holy_weapon_damage(attacker, defender)
    return damage


def hero_attack_proc(attacker: "Entity", defender: "Entity", damage: int, ctx) -> int:
    """`Hero.attackProc` for a hit outside `Char.attack`: the talents' attack procs, then the wielded
    weapon's enchantment."""
    damage = attacker.talents.fold("on_attack_proc", damage, defender, False, False, False)
    damage = attacker.talents.fold("before_weapon_proc", damage, defender, ctx)
    weapon = attack_proc_weapon(attacker)
    was_ally = defender.faction == attacker.faction
    damage = melee_weapon_proc(weapon, attacker, defender, damage, ctx)
    _weapon_proc_extras(attacker, defender, was_ally)
    return damage


def resolve_melee_attack(attacker: "Entity", defender: "Entity", *args, **kwargs) -> dict:
    """`Char.attack` (see `_resolve_melee_attack`), then a hero's `Hero.attack`
    clean-up: the trackers a regular attack spends, hit or miss."""
    result = _resolve_melee_attack(attacker, defender, *args, **kwargs)
    if hasattr(attacker, "belongings"):
        for _p, _s, bt, buff in tuple(buff_hooks(attacker, "hero_attack_done")):
            bt.hero_attack_done(attacker, buff)
    return result


def _resolve_melee_attack(
    attacker: "Entity",
    defender: "Entity",
    floor_mobs: dict,
    tile_x: int,
    tile_y: int,
    is_in_los: Optional[Callable[["Position", "Position"], bool]] = None,
    dmg_multi: float = 1.0,
    dmg_bonus: int = 0,
    guaranteed_hit: bool = False,
    floor=None,
    add_event=None,
    game=None,
    acc_multi: float = 1.0,
    round_damage: bool = False,
    flat_bonus: int = 0,
    surprise_check: bool = False,
) -> dict:
    """`round_damage` rounds the scaled roll half up as SPD's `Char.attack` does,
    instead of truncating it; `flat_bonus` is SPD's `dmgBonus`, added after the
    roll is scaled by `dmg_multi`; `surprise_check` lets a guaranteed hit still
    be a surprise attack (SPD `Mob.surprisedBy`)."""
    result = {
        "hit": False,
        "damage": 0,
        "rolled": False,
        "missed": False,
        "surprise": False,
        "crit": False,
        "grim_proc": False,
    }

    if not attacker.is_alive or not defender.is_alive:
        return result
    if game is not None:
        game.quest_penalty_on_attack(attacker, defender)

    # Afterimage decoy (Feint armor ability): attacker strikes decoy, triggers Feint talents
    if getattr(defender, "type", "") == "afterimage":
        owner_id = getattr(defender, "owner_id", None)
        if game is not None and owner_id and hasattr(game, "players") and owner_id in game.players:
            owner = game.players[owner_id]
            from app.engine.entities.talent_enum import ArmorAbilityType
            from app.engine.game.duelist_armor_abilities import DUELIST_ARMOR_ABILITY_MAP
            feint_ability = DUELIST_ARMOR_ABILITY_MAP.get(ArmorAbilityType.FEINT)
            if feint_ability is not None:
                feint_ability.on_afterimage_struck(game, owner, attacker)
        defender.take_damage(max(1, defender.hp))
        result["hit"] = True
        result["damage"] = 1
        return result

    parry_verb = _parry(defender)
    if parry_verb is not None:
        result["missed"] = True
        result["defense_verb"] = parry_verb
        return result

    if guaranteed_hit or defender.has_buff("illuminated") or _sure_hit(attacker):
        result["hit"] = True
        if surprise_check and (
            (getattr(attacker, "invisible", 0) > 0 and _can_surprise_attack(attacker))
            or _is_surprise_attack(attacker, defender, is_in_los)
        ):
            result["surprise"] = True
    elif getattr(attacker, "invisible", 0) > 0 and _can_surprise_attack(attacker):
        result["surprise"] = True
        result["hit"] = True
    # Sneak attack: mob never noticed the attacker, or can't see them.
    elif _is_surprise_attack(attacker, defender, is_in_los):
        result["surprise"] = True
        result["hit"] = True
    elif getattr(attacker, "is_admin", False):
        result["hit"] = True
    else:
        atk_acc = fold_buffs(attacker, "accuracy", attacker.attack_skill, False)
        atk_acc = attacker.talents.fold("hero_accuracy", atk_acc, False)

        def_ev = fold_buffs(defender, "evasion", defender.get_effective_defense_skill(), False)

        if hasattr(attacker, "belongings"):
            from app.engine.entities.rings import accuracy_multiplier
            atk_acc = int(atk_acc * accuracy_multiplier(attacker))
            atk_acc = max(1, math.floor(atk_acc * weapon_accuracy_factor(attacker) + 0.5))
        atk_acc *= acc_multi
        acu_roll = random.random() * atk_acc * asc_mod(attacker) * allied_hit_factor(attacker, game)
        def_roll = random.random() * def_ev * asc_mod(defender) * allied_hit_factor(defender, game)
        if acu_roll < def_roll:
            if game is not None:
                game.quest_penalty_on_miss(attacker, defender)
            result["missed"] = True
            result["defense_verb"] = defender.defense_verb
            return result
        result["hit"] = True

    for _p, _s, bt, buff in tuple(buff_hooks(attacker, "strike_landed")):
        bt.strike_landed(attacker, buff)

    result["rolled"] = True
    result["crit"] = result["surprise"]

    ko_hooks = tuple(buff_hooks(attacker, "attack_ko"))

    for _p, _s, bt, buff in tuple(buff_hooks(attacker, "melee_bonus")):
        dmg_bonus = bt.melee_bonus(attacker, buff, dmg_bonus)

    dmg_roll = _roll_damage(attacker, result, defender=defender)
    # ThirteenLeafClover trinket: alters damage roll toward extremes
    if hasattr(attacker, "belongings"):
        from app.engine.entities.trinkets import ThirteenLeafClover as _TLC
        from app.engine.entities.trinkets import trinket_level
        tlc_lvl = trinket_level(attacker, "thirteen_leaf_clover")
        if tlc_lvl >= 0 and random.random() < _TLC.alter_damage_chance(tlc_lvl):
            if random.random() < 0.6:
                dmg_roll = attacker.get_damage_max()
            else:
                dmg_roll = attacker.get_damage_min()
    scaled = attacker.talents.fold("hero_damage_roll", dmg_roll + dmg_bonus) * dmg_multi + flat_bonus
    dmg_roll = math.floor(scaled + 0.5) if round_damage else int(scaled)
    dmg_roll = fold_buffs(attacker, "damage_roll", dmg_roll, defender)
    dmg_roll = int(dmg_roll * asc_mod(attacker))

    dr_roll = round(defender.dr_roll() * asc_mod(defender))
    for _p, _s, bt, buff in buff_hooks(defender, "dr_bonus"):
        dr_roll += bt.dr_bonus(defender, buff)
    unarmed_ability = attacker.has_buff("unarmed_ability_tracker")
    if unarmed_ability:
        dr_roll = 0

    if defender.has_buff("illuminated"):
        from app.engine.game.illuminated import attacked_while_illuminated
        dmg_roll = attacked_while_illuminated(game, attacker, defender, dmg_roll)

    # Char.attack: multipliers, enemy.defenseProc, then armor.
    dmg_roll = attack_multipliers(attacker, defender, dmg_roll, game)

    # Invisibility dispel on attack
    _dispel_stealth(attacker)

    dmg_roll = defense_proc_stage(defender, attacker, dmg_roll, floor_mobs, tile_x, tile_y,
                                  floor=floor, add_event=add_event, game=game)
    if dmg_roll <= 0:
        return result
    raw_damage = max(0, dmg_roll - dr_roll)

    weapon = attack_proc_weapon(attacker)

    # Post-DR multipliers (melee = not ranged)
    effective_damage = _apply_post_dr_multipliers(raw_damage, attacker, defender, result, is_ranged=False)
    if isinstance(weapon, Staff):
        effective_damage = attacker.talents.fold("staff_proc", effective_damage, defender, game)
    if getattr(attacker, "is_admin", False):
        effective_damage *= 4
    if hasattr(defender, "belongings"):
        from app.engine.entities.rings import tenacity_multiplier
        effective_damage = int(effective_damage * tenacity_multiplier(defender))

    # Mirror image weapon proc delegation: images have no belongings, but the hero's weapon
    # enchantment still procs through them (SPD MirrorImage.attackProc -> hero.belongings.weapon().proc).
    delegated = getattr(attacker, "delegated_weapon", None)
    proc_weapon = weapon if weapon is not None else (delegated() if delegated is not None else None)
    proc_ctx = ProcContext(floor_mobs, tile_x, tile_y, floor, add_event, game)
    effective_damage = attacker.talents.fold("before_weapon_proc", effective_damage, defender, proc_ctx)
    was_ally = defender.faction == attacker.faction
    effective_damage = melee_weapon_proc(proc_weapon, attacker, defender, effective_damage, proc_ctx)
    if hasattr(attacker, "belongings"):
        _weapon_proc_extras(attacker, defender, was_ally)

    # `Char.attack`: an enemy the enchantment killed takes no blow.
    actual_damage = deal_attack_damage(defender, effective_damage, attacker, proc_ctx, result) if defender.is_alive else 0
    if _knocked_out(attacker, defender, ko_hooks):
        actual_damage += defender.take_damage(max(1, defender.hp))
        result["ko"] = True
    result["damage"] = actual_damage
    _alert_defender(defender)

    # Dwarf King boss badge challenge: disqualified by direct weapon attacks
    if getattr(defender, "name", "") == "Dwarf King" and game is not None:
        if getattr(attacker, "is_player", False) or hasattr(attacker, "belongings"):
            from app.engine.entities.rings.ring_mechanics import using_force
            weapon = getattr(getattr(attacker, "belongings", None), "weapon", None)
            if (weapon is not None and not attacker.fighting_unarmed()) or using_force(attacker):
                game.qualified_for_boss_challenge = False

    # SPD MirrorImage.attackProc: when an ally (mirror image / ghost hero)
    # hits a mob, the mob aggros onto that ally specifically instead of
    # continuing to chase the nearest player.
    if (actual_damage > 0
            and hasattr(defender, "aggro_target_id")
            and getattr(attacker, "owner_id", None) is not None):
        defender.aggro_target_id = attacker.id
        defender.ai_state = "hunting"

    if hasattr(attacker, "attack_proc") and actual_damage > 0:
        if game is not None:
            game.run_attack_proc(attacker, defender, floor)
        else:
            attacker.attack_proc(defender)
        pending = getattr(attacker, "_pending_sound", None)
        if pending:
            add_event("PLAY_SOUND", {"sound": pending}, floor_id=getattr(attacker, "floor_id", 0))
            attacker._pending_sound = None

    # Weapon hit-to-ID (SPD Weapon.proc usesLeftToID)
    if weapon is not None and hasattr(attacker, "subclass_info") and not weapon.level_known and actual_damage > 0:
        base_use = attacker.talents.fold("weapon_id_speed", 1.0)
        uses = min(weapon.available_uses_to_id, float(base_use))
        weapon.available_uses_to_id -= uses
        weapon.uses_left_to_id -= uses
        if weapon.uses_left_to_id <= 0:
            from app.engine.game.shard_of_oblivion import identify_or_ready
            identify_or_ready(attacker, weapon, _notifier(add_event, attacker))

    # SPD MagesStaff.proc: a Battlemage's staff hit charges the imbued wand
    # and triggers its onHit; an Empowered Strike is then spent.
    if isinstance(weapon, Staff) and actual_damage > 0:
        wand = weapon.imbued_wand
        if wand is not None and attacker.subclass_info.subclass == Subclass.BATTLEMAGE:
            if wand.charges < wand.max_charges:
                wand.gain_charge(STAFF_MELEE_WAND_CHARGE)
            wand.on_hit(
                attacker, defender, actual_damage,
                floor_mobs=floor_mobs, tile_x=tile_x, tile_y=tile_y,
                floor=floor, add_event=add_event,
            )
        if attacker.remove_buff("empowered_strike_tracker") is not None:
            surprised = getattr(defender, "surprised", False) or result.get("surprise", False)
            if not surprised and add_event:
                add_event("PLAY_SOUND", {"sound": "HIT_STRONG", "rate": 1.2}, floor_id=getattr(attacker, "floor_id", 0))

    add_event_fn = add_event or (getattr(game, "add_event", None) if game is not None else None)

    if actual_damage > 0:
        apply_attack_buff_procs(attacker, defender, actual_damage, is_ranged=False, add_event=add_event_fn, floor=floor, game=game)

    return result


def resolve_zap(
    attacker: "Entity",
    defender: "Entity",
    damage_roll: int,
    add_event=None,
    game=None,
) -> dict:
    """A wand zap: `Wand.onZap` calls `Char.damage` directly, so there is no
    accuracy roll, surprise or crit, armor, `defenseProc`/`attackProc` or
    attack talent. Only the damage-time effects of `Char.damage` apply."""
    result = {
        "hit": False,
        "damage": 0,
        "rolled": False,
        "missed": False,
        "surprise": False,
        "crit": False,
        "grim_proc": False,
    }
    if not attacker.is_alive or not defender.is_alive:
        return result
    if game is not None:
        game.quest_penalty_on_attack(attacker, defender)

    result["hit"] = True
    result["rolled"] = True
    dmg = int(damage_roll * asc_mod(attacker))
    if dmg <= 0:
        return result
    dmg = _aura_of_protection(defender, dmg, game)
    dmg = fold_buffs(defender, "damage_taken_mult", dmg)
    if getattr(attacker, "is_admin", False):
        dmg *= 4

    _dispel_stealth(attacker)
    result["damage"] = deal_zap_damage(defender, dmg, attacker)
    _alert_defender(defender)

    if getattr(defender, "name", "") == "Dwarf King" and game is not None:
        if getattr(attacker, "is_player", False) or hasattr(attacker, "belongings"):
            game.qualified_for_boss_challenge = False
    return result


def _missile_accuracy_factor(attacker: "Entity", defender: "Entity", item) -> float:
    """`MissileWeapon.accuracyFactor`: clumsy up close, better at range."""
    if not isinstance(item, (MissileWeapon, SpiritBow)):
        return 1.0
    if max(abs(attacker.pos.x - defender.pos.x), abs(attacker.pos.y - defender.pos.y)) > 1:
        return MISSILE_DISTANT_ACCURACY
    return attacker.talents.fold("missile_adjacent_accuracy", MISSILE_ADJACENT_ACCURACY)


def resolve_ranged_attack(
    attacker: "Entity",
    defender: "Entity",
    item,
    floor_mobs: dict,
    tile_x: int,
    tile_y: int,
    is_in_los: Optional[Callable[["Position", "Position"], bool]] = None,
    floor=None,
    add_event=None,
    game=None,
    damage_roll: Optional[int] = None,
    sure_hit: bool = False,
) -> dict:
    """`damage_roll` replaces the attacker's own damage roll; `sure_hit` is an
    accuracy no evasion can beat (a Sniper's damage special)."""
    from app.engine.game.dart_effects import apply_dart_effect, spread_charged_shot
    from app.engine.game.darts import crossbow_of, dart_sure_hit

    result = {
        "hit": False,
        "damage": 0,
        "rolled": False,
        "missed": False,
        "surprise": False,
        "crit": False,
        "grim_proc": False,
    }

    if not attacker.is_alive or not defender.is_alive:
        return result
    if game is not None:
        game.quest_penalty_on_attack(attacker, defender)

    if getattr(attacker, "invisible", 0) > 0 and _can_surprise_attack(attacker, weapon=item):
        result["surprise"] = True
        result["hit"] = True
    elif _is_surprise_attack(attacker, defender, is_in_los, weapon=item):
        result["surprise"] = True
        result["hit"] = True
    elif getattr(attacker, "is_admin", False) or sure_hit:
        result["hit"] = True
    else:
        attack_skill = fold_buffs(attacker, "accuracy", attacker.attack_skill, True)
        def_ev = fold_buffs(defender, "evasion", defender.get_effective_defense_skill(), True)
        acc_mult = getattr(item, "acc_factor", 1.0) * _missile_accuracy_factor(attacker, defender, item)
        acu_roll = random.random() * attack_skill * acc_mult * asc_mod(attacker)
        def_roll = random.random() * def_ev * asc_mod(defender)
        if acu_roll < def_roll:
            result["missed"] = True
            result["defense_verb"] = defender.defense_verb
            return result
        result["hit"] = True

    result["rolled"] = True
    result["crit"] = result["surprise"]

    ko_hooks = tuple(buff_hooks(attacker, "attack_ko"))
    own_weapon = item if isinstance(item, (MissileWeapon, SpiritBow)) else None
    result["spirit_arrow"] = isinstance(item, SpiritBow)
    dart = own_weapon if isinstance(own_weapon, Dart) else None
    if dart is not None and dart.allied_effect and defender.faction == attacker.faction:
        if game is not None:
            apply_dart_effect(game, attacker, dart, defender, floor, attacker.floor_id)
        return result
    if damage_roll is None:
        dmg_roll = _roll_damage(attacker, result, item=own_weapon)
        if own_weapon is not None:
            from app.engine.game.missile_weapons import excess_strength_damage
            dmg_roll += excess_strength_damage(attacker, own_weapon)
    else:
        dmg_roll = damage_roll
        for _p, _s, bt, buff in tuple(buff_hooks(attacker, "attack_damage_roll")):
            dmg_roll = bt.attack_damage_roll(attacker, buff, dmg_roll, lambda: damage_roll)
    dmg_roll = fold_buffs(attacker, "missile_damage_roll", dmg_roll)
    if hasattr(attacker, "belongings"):
        from app.engine.entities.rings import sharpshooting_damage_bonus
        dmg_roll += sharpshooting_damage_bonus(attacker)
    dmg_roll = int(dmg_roll * asc_mod(attacker))
    dr_roll = round(defender.dr_roll() * asc_mod(defender))
    # Char.attack: a Sniper's missile weapons ignore armor beyond melee range.
    sub = getattr(getattr(attacker, "subclass_info", None), "subclass", None)
    if (sub == "sniper" and isinstance(item, MissileWeapon)
            and max(abs(attacker.pos.x - defender.pos.x), abs(attacker.pos.y - defender.pos.y)) > 1):
        dr_roll = 0

    dmg_roll = attack_multipliers(attacker, defender, dmg_roll, game)

    # Invisibility dispel on attack
    _dispel_stealth(attacker)

    dmg_roll = defense_proc_stage(defender, attacker, dmg_roll, floor_mobs, tile_x, tile_y,
                                  floor=floor, add_event=add_event, game=game)
    if dmg_roll <= 0:
        return result
    raw_damage = max(0, dmg_roll - dr_roll)

    followup = None
    if dart is not None and game is not None:
        followup = apply_dart_effect(game, attacker, dart, defender, floor, attacker.floor_id)
        if dart_sure_hit(attacker, dart):
            spread_charged_shot(game, attacker, dart, defender, (tile_x, tile_y), floor, attacker.floor_id)
        if not defender.is_alive:
            return result

    # Post-DR multipliers (ranged)
    effective_damage = _apply_post_dr_multipliers(raw_damage, attacker, defender, result, is_ranged=True)
    if getattr(attacker, "is_admin", False):
        effective_damage *= 4

    add_event_fn = add_event or (getattr(game, "add_event", None) if game is not None else None)
    proc_ctx = ProcContext(floor_mobs, tile_x, tile_y, floor, add_event_fn, game)
    crossbow = crossbow_of(attacker) if dart is not None else None
    if crossbow is not None:
        effective_damage = proc_weapon_enchantment(crossbow, attacker, defender, effective_damage, proc_ctx)
    if isinstance(item, MissileWeapon):
        effective_damage = attacker.talents.fold("on_missile_hit", effective_damage, game, item, defender, proc_ctx)
    if dart is None:
        effective_damage = proc_weapon_enchantment(own_weapon, attacker, defender, effective_damage, proc_ctx)

    actual_damage = deal_attack_damage(defender, effective_damage, attacker, proc_ctx, result) if defender.is_alive else 0
    if _knocked_out(attacker, defender, ko_hooks):
        actual_damage += defender.take_damage(max(1, defender.hp))
        result["ko"] = True
    result["damage"] = actual_damage
    _alert_defender(defender)
    if followup is not None:
        followup()

    # Dwarf King boss badge challenge: disqualified by direct ranged attacks
    if getattr(defender, "name", "") == "Dwarf King" and game is not None:
        if getattr(attacker, "is_player", False) or hasattr(attacker, "belongings"):
            game.qualified_for_boss_challenge = False

    if hasattr(attacker, "attack_proc") and actual_damage > 0:
        if game is not None:
            game.run_attack_proc(attacker, defender, floor)
        else:
            attacker.attack_proc(defender)
        pending = getattr(attacker, "_pending_sound", None)
        if pending and add_event_fn:
            add_event_fn("PLAY_SOUND", {"sound": pending}, floor_id=getattr(attacker, "floor_id", 0))
            attacker._pending_sound = None

    if actual_damage > 0:
        apply_attack_buff_procs(attacker, defender, actual_damage, is_ranged=True, add_event=add_event_fn)

    return result
