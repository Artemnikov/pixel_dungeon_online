import math
import random
import time
from typing import Callable, Optional, TYPE_CHECKING

from app.engine.entities.buffs import buff_hooks, fold_buffs
from app.engine.entities.items.darts import Dart
from app.engine.entities.items.equip import MeleeWeapon, MissileWeapon, SpiritBow, Staff
from app.engine.entities.talent_enum import Subclass
from app.engine.game.ascension import asc_mod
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
    - Dynamically blocks up to (scalingDepth+5)//2 per hit, depleting the pool.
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
        max_absorb = max(1, (depth + 5) // 2)
        blocked = min(max_absorb, armor.level, amount)
    else:
        blocked = min(armor.level, amount)
    if blocked > 0:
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
GRIM_EXECUTE_FRACTION = 0.5                 # fraction of current HP dealt on a Grim proc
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
    if not hasattr(attacker, "belongings"):
        return False
    if not _can_surprise_attack(attacker, weapon):
        return False
    if getattr(attacker, "invisible", 0) > 0:
        return True
    if defender.ai_state in _UNAWARE_AI_STATES:
        return True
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

    def reroll() -> int:
        return attacker.adjust_damage_roll(augment_damage(weapon, random.randint(dmg_min, dmg_max)))

    dmg_roll = reroll()
    for _p, _s, bt, buff in tuple(buff_hooks(attacker, "attack_damage_roll")):
        dmg_roll = bt.attack_damage_roll(attacker, buff, dmg_roll, reroll)

    if attacker.has_buff("holy_weapon"):
        b = attacker.get_buff("holy_weapon")
        dmg_roll += b.level if b and b.level > 0 else 2

    if defender is not None and defender.has_buff("illuminated"):
        ti = getattr(attacker, "talent_info", None)
        if ti is not None and ti.level("searing_light") > 0:
            dmg_roll += 3 if ti.level("searing_light") == 1 else 5

    # Kinetic conserved damage
    if attacker.conserved_damage > 0:
        dmg_roll += attacker.conserved_damage
        attacker.conserved_damage = 0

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


def _aura_of_protection_level(defender: "Entity", game) -> int:
    level = 0
    if defender.has_buff("aura_of_protection"):
        buff = defender.get_buff("aura_of_protection")
        level = buff.level if buff else 1
    elif game is not None and hasattr(game, "_players_on_floor"):
        for p in game._players_on_floor(getattr(defender, "floor_id", None)):
            if getattr(p, "is_alive", False) and p.has_buff("aura_of_protection") and (p.faction == getattr(defender, "faction", None) or getattr(defender, "faction", None) == "player"):
                if abs(p.pos.x - defender.pos.x) <= 2 and abs(p.pos.y - defender.pos.y) <= 2:
                    buff = p.get_buff("aura_of_protection")
                    level = max(level, buff.level if buff else 1)
    return level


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
    aop_level = _aura_of_protection_level(defender, game)
    if aop_level > 0:
        dmg = max(0, int(dmg * (0.90 - 0.10 * aop_level)))
    return dmg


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
    if armor is not None:
        g = armor.enchantment
        if g is not None and g.type not in ("none", None):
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
                armor.level_known = True
                armor.cursed_known = True

    floor_depth = getattr(floor, "floor_id", 1)
    dmg = _apply_earthroot_armor(
        defender, max(0, dmg),
        game.scaling_depth(floor_depth) if game is not None else floor_depth,
    )

    if defender.has_buff("shield_of_light_tracker"):
        sol_buff = defender.get_buff("shield_of_light_tracker")
        source_id = getattr(sol_buff, "source_id", None)
        if sol_buff and sol_buff.level > 0 and (source_id is None or source_id == attacker.id):
            dmg = max(0, dmg - random.randint(sol_buff.level, sol_buff.level * 2))
    return dmg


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


def deal_attack_damage(defender: "Entity", damage: int) -> int:
    """`Char.damage` for a Char's attack, whose pre-armor buff reductions
    `Char.attack` already ran."""
    defender._hit_by_attack = True
    try:
        return defender.take_damage(max(0, damage))
    finally:
        defender._hit_by_attack = False


def deal_zap_damage(defender: "Entity", damage: int) -> int:
    """`Char.damage(dmg, wand)`: a wand is no Char, so nothing was reduced
    beforehand, and it is in `AntiMagic.RESISTS`."""
    return defender.take_magic_damage(max(0, damage))


def _check_grim(attacker: "Entity", defender: "Entity", result: dict):
    """Grim enchantment: % max-HP execute scaling with missing HP."""
    grim_chance = attacker.grim_max_chance * fold_buffs(attacker, "enchant_factor", 1.0)

    if grim_chance <= 0 or not defender.is_alive:
        return 0
    hp_ratio = defender.hp / max(defender.max_hp, 1)
    final_chance = grim_chance * (1 - hp_ratio) ** 2
    if random.random() < final_chance:
        extra_dmg = int(defender.hp * GRIM_EXECUTE_FRACTION)
        if extra_dmg > 0:
            defender.hp -= extra_dmg
            result["grim_proc"] = True
            if defender.hp <= 0:
                defender.hp = 0
                defender.is_alive = False
            return extra_dmg
    return 0


def _check_kinetic(attacker: "Entity", raw_damage: int, defender: "Entity", hp_before: int):
    """Kinetic enchantment: overflow damage beyond fatality is conserved."""
    if not defender.is_alive and hp_before > 0:
        overflow = raw_damage - hp_before
        if overflow > 0:
            attacker.conserved_damage += int(overflow)


def proc_weapon_enchantment(name, weapon, attacker, defender, raw_damage, actual_damage, hp_before, result,
                            floor_mobs, tile_x, tile_y, floor=None, add_event=None) -> None:
    """`Weapon.Enchantment.proc` of a thrown weapon or bow: Grim and Kinetic act on the
    hit itself, every other enchantment through its own handler."""
    if name == "grim":
        from app.engine.entities.weapons.weapon_enchants import grim_chance
        attacker.grim_max_chance = grim_chance(weapon.buffed_lvl())
        _check_grim(attacker, defender, result)
        attacker.grim_max_chance = 0.0
    elif name == "kinetic":
        _check_kinetic(attacker, raw_damage, defender, hp_before)
    else:
        from app.engine.entities.weapons.weapon_enchants import apply_enchant_proc
        apply_enchant_proc(name, attacker, defender, weapon, raw_damage, actual_damage, hp_before, result,
                           floor_mobs, tile_x, tile_y, floor, add_event=add_event)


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
        acu_roll = random.random() * atk_acc * asc_mod(attacker)
        def_roll = random.random() * def_ev * asc_mod(defender)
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

    # Char.attack: multipliers, enemy.defenseProc, then armor.
    dmg_roll = attack_multipliers(attacker, defender, dmg_roll, game)

    # Invisibility dispel on attack
    _dispel_stealth(attacker)

    dmg_roll = defense_proc_stage(defender, attacker, dmg_roll, floor_mobs, tile_x, tile_y,
                                  floor=floor, add_event=add_event, game=game)
    if dmg_roll <= 0:
        return result
    raw_damage = max(0, dmg_roll - dr_roll)

    if defender.has_buff("illuminated"):
        defender.remove_buff("illuminated")
        subclass = getattr(getattr(attacker, "subclass_info", None), "subclass", None)
        if subclass == "priest":
            explosion_dmg = getattr(attacker, "level", 1) + 5
            raw_damage += explosion_dmg

    belongings = getattr(attacker, "belongings", None)
    weapon = belongings.attacking_weapon() if belongings is not None else None
    if hasattr(attacker, "fighting_unarmed") and attacker.fighting_unarmed() and not attacker.unarmed_gets_weapon_enchantment():
        weapon = None

    # Polarized curse: replaces the hit with either 1.5x or 0x damage.
    if weapon is not None and weapon.cursed and weapon.enchantment == "polarized" and raw_damage > 0:
        from app.engine.entities.weapons.weapon_enchants import polarized_roll
        raw_damage = int(raw_damage * polarized_roll())

    # Post-DR multipliers (melee = not ranged)
    effective_damage = _apply_post_dr_multipliers(raw_damage, attacker, defender, result, is_ranged=False)
    if isinstance(weapon, Staff):
        effective_damage = attacker.talents.fold("staff_proc", effective_damage, defender, game)
    if getattr(attacker, "is_admin", False):
        effective_damage *= 4
    if hasattr(defender, "belongings"):
        from app.engine.entities.rings import tenacity_multiplier
        effective_damage = int(effective_damage * tenacity_multiplier(defender))

    hp_before = defender.hp
    actual_damage = deal_attack_damage(defender, effective_damage)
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

    # Grim enchant: % max-HP execute scaling with missing HP.
    if weapon is not None and weapon.enchantment == "grim" and actual_damage > 0:
        from app.engine.entities.weapons.weapon_enchants import grim_chance
        attacker.grim_max_chance = grim_chance(weapon.buffed_lvl())
        _check_grim(attacker, defender, result)
        attacker.grim_max_chance = 0.0

    # Kinetic enchant: overflow damage beyond fatality is conserved.
    if weapon is not None and weapon.enchantment == "kinetic":
        _check_kinetic(attacker, raw_damage, defender, hp_before)

    if hasattr(attacker, "attack_proc") and actual_damage > 0:
        if game is not None:
            game.run_attack_proc(attacker, defender, floor)
        else:
            attacker.attack_proc(defender)
        pending = getattr(attacker, "_pending_sound", None)
        if pending:
            add_event("PLAY_SOUND", {"sound": pending}, floor_id=getattr(attacker, "floor_id", 0))
            attacker._pending_sound = None

    # Other weapon enchants/curses (vampiric, blocking, elastic, shocking,
    # sacrificial, displacing, annoying, unstable).
    if weapon is not None and weapon.enchantment and actual_damage > 0:
        from app.engine.entities.weapons.weapon_enchants import apply_enchant_proc
        apply_enchant_proc(
            weapon.enchantment, attacker, defender, weapon,
            raw_damage, actual_damage, hp_before, result,
            floor_mobs, tile_x, tile_y, floor,
            add_event=add_event,
        )

    # Weapon hit-to-ID (SPD Weapon.proc usesLeftToID)
    if weapon is not None and hasattr(attacker, "subclass_info") and not weapon.level_known and actual_damage > 0:
        base_use = attacker.talents.fold("weapon_id_speed", 1.0)
        uses = min(weapon.available_uses_to_id, float(base_use))
        weapon.available_uses_to_id -= uses
        weapon.uses_left_to_id -= uses
        if weapon.uses_left_to_id <= 0:
            weapon.level_known = True
            weapon.cursed_known = True

    # Mirror image weapon proc delegation: images have no belongings, but the
    # hero's weapon enchantment should still proc through them (SPD
    # MirrorImage.attackProc delegates to hero.belongings.weapon().proc).
    delegated = getattr(attacker, "delegated_weapon", None)
    owner_weapon = delegated() if delegated is not None else None
    if owner_weapon is not None and owner_weapon.enchantment and actual_damage > 0:
        from app.engine.entities.weapons.weapon_enchants import apply_enchant_proc
        apply_enchant_proc(
            owner_weapon.enchantment, attacker, defender, owner_weapon,
            raw_damage, actual_damage, hp_before, result,
            floor_mobs, tile_x, tile_y, floor,
            add_event=add_event,
        )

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
        apply_attack_buff_procs(attacker, defender, actual_damage, is_ranged=False, add_event=add_event_fn, floor=floor)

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
    aop_level = _aura_of_protection_level(defender, game)
    if aop_level > 0:
        dmg = max(0, int(dmg * (0.90 - 0.10 * aop_level)))
    dmg = fold_buffs(defender, "damage_taken_mult", dmg)
    if getattr(attacker, "is_admin", False):
        dmg *= 4

    _dispel_stealth(attacker)
    result["damage"] = deal_zap_damage(defender, dmg)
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

    hp_before = defender.hp
    actual_damage = deal_attack_damage(defender, effective_damage)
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

    if attacker.grim_max_chance > 0 and actual_damage > 0:
        _check_grim(attacker, defender, result)

    add_event_fn = add_event or (getattr(game, "add_event", None) if game is not None else None)
    if actual_damage > 0 and isinstance(item, MissileWeapon):
        attacker.talents.fire("on_missile_hit", game, item, defender, {
            "raw_damage": raw_damage, "actual_damage": actual_damage, "hp_before": hp_before, "result": result,
            "floor_mobs": floor_mobs, "tile_x": tile_x, "tile_y": tile_y, "floor": floor, "add_event": add_event_fn,
        })
    if hasattr(attacker, "attack_proc") and actual_damage > 0:
        if game is not None:
            game.run_attack_proc(attacker, defender, floor)
        else:
            attacker.attack_proc(defender)
        pending = getattr(attacker, "_pending_sound", None)
        if pending and add_event_fn:
            add_event_fn("PLAY_SOUND", {"sound": pending}, floor_id=getattr(attacker, "floor_id", 0))
            attacker._pending_sound = None

    proc_weapon = own_weapon
    if dart is not None:
        bow = crossbow_of(attacker)
        if bow is not None and not attacker.has_buff("magic_immune"):
            proc_weapon = bow
    if proc_weapon is not None and proc_weapon.enchantment and actual_damage > 0:
        proc_weapon_enchantment(
            proc_weapon.enchantment, proc_weapon, attacker, defender, raw_damage, actual_damage, hp_before,
            result, floor_mobs, tile_x, tile_y, floor, add_event_fn,
        )

    if actual_damage > 0:
        apply_attack_buff_procs(attacker, defender, actual_damage, is_ranged=True, add_event=add_event_fn)

    return result
