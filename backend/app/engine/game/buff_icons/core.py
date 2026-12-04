# Copyright (C) 2026 ArtemNikov
#
"""Icon specs for SPD `actors/buffs/*` buffs that live in a port `Buff`."""

from __future__ import annotations

from app.engine.entities.buff_type import buff_type
from app.engine.game.barkskin import arcane_armor_level, barkskin_level, decaying_level
from app.engine.game.buff_icons.registry import register_buff
from app.engine.game.buff_icons.spec import (
    BI, NEGATIVE, NEUTRAL, POSITIVE, IconSpec, brightness, flavour, hardlight, std_fade, turns,
    turns_arg, turns_text, vc,
)


def talent(e, name: str) -> int:
    info = getattr(e, "talent_info", None)
    return info.level(name) if info is not None else 0


def hero_lvl(e) -> int:
    return int(getattr(e, "level", 1) or 1)


def max_hp(e) -> int:
    fn = getattr(e, "get_total_max_hp", None)
    return int(fn() if fn else getattr(e, "max_hp", 1) or 1)


def lvl(e, b) -> int:
    return int(b.level)


def lvl_text(e, b) -> str:
    return str(int(b.level))


left_text = turns_text
left_fade = std_fade


def _ascension_tint(e, b):
    stacks = b.level / 2.0
    if stacks < 2:
        return hardlight(0.5, 1, 0)
    if stacks < 4:
        return hardlight(1, 1, 0)
    if stacks < 6:
        return hardlight(1, 0.67, 0)
    if stacks < 8:
        return hardlight(1, 0.33, 0)
    return hardlight(1, 0, 0)


def _ascension_desc(e, b):
    stacks = b.level / 2.0
    parts = [("desc", [], "")]
    if stacks < 2:
        parts.append(("desc_clear", [], "\n\n"))
        return parts
    sep = "\n\n"
    for need, key in ((2, "desc_beckon"), (4, "desc_haste"), (6, "desc_slow"), (8, "desc_damage")):
        if stacks >= need:
            parts.append((key, [], sep))
            sep = "\n"
    return parts


def _barkskin_fade(e, b) -> float:
    if getattr(e, "type", None) != "player":
        return 0.0
    mx = float(hero_lvl(e) * talent(e, "barkskin") // 2)
    mx = max(mx, float(2 + hero_lvl(e) // 3))
    return max(0.0, (mx - barkskin_level(e)) / mx)


def _arcane_armor_fade(e, b) -> float:
    if getattr(e, "type", None) != "player":
        return 0.0
    mx = float(hero_lvl(e) // 2 + 5)
    return (mx - arcane_armor_level(e)) / mx


def _chill_args(e, b):
    speed = buff_type("chill").time_scale(e, b)
    return [turns(vc(b)), round((1.0 - speed) * 100.0, 2)]


def _earthroot_args(e, b):
    depth = int(getattr(e, "floor_id", 1) or 1)
    return [(depth + 5) // 2, int(b.level)]


def _salt_mult(e) -> float:
    from app.engine.entities.trinkets import SaltCube, trinket_level
    try:
        return SaltCube.hunger_gain_multiplier(trinket_level(e, "salt_cube"))
    except Exception:
        return 1.0


def _well_fed_left(e, b) -> int:
    return int(vc(b) / _salt_mult(e)) + 1


def _aggression_fade(e, b) -> float:
    d = 20.0
    if getattr(e, "is_boss", False) or getattr(e, "is_miniboss", False):
        d = d / 4.0
    return max(0.0, (d - vc(b)) / d)


def _next_decay(e, b) -> float:
    """visualcooldown() of a level-decaying buff: time until it next acts."""
    lvl = decaying_level(e, b.type)
    return max(0.0, vc(b) - max(0, lvl - 1) * float(b.interval or 1.0))


def _atg(b) -> int:
    return 8 + 4 * b.state.wand_level


def _applied_fade(e, b) -> float:
    d = float(b.duration or 0.0)
    return max(0.0, (d - vc(b)) / d) if d > 0 else 0.0


SPECS = [
    (flavour("adrenaline", "adrenaline", BI.UPGRADE, 10, POSITIVE, hardlight(1, 0, 0), "actors.buffs.adrenaline"),),
    (IconSpec("adrenaline_surge", "strength boost", BI.UPGRADE, POSITIVE, hardlight(1, 0.5, 0),
              fade=lambda e, b: max(0.0, (200.0 - _next_decay(e, b)) / 200.0),
              text=lambda e, b: str(turns(_next_decay(e, b))),
              desc_args=lambda e, b: [decaying_level(e, "adrenaline_surge"), turns(_next_decay(e, b))],
              msg="actors.buffs.adrenalinesurge"),),
    (flavour("amok", "amok", BI.AMOK, None, NEGATIVE, msg="actors.buffs.amok"),),
    (IconSpec("arcane_armor", "arcane armor", BI.ARMOR, POSITIVE, hardlight(1, 0.5, 2),
              fade=_arcane_armor_fade, text=lambda e, b: str(arcane_armor_level(e)),
              desc_args=lambda e, b: [arcane_armor_level(e), turns(_next_decay(e, b))], msg="actors.buffs.arcanearmor"),),
    (IconSpec("artifact_recharge", "artifact recharging", BI.RECHARGING, POSITIVE, hardlight(0, 1, 0),
              fade=left_fade(30), text=left_text, desc_args=turns_arg, msg="actors.buffs.artifactrecharge"),),
    (IconSpec("ascension", "amulet's curse", BI.AMULET, NEUTRAL, _ascension_tint, level=lvl,
              desc=_ascension_desc, msg="actors.buffs.ascensionchallenge"),),
    (IconSpec("barkskin", "barkskin", BI.BARKSKIN, POSITIVE, fade=_barkskin_fade,
              text=lambda e, b: str(barkskin_level(e)),
              desc_args=lambda e, b: [barkskin_level(e), turns(_next_decay(e, b))], msg="actors.buffs.barkskin"),),
    (IconSpec("bleeding", "bleeding", BI.BLEEDING, NEGATIVE, text=lvl_text,
              desc_args=lambda e, b: [int(b.level)], msg="actors.buffs.bleeding"),),
    (flavour("bless", "blessed", BI.BLESS, 30, POSITIVE, msg="actors.buffs.bless"),),
    (flavour("blindness", "blinded", BI.BLINDNESS, 10, NEGATIVE, msg="actors.buffs.blindness"), "blindness", "blinded"),
    (flavour("blob_immunity", "purification barrier", BI.IMMUNITY, 20, POSITIVE, msg="actors.buffs.blobimmunity"),),
    (IconSpec("burning", "burning", BI.FIRE, NEGATIVE, fade=left_fade(8), text=left_text,
              desc_args=turns_arg, msg="actors.buffs.burning"),),
    (flavour("charm", "charmed", BI.HEART, 10, NEGATIVE, msg="actors.buffs.charm"),),
    (flavour("chill", "chilled", BI.FROST, 10, NEGATIVE, msg="actors.buffs.chill", desc_args=_chill_args), "chill", "chilled"),
    (IconSpec("corrosion", "corrosion", BI.POISON, NEGATIVE, hardlight(1, 0.5, 0),
              text=lambda e, b: str(int(b.state.damage or b.level)),
              desc_args=lambda e, b: [turns(vc(b)), int(b.state.damage or b.level)],
              msg="actors.buffs.corrosion"),),
    (IconSpec("corruption", "corrupted", BI.CORRUPT, NEGATIVE, msg="actors.buffs.corruption"),),
    (flavour("cripple", "crippled", BI.CRIPPLE, 10, NEGATIVE, msg="actors.buffs.cripple"), "cripple", "crippled"),
    (flavour("daze", "dazed", BI.DAZE, 5, NEGATIVE, msg="actors.buffs.daze"),),
    (flavour("degrade", "degraded", BI.DEGRADE, None, NEGATIVE, msg="actors.buffs.degrade",
             fade=lambda e, b: (30.0 - vc(b)) / 30.0),),
    (IconSpec("doom", "doomed", BI.CORRUPT, NEGATIVE, msg="actors.buffs.doom"),),
    (IconSpec("dread", "dread", BI.TERROR, NEGATIVE, hardlight(1, 0, 0), fade=left_fade(20),
              text=left_text, desc_args=turns_arg, msg="actors.buffs.dread"),),
    (flavour("drowsy", "drowsy", BI.DROWSY, 5, NEUTRAL, msg="actors.buffs.drowsy"),),
    (IconSpec("fire_imbue", "imbued with fire", BI.IMBUE, POSITIVE, hardlight(2, 0.75, 0),
              fade=left_fade(50), text=left_text, desc_args=turns_arg, msg="actors.buffs.fireimbue"),),
    (flavour("foresight", "foresight", BI.FORESIGHT, 400, POSITIVE, msg="actors.buffs.foresight"),),
    (flavour("frost_imbue", "imbued with frost", BI.IMBUE, 50, POSITIVE, hardlight(0, 2, 3), "actors.buffs.frostimbue"),),
    (flavour("frost", "frozen", BI.FROST, 10, NEGATIVE, hardlight(0, 0.75, 1), "actors.buffs.frost"), "frost", "frozen"),
    (flavour("haste", "haste", BI.HASTE, 20, POSITIVE, hardlight(1, 0.8, 0), "actors.buffs.haste"),),
    (IconSpec("greater_haste", "greater haste", BI.HASTE, POSITIVE, hardlight(1, 0.3, 0),
              fade=lambda e, b: max(0.0, ((1 + 2 * talent(e, "lethal_haste")) - b.level)
                                    / float(1 + 2 * talent(e, "lethal_haste"))),
              text=lvl_text, desc_args=lambda e, b: [int(b.level)], msg="actors.buffs.greaterhaste"),),
    (flavour("enhanced_rings", "enhanced rings", BI.UPGRADE, None, NEUTRAL, hardlight(0, 1, 0),
             "actors.buffs.enhancedrings",
             fade=lambda e, b: max(0.0, (3.0 * talent(e, "enhanced_rings") - vc(b))
                                   / max(1.0, 3.0 * talent(e, "enhanced_rings")))),),
    (flavour("cleanse", "cleansed", BI.IMMUNITY, 5, POSITIVE, hardlight(1, 0, 2),
             "items.potions.exotic.potionofcleansing$cleanse"),),
    (IconSpec("ht_boost", "health boost", BI.HEALING, POSITIVE, hardlight(1, 0.5, 0),
              fade=lambda e, b: (5.0 - b.level) / 5.0, text=lvl_text,
              desc_args=lambda e, b: [e.ht_boost() if hasattr(e, "ht_boost") else 0, int(b.level)],
              msg="items.potions.elixirs.elixirofmight$htboost"),),
    (IconSpec("lost_inventory", "lost inventory", BI.NOINV, NEGATIVE, msg="actors.buffs.lostinventory"),),
    (IconSpec("gravity_chaos", "gravity chaos", BI.VERTIGO, NEUTRAL,
              lambda e, b: hardlight(0, 1, 0) if b.source_id == "positive" else hardlight(1, 0, 0),
              desc=lambda e, b: ([("desc_intro", [], "")]
                                 + ([("desc_positive", [], " ")] if b.source_id == "positive" else [])
                                 + [("desc_duration", [], "\n\n")]),
              msg="actors.buffs.gravitychaostracker"),),
    (IconSpec("prismatic_guard", "prismatic guard", BI.ARMOR, POSITIVE, hardlight(1, 1, 2),
              fade=lambda e, b: 1.0 - e.prismatic_hp / float(10 + int(e.level * 2.5)),
              text=lambda e, b: str(int(e.prismatic_hp)),
              desc_args=lambda e, b: [int(e.prismatic_hp), 10 + int(e.level * 2.5)],
              msg="actors.buffs.prismaticguard"),),
    (IconSpec("physical_empower", "physically empowered", BI.UPGRADE, POSITIVE, hardlight(1, 0.5, 0),
              fade=lambda e, b: max(0.0, ((1 + talent(e, "strengthening_meal")) - b.level)
                                    / float(1 + talent(e, "strengthening_meal"))),
              text=lvl_text, desc_args=lambda e, b: [int(b.state.dmg), int(b.level)],
              msg="actors.buffs.physicalempower"),),
    (IconSpec("pin_cushion", "pincushion", BI.PINCUSHION, NEUTRAL, msg="actors.buffs.pincushion"),),
    (flavour("disguise", "disguise", BI.DISGUISE, 1000, NEUTRAL, msg="actors.buffs.herodisguise"),),
    (flavour("hex", "hexed", BI.HEX, 30, NEGATIVE, msg="actors.buffs.hex"),),
    (flavour("invisibility", "invisible", BI.INVISIBLE, 20, POSITIVE, msg="actors.buffs.invisibility"),),
    (IconSpec("shadows", "shadowmelded", BI.SHADOWS, POSITIVE, fade=lambda e, b: 0.0,
              text=lambda e, b: "1", msg="actors.buffs.shadows"),),
    (flavour("invulnerability", "invulnerable", BI.ANKH, 3, NEUTRAL, msg="actors.buffs.invulnerability"),),
    (flavour("levitation", "levitating", BI.LEVITATION, 20, POSITIVE, hardlight(1, 2.1, 2.5), "actors.buffs.levitation"),),
    (flavour("life_link", "life link", BI.HERB_HEALING, None, POSITIVE, hardlight(1, 0, 1), "actors.buffs.lifelink",
             fade=_applied_fade),),
    (flavour("light", "illuminated", BI.LIGHT, 250, POSITIVE, msg="actors.buffs.light"),),
    (flavour("magical_sight", "magical sight", BI.MIND_VISION, 50, POSITIVE, hardlight(1, 1.67, 1), "actors.buffs.magicalsight"),),
    (IconSpec("magical_sleep", "magical sleep", BI.MAGIC_SLEEP, NEUTRAL, msg="actors.buffs.magicalsleep"),),
    (flavour("magic_immune", "immune to magic", BI.COMBO, 20, POSITIVE, hardlight(0, 1, 0), "actors.buffs.magicimmune"),),
    (flavour("mind_vision", "mind vision", BI.MIND_VISION, 20, POSITIVE, msg="actors.buffs.mindvision"),),
    (IconSpec("ooze", "caustic ooze", BI.OOZE, NEGATIVE, fade=left_fade(20), text=left_text,
              desc_args=turns_arg, msg="actors.buffs.ooze"),),
    (flavour("paralysis", "paralysed", BI.PARALYSIS, 10, NEGATIVE, msg="actors.buffs.paralysis"),),
    (IconSpec("poison", "poisoned", BI.POISON, NEGATIVE, hardlight(0.6, 0.2, 0.6), text=left_text,
              desc_args=turns_arg, msg="actors.buffs.poison"), "poison", "poisoned"),
    (flavour("recharging", "recharging", BI.RECHARGING, 30, POSITIVE, hardlight(1, 1, 0), "actors.buffs.recharging"),),
    (flavour("roots", "rooted", BI.ROOTS, 5, NEGATIVE, msg="actors.buffs.roots"), "roots", "rooted"),
    (IconSpec("scroll_empower", "scroll empower", BI.WAND, POSITIVE, hardlight(0.84, 0.79, 0.65),
              fade=lambda e, b: max(0.0, (3.0 - b.level) / 3.0), text=lvl_text,
              desc_args=lambda e, b: [2, int(b.level)], msg="actors.buffs.scrollempower"),),
    (flavour("slow", "slowed", BI.TIME, 10, NEGATIVE, hardlight(1, 0.33, 0.2), "actors.buffs.slow"),),
    (flavour("stamina", "stamina", BI.HASTE, 100, POSITIVE, hardlight(0.5, 1, 0.5), "actors.buffs.stamina"),),
    (flavour("terror", "terrified", BI.TERROR, 20, NEGATIVE, msg="actors.buffs.terror"),),
    (IconSpec("toxic_imbue", "imbued with toxicity", BI.IMBUE, POSITIVE, hardlight(1, 1.5, 0),
              fade=left_fade(50), text=left_text, desc_args=turns_arg, msg="actors.buffs.toxicimbue"),),
    (flavour("vertigo", "vertigo", BI.VERTIGO, 10, NEGATIVE, msg="actors.buffs.vertigo"),),
    (flavour("vulnerable", "vulnerable", BI.VULNERABLE, 20, NEGATIVE, msg="actors.buffs.vulnerable"),),
    (IconSpec("wand_empower", "wands empowered", BI.WAND, POSITIVE, hardlight(1, 1, 0),
              fade=lambda e, b: max(0.0, (3.0 - b.level) / 3.0), text=lvl_text,
              desc_args=lambda e, b: [b.state.dmg_boost, int(b.level)], msg="actors.buffs.wandempower"),),
    (flavour("weakness", "weakened", BI.WEAKNESS, 20, NEGATIVE, msg="actors.buffs.weakness"),),
    (IconSpec("well_fed", "well fed", BI.WELL_FED, POSITIVE, fade=lambda e, b: max(0.0, (450.0 - vc(b)) / 450.0),
              text=lambda e, b: str(_well_fed_left(e, b)), desc_args=lambda e, b: [_well_fed_left(e, b)],
              msg="actors.buffs.wellfed"),),
    (IconSpec("sungrass_health", "herbal healing", BI.HERB_HEALING, POSITIVE,
              fade=lambda e, b: max(0.0, (max_hp(e) - b.level) / float(max_hp(e))), text=lvl_text,
              desc_args=lambda e, b: [int(b.level)], msg="plants.sungrass$health"),),
    (IconSpec("earthroot_armor", "herbal armor", BI.ARMOR, POSITIVE,
              fade=lambda e, b: max(0.0, (max_hp(e) - b.level) / float(max_hp(e))), text=lvl_text,
              desc_args=_earthroot_args, msg="plants.earthroot$armor"),),
    (IconSpec("deferred_damage", "deferred damage", BI.DEFERRED, NEGATIVE, text=lvl_text,
              desc_args=lambda e, b: [int(b.level)], msg="items.armor.glyphs.viscosity$defereddamage"),),
    (IconSpec("time_bubble", "time bubble", BI.TIME, POSITIVE, hardlight(1, 1, 0), fade=left_fade(6),
              text=left_text, desc_args=turns_arg, msg="plants.swiftthistle$timebubble"),),
    (flavour("feather_fall", "feather fall", BI.LEVITATION, 50, POSITIVE, hardlight(1, 2, 1.25),
             "items.potions.elixirs.elixiroffeatherfall$featherbuff"),),
    (flavour("magic_charge", "magic charge", BI.UPGRADE, 4, POSITIVE, hardlight(0.2, 0.6, 1),
             "items.wands.wandofmagicmissile$magiccharge",
             desc_args=lambda e, b: [int(b.level), turns(vc(b))]),),
    (IconSpec("rock_armor", "rock armor", BI.ARMOR, POSITIVE, brightness(0.6),
              fade=lambda e, b: max(0.0, (_atg(b) - b.level) / float(_atg(b))), text=lvl_text,
              desc_args=lambda e, b: [int(b.level), _atg(b)],
              msg="items.wands.wandoflivingearth$rockarmor"),),
    (flavour("lightning_charge", "Electrically charged", BI.IMBUE, None, POSITIVE, hardlight(1, 1, 0),
             "items.wands.wandoflightning$lightningcharge"),),
    (IconSpec("challenge_arena", "challenge arena", BI.ARMOR, POSITIVE, hardlight(1, 0, 0), fade=left_fade(100),
              text=left_text, desc_args=turns_arg, msg="items.scrolls.exotic.scrollofchallenge$challengearena"),),
    (flavour("aggression", "targeted", BI.TARGETED, None, NEGATIVE, msg="items.stones.stoneofaggression$aggression",
             fade=_aggression_fade),),
    (flavour("wayward_buff", "wayward", BI.WEAKNESS, 10, NEGATIVE, hardlight(1, 1, 0),
             "items.weapon.curses.wayward$waywardbuff"),),
    (IconSpec("illuminated", "Illuminated", BI.ILLUMINATED, NEGATIVE,
              msg="actors.hero.spells.guidinglight$illuminated"),),
    (flavour("death_mark", "marked for death", BI.INVERT_MARK, 5, NEGATIVE, hardlight(1, 0.2, 0.2),
             "actors.hero.abilities.rogue.deathmark$deathmarktracker"),),
    (flavour("soul_mark", "soul mark", BI.INVERT_MARK, 10, NEGATIVE, hardlight(0.5, 0.2, 1),
             "actors.buffs.soulmark"),),
    # Port-only buffs (no SPD class): keep their existing indicator.
    (flavour("stagger", "staggered", BI.DAZE, 5, NEGATIVE),),
    (flavour("nourished", "nourished", BI.HEALING, None, POSITIVE, fade=_applied_fade),),
]

for entry in SPECS:
    spec, *types = entry
    register_buff(spec, *types)
