# Copyright (C) 2026 ArtemNikov
#
"""Icon specs for SPD talent, spell, armor-ability and weapon-ability buffs
that live in a port `Buff`."""

from __future__ import annotations

from app.engine.game.buff_icons.core import _applied_fade, talent
from app.engine.game.buff_icons.registry import register_buff
from app.engine.game.buff_icons.spec import (
    BI, NEUTRAL, POSITIVE, IconSpec, flavour, gate, hardlight, turns, vc,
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


SPECS = [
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
    (flavour("shield_of_light_tracker", "shield of light", BI.LIGHT_SHIELD, 5, POSITIVE,
             msg="actors.hero.spells.shieldoflight$shieldoflighttracker"),),
    (flavour("empowered_strike", "body form", BI.TRINITY_FORM, None, POSITIVE, hardlight(1, 0, 0),
             "actors.hero.spells.bodyform$bodyformbuff", fade=_applied_fade),),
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
    (flavour("guard_tracker", "guarding", BI.DUEL_GUARD, 5, POSITIVE,
             msg="items.weapon.melee.roundshield$guardtracker"),),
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
    (flavour("power_of_many", "power of many", BI.MANY_POWER, 100, POSITIVE,
             msg="actors.hero.abilities.cleric.powerofmany$powerbuff"),),
    (flavour("beaming_ray_boost", "beaming ray boost", BI.HOLY_WEAPON, 10, POSITIVE,
             msg="actors.hero.spells.beamingray$beamingrayboost"),),
    (flavour("used_item_tracker", "recall inscription", BI.GLYPH_RECALL, None, POSITIVE,
             msg="actors.hero.spells.recallinscription$useditemtracker", fade=_applied_fade,
             desc_args=lambda e, b: [str((getattr(e, "last_used_inscription", None) or {}).get("kind", "")),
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
             desc_args=lambda e, b: [str(b.source_id or ""), turns(vc(b))]),),
    (flavour("followup_strike_tracker", "followup strike", BI.INVERT_MARK, None, POSITIVE,
             hardlight(0, 0.75, 1), "actors.hero.talent$followupstriketracker", fade=_tracker_fade),),
    (flavour("shuriken_instant_tracker", "shuriken cooldown", BI.THROWN_WEP, 20, NEUTRAL, hardlight(0.6, 0.6, 0.6),
             "items.weapon.missiles.shuriken$shurikeninstanttracker"),),
    (IconSpec("charged_shot", "charged", BI.DUEL_XBOW, POSITIVE,
              msg="items.weapon.melee.crossbow$chargedshot"),),
]

for entry in SPECS:
    spec, *types = entry
    register_buff(spec, *types)
