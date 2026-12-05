# Copyright (C) 2026 ArtemNikov
#
"""Icon specs for SPD talent, spell, armor-ability and weapon-ability buffs
that live in a port `Buff`."""

from __future__ import annotations

import math
from types import SimpleNamespace

from app.engine.game.buff_icons.core import _applied_fade, talent
from app.engine.game.buff_types.warrior import (
    BERSERKING, NORMAL, RECOVERING, BerserkState, current_shield_boost, highest_combo_move, max_shield_boost,
)
from app.engine.game.constants import (
    ASCENDED_FORM_DURATION,
    CLOAK_TURNS_PER_CHARGE, MOMENTUM_ICON_COOLDOWN_TURNS, MOMENTUM_ICON_RUN_TURNS,
    BERSERK_LEVEL_RECOVER_START, BERSERK_MAX_POWER_PER_ENDLESS_RAGE, BERSERK_TURN_RECOVERY_START,
    BROKEN_SEAL_COOLDOWN_START, SEAL_SHIELD,
)
from app.engine.game.buff_types.cleric_ascended import ascended_shielding
from app.engine.game.buff_icons.registry import register_buff
from app.engine.systems.rogue_prep import PREP_LEVELS, prep_blink_range, prep_ko_threshold, prep_level
from app.engine.game.buff_icons.spec import (
    BI, NEUTRAL, POSITIVE, IconSpec, brightness, flavour, gate, hardlight, hardlight_rgb, invert, tint, turns, vc,
)


def _cooldown_fade(span: float):
    """`Math.max(0, visualcooldown() / span)` (talent cooldown icons)."""
    return lambda e, b: max(0.0, vc(b) / span)


def _tracker_fade(e, b) -> float:
    """`Math.max(0, 1f - (visualcooldown() / 5))`."""
    return max(0.0, 1.0 - vc(b) / 5.0)


def _rejuv_fade(e, b) -> float:
    span = 15 - 5 * talent(e, "rejuvenating_steps")
    return gate(vc(b) / span) if span > 0 else 0.0


def _ttc(b) -> float:
    """timeFreeze.turnsToCost: frozen turns left before the next charge."""
    rem = vc(b) % 2.0
    return 2.0 if rem == 0 and vc(b) > 0 else rem


def _spin_tint(e, b):
    spins = int(b.level)
    if spins == 2:
        return hardlight(1, 1, 0)
    if spins >= 3:
        return hardlight(1, 0, 0)
    return hardlight(0, 1, 0)


def _sai_icon(e, b) -> int:
    belongings = getattr(e, "belongings", None)
    kinds = {"gloves", "sai", "gauntlet"}
    for item in (getattr(belongings, "weapon", None), getattr(belongings, "secondary_weapon", None)):
        if item is not None and getattr(item, "kind", "") in kinds:
            return BI.DUEL_COMBO
    return BI.NONE


def _duel_left(e, b) -> int:
    return int(b.state.left)


def _swift_tint(e, b):
    return hardlight(0.85, 0, 1.0) if b.state.second_use else hardlight(0.35, 0, 0.7)


def _monk_fade(e, b) -> float:
    return gate(b.state.cooldown / 5.0)


def _monk_desc(e, b):
    parts = [("desc", [int(b.state.energy), e.get_max_monk_energy()], "")]
    if b.state.cooldown > 0:
        parts.append(("desc_cooldown", [b.state.cooldown], "\n\n"))
    return parts


def _guard_tint(e, b):
    return tint(0x651F66, 0.5) if b.state.has_blocked else None


SPECS = [
    # Duelist: MonkEnergy, Challenge, Brawler's Stance and the talent trackers
    (IconSpec("monk_energy", "energy", BI.MONK_ENERGY, POSITIVE,
              lambda e, b: hardlight(0.33, 0.33, 1) if b.state.cooldown > 0 else None, fade=_monk_fade,
              text=lambda e, b: str(b.state.cooldown) if b.state.cooldown > 0 else "", desc=_monk_desc,
              msg="actors.buffs.monkenergy"),),
    (IconSpec("brawlers_stance", "brawler's stance", lambda e, b: BI.DUEL_BRAWL if b.state.active else BI.NONE,
              POSITIVE, msg="items.rings.ringofforce$brawlersstance"),),
    (IconSpec("duel_participant", "duel participant", lambda e, b: BI.CHALLENGE if b.source_id is None else BI.NONE,
              NEUTRAL, fade=lambda e, b: max(0.0, (10.0 - _duel_left(e, b)) / 10.0),
              text=lambda e, b: str(_duel_left(e, b)), desc_args=lambda e, b: [_duel_left(e, b)],
              msg="actors.hero.abilities.duelist.challenge$duelparticipant"),),
    (IconSpec("swift_equip_cooldown", "swift equip cooldown", BI.TIME, NEUTRAL, _swift_tint,
              fade=lambda e, b: gate(vc(b) / 20.0), text=lambda e, b: str(turns(vc(b))),
              desc_args=lambda e, b: [turns(vc(b))], msg="actors.hero.talent$swiftequipcooldown"),),
    (IconSpec("patient_strike", "patient strike", BI.TIME, POSITIVE, hardlight(0.5, 0, 1),
              msg="actors.hero.talent$patientstriketracker"), "patient_strike_tracker"),
    # Talent.* inner buffs
    (flavour("improvised_projectile_cooldown", "improvised projectiles cooldown", BI.TIME, None, NEUTRAL,
             hardlight(0.15, 0.2, 0.5), "actors.hero.talent$improvisedprojectilecooldown",
             fade=_cooldown_fade(50)),),
    (flavour("rejuvenating_steps_cooldown", "rejuvenating steps cooldown", BI.TIME, None, NEUTRAL,
             hardlight(0, 0.35, 0.15), "actors.hero.talent$rejuvenatingstepscooldown", fade=_rejuv_fade),),
    (flavour("liquid_agility_accuracy", "liquid agility", BI.INVERT_MARK, None, POSITIVE,
             hardlight(0.5, 0, 1), "actors.hero.talent$liquidagilacctracker", fade=_tracker_fade),),
    (flavour("deadly_followup_tracker", "deadly followup", BI.INVERT_MARK, None, POSITIVE,
             hardlight(0.5, 0, 1), "actors.hero.talent$deadlyfollowuptracker", fade=_tracker_fade),),
    (flavour("precise_assault_tracker", "precise assault", BI.INVERT_MARK, None, POSITIVE,
             hardlight(1, 1, 0), "actors.hero.talent$preciseassaulttracker", fade=_tracker_fade),),
    (flavour("lethal_haste_cooldown", "lethal haste cooldown", BI.TIME, None, NEUTRAL,
             hardlight(0.35, 0, 0.7), "actors.hero.talent$lethalhastecooldown", fade=_cooldown_fade(100)),),
    (flavour("aggressive_barrier_cooldown", "aggressive barrier cooldown", BI.TIME, None, NEUTRAL,
             hardlight(0.35, 0, 0.7), "actors.hero.talent$aggressivebarriercooldown", fade=_cooldown_fade(50)),),
    (flavour("searing_light_cooldown", "searing light cooldown", BI.TIME, None, NEUTRAL,
             hardlight(0, 0, 1), "actors.hero.talent$searinglightcooldown", fade=_cooldown_fade(20)),),
    (IconSpec("satiated_spells_tracker", "Shielding Spell", BI.SPELL_FOOD, NEUTRAL,
              msg="actors.hero.talent$satiatedspellstracker"),),
    (flavour("provoked_anger_tracker", "provoked anger", BI.WEAPON, None, POSITIVE,
             hardlight(1.43, 1.43, 1.43), "actors.hero.talent$provokedangertracker", fade=_tracker_fade),),
    (flavour("lingering_magic_tracker", "lingering magic", BI.WEAPON, None, POSITIVE,
             hardlight(1.43, 1.43, 0), "actors.hero.talent$lingeringmagictracker", fade=_tracker_fade),),
    # Cleric spells
    (flavour("guiding_light_priest_cooldown", "Guiding Light", BI.ILLUMINATED, 50, NEUTRAL, brightness(0.5),
             "actors.hero.spells.guidinglight$guidinglightpriestcooldown"),),
    (flavour("shield_of_light_tracker", "shield of light", BI.LIGHT_SHIELD, 5, POSITIVE,
             msg="actors.hero.spells.shieldoflight$shieldoflighttracker"),),
    (flavour("body_form", "body form", BI.TRINITY_FORM, None, POSITIVE, hardlight(1, 0, 0),
             "actors.hero.spells.bodyform$bodyformbuff", fade=_applied_fade,
             desc_args=lambda e, b: [str(b.state.effect or ""), turns(vc(b))]),),
    (flavour("lance_cooldown", "holy lance cooldown", BI.TIME, None, NEUTRAL, hardlight(0.67, 0.67, 0),
             "actors.hero.spells.holylance$lancecooldown", fade=_cooldown_fade(30)),),
    (flavour("aura_of_protection", "aura of protection", BI.PROT_AURA, 20, POSITIVE,
             msg="actors.hero.spells.auraofprotection$aurabuff"),),
    (flavour("holy_weapon", "holy weapon", BI.HOLY_WEAPON, 50, POSITIVE,
             msg="actors.hero.spells.holyweapon$holywepbuff"),),
    (flavour("holy_ward", "holy ward", BI.HOLY_ARMOR, 50, POSITIVE,
             msg="actors.hero.spells.holyward$holyarmbuff"),),
    (flavour("stasis", "ally in stasis", BI.MANY_POWER, None, POSITIVE,
             msg="actors.hero.spells.stasis$stasisbuff", fade=_applied_fade),),
    # Duelist weapon abilities
    (flavour("cleave_tracker", "cleave", BI.DUEL_CLEAVE, 5, POSITIVE,
             msg="items.weapon.melee.sword$cleavetracker"),),
    (flavour("guard_tracker", "guarding", BI.DUEL_GUARD, 5, POSITIVE, _guard_tint,
             "items.weapon.melee.roundshield$guardtracker"),),
    (flavour("spin_tracker", "spinning", BI.DUEL_SPIN, 3, POSITIVE, _spin_tint,
             "items.weapon.melee.flail$spinabilitytracker",
             desc_args=lambda e, b: [round(int(b.level) / 3.0 * 100.0), turns(vc(b))]),),
    (flavour("defensive_stance", "defensive stance", BI.DUEL_EVASIVE, 4, POSITIVE,
             msg="items.weapon.melee.quarterstaff$defensivestance"),),
    (flavour("sword_dance", "sword dance", BI.DUEL_DANCE, 4, POSITIVE,
             msg="items.weapon.melee.scimitar$sworddance"),),
    (IconSpec("combo_hits_tracker", "combo strike", _sai_icon, POSITIVE,
              fade=lambda e, b: max(0.0, (5.0 - vc(b)) / 5.0),
              text=lambda e, b: str(turns(vc(b))),
              desc_args=lambda e, b: [int(b.level), turns(vc(b))],
              msg="items.weapon.melee.sai$combostriketracker"),),
    (IconSpec("focus_parry_buff", "focused", BI.MIND_VISION, POSITIVE, hardlight(0.25, 1.5, 1),
              msg="actors.buffs.monkenergy$monkability$focus$focusbuff"),),
    (IconSpec("time_freeze", "time frozen", BI.TIME, POSITIVE, hardlight(1, 0.5, 0),
              fade=lambda e, b: max(0.0, (2.0 - _ttc(b)) / 2.0),
              text=lambda e, b: str(int(_ttc(b) + 0.001)),
              desc_args=lambda e, b: [round(_ttc(b), 2)],
              msg="items.artifacts.timekeepershourglass$timefreeze"),),
    (flavour("wand_use_tracker", "wand use", BI.WAND, 50, POSITIVE, hardlight(0, 0.6, 1),
             "items.trinkets.shardofoblivion$wandusetracker"),),
    (flavour("thrown_use_tracker", "thrown weapon use", BI.THROWN_WEP, 50, POSITIVE, hardlight(0, 0.6, 1),
             "items.trinkets.shardofoblivion$thrownusetracker"),),
    (flavour("divine_sense", "divine sense", BI.HOLY_SIGHT, 50, POSITIVE,
             msg="actors.hero.spells.divinesense$divinesensetracker"),),
    (IconSpec("ascended_form", "ascended form", BI.ASCEND, POSITIVE,
              fade=lambda e, b: max(0.0, (ASCENDED_FORM_DURATION - b.state.left) / ASCENDED_FORM_DURATION),
              text=lambda e, b: str(max(0, b.state.left)),
              desc_args=lambda e, b: [ascended_shielding(e), b.state.left],
              msg="actors.hero.abilities.cleric.ascendedform$ascendbuff"),),
    (flavour("power_of_many", "power of many", BI.MANY_POWER, 100, POSITIVE,
             msg="actors.hero.abilities.cleric.powerofmany$powerbuff"),),
    (flavour("beaming_ray_boost", "beaming ray boost", BI.HOLY_WEAPON, 10, POSITIVE,
             msg="actors.hero.spells.beamingray$beamingrayboost"),),
    (flavour("life_link_spell", "life link", BI.HOLY_ARMOR, None, POSITIVE,
             msg="actors.hero.spells.lifelinkspell$lifelinkspellbuff", fade=_applied_fade),),
    (flavour("life_link_pact", "life link", BI.HERB_HEALING, None, POSITIVE, hardlight(1, 0, 1),
             "actors.buffs.lifelink", fade=_applied_fade),),
    (flavour("used_item_tracker", "recall inscription", BI.GLYPH_RECALL, None, POSITIVE,
             msg="actors.hero.spells.recallinscription$useditemtracker", fade=_applied_fade,
             desc_args=lambda e, b: [b.state.item.model_fields["name"].default if b.state.item else "",
                                     turns(vc(b))]),),
    (flavour("natures_power", "nature's power", BI.NATURE_POWER, 8, POSITIVE,
             msg="actors.hero.abilities.huntress.naturespower$naturespowertracker"),),
    (flavour("revealed_area", "revealed area", BI.MIND_VISION, None, NEUTRAL, hardlight(0, 1, 1),
             "actors.buffs.revealedarea",
             fade=lambda e, b: max(0.0, (5.0 * talent(e, "seer_shot") - vc(b))
                                   / max(1.0, 5.0 * talent(e, "seer_shot")))),),
    (flavour("seer_shot_cooldown", "seer shot cooldown", lambda e, b: BI.NONE if e.has_buff("revealed_area") else BI.TIME,
             None, NEUTRAL, hardlight(0.7, 0.4, 0.7), "actors.hero.talent$seershotcooldown",
             fade=_cooldown_fade(20)),),
    (flavour("snipers_mark", "sniper's mark", BI.MARK, 4, POSITIVE, msg="actors.buffs.snipersmark"),),
    (flavour("spirit_form", "spirit form", BI.TRINITY_FORM, 20, POSITIVE, hardlight(0, 1, 0),
             "actors.hero.spells.spiritform$spiritformbuff",
             desc_args=lambda e, b: [str(b.state.effect or ""), turns(vc(b))]),),
    (flavour("followup_strike_tracker", "followup strike", BI.INVERT_MARK, None, POSITIVE,
             hardlight(0, 0.75, 1), "actors.hero.talent$followupstriketracker", fade=_tracker_fade),),
    (flavour("shuriken_instant_tracker", "shuriken cooldown", BI.THROWN_WEP, 20, NEUTRAL, hardlight(0.6, 0.6, 0.6),
             "items.weapon.missiles.shuriken$shurikeninstanttracker"),),
    (IconSpec("charged_shot", "charged", BI.DUEL_XBOW, POSITIVE,
              msg="items.weapon.melee.crossbow$chargedshot"),),
]

def _berserk_max_power(e) -> float:
    return 1.0 + BERSERK_MAX_POWER_PER_ENDLESS_RAGE * talent(e, "endless_rage")


def _berserk_tint(e, b):
    st = b.state
    if st.mode == RECOVERING:
        return hardlight(0, 0, 1)
    if st.mode == NORMAL and st.power < 1:
        return hardlight(1, 0.5, 0)
    return hardlight(1, 0, 0)


def _berserk_fade(e, b) -> float:
    st = b.state
    if st.mode == NORMAL:
        mx = _berserk_max_power(e)
        return (mx - st.power) / mx
    if st.mode == BERSERKING:
        return 1.0 - e.get_total_shield() / float(max_shield_boost(e))
    if st.level_recovery > 0:
        return st.level_recovery / (BERSERK_LEVEL_RECOVER_START - talent(e, "deathless_fury"))
    return st.turn_recovery / float(BERSERK_TURN_RECOVERY_START)


def _berserk_text(e, b) -> str:
    st = b.state
    if st.mode == NORMAL:
        return f"{int(st.power * 100)}%"
    if st.mode == BERSERKING:
        return str(e.get_total_shield())
    return str(int(st.level_recovery) if st.level_recovery > 0 else st.turn_recovery)


def _berserk_desc(e, b):
    st = b.state
    if st.mode == NORMAL:
        dmg = int(10000 * min(1.5, 1.0 + st.power / 2.0)) / 100.0 - 100.0
        boost = current_shield_boost(e, _preview(b))
        return [("angered_desc", [math.floor(st.power * 100.0), dmg, boost], "")]
    if st.mode == BERSERKING:
        return [("berserk_desc", [e.get_total_shield()], "")]
    turns_left = int(st.level_recovery) if st.level_recovery > 0 else st.turn_recovery
    return [("recovering_desc", [], ""), ("recovering_desc_turns", [turns_left], "\n\n")]


def _preview(b):
    return SimpleNamespace(state=BerserkState(power=b.state.power))


def _combo_tint(e, b):
    best = highest_combo_move(b.state.count)
    return hardlight_rgb(COMBO_TINTS[best]) if best is not None else None


COMBO_TINTS = {"clobber": 0x00FF00, "slam": 0xCCFF00, "parry": 0xFFFF00, "crush": 0xFFCC00, "fury": 0xFF0000}

SPECS += [
    (IconSpec("berserk", "angered", BI.BERSERK, POSITIVE, _berserk_tint, fade=_berserk_fade,
              text=_berserk_text, desc=_berserk_desc, msg="actors.buffs.berserk",
              name_key=lambda e, b: {NORMAL: "angered", BERSERKING: "berserk"}.get(b.state.mode, "recovering")),),
    (IconSpec("combo", "combo", BI.COMBO, POSITIVE, _combo_tint,
              fade=lambda e, b: max(0.0, (b.state.initial_combo_time - b.state.combo_time) / b.state.initial_combo_time),
              text=lambda e, b: str(int(b.state.combo_time)),
              desc_args=lambda e, b: [b.state.count, round(b.state.combo_time, 2)], msg="actors.buffs.combo"),),
    (IconSpec("endure", "endurance", lambda e, b: BI.NONE if b.state.enduring else BI.ARMOR, POSITIVE,
              hardlight(1, 0, 0), fade=lambda e, b: max(0.0, (10.0 - vc(b)) / 10.0),
              desc_args=lambda e, b: [b.state.damage_bonus, b.state.hits_left],
              msg="actors.hero.abilities.warrior.endure$enduretracker"), "endure_tracker"),
    (IconSpec("hold_fast", "hold fast", BI.ARMOR, POSITIVE, hardlight(1.9, 2.4, 3.25),
              desc_args=lambda e, b: [talent(e, "hold_fast"), 2 * talent(e, "hold_fast"),
                                      25 + 25 * talent(e, "hold_fast")],
              msg="actors.buffs.holdfast"),),
]

def _momentum_icon(e, b) -> int:
    s = b.state
    return BI.MOMENTUM if s.stacks > 0 or s.freerun_cooldown > 0 else BI.NONE


def _momentum_tint(e, b):
    s = b.state
    return hardlight(1, 1, 0) if s.freerun_cooldown == 0 or s.freerun_turns > 0 else hardlight(0.5, 0.5, 1)


def _momentum_fade(e, b) -> float:
    s = b.state
    if s.freerun_turns > 0:
        return (MOMENTUM_ICON_RUN_TURNS - s.freerun_turns) / MOMENTUM_ICON_RUN_TURNS
    if s.freerun_cooldown > 0:
        return s.freerun_cooldown / MOMENTUM_ICON_COOLDOWN_TURNS
    return 0.0


def _momentum_text(e, b) -> str:
    s = b.state
    if s.freerun_turns > 0:
        return str(s.freerun_turns)
    return str(s.freerun_cooldown) if s.freerun_cooldown > 0 else ""


def _momentum_desc(e, b):
    s = b.state
    if s.freerun_turns > 0:
        return [("running_desc", [s.freerun_turns], "")]
    if s.freerun_cooldown > 0:
        return [("resting_desc", [s.freerun_cooldown], "")]
    return [("momentum_desc", [s.stacks], "")]


def _momentum_name(e, b) -> str:
    s = b.state
    if s.freerun_turns > 0:
        return "running"
    return "resting" if s.freerun_cooldown > 0 else "momentum"


_PREP_TINTS = (hardlight(0, 1, 0), hardlight(1, 1, 0), hardlight(1, 0.6, 0), hardlight(1, 0, 0))


def _prep_level(b) -> int:
    return prep_level(b.state.turns_invis)


def _prep_desc(e, b):
    level = _prep_level(b)
    _req, dmg, rolls = PREP_LEVELS[level]
    ko = prep_ko_threshold(level, talent(e, "enhanced_lethality"))
    blink = prep_blink_range(level, talent(e, "assassins_reach"))
    parts = [("desc", [], ""), ("desc_dmg", [int(dmg * 100), int(ko * 100), int(ko * 20)], "\n\n")]
    if rolls > 1:
        parts.append(("desc_dmg_likely", [], " "))
    if blink > 0:
        parts.append(("desc_blink", [blink], "\n\n"))
    parts.append(("desc_invis_time", [b.state.turns_invis], "\n\n"))
    if level < len(PREP_LEVELS) - 1:
        parts.append(("desc_invis_next", [PREP_LEVELS[level + 1][0]], "\n"))
    return parts


SPECS += [
    (IconSpec("momentum", "momentum", _momentum_icon, POSITIVE, _momentum_tint, fade=_momentum_fade,
              text=_momentum_text, desc=_momentum_desc, msg="actors.buffs.momentum",
              name_key=_momentum_name),),
    (IconSpec("preparation", "preparation", BI.PREPARATION, POSITIVE, lambda e, b: _PREP_TINTS[_prep_level(b)],
              desc=_prep_desc, msg="actors.buffs.preparation"),),
    (IconSpec("cloak_stealth", "cloaked", BI.INVISIBLE, POSITIVE, brightness(0.6),
              fade=lambda e, b: (CLOAK_TURNS_PER_CHARGE - b.state.turns_to_cost) / CLOAK_TURNS_PER_CHARGE,
              text=lambda e, b: str(b.state.turns_to_cost), desc_args=lambda e, b: [b.state.turns_to_cost],
              msg="items.artifacts.cloakofshadows$cloakstealth"),),
]


def _seal_shielding(e) -> int:
    shield = e.get_shield(SEAL_SHIELD)
    return int(shield.amount) if shield else 0


def _seal_icon(e, b) -> int:
    if b.state.cooldown != 0 or _seal_shielding(e) > 0:
        return BI.SEAL_SHIELD
    return BI.NONE


def _seal_tint(e, b):
    if b.state.cooldown > 0 and _seal_shielding(e) == 0:
        return brightness(0.3)
    if b.state.cooldown < 0:
        return invert()
    return None


def _seal_fade(e, b) -> float:
    cooldown = b.state.cooldown
    if _seal_shielding(e) > 0:
        return gate(1.0 - _seal_shielding(e) / float(max(1, b.state.initial_shield)))
    if cooldown > 0:
        return gate(cooldown / float(BROKEN_SEAL_COOLDOWN_START))
    if cooldown < 0:
        return gate((BROKEN_SEAL_COOLDOWN_START + cooldown) / float(BROKEN_SEAL_COOLDOWN_START))
    return 0.0


def _seal_text(e, b) -> str:
    if _seal_shielding(e) > 0:
        return str(_seal_shielding(e))
    return str(b.state.cooldown) if b.state.cooldown != 0 else ""


def _seal_desc(e, b):
    cooldown = b.state.cooldown
    if _seal_shielding(e) > 0:
        return [("desc_active", [_seal_shielding(e), cooldown], "")]
    if cooldown < 0:
        return [("desc_negative_cooldown", [cooldown], "")]
    return [("desc_cooldown", [cooldown], "")]


SPECS += [
    (IconSpec("seal_shield", "Warrior Shield", _seal_icon, POSITIVE, _seal_tint, fade=_seal_fade,
              text=_seal_text, desc=_seal_desc, msg="items.brokenseal$warriorshield"), "warrior_shield"),
]

for entry in SPECS:
    spec, *types = entry
    register_buff(spec, *types)
