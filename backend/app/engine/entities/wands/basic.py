# Copyright (C) 2026 ArtemNikov
#
"""Simple damage wands: Magic Missile, Prismatic Light, Blast Wave, Transfusion."""
from __future__ import annotations

import random as _random
from typing import ClassVar, Literal, Optional, List

from app.engine.entities.base import *  # noqa: F401,F403
from app.engine.entities.wands.base import Wand, DamageWand, ZapContext


class WandOfMagicMissile(DamageWand):
    kind: Literal["wand_magic_missile"] = "wand_magic_missile"
    name: str = "Wand of Magic Missile"
    type: str = "wand"
    charges: int = 3
    max_charges: int = 3
    range: int = 8
    projectile_type: str = "magic_missile"
    wand_sound: str = "ATTACK_MAGIC"
    staff_name: str = "Staff of Magic Missile"
    DESC: ClassVar[str] = "A basic wand that fires a magic missile."

    def min(self, lvl: int) -> int: return 2 + lvl
    def max(self, lvl: int) -> int: return 8 + 2 * lvl

    def initial_charges(self) -> int:
        return 3

    def on_hit(self, attacker, defender, damage, floor_mobs=None, tile_x=None, tile_y=None, floor=None, add_event=None):
        if add_event:
            add_event("SPELL_SPRITE", {
                "x": attacker.pos.x, "y": attacker.pos.y, "index": 2  # SPELL_CHARGE
            })
        belongings = getattr(attacker, "belongings", None)
        if belongings is None:
            return
        for item in belongings.all_items():
            if isinstance(item, Wand) and item.id != self.id and item.charges < item.max_charges:
                item.gain_charge(0.5 * Wand.proc_chance_multiplier(attacker))

    def handle_zap(self, ctx):
        if ctx.hit and ctx.damage_dealt > 0:
            lvl = self.buffed_lvl()
            ctx.attacker.add_buff("magic_charge", duration=4.0, level=lvl, stack_mode="extend")


class WandOfPrismaticLight(DamageWand):
    kind: Literal["wand_prismatic_light"] = "wand_prismatic_light"
    name: str = "Wand of Prismatic Light"
    type: str = "wand"
    range: int = 8
    projectile_type: str = "rainbow"
    wand_sound: str = "RAY"
    staff_name: str = "Staff of Prismatic Light"
    DESC: ClassVar[str] = "A wand that fires a beam of prismatic light."

    def min(self, lvl: int) -> int: return 1 + lvl
    def max(self, lvl: int) -> int: return 5 + 3 * lvl

    def on_hit(self, attacker, defender, damage, floor_mobs=None, tile_x=None, tile_y=None, floor=None, add_event=None):
        if defender is None:
            return
        lvl = max(0, self.level)
        duration = round((1 + lvl) * Wand.proc_chance_multiplier(attacker))
        defender.add_buff("cripple", duration=float(duration), level=1)

    def handle_zap(self, ctx):
        lvl = self.buffed_lvl()
        if ctx.floor:
            # SPD: reveal map along entire beam path (3×3 per cell)
            sx, sy = ctx.attacker.pos.x, ctx.attacker.pos.y
            tx, ty = ctx.target_x, ctx.target_y
            dx = max(1, abs(tx - sx))
            dy = max(1, abs(ty - sy))
            steps = max(dx, dy)
            for i in range(steps + 1):
                cx = sx + round((tx - sx) * i / steps)
                cy = sy + round((ty - sy) * i / steps)
                for ddy in (-1, 0, 1):
                    for ddx in (-1, 0, 1):
                        nx, ny = cx + ddx, cy + ddy
                        if 0 <= nx < ctx.floor.width and 0 <= ny < ctx.floor.height:
                            if ctx.floor.flags and ctx.floor.flags.discoverable[ny][nx]:
                                if not ctx.floor.mapped:
                                    ctx.floor.mapped = True
                                if (nx, ny) not in ctx.floor.mapped_tiles:
                                    ctx.floor.mapped_tiles.append((nx, ny))
            # Light buff
            ctx.attacker.add_buff("light", duration=10.0 + lvl * 5, level=1)
        if ctx.hit and ctx.target_entity and ctx.target_entity.is_alive:
            blind_dur = 2.0 + lvl * 0.333
            if _random.random() < 3.0 / (5.0 + lvl):
                ctx.target_entity.add_buff("blindness", duration=blind_dur, level=1)


class WandOfBlastWave(DamageWand):
    kind: Literal["wand_blast_wave"] = "wand_blast_wave"
    name: str = "Wand of Blast Wave"
    type: str = "wand"
    range: int = 8
    projectile_type: str = "force"
    wand_sound: str = "ATTACK_MAGIC"
    staff_name: str = "Staff of Blast Wave"
    DESC: ClassVar[str] = "A wand that blasts enemies backwards."

    def min(self, lvl: int) -> int: return 1 + lvl
    def max(self, lvl: int) -> int: return 3 + 3 * lvl

    def on_hit(self, attacker, defender, damage, floor_mobs=None, tile_x=None, tile_y=None, floor=None, add_event=None):
        if defender is None or not defender.is_alive:
            return
        if (defender.has_buff("paralysis")
                and not defender.has_buff("blast_on_hit_tracker")):
            defender.remove_buff("paralysis")
            lvl = max(0, self.level)
            dmg = round(_random.randint(8 + 2 * lvl, 12 + 3 * lvl) * Wand.proc_chance_multiplier(attacker))
            defender.take_damage(dmg)
            defender.add_buff("blast_on_hit_tracker", duration=3.0, level=1)
            if add_event:
                add_event("PLAY_SOUND", {"sound": "BLAST"}, floor_id=getattr(defender, "floor_id", 0))

    def handle_zap(self, ctx):
        from app.engine.dungeon.constants import TrapType
        lvl = self.buffed_lvl()
        tx, ty = ctx.target_x, ctx.target_y
        floor = ctx.floor
        if floor is None:
            return
        from app.engine.game.throw_char import throw_along
        from app.engine.systems.spd_ballistica import PROJECTILE, Ballistica, char_lookup
        if ctx.game is not None:
            finder = char_lookup(ctx.game, floor, ctx.floor_id)
        else:
            occupied = {(m.pos.x, m.pos.y): m for m in ctx.floor_mobs.values() if m.is_alive}
            finder = lambda x, y: occupied.get((x, y))
        bolt = Ballistica((ctx.attacker.pos.x, ctx.attacker.pos.y), (tx, ty), PROJECTILE, floor, finder)
        bolt_at = bolt.path.index((tx, ty)) if (tx, ty) in bolt.path else bolt.dist
        # Press all 9 cells (grass/plants), skipping Tengu dart traps.
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                px, py = tx + dx, ty + dy
                if not (0 <= px < floor.width and 0 <= py < floor.height):
                    continue
                trap = floor.traps.get((px, py))
                if trap and trap.trap_type == TrapType.TENGU_DART:
                    continue
                from app.engine.game.terrain_effects import press_cell
                press_cell(floor, (px, py), ctx.attacker)
        # Collect ALL chars in 3×3 (including attacker — SPD self-knockback)
        chars = [m for m in list(ctx.floor_mobs.values())
                 if m.is_alive and abs(m.pos.x - tx) <= 1 and abs(m.pos.y - ty) <= 1]
        for p in (ctx.floor_players or []):
            if getattr(p, "is_alive", True) and abs(p.pos.x - tx) <= 1 and abs(p.pos.y - ty) <= 1:
                chars.append(p)
        ctx.add_event("PLAY_SOUND", {"sound": "BLAST"}, floor_id=ctx.floor_id)
        centre = [(c, True) for c in chars if c.pos.x == tx and c.pos.y == ty]
        around = [(c, False) for c in chars if not (c.pos.x == tx and c.pos.y == ty)]
        for ch, at_center in around + centre:
            ctx.proc(ch)
            # SPD: neighbours take damageRoll() if not ally
            is_enemy = ch.faction != ctx.attacker.faction
            if at_center:
                power = lvl + 3
                # Centre char always takes the zap's damage once (SPD: unconditional);
                # the engine's zap resolution already dealt it to a hostile target.
                if not (ch is ctx.target_entity and ctx.hit):
                    ch.take_damage(self.damage_roll(lvl))
                dest = bolt.path[bolt_at + 1] if len(bolt.path) > bolt_at + 1 else None
            else:
                kdx, kdy = ch.pos.x - tx, ch.pos.y - ty
                # Java Math.round(1.5f + lvl/2f) for non-negative integers
                power = int(2.0 + lvl / 2.0)
                if is_enemy:
                    wand_dmg = self.damage_roll(lvl)
                    ch.take_damage(wand_dmg)
                dest = (ch.pos.x + kdx, ch.pos.y + kdy)
            # SPD: skip push if char died over a pit, or moved from damage
            on_pit = (floor.flags and floor.flags.pit[ch.pos.y][ch.pos.x])
            alive_or_safe = ch.is_alive or getattr(ch, "flying", False) or not on_pit
            if not alive_or_safe or dest is None:
                continue
            if at_center and (ch.pos.x, ch.pos.y) != (tx, ty):
                continue
            if not at_center and (ch.pos.x, ch.pos.y) != (tx + kdx, ty + kdy):
                continue
            throw_along(ctx.game, floor, ctx.floor_id, ch, dest, power, False, True, ctx.add_event)


class WandOfTransfusion(DamageWand):
    kind: Literal["wand_transfusion"] = "wand_transfusion"
    name: str = "Wand of Transfusion"
    type: str = "wand"
    range: int = 6
    projectile_type: str = "beacon"
    wand_sound: str = "RAY"
    staff_name: str = "Staff of Transfusion"
    DESC: ClassVar[str] = "A wand that transfers health."

    def min(self, lvl: int) -> int: return 3 + lvl
    def max(self, lvl: int) -> int: return 6 + 2 * lvl

    def on_hit(self, attacker, defender, damage, floor_mobs=None, tile_x=None, tile_y=None, floor=None, add_event=None):
        if defender is None or attacker is None:
            return
        if defender.has_buff("charm"):
            from app.engine.game.charm import set_barrier
            lvl = max(0, self.level)
            shield_amt = round(2 * (5 + lvl) * Wand.proc_chance_multiplier(attacker))
            set_barrier(attacker, shield_amt)

    def zap_deals_damage(self, target, hero) -> bool:
        """WandOfTransfusion.onZap: only an undead foe takes the damage roll."""
        from app.engine.entities.player import Mob as MobEntity
        if not isinstance(target, MobEntity) or target.faction == hero.faction or target.has_buff("charm"):
            return False
        return "UNDEAD" in (getattr(target, "properties", None) or [])

    def handle_zap(self, ctx):
        from app.engine.entities.player import Mob as MobEntity
        from app.engine.game.buff_types.warrior import java_round
        from app.engine.game.charm import apply_charm, set_barrier
        lvl = self.buffed_lvl()
        target = ctx.target_entity
        player = ctx.attacker
        if not isinstance(target, MobEntity):
            return
        ctx.proc(target)
        is_enemy = target.faction != player.faction
        if not is_enemy or target.has_buff("charm"):
            self_dmg = java_round(player.get_total_max_hp() * 0.05)
            healing = self_dmg + 3 * lvl
            shielding = target.hp + healing - target.max_hp
            if shielding > 0:
                healing -= shielding
                set_barrier(target, shielding)
            target.hp += healing
            ctx.add_event("HEAL", {"target": target.id, "amount": healing}, floor_id=ctx.floor_id)
            player.take_damage(self_dmg)
        else:
            set_barrier(player, 5 + lvl)
            if "UNDEAD" not in (getattr(target, "properties", None) or []):
                apply_charm(target, player.id, 5.0)
