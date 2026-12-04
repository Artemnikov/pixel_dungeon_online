# Copyright (C) 2026 ArtemNikov
#
"""Icon specs for SPD buffs whose state the port keeps in entity fields
rather than in a `Buff` (Hunger, Healing, Berserk, Combo, WarriorShield...)."""

from __future__ import annotations

import math
from types import SimpleNamespace

from app.engine.game.buff_icons.core import max_hp
from app.engine.game.buff_icons.registry import register_field
from app.engine.game.buff_icons.spec import (
    BI, NEUTRAL, POSITIVE, IconSpec, brightness, gate, hardlight,
    turns,
)

HUNGRY = 300.0
STARVING = 450.0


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


# --- Fury / LockedFloor -----------------------------------------------------

register_field(lambda e: _src() if getattr(e, "has_fury", False) else None, IconSpec(
    "fury", "furious", BI.FURY, POSITIVE, msg="actors.buffs.fury"), players_only=False)

register_field(lambda e: _src() if getattr(e, "locked_floor_left", None) is not None else None, IconSpec(
    "locked_floor", "floor is locked", BI.LOCKED_FLOOR, NEUTRAL, msg="actors.buffs.lockedfloor"))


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
