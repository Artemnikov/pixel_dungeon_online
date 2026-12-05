# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/huntress/SpectralBlades.java`.

The Huntress throws spectral blades along a line to the first enemy she can
see, each a ranged strike with her melee weapon (so its enchantment procs).
Fan of Blades adds `points` targets within a `30 * points` degree cone, who
take half damage; Projecting Blades gives the blades accuracy and lets them
pass through walls; Spirit Blades lets a blade also proc the Spirit Bow's
enchantment.
"""
from __future__ import annotations

import math
import random
from typing import Any, List, Optional

from app.engine.entities.buffs import add_buff, remove_buff
from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Talent
from app.engine.game.boss_targets import player_fov
from app.engine.game.constants import (
    FAN_OF_BLADES_DEGREES_PER_POINT,
    PROJECTING_BLADES_ACCURACY_PER_POINT,
    PROJECTING_BLADES_WALLS_PER_POINT,
    SPECTRAL_BLADES_COST,
    SPECTRAL_BLADES_SPLASH_DAMAGE,
    SPIRIT_BLADES_CHANCE_PER_POINT,
    SPIRIT_BLADES_ODDS,
)
from app.engine.game.huntress_ability_base import HuntressArmorAbility, pts
from app.engine.game.sniper import spirit_bow
from app.engine.mechanics.cone_aoe import ConeAOE
from app.engine.entities.weapons.weapon_enchants import ProcContext
from app.engine.systems.combat import _dispel_stealth, deal_attack_damage, proc_weapon_enchantment, resolve_melee_attack
from app.engine.systems.spd_ballistica import WONT_STOP, Ballistica, char_lookup

SPIRIT_BLADES_TRACKER = "spirit_blades_tracker"
SELF_TARGET = "You can't target yourself!"
NO_TARGET = "You can't see an enemy there."


def _find_char(path, flags, char_at, hero: Player, wall_penetration: int, existing: List[Any]) -> Optional[Any]:
    """`SpectralBlades.findChar`: the first character on `path` that is neither
    the hero, already chosen, nor an ally; each solid cell passed costs one
    point of wall penetration."""
    for x, y in path:
        ch = char_at(x, y)
        if ch is not None:
            if ch is hero or any(ch is t for t in existing) or ch.faction == hero.faction:
                continue
            return ch
        if flags.solid[y][x]:
            wall_penetration -= 1
            if wall_penetration < 0:
                return None
    return None


def _true_distance(a, b) -> float:
    return math.hypot(a.pos.x - b.pos.x, a.pos.y - b.pos.y)


class SpectralBladesArmorAbility(HuntressArmorAbility):
    """25% Charge: strike a visible enemy (and, with Fan of Blades, a few more) from afar."""

    base_cost = SPECTRAL_BLADES_COST

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        if tx is None or ty is None:
            return self.refuse(game, player, "")
        floor = game._get_or_create_floor(player.floor_id)
        if not (0 <= tx < floor.width and 0 <= ty < floor.height):
            return self.refuse(game, player, NO_TARGET)
        if (tx, ty) == (player.pos.x, player.pos.y):
            return self.refuse(game, player, SELF_TARGET)

        char_at = char_lookup(game, floor, player.floor_id)
        walls = PROJECTING_BLADES_WALLS_PER_POINT * pts(player, Talent.PROJECTING_BLADES)
        fan = pts(player, Talent.FAN_OF_BLADES)
        fov = player_fov(game, player)
        flags = floor.flags

        ray = Ballistica((player.pos.x, player.pos.y), (tx, ty), WONT_STOP, floor, char_at)
        enemy = _find_char(ray.path, flags, char_at, player, walls, [])
        if enemy is None or (enemy.pos.x, enemy.pos.y) not in fov:
            return self.refuse(game, player, NO_TARGET)
        targets = [enemy]

        if fan > 0:
            cone = ConeAOE(ray, floor, math.inf, FAN_OF_BLADES_DEGREES_PER_POINT * fan,
                           ray.collision_properties, char_at)
            for extra_ray in cone.rays:
                extra = _find_char(extra_ray.path, flags, char_at, player, walls, targets)
                if extra is not None and (extra.pos.x, extra.pos.y) in fov:
                    targets.append(extra)
            while len(targets) > 1 + fan:
                furthest = targets[0]
                for ch in targets:
                    if _true_distance(enemy, ch) > _true_distance(enemy, furthest):
                        furthest = ch
                targets.remove(furthest)

        self._spend(player)
        accuracy = 1.0 + PROJECTING_BLADES_ACCURACY_PER_POINT * pts(player, Talent.PROJECTING_BLADES)
        for target in targets:
            game.add_event("RANGED_ATTACK", {
                "source": player.id, "x": player.pos.x, "y": player.pos.y,
                "target_x": target.pos.x, "target_y": target.pos.y,
                "projectile": "shuriken", "is_wand": False, "is_bow": False, "sound": "THROW",
            }, floor_id=player.floor_id)
        for target in targets:
            if target.is_alive:
                self._strike(game, player, floor, target,
                             1.0 if target is enemy else SPECTRAL_BLADES_SPLASH_DAMAGE, accuracy)
        _dispel_stealth(player)
        game.spend_hero(player, player.get_attack_delay())
        return True

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        """Unused: `use` strikes the targets itself."""

    @staticmethod
    def _strike(game: Any, player: Player, floor, target, damage_multi: float, accuracy: float) -> None:
        """`hero.attack(ch, dmgMulti, 0, accMulti)` and the Spirit Blades proc."""
        floor_id = player.floor_id
        hp_before = target.hp
        player._last_action = ""
        result = resolve_melee_attack(
            player, target, floor.mobs, player.pos.x, player.pos.y,
            is_in_los=lambda a, b: game._is_in_los(a, b, floor_id=floor_id),
            dmg_multi=damage_multi, acc_multi=accuracy, round_damage=True, floor=floor, game=game,
            add_event=lambda t, d, **kw: game.add_event(t, d, **{
                "floor_id": floor_id, "source_player_id": player.id, "echo_to_source": True, **kw}),
        )
        if result["missed"]:
            game.add_event("MISS", {"source": player.id, "target": target.id,
                                    "defense_verb": result.get("defense_verb", "dodged")}, floor_id=floor_id)
            return
        damage = result["damage"]
        game.add_event("ATTACK", {
            "source": player.id, "target": target.id, "damage": damage, "surprise": result["surprise"],
            "crit": result.get("crit", False), "grim_proc": result.get("grim_proc", False),
        }, floor_id=floor_id)
        game._emit_player_melee_hit_sound(player, result, floor_id)
        if damage > 0:
            game.add_event("DAMAGE", {"target": target.id, "amount": damage,
                                      "grim_proc": result.get("grim_proc", False)}, floor_id=floor_id)
            _spirit_blades_proc(game, player, floor, target, damage, hp_before, result)
        if not target.is_alive:
            game._finish_kill(player, target, floor, floor_id)


def _spirit_blades_proc(game: Any, player: Player, floor, target, damage: int, hp_before: int, result: dict) -> None:
    """`Talent.onAttackProc` with a SpiritBladesTracker: a chance for the blade to
    proc the Spirit Bow's enchantment; at +4 the enchantment is 10% stronger."""
    points = pts(player, Talent.SPIRIT_BLADES)
    if points <= 0 or random.randrange(SPIRIT_BLADES_ODDS) >= SPIRIT_BLADES_CHANCE_PER_POINT * points:
        return
    bow = spirit_bow(player)
    if bow is None or not bow.enchantment or player.has_buff("magic_immune"):
        return
    add_buff(player.buffs, SPIRIT_BLADES_TRACKER, 1.0, level=points)
    ctx = ProcContext(floor.mobs, target.pos.x, target.pos.y, floor,
                      lambda t, d, **kw: game.add_event(t, d, floor_id=player.floor_id, **kw), game)
    try:
        proc_weapon_enchantment(bow, player, target, damage, ctx)
        deal_attack_damage(target, 0, player, ctx, result)
    finally:
        remove_buff(player.buffs, SPIRIT_BLADES_TRACKER)
