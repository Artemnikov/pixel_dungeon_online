# Copyright (C) 2026 ArtemNikov
#
"""Ranged/thrown/wand attacks for GameInstance (part of MovementCombatMixin).

Auto-aim, ballistica line-of-fire resolution, damage roll, per-wand post-zap
effects and thrown-item consumption.
"""

import random
import time
import uuid
from typing import Optional

from app.engine.entities.player import CharacterClass
from app.engine.entities.base import Position, consume_backpack_item
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.wands.cursed_dispatcher import fire_cursed_wand
from app.engine.entities.items.darts import Dart, IncendiaryDart
from app.engine.entities.items.equip import Bow, MissileWeapon, Shuriken, SpiritBow, Staff
from app.engine.entities.wands import Wand, ZapContext
from app.engine.entities.mobs import Goo
from app.engine.entities.player import Player, Weapon, hurt_warning_sound
from app.engine.entities.rings import furor_multiplier
from app.engine.entities.trinkets import WondrousResin, trinket_level
from app.engine.entities.wands.wandmaker_quest_items import CeremonialCandle
from app.engine.game.ai_goo import _goo_add_locked_floor_time
from app.engine.game.buff_types.mage import use_scroll_empower, wand_empower_roll
from app.engine.entities.weapons.weapon_enchants import generic_proc_chance_multiplier
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import (
    INCENDIARY_DART_FIRE_VOLUME, PROJECTING_THROW_REACH, SCROLL_EMPOWER_LEVEL_BONUS, TIME_TO_THROW,
)
from app.engine.game.darts import crossbow_of, dart_sure_hit
from app.engine.game.missile_weapons import cast_delay, identify_by_use, wear_on_hit
from app.engine.game.wand_proc import wand_proc, wand_refusal
from app.engine.game.sniper import SniperShot, apply_snipers_mark, roll_special
from app.engine.systems.ballistica import ballistica_trace
from app.engine.systems.combat import _dispel_stealth, resolve_ranged_attack, resolve_zap


def _effective_wand_damage(w, lvl_bonus: int = 0) -> int:
    if hasattr(w, 'damage_roll_buffed'):
        return w.damage_roll_buffed(lvl_bonus=lvl_bonus)
    return w.damage


def _shard_held(player) -> bool:
    """ShardOfOblivion.passiveIDDisabled()."""
    from app.engine.entities.trinkets import trinket_level
    return trinket_level(player, "shard_of_oblivion") >= 0


_MAGIC_PROJECTILE_TYPES = {
    "magic_bolt", "magic_missile", "fire_bolt", "frost", "corrosion", "foliage",
    "force", "beacon", "shadow", "rainbow", "earth", "ward", "shaman_red",
    "shaman_blue", "shaman_purple", "elmo", "poison", "light_missile", "lightning", "beam",
}


class RangedAttackMixin:
    def _wand_identify_by_use(self, player, wand) -> None:
        """Wand.wandUsed's identification: the zap counts toward identifying an
        unknown wand; ShardOfOblivion.WandUseTracker is tracked while it is held."""
        if wand.is_identified():
            return
        shard = _shard_held(player)
        wand.use_to_identify(player, shard)
        if shard:
            add_buff(player.buffs, "wand_use_tracker", duration=50.0, level=1, stack_mode="extend")

    def _autoaim_cell(self, player, target) -> tuple:
        """Mirror of SPD QuickSlotButton.autoAim: aim straight at the target if a
        shot lands on it, else 'angle' the shot from a nearby cell whose ballistica
        still hits the target (shooting around a corner). Falls back to the
        target's own cell when no line of fire exists."""
        floor = self._get_or_create_floor(player.floor_id)
        others = list(self._players_on_floor(player.floor_id))
        mobs = list(floor.mobs.values())

        def hits(tx: int, ty: int) -> bool:
            rx, ry = ballistica_trace(
                player.pos.x, player.pos.y, tx, ty,
                floor.flags, floor.width, floor.height,
                others, mobs, player.id,
            )
            return rx == target.pos.x and ry == target.pos.y

        if hits(target.pos.x, target.pos.y):
            return target.pos.x, target.pos.y

        best = None
        best_d = 99
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                cx, cy = target.pos.x + dx, target.pos.y + dy
                if (cx, cy) == (target.pos.x, target.pos.y):
                    continue
                if hits(cx, cy):
                    d = abs(player.pos.x - cx) + abs(player.pos.y - cy)
                    if d < best_d:
                        best_d, best = d, (cx, cy)
        return best if best is not None else (target.pos.x, target.pos.y)

    def _throw_landing(self, player, item, floor, tx: int, ty: int) -> tuple:
        """`Item.throwPos` / `MissileWeapon.throwPos`: a thrown item flies along its
        ballistica to the first character or wall; Projecting sends it straight to a
        reachable target up to 4 cells away. Returns the landing cell and whether
        Projecting carried it."""
        enchantment = getattr(item, "enchantment", None)
        if isinstance(item, Dart):
            bow = crossbow_of(player)
            if bow is not None and not player.has_buff("magic_immune"):
                enchantment = bow.enchantment
        reach = PROJECTING_THROW_REACH if enchantment == "projecting" else 0
        if isinstance(item, MissileWeapon):
            reach = player.talents.fold("missile_projecting", reach)
        if reach > 0 and 0 <= tx < floor.width and 0 <= ty < floor.height:
            open_cell = (floor.flags.passable[ty][tx] or floor.flags.avoid[ty][tx]
                         or self._entity_at(floor, player.floor_id, tx, ty, player.id) is not None)
            distance = max(abs(player.pos.x - tx), abs(player.pos.y - ty))
            if open_cell and distance <= java_round(reach * generic_proc_chance_multiplier(player)):
                return tx, ty, True
        lx, ly = ballistica_trace(
            player.pos.x, player.pos.y, tx, ty,
            floor.flags, floor.width, floor.height,
            list(self._players_on_floor(player.floor_id)), list(floor.mobs.values()), player.id,
        )
        return lx, ly, False

    def perform_ranged_attack(self, player_id: str, item_id: str, target_x: int, target_y: int,
                              target_entity_id: Optional[str] = None, wild_magic: bool = False,
                              special: Optional[SniperShot] = None) -> Optional[int]:
        """`wild_magic`: a Wild Magic zap (SPD `WildMagic.zapWand`): the wand is
        assumed charged and only its own effect resolves -- no cooldown, charge
        spend, identification or zap talents (the ability pays and times it).
        `special`: a Sniper's Mark shot of the Spirit Bow (SPD `sniperSpecial`)."""
        player = self.players.get(player_id)
        if not player or player.is_downed:
            return None

        floor_id = player.floor_id
        floor = self._get_or_create_floor(floor_id)

        item = player.belongings.get_item(item_id)

        if not item:
            return None

        is_throwable = getattr(item, "throw_behavior", "") == "missile"
        is_weapon = isinstance(item, (Weapon, Bow, SpiritBow))
        is_wand = isinstance(item, Wand)
        is_staff = isinstance(item, Staff)
        is_bow = isinstance(item, (Bow, SpiritBow))

        if not is_weapon and not is_wand and not is_staff and not is_bow and not is_throwable:
            from app.engine.entities.items.actions import action_throw
            action_throw(self, player, item, target_x, target_y)
            return 0

        # Staff zap: delegate to imbued wand for charge/damage checks
        staff_wand = item.imbued_wand if is_staff else None
        effective_wand = staff_wand if is_staff else (item if is_wand else None)

        if is_staff and staff_wand is None:
            return None

        if effective_wand is not None and not wild_magic:
            refusal = wand_refusal(player, effective_wand)
            if refusal is not None:
                self.add_event("MESSAGE", {"text": refusal}, player_id=player.id)
                self.refund_hero_turn(player)
                return None

        current_time = time.time()
        cooldown = 1.0
        if is_weapon and not isinstance(item, (SpiritBow, MissileWeapon)):
            cooldown = item.attack_cooldown
        speed = furor_multiplier(player)
        if isinstance(item, (SpiritBow, MissileWeapon)):
            cooldown = TIME_TO_THROW
        else:
            cooldown /= speed
        if special is not None:
            cooldown = 0.0
        else:
            extra_speed = 0.0
            if isinstance(item, SpiritBow) and player.has_buff("natures_power"):
                from app.engine.game.huntress_armor_abilities import natures_power_bow_bonus
                extra_speed = natures_power_bow_bonus(player)
            cooldown = cast_delay(self, player, item, cooldown, target_x, target_y, target_entity_id, extra_speed)
        # Shuriken.castDelay: instant while no ShurikenInstantTracker is up;
        # the instant throw starts a 20-turn tracker (1 less: it was instant).
        shuriken_instant = isinstance(item, Shuriken) and not player.has_buff("shuriken_instant_tracker")
        if shuriken_instant:
            cooldown = 0.0

        if not wild_magic and not self.attack_ready(player, cooldown):
            return None

        if effective_wand is not None and (target_x, target_y) == (player.pos.x, player.pos.y):
            player.last_attack_time = current_time
            if player.talents.fold("wand_self_target", False, self, effective_wand):
                return 0

        wand_item = staff_wand if is_staff else item

        # SPD Wand.buffedLvl: ScrollEmpower and talents raise the level the
        # zap resolves at. Set transiently so buffed_lvl() reports it for
        # damage rolls and utility-wand effects, cleared after the zap.
        scroll_empower_buff = None
        if (is_wand or is_staff) and effective_wand is not None:
            scroll_empower_buff = get_buff(player.buffs, "scroll_empower")
            base_lvl = effective_wand.buffed_lvl()
            talent_lvl = player.talents.fold("wand_buffed_lvl", base_lvl, effective_wand)
            effective_wand._empower_bonus = (
                (SCROLL_EMPOWER_LEVEL_BONUS if scroll_empower_buff is not None else 0) + talent_lvl - base_lvl
            )
            if wild_magic:
                from app.engine.game.wild_magic import wild_power_level
                total_lvl = base_lvl + effective_wand._empower_bonus
                effective_wand._empower_bonus += wild_power_level(player, total_lvl) - total_lvl

        # Locked-target auto-aim (SPD QuickSlotButton.autoAim): when the client
        # sends the mob/player it is aiming at, resolve the firing cell here so
        # line-of-fire stays server-authoritative.
        if target_entity_id is not None:
            ent = floor.mobs.get(target_entity_id)
            if ent is None:
                for pp in self._players_on_floor(floor_id):
                    if pp.id == target_entity_id:
                        ent = pp
                        break
            if ent is not None and getattr(ent, "is_alive", True):
                target_x, target_y = self._autoaim_cell(player, ent)

        dist = abs(player.pos.x - target_x) + abs(player.pos.y - target_y)
        is_piercing = False
        if is_wand or is_staff:
            bfloor = self._get_or_create_floor(floor_id)
            is_piercing = getattr(effective_wand, "beam_type", None) == "death_ray"
            if is_piercing and effective_wand is not None:
                max_dist = 6 + 2 * effective_wand.buffed_lvl()
                target_x, target_y = ballistica_trace(
                    player.pos.x, player.pos.y, target_x, target_y,
                    bfloor.flags, bfloor.width, bfloor.height,
                    [], [], player.id,
                    stop_chars=False, stop_solid=False, max_dist=max_dist,
                )
            else:
                target_x, target_y = ballistica_trace(
                    player.pos.x, player.pos.y, target_x, target_y,
                    bfloor.flags, bfloor.width, bfloor.height,
                    list(self._players_on_floor(floor_id)),
                    list(bfloor.mobs.values()),
                    player.id,
                )
        else:
            aimed = Position(x=target_x, y=target_y)
            target_x, target_y, projected = self._throw_landing(player, item, floor, target_x, target_y)
            if (is_weapon or is_bow) and ((not is_bow and dist > item.get_reach())
                                          or not (projected or self._is_in_los(player.pos, aimed, floor_id=floor_id))):
                return None

        player.last_attack_time = current_time
        player._last_action = "ranged"
        if shuriken_instant:
            player.add_buff("shuriken_instant_tracker", duration=19.0, level=1)
        projectile_type = getattr(item, "projectile_type", "arrow")

        target_entity = self._entity_at(floor, floor_id, target_x, target_y, player_id)

        if isinstance(item, SpiritBow):
            player.talents.fire("on_bow_cast", self, (target_x, target_y), target_entity)
        elif isinstance(item, MissileWeapon) and target_entity is None:
            player.talents.fire("on_missile_landed", self, (target_x, target_y))

        # SPD Wand.tryToZap: zapping a CURSED wand never fires its normal
        # effect — it triggers a random CursedWand effect instead, and the
        # curse becomes known. Rainbow bolt visual + ZAP sound (SPD fx()).
        if effective_wand is not None and effective_wand.cursed:
            effective_wand.cursed_known = True
            next_attack_in_ms = round(max(0.0, player.last_attack_time + cooldown - time.time()) * 1000)
            self.add_event("RANGED_ATTACK", {
                "source": player_id,
                "x": player.pos.x, "y": player.pos.y,
                "target_x": target_x, "target_y": target_y,
                "projectile": "rainbow",
                "crit": False, "grim_proc": False,
                "beam_type": None, "target_hp_ratio": None,
                "sound": "ATTACK_MAGIC",
                "is_wand": True, "is_bow": False,
                "next_attack_in_ms": next_attack_in_ms,
            }, floor_id=floor_id)
            fire_cursed_wand(self, player, effective_wand, target_x, target_y,
                             consume_charge=False)
            if wild_magic:
                effective_wand._empower_bonus = 0
                return 0
            _dispel_stealth(player)
            # SPD Wand.zapper: before-zap talents run before the curse branch,
            # so a cursed zap that empties the wand still shields.
            player.talents.fire("before_wand_zap", self, effective_wand, is_staff)
            self._wand_identify_by_use(player, effective_wand)
            player.talents.fire("on_wand_used", self, effective_wand, is_staff)
            # SPD wandUsed(): cursed zaps always consume exactly 1 charge
            effective_wand.charges = max(0, effective_wand.charges - 1)
            effective_wand._empower_bonus = 0
            return 0

        if (is_wand or is_staff) and not wild_magic:
            player.talents.fire("before_wand_zap", self, wand_item, is_staff)

        procced = set()

        def proc_target(ch):
            if ch is None or ch.id in procced:
                return
            procced.add(ch.id)
            wand_proc(self, player, effective_wand, ch)

        # GreatCrab: negates wand/spell damage while awake & not paralyzed
        crab_blocked = (
            target_entity is not None
            and hasattr(target_entity, "blocks_ranged_source")
            and target_entity.blocks_ranged_source(player)
        )
        wand_ignored = (
            target_entity is not None and effective_wand is not None
            and (effective_wand.ignores_target(target_entity)
                 or not effective_wand.zap_deals_damage(target_entity, player))
        )

        beam_type = getattr(item, "beam_type", None)
        target_hp_ratio = None
        if beam_type == "health_ray" and target_entity and target_entity.get_total_max_hp() > 0:
            target_hp_ratio = target_entity.hp / target_entity.get_total_max_hp()
        next_attack_in_ms = round(max(0.0, player.last_attack_time + cooldown - time.time()) * 1000)
        ranged_event_data = {
            "source": player_id,
            "x": player.pos.x,
            "y": player.pos.y,
            "target_x": target_x,
            "target_y": target_y,
            "projectile": projectile_type,
            "crit": False,
            "grim_proc": False,
            "beam_type": beam_type,
            "target_hp_ratio": target_hp_ratio,
            "sound": getattr(effective_wand or item, "wand_sound", None),
            "is_wand": is_wand or is_staff,
            "is_bow": is_bow,
            "next_attack_in_ms": next_attack_in_ms,
        }
        # Thrown inventory items fly as their own sprite (not a generic dart).
        # Wands keep the magic_bolt projectile. Bows are not thrown — they fire
        # arrows, so the bow item itself is not serialized as the projectile.
        if not is_wand and not is_bow:
            ranged_event_data["item"] = self._serialize_floor_item(item)
        self.add_event(
            "RANGED_ATTACK",
            ranged_event_data,
            floor_id=floor_id,
        )

        charged_dart = dart_sure_hit(player, item)
        damage_dealt = 0
        result = {}
        magic_charge_consumed = False
        zap_damage = None
        if (not crab_blocked and not wand_ignored and not is_piercing and target_entity
                and (player.faction != target_entity.faction or getattr(item, "allied_effect", False))):
            if isinstance(item, SpiritBow):
                atk_min = item.dmg_min(player.level)
                atk_max = item.dmg_max(player.level)
            elif effective_wand is not None:
                # SPD MagicCharge buff: while active, non-MM wands cast at
                # the Magic Missile's level instead of their own.
                magic_charge_lvl = 0
                mc = get_buff(player.buffs, "magic_charge")
                if effective_wand.kind != "wand_magic_missile" and mc:
                    magic_charge_lvl = mc.level - effective_wand.buffed_lvl()
                    if not wild_magic:
                        remove_buff(player.buffs, "magic_charge")
                        magic_charge_consumed = True
                atk_min = atk_max = _effective_wand_damage(effective_wand, lvl_bonus=magic_charge_lvl)
                # SPD WandEmpower (Empowering Meal): flat bonus damage on damage
                # wands for the next zaps (DamageWand.damageRoll).
                if hasattr(effective_wand, "damage_roll_buffed"):
                    atk_min += wand_empower_roll(player)
                    atk_max = atk_min
                # SPD WandOfPrismaticLight: +33% vs demonic/undead
                if effective_wand.kind == "wand_prismatic_light" and target_entity:
                    tprops = getattr(target_entity, "properties", None) or []
                    if "DEMONIC" in tprops or "UNDEAD" in tprops:
                        atk_min = atk_max = int(atk_min * 1.333)
                zap_damage = effective_wand.adjust_zap_damage(target_entity, atk_min)
            elif is_weapon:
                if player.belongings.weapon and item.id == player.belongings.weapon.id:
                    atk_min = player.get_damage_min()
                    atk_max = player.get_damage_max()
                else:
                    dmg = item.damage + (player.strength // 2)
                    atk_min = atk_max = dmg
            else:
                dmg = item.damage + (player.strength // 2)
                atk_min = atk_max = dmg
            if effective_wand is not None:
                proc_target(target_entity)
            if effective_wand is not None:
                result = resolve_zap(player, target_entity, zap_damage, game=self)
            else:
                old_min, old_max = player.damage_min, player.damage_max
                player.damage_min, player.damage_max = atk_min, atk_max
                result = resolve_ranged_attack(
                    player, target_entity, item,
                    floor.mobs, target_x, target_y,
                    is_in_los=lambda a, b: self._is_in_los(a, b, floor_id=floor_id),
                    floor=floor,
                    game=self,
                    damage_roll=roll_special(item, player, special, (target_x, target_y)) if special else None,
                    sure_hit=(special is not None and special.augment == "damage") or charged_dart,
                )
                player.damage_min, player.damage_max = old_min, old_max
                if not result["missed"] and target_entity.faction != player.faction:
                    self.on_duelist_hit(player)
            if result["missed"]:
                self.add_event("MISS", {"source": player.id, "target": target_entity.id, "defense_verb": result.get("defense_verb", "dodged")}, floor_id=floor_id)
            damage_dealt = result["damage"]
            ranged_event_data["crit"] = result.get("crit", False)
            ranged_event_data["grim_proc"] = result.get("grim_proc", False)

            if damage_dealt > 0:
                if projectile_type in _MAGIC_PROJECTILE_TYPES:
                    splash_lvl = effective_wand.buffed_lvl() if effective_wand is not None else 0
                    dmg_beam_type = getattr(effective_wand or item, "beam_type", None) if (is_wand or is_staff) else None
                    self.add_event("DAMAGE", {
                        "target": target_entity.id,
                        "amount": damage_dealt,
                        "crit": result.get("crit", False),
                        "grim_proc": result.get("grim_proc", False),
                        "projectile": projectile_type,
                        "splash_count": splash_lvl // 2 + 2,
                        "source_x": player.pos.x,
                        "source_y": player.pos.y,
                        "beam_type": dmg_beam_type,
                    }, floor_id=floor_id)
                else:
                    self.add_event("DAMAGE", {
                        "target": target_entity.id,
                        "amount": damage_dealt,
                        "crit": result.get("crit", False),
                        "grim_proc": result.get("grim_proc", False),
                        "source_x": player.pos.x,
                        "source_y": player.pos.y,
                    }, floor_id=floor_id)
                    self.add_event("PLAY_SOUND", {"sound": "HIT_STRONG" if result.get("crit") else "HIT_ARROW"}, floor_id=floor_id, source_player_id=player.id)
                if result.get("grim_proc"):
                    self.add_event("PLAY_SOUND", {"sound": "HIT_STRONG"}, floor_id=floor_id, source_player_id=player.id)

                if isinstance(target_entity, Player):
                    self.add_event("PLAY_SOUND", {"sound": "HIT_BODY"}, floor_id=floor_id, source_player_id=target_entity.id)
                    warn_sound = hurt_warning_sound(damage_dealt, target_entity.hp, target_entity.get_total_max_hp())
                    if warn_sound:
                        self.add_event("PLAY_SOUND", {"sound": warn_sound}, player_id=target_entity.id)
                if isinstance(target_entity, Goo):
                    _goo_add_locked_floor_time(self, floor_id, player, damage_dealt)

                # ShardOfOblivion.ThrownUseTracker (MissileWeapon.hitSound path).
                if isinstance(item, MissileWeapon) and _shard_held(player) and not item.is_identified():
                    add_buff(player.buffs, "thrown_use_tracker", duration=50.0, level=1, stack_mode="extend")

                # Hero.attackProc (Sniper): a thrown weapon hit marks the target.
                if (player.subclass_info.subclass == "sniper" and isinstance(item, MissileWeapon)
                        and target_entity.is_alive):
                    apply_snipers_mark(player, target_entity, item)

                if isinstance(item, SpiritBow) and player.has_buff("natures_power") and special is None:
                    from app.engine.game.huntress_armor_abilities import natures_power_bow_proc
                    natures_power_bow_proc(self, player, target_entity, floor)

            self._maybe_trigger_dm300_supercharge(target_entity, floor, floor_id, player.pos)

            if is_throwable and not isinstance(item, MissileWeapon):
                player.talents.fire("on_item_thrown", self, item, target_entity)

            if not target_entity.is_alive:
                if charged_dart:
                    player.talents.fire("on_ability_kill", self, target_entity)
                self._finish_kill(player, target_entity, floor, floor_id)
            if result and not (is_wand or is_staff):
                self.hero_attack_done(player, target_entity, not result["missed"])

        if crab_blocked:
            self.add_event("MISS", {"source": player_id, "target": target_entity.id, "defense_verb": "blocks"}, floor_id=floor_id)

        # Delegate wand-specific post-damage effects to the wand's handle_zap
        if effective_wand is not None and isinstance(effective_wand, Wand) and not crab_blocked:
            ctx = ZapContext(
                attacker=player,
                target_x=target_x, target_y=target_y,
                target_entity=target_entity,
                damage_dealt=damage_dealt,
                hit=result.get("hit", False),
                crit=result.get("crit", False),
                missed=result.get("missed", False),
                floor=floor, floor_id=floor_id,
                floor_mobs=floor.mobs,
                floor_players=list(self._players_on_floor(floor_id)),
                add_event=lambda type, data, **kw: self.add_event(type, data, **kw),
                game=self,
                proc=proc_target,
            )
            effective_wand.handle_zap(ctx)

        if wild_magic:
            effective_wand._empower_bonus = 0
        elif is_wand or is_staff:
            if not effective_wand.cursed:
                extra = WondrousResin.extra_curse_effect_chance(trinket_level(player, "wondrous_resin"))
                if random.random() < extra:
                    fire_cursed_wand(self, player, effective_wand, target_x, target_y,
                                     consume_charge=False, force_positive=True)
            # SPD Invisibility.dispel(): every zap breaks invisibility, even
            # one aimed at empty ground (entity hits already dispel in the
            # ranged resolver).
            _dispel_stealth(player)
            self._wand_identify_by_use(player, wand_item)
            player.talents.fire("on_wand_used", self, wand_item, is_staff)
            wand_item.charges = max(0, wand_item.charges - effective_wand.charges_per_cast())
            # Magic Charge: buff that boosts next non-Magic-Missile wand by +1 level
            if wand_item.kind == "wand_magic_missile" and damage_dealt > 0:
                player.add_buff("magic_charge", duration=4.0, level=wand_item.buffed_lvl(), stack_mode="extend")
            # Searing Light (metamorphed onto a non-Cleric, Wand.wandUsed):
            # the target is illuminated, then a 20-turn cooldown.
            if (target_entity is not None and getattr(target_entity, "faction", None) != player.faction
                    and player.class_type != CharacterClass.CLERIC
                    and player.talent_info.level("searing_light") > 0
                    and not player.has_buff("searing_light_cooldown")):
                target_entity.add_buff("illuminated", duration=1.0e9, level=1)
                player.add_buff("searing_light_cooldown", duration=20.0, level=1)
            # SPD Wand.wandUsed: ScrollEmpower is spent unless MagicCharge was.
            if scroll_empower_buff is not None and not magic_charge_consumed:
                use_scroll_empower(player)
            effective_wand._empower_bonus = 0
        elif not is_bow:
            removed = consume_backpack_item(player, item)
            if isinstance(removed, MissileWeapon):
                if removed is item:
                    removed._parent = None
                cell = (target_x, target_y)
                # MissileWeapon.rangedHit: only a hit wears the weapon down (and a
                # worn-out one is gone); a miss leaves it whole where it lands.
                if result.get("hit"):
                    identify_by_use(self, player, removed)
                    if not wear_on_hit(self, player, removed, cell):
                        removed = Dart(id=str(uuid.uuid4()), quantity=1) if removed.tipped else None
                elif isinstance(removed, IncendiaryDart) and target_entity is None and floor.flags.flamable[target_y][target_x]:
                    floor.blob_areas[f"fire_dart_{removed.id}"] = {
                        "type": "fire", "cells": {cell}, "volume": {cell: INCENDIARY_DART_FIRE_VOLUME},
                    }
                    if not wear_on_hit(self, player, removed, cell):
                        removed = Dart(id=str(uuid.uuid4()), quantity=1)
                    else:
                        removed._parent = None
                else:
                    removed._parent = None
            # MissileWeapon.rangedHit: a weapon that hits sticks in the enemy
            # (PinCushion) and drops when it dies; otherwise it lands.
            if (removed is not None and isinstance(removed, MissileWeapon) and getattr(removed, "sticky", True)
                    and result.get("hit") and target_entity is not None and target_entity.is_alive
                    and getattr(target_entity, "faction", None) != player.faction
                    and not isinstance(target_entity, Player)):
                from app.engine.game.pin_cushion import stick
                stick(target_entity, removed)
                removed = None
            if removed is not None:
                removed.pos = Position(x=target_x, y=target_y)
                floor.items[removed.id] = removed
                if isinstance(removed, CeremonialCandle):
                    self._check_ritual_candles(floor_id)

        return damage_dealt
