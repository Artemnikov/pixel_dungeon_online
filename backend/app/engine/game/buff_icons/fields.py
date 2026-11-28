# Copyright (C) 2026 ArtemNikov
#
"""Icon specs for SPD buffs whose state the port keeps in entity fields
rather than in a `Buff` (Hunger, Healing, Berserk, Combo, WarriorShield...)."""

from __future__ import annotations

import math
from types import SimpleNamespace

from app.engine.game.buff_icons.core import max_hp, talent
from app.engine.game.buff_icons.registry import register_field
from app.engine.game.buff_icons.spec import (
    BI, NEGATIVE, NEUTRAL, POSITIVE, IconSpec, brightness, gate, hardlight, hardlight_rgb,
    invert, turns,
)

HUNGRY = 300.0
STARVING = 450.0
SEAL_COOLDOWN_START = 150
BERSERK_TURN_RECOVERY_START = 100
COMBO_MOVES = ((2, 0x00FF00), (4, 0xCCFF00), (6, 0xFFFF00), (8, 0xFFCC00), (10, 0xFF0000))
PREP_LEVELS = ((1, 0.10, 1), (3, 0.20, 1), (5, 0.35, 2), (9, 0.50, 3))
CLOAK_TURNS_TO_COST = 4.0


def _subclass(e) -> str:
    info = getattr(e, "subclass_info", None)
    sub = getattr(info, "subclass", None) if info is not None else None
    return getattr(sub, "value", sub) or ""


def _src(**kw):
    return SimpleNamespace(**kw)


# --- Hunger ------------------------------------------------------------------

def _hunger(e):
    level = float(getattr(e, "hunger", 0.0) or 0.0)
    return _src(level=level) if level >= HUNGRY else None


register_field(_hunger, IconSpec(
    "hunger", "hungry", lambda e, s: BI.HUNGER if s.level < STARVING else BI.STARVATION, NEUTRAL,
    name_key=lambda e, s: "hungry" if s.level < STARVING else "starving",
    desc=lambda e, s: [("desc_intro_hungry" if s.level < STARVING else "desc_intro_starving", [], ""),
                       ("desc", [], "")],
    msg="actors.buffs.hunger"))


# --- Healing / AquaHealing ------------------------------------------------

def _healing(e):
    left = float(getattr(e, "heal_left", 0.0) or 0.0)
    return _src(left=left) if left > 0 else None


def _healing_this_tick(e, s) -> int:
    pct = float(getattr(e, "heal_pct_per_tick", 0.0) or 0.0)
    flat = float(getattr(e, "heal_flat_per_tick", 0.0) or 0.0)
    return int(min(max(1, round(s.left * pct) + flat), s.left))


register_field(_healing, IconSpec(
    "healing", "healing", BI.HEALING, POSITIVE, text=lambda e, s: str(int(math.ceil(s.left))),
    desc_args=lambda e, s: [_healing_this_tick(e, s), int(math.ceil(s.left))],
    msg="actors.buffs.healing"))


def _aqua(e):
    left = float(getattr(e, "aqua_heal_left", 0.0) or 0.0)
    return _src(left=left) if left > 0 else None


def _aqua_fade(e, s) -> float:
    mx = float(round(max_hp(e) * 1.5))
    return max(0.0, (mx - s.left) / mx) if mx > 0 else 0.0


register_field(_aqua, IconSpec(
    "aqua_healing", "aquatic healing", BI.HEALING, POSITIVE, hardlight(0, 0.75, 0.75),
    fade=_aqua_fade, text=lambda e, s: str(int(math.ceil(s.left))),
    desc_args=lambda e, s: [int(math.ceil(s.left))],
    msg="items.potions.elixirs.elixirofaquaticrejuvenation$aquahealing"))


# --- Berserk -----------------------------------------------------------------

def _berserk(e):
    if _subclass(e) != "berserker":
        return None
    power = float(getattr(e, "berserk_power", 0.0) or 0.0)
    if getattr(e, "berserk_active", False):
        state = "berserk"
    elif int(getattr(e, "berserk_cooldown", 0) or 0) > 0:
        state = "recovering"
    elif power > 0:
        state = "normal"
    else:
        return None
    shield = e.get_shield("berserk") if hasattr(e, "get_shield") else None
    return _src(state=state, power=power, shielding=int(shield.amount) if shield else 0,
                recovery=int(getattr(e, "berserk_cooldown", 0) or 0))


def _berserk_max_shield(e) -> int:
    armor = getattr(getattr(e, "belongings", None), "armor", None)
    base = 8
    if armor is not None:
        base += 2 * int(getattr(armor, "level", 0) or 0)
    return base * 3


def _berserk_tint(e, s):
    if s.state == "recovering":
        return hardlight(0, 0, 1)
    if s.state == "normal" and s.power < 1:
        return hardlight(1, 0.5, 0)
    return hardlight(1, 0, 0)


def _berserk_fade(e, s) -> float:
    if s.state == "normal":
        mx = 1.0 + 0.1667 * talent(e, "endless_rage")
        return (mx - s.power) / mx
    if s.state == "berserk":
        return 1.0 - s.shielding / float(_berserk_max_shield(e))
    return s.recovery / float(BERSERK_TURN_RECOVERY_START)


def _berserk_text(e, s) -> str:
    if s.state == "normal":
        return f"{int(s.power * 100)}%"
    if s.state == "berserk":
        return str(s.shielding)
    return str(s.recovery)


def _berserk_desc(e, s):
    if s.state == "normal":
        dmg = int(10000 * min(1.5, 1.0 + s.power / 2.0)) / 100.0 - 100.0
        boost = int(e.get_berserk_shield_amount()) if hasattr(e, "get_berserk_shield_amount") else 0
        return [("angered_desc", [math.floor(s.power * 100.0), dmg, boost], "")]
    if s.state == "berserk":
        return [("berserk_desc", [s.shielding], "")]
    return [("recovering_desc", [], ""), ("recovering_desc_turns", [s.recovery], "\n\n")]


register_field(_berserk, IconSpec(
    "berserk", "angered", BI.BERSERK, POSITIVE, _berserk_tint, fade=_berserk_fade,
    text=_berserk_text, desc=_berserk_desc, msg="actors.buffs.berserk",
    name_key=lambda e, s: {"normal": "angered", "berserk": "berserk"}.get(s.state, "recovering")))


# --- Fury / LockedFloor -----------------------------------------------------

register_field(lambda e: _src() if getattr(e, "has_fury", False) else None, IconSpec(
    "fury", "furious", BI.FURY, POSITIVE, msg="actors.buffs.fury"), players_only=False)

register_field(lambda e: _src() if getattr(e, "locked_floor_left", None) is not None else None, IconSpec(
    "locked_floor", "floor is locked", BI.LOCKED_FLOOR, NEUTRAL, msg="actors.buffs.lockedfloor"))


# --- BrokenSeal.WarriorShield ---------------------------------------------

def _seal(e):
    if not getattr(e, "seal_affixed", False):
        return None
    shield = e.get_shield("broken_seal") if hasattr(e, "get_shield") else None
    return _src(shielding=int(shield.amount) if shield else 0,
                cooldown=int(getattr(e, "seal_cooldown", 0) or 0),
                initial=int(getattr(e, "seal_initial_shield", 0) or 0))


def _seal_icon(e, s) -> int:
    if s.cooldown > 0 or s.shielding > 0 or s.cooldown < 0:
        return BI.SEAL_SHIELD
    return BI.NONE


def _seal_tint(e, s):
    if s.cooldown > 0 and s.shielding == 0:
        return brightness(0.3)
    if s.cooldown < 0:
        return invert()
    return None


def _seal_fade(e, s) -> float:
    if s.shielding > 0:
        return gate(1.0 - s.shielding / float(max(1, s.initial)))
    if s.cooldown > 0:
        return gate(s.cooldown / float(SEAL_COOLDOWN_START))
    if s.cooldown < 0:
        return gate((SEAL_COOLDOWN_START + s.cooldown) / float(SEAL_COOLDOWN_START))
    return 0.0


def _seal_text(e, s) -> str:
    if s.shielding > 0:
        return str(s.shielding)
    if s.cooldown != 0:
        return str(s.cooldown)
    return ""


def _seal_desc(e, s):
    if s.shielding > 0:
        return [("desc_active", [s.shielding, s.cooldown], "")]
    if s.cooldown < 0:
        return [("desc_negative_cooldown", [s.cooldown], "")]
    return [("desc_cooldown", [s.cooldown], "")]


register_field(_seal, IconSpec(
    "seal_shield", "Warrior Shield", _seal_icon, POSITIVE, _seal_tint, fade=_seal_fade,
    text=_seal_text, desc=_seal_desc, msg="items.brokenseal$warriorshield"))


# --- Combo (Gladiator) -------------------------------------------------------

def _combo(e):
    if _subclass(e) != "gladiator":
        return None
    t = float(getattr(e, "combo_timer", 0.0) or 0.0)
    count = int(getattr(e, "combo_count", 0) or 0)
    if t <= 0 or count <= 0:
        return None
    initial = float(getattr(e, "combo_initial_time", 0.0) or 0.0) or max(5.0, t)
    return _src(time=t, count=count, initial=initial)


def _combo_tint(e, s):
    best = None
    for req, color in COMBO_MOVES:
        if s.count >= req:
            best = color
    return hardlight_rgb(best) if best is not None else None


register_field(_combo, IconSpec(
    "combo", "combo", BI.COMBO, POSITIVE, _combo_tint,
    fade=lambda e, s: max(0.0, (s.initial - s.time) / s.initial),
    text=lambda e, s: str(int(s.time)),
    desc_args=lambda e, s: [s.count, round(s.time, 2)], msg="actors.buffs.combo"))


# --- Momentum (Freerunner) ---------------------------------------------------

def _momentum(e):
    if _subclass(e) != "freerunner":
        return None
    stacks = int(getattr(e, "momentum_stacks", 0) or 0)
    run = turns(float(getattr(e, "freerun_seconds", 0.0) or 0.0))
    cooldown = turns(float(getattr(e, "freerun_cooldown", 0.0) or 0.0))
    if stacks <= 0 and cooldown <= 0 and run <= 0:
        return None
    return _src(stacks=stacks, run=run, cooldown=cooldown)


def _momentum_desc(e, s):
    if s.run > 0:
        return [("running_desc", [s.run], "")]
    if s.cooldown > 0:
        return [("resting_desc", [s.cooldown], "")]
    return [("momentum_desc", [s.stacks], "")]


register_field(_momentum, IconSpec(
    "momentum", "momentum", BI.MOMENTUM, POSITIVE,
    lambda e, s: hardlight(1, 1, 0) if (s.cooldown == 0 or s.run > 0) else hardlight(0.5, 0.5, 1),
    fade=lambda e, s: (20 - s.run) / 20.0 if s.run > 0 else (s.cooldown / 30.0 if s.cooldown > 0 else 0.0),
    text=lambda e, s: str(s.run) if s.run > 0 else (str(s.cooldown) if s.cooldown > 0 else ""),
    desc=_momentum_desc, msg="actors.buffs.momentum",
    name_key=lambda e, s: "running" if s.run > 0 else ("resting" if s.cooldown > 0 else "momentum")))


# --- MonkEnergy (Monk) ----------------------------------------------------

def _monk(e):
    if _subclass(e) != "monk":
        return None
    cap = int(e.get_max_monk_energy()) if hasattr(e, "get_max_monk_energy") else 0
    cooldown = int(getattr(e, "monk_cooldown", 0) or 0)
    return _src(energy=float(getattr(e, "monk_energy", 0.0) or 0.0), cap=cap, cooldown=cooldown)


def _monk_desc(e, s):
    parts = [("desc", [int(s.energy), s.cap], "")]
    if s.cooldown > 0:
        parts.append(("desc_cooldown", [s.cooldown], "\n\n"))
    return parts


register_field(_monk, IconSpec(
    "monk_energy", "energy", BI.MONK_ENERGY, POSITIVE,
    lambda e, s: hardlight(0.33, 0.33, 1) if s.cooldown > 0 else None,
    fade=lambda e, s: gate(s.cooldown / 5.0),
    text=lambda e, s: str(s.cooldown) if s.cooldown > 0 else "",
    desc=_monk_desc, msg="actors.buffs.monkenergy"))


# --- Preparation (Assassin) ---------------------------------------------------

def _prep(e):
    if _subclass(e) != "assassin":
        return None
    secs = float(getattr(e, "prep_seconds", 0.0) or 0.0)
    if secs <= 0:
        return None
    turns_invis = int(secs)
    level = 0
    for i, (req, _b, _r) in enumerate(PREP_LEVELS):
        if turns_invis >= req:
            level = i
    return _src(turns=turns_invis, level=level)


def _prep_desc(e, s):
    from app.engine.systems.rogue_prep import PREP_BLINK_RANGES, PREP_KO_THRESHOLDS
    _req, dmg, rolls = PREP_LEVELS[s.level]
    ko = PREP_KO_THRESHOLDS[s.level][min(3, talent(e, "enhanced_lethality"))]
    blink = PREP_BLINK_RANGES[s.level][min(3, talent(e, "assassins_reach"))]
    parts = [("desc", [], ""), ("desc_dmg", [int(dmg * 100), int(ko * 100), int(ko * 20)], "\n\n")]
    if rolls > 1:
        parts.append(("desc_dmg_likely", [], " "))
    if blink > 0:
        parts.append(("desc_blink", [blink], "\n\n"))
    parts.append(("desc_invis_time", [s.turns], "\n\n"))
    if s.level < len(PREP_LEVELS) - 1:
        parts.append(("desc_invis_next", [PREP_LEVELS[s.level + 1][0]], "\n"))
    return parts


_PREP_TINTS = (hardlight(0, 1, 0), hardlight(1, 1, 0), hardlight(1, 0.6, 0), hardlight(1, 0, 0))

register_field(_prep, IconSpec(
    "preparation", "preparation", BI.PREPARATION, POSITIVE, lambda e, s: _PREP_TINTS[s.level],
    desc=_prep_desc, msg="actors.buffs.preparation"))


# --- CloakOfShadows.cloakStealth ---------------------------------------------

def _cloak(e):
    if not getattr(e, "cloak_stealth_active", False):
        return None
    from app.engine.game.rogue import CLOAK_DRAIN_INTERVAL
    accum = float(getattr(e, "_cloak_drain_accum", 0.0) or 0.0)
    return _src(turns_to_cost=turns(CLOAK_DRAIN_INTERVAL - accum))


register_field(_cloak, IconSpec(
    "cloak_stealth", "cloaked", BI.INVISIBLE, POSITIVE, brightness(0.6),
    fade=lambda e, s: (CLOAK_TURNS_TO_COST - s.turns_to_cost) / CLOAK_TURNS_TO_COST,
    text=lambda e, s: str(s.turns_to_cost), desc_args=lambda e, s: [s.turns_to_cost],
    msg="items.artifacts.cloakofshadows$cloakstealth"))


# --- Duelist / Cleric ability state -----------------------------------------

register_field(lambda e: _src() if getattr(e, "brawler_stance", False) else None, IconSpec(
    "brawlers_stance", "brawler's stance", BI.DUEL_BRAWL, POSITIVE,
    msg="items.rings.ringofforce$brawlersstance"))


def _duel(e):
    if not getattr(e, "duel_mode_active", False):
        return None
    return _src(left=turns(float(getattr(e, "duel_mode_turns_left", 0.0) or 0.0)))


register_field(_duel, IconSpec(
    "duel_participant", "duel participant", BI.CHALLENGE, NEUTRAL,
    fade=lambda e, s: max(0.0, (10.0 - s.left) / 10.0), text=lambda e, s: str(s.left),
    desc_args=lambda e, s: [s.left], msg="actors.hero.abilities.duelist.challenge$duelparticipant"))


def _ascended(e):
    if not getattr(e, "ascended_form_active", False):
        return None
    shield = e.get_shield("ascended_form") if hasattr(e, "get_shield") else None
    return _src(left=float(getattr(e, "ascended_form_timer", 0.0) or 0.0),
                shielding=int(shield.amount) if shield else 0)


register_field(_ascended, IconSpec(
    "ascended_form", "ascended form", BI.ASCEND, POSITIVE,
    fade=lambda e, s: max(0.0, (10.0 - s.left) / 10.0), text=lambda e, s: str(int(s.left)),
    desc_args=lambda e, s: [s.shielding, int(s.left)],
    msg="actors.hero.abilities.cleric.ascendedform$ascendbuff"))


def _priest_cd(e):
    left = float(getattr(e, "guiding_light_priest_cd", 0.0) or 0.0)
    return _src(remaining=left) if left > 0 else None


register_field(_priest_cd, IconSpec(
    "guiding_light_priest_cooldown", "Guiding Light", BI.ILLUMINATED, NEUTRAL, brightness(0.5),
    fade=lambda e, s: max(0.0, s.remaining / 50.0), text=lambda e, s: str(turns(s.remaining)),
    desc_args=lambda e, s: [turns(s.remaining)],
    msg="actors.hero.spells.guidinglight$guidinglightpriestcooldown"))


def _swift_equip(e):
    left = float(getattr(e, "swift_equip_cooldown", 0.0) or 0.0)
    return _src(remaining=left, second=int(getattr(e, "swift_equip_charges", 0) or 0) > 0) if left > 0 else None


register_field(_swift_equip, IconSpec(
    "swift_equip_cooldown", "swift equip cooldown", BI.TIME, NEUTRAL,
    lambda e, s: hardlight(0.85, 0, 1.0) if s.second else hardlight(0.35, 0, 0.7),
    fade=lambda e, s: gate(s.remaining / 20.0), text=lambda e, s: str(turns(s.remaining)),
    desc_args=lambda e, s: [turns(s.remaining)], msg="actors.hero.talent$swiftequipcooldown"))


register_field(lambda e: _src() if getattr(e, "patient_strike_ready", False) else None, IconSpec(
    "patient_strike", "patient strike", BI.TIME, POSITIVE, hardlight(0.5, 0, 1),
    msg="actors.hero.talent$patientstriketracker"))


def _endure_bonus(e):
    if getattr(e, "has_buff", None) and e.has_buff("endure_tracker"):
        return None
    hits = int(getattr(e, "endure_hits_left", 0) or 0)
    if hits <= 0:
        return None
    return _src(bonus=int(getattr(e, "endure_damage_bonus", 0.0) or 0.0), hits=hits)


register_field(_endure_bonus, IconSpec(
    "endure", "endurance", BI.ARMOR, POSITIVE, hardlight(1, 0, 0),
    desc_args=lambda e, s: [s.bonus, s.hits], msg="actors.hero.abilities.warrior.endure$enduretracker"))


# --- Kinetic.ConservedDamage --------------------------------------------------

def _kinetic(e):
    dmg = float(getattr(e, "conserved_damage", 0) or 0)
    return _src(preserved=dmg) if dmg > 0 else None


def _kinetic_tint(e, s):
    p = s.preserved
    if p >= 10:
        return hardlight(1, 0, 0)
    if p >= 5:
        return hardlight(1, 1 - (p - 5) * 0.2, 0)
    return hardlight(1, 1, 1 - p * 0.2)


register_field(_kinetic, IconSpec(
    "conserved_damage", "conserved damage", BI.WEAPON, POSITIVE, _kinetic_tint,
    text=lambda e, s: str(int(math.ceil(s.preserved))), desc_args=lambda e, s: [int(math.ceil(s.preserved))],
    msg="items.weapon.enchantments.kinetic$conserveddamage"))


# --- ShieldBuffs kept in the entity shield list -----------------------------

def _shield(name):
    def extract(e):
        shield = e.get_shield(name) if hasattr(e, "get_shield") else None
        return _src(shielding=int(shield.amount)) if shield is not None and shield.amount > 0 else None
    return extract


register_field(_shield("barrier"), IconSpec(
    "barrier", "barrier", BI.ARMOR, POSITIVE, hardlight(0.5, 1, 2),
    text=lambda e, s: str(s.shielding), desc_args=lambda e, s: [s.shielding],
    msg="actors.buffs.barrier"), players_only=False)

register_field(_shield("block"), IconSpec(
    "block", "blocking", BI.ARMOR, POSITIVE, hardlight(0.5, 1, 2),
    desc_args=lambda e, s: [s.shielding, 0], msg="items.weapon.enchantments.blocking$blockbuff"))


# --- CapeOfThorns.Thorns ------------------------------------------------------

def _thorns(e):
    from app.engine.game.cape_of_thorns import worn_cape
    cape = worn_cape(e)
    return _src(cooldown=int(cape.cooldown)) if cape is not None and cape.cooldown > 0 else None


register_field(_thorns, IconSpec(
    "thorns", "thorns", BI.THORNS, NEUTRAL, text=lambda e, s: "",
    desc_args=lambda e, s: [s.cooldown], msg="items.artifacts.capeofthorns$thorns"))


# --- TalismanOfForesight.Foresight -----------------------------------------

def _talisman(e):
    art = e.belongings.artifact
    if art is None or getattr(art, "kind", "") != "talisman_of_foresight" or not getattr(art, "warn", False):
        return None
    return _src()


register_field(_talisman, IconSpec(
    "talisman_foresight", "foresight", BI.FORESIGHT, NEUTRAL,
    msg="items.artifacts.talismanofforesight$foresight"))
