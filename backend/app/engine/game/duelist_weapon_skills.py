# Copyright (C) 2026 ArtemNikov
#
"""The Duelist's melee weapon abilities: `MeleeWeapon.duelistAbility` of every
weapon in items/weapon/melee/*.java, with the shared `beforeAbilityUsed` /
`afterAbilityUsed` / `onAbilityKill` flow of items/weapon/melee/MeleeWeapon.java.

An ability is a strategy per weapon family; `use` runs one whole ability and
returns False when it was refused, which costs no charge and no time."""
from __future__ import annotations

import math
import random
import time
from typing import Any, Dict, Optional, Tuple

from app.engine.entities.player import Mob as _MobBase
from app.engine.entities.buffs import add_buff, get_buff, has_buff, remove_buff
from app.engine.game.armor_ability_base import resolve_target_entity
from app.engine.game.boss_targets import player_fov
from app.engine.game.buff_types.duelist import (
    BRAWLERS_STANCE,
    reset_brawlers_stance,
    spend_charge,
)
from app.engine.game.buff_types.weapon_abilities import (
    CHARGED_SHOT,
    CLEAVE_TRACKER,
    COMBO_STRIKE_TRACKER,
    DEFENSIVE_STANCE,
    GUARD_TRACKER,
    HARVEST_BLEED_TRACKER,
    RUNIC_SLASH_TRACKER,
    SPIN_TRACKER,
    SWORD_DANCE,
    augment_damage,
)
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import (
    CLEAVE_BOOST,
    CLEAVE_TRACKER_DURATION,
    COMBO_STRIKE_BOOST,
    COMBO_STRIKE_DURATION,
    FLAIL_MAX_SPINS,
    FLAIL_SPIN_DURATION,
    GREATAXE_BOOST,
    GREATAXE_BOOST_PER_LEVEL,
    GREATAXE_HP_LIMIT,
    GUARD_DURATION,
    HARVEST_BLEED,
    HEAVY_BLOW_BOOST,
    HEAVY_BLOW_DAZE,
    LUNGE_BOOST,
    PICKAXE_BOOST,
    PICKAXE_BOOST_PER_LEVEL,
    PICKAXE_ORGANIC_EXCEPTIONS,
    PICKAXE_VULNERABLE,
    RUNIC_SLASH_BOOST,
    RUNIC_SLASH_BOOST_PER_LEVEL,
    SNEAK_INVISIBILITY_BASE,
    SNEAK_RANGE,
    SPIKE_BOOST,
    SPIKE_KNOCKBACK,
    STANCE_DURATION_BASE,
    PERMANENT_BUFF_DURATION,
)
from app.engine.systems.combat import _is_surprise_attack, resolve_melee_attack

NO_TARGET = "ability_no_target"
TARGET_RANGE = "ability_target_range"
OCCUPIED = "ability_occupied"
NEIGHBOURS8 = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _lvl(player, weapon) -> int:
    """`buffedLvl()`: the weapon's level, as Twin Upgrades raises it."""
    return player.get_effective_weapon_level(weapon)


def _refuse(game, player, reason: str) -> bool:
    game.add_event("ACTION_FAILED", {"player": player.id, "reason": reason}, floor_id=player.floor_id, player_id=player.id)
    return False


def _floor(game, player):
    return game._get_or_create_floor(player.floor_id)


def _true_distance(ax: int, ay: int, bx: int, by: int) -> float:
    return math.hypot(ax - bx, ay - by)


def _blocked_by_char(game, floor, player, x: int, y: int, through_allies: bool = False) -> bool:
    blocker = game._entity_at(floor, player.floor_id, x, y, exclude_id=player.id)
    return blocker is not None and not (through_allies and blocker.faction == player.faction)


def can_attack(game, floor, player, weapon, enemy, through_allies: bool = False) -> bool:
    """`Hero.canAttack` with the weapon in use: adjacent, or within its reach
    along cells no other character blocks (`KindOfWeapon.canReach`); `through_allies` lets the strike pass
    the hero's allies."""
    ex, ey = enemy.pos.x, enemy.pos.y
    dist = max(abs(ex - player.pos.x), abs(ey - player.pos.y))
    if dist == 0:
        return False
    if dist == 1:
        return True
    reach = player.melee_reach() if player.fighting_unarmed() else (weapon.get_reach() if weapon is not None else 1)
    if dist > reach:
        return False
    flags = floor.flags
    seen = {(ex, ey): 0}
    frontier = [(ex, ey)]
    for step in range(1, reach + 1):
        nxt = []
        for cx, cy in frontier:
            for dx, dy in NEIGHBOURS8:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in seen or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                    continue
                if flags is not None and flags.solid[ny][nx]:
                    continue
                if (nx, ny) != (player.pos.x, player.pos.y) and _blocked_by_char(game, floor, player, nx, ny, through_allies):
                    continue
                seen[(nx, ny)] = step
                nxt.append((nx, ny))
        frontier = nxt
    return seen.get((player.pos.x, player.pos.y), reach + 1) <= reach


def find_enemy(game, floor, player, tx: Optional[int], ty: Optional[int], fov=None) -> Optional[Any]:
    """The foe on the chosen cell, as the abilities' target check accepts it."""
    if tx is None or ty is None:
        return None
    enemy = resolve_target_entity(game, player, floor, tx, ty)
    if enemy is None or enemy is player or not enemy.is_alive or enemy.faction == player.faction:
        return None
    if fov is None:
        fov = player_fov(game, player)
    return enemy if (tx, ty) in fov else None


def hero_attack(game, player, floor, enemy, weapon, dmg_multi: float = 1.0, flat: int = 0,
                hit_sound: bool = True, guaranteed_hit: bool = True) -> dict:
    """`hero.attack(enemy, dmgMulti, dmgBonus, Char.INFINITE_ACCURACY)`."""
    floor_id = player.floor_id
    res = resolve_melee_attack(
        attacker=player, defender=enemy, floor_mobs=floor.mobs, tile_x=enemy.pos.x, tile_y=enemy.pos.y,
        is_in_los=lambda a, b: game._is_in_los(a, b, floor_id=floor_id),
        dmg_multi=dmg_multi, flat_bonus=flat, guaranteed_hit=guaranteed_hit, surprise_check=True, round_damage=True,
        floor=floor, add_event=lambda t, d, **kw: game.add_event(t, d, floor_id=floor_id, **kw), game=game,
    )
    _emit_attack_events(game, player, enemy, res, weapon, hit_sound)
    return res


def _emit_attack_events(game, player, target, res: dict, weapon, hit_sound: bool) -> None:
    floor_id = player.floor_id
    if res.get("missed"):
        game.add_event("MISS", {"source": player.id, "target": target.id,
                                "defense_verb": res.get("defense_verb", "dodged")}, floor_id=floor_id)
        game.add_event("ATTACK", {"source": player.id, "target": target.id, "damage": 0, "surprise": False},
                       floor_id=floor_id)
        return
    dmg = res.get("damage", 0)
    game.add_event("ATTACK", {"source": player.id, "target": target.id, "damage": dmg,
                              "surprise": res.get("surprise", False), "crit": True,
                              "grim_proc": res.get("grim_proc", False)}, floor_id=floor_id)
    if dmg > 0:
        game.add_event("DAMAGE", {"target": target.id, "amount": dmg}, floor_id=floor_id)
    jitter = random.uniform(0.87, 1.15)
    sound = getattr(weapon, "hit_sound", None) or "HIT_SLASH"
    game.add_event("PLAY_SOUND", {"sound": sound, "rate": jitter * (getattr(weapon, "hit_sound_pitch", 1.0) or 1.0)},
                   floor_id=floor_id, source_player_id=player.id, echo_to_source=True)
    if hit_sound:
        game.add_event("PLAY_SOUND", {"sound": "HIT_STRONG", "rate": jitter}, floor_id=floor_id,
                       source_player_id=player.id, echo_to_source=True)


def _relocate(game, player, floor, x: int, y: int) -> None:
    """The hero lands on a cell (`Dungeon.level.occupyCell`)."""
    player.pos.x, player.pos.y = x, y
    game._invalidate_fov_cache()
    game.add_event("MOVE", {"entity": player.id, "x": x, "y": y}, floor_id=player.floor_id)
    game._process_cell_press(floor, player, player.floor_id)
    game._trigger_trap_if_needed(floor, player, player.floor_id)


def clear_line(game, floor, player, tx: int, ty: int) -> bool:
    """A projectile line from the hero reaches `(tx, ty)` unobstructed (`Ballistica.PROJECTILE`)."""
    from app.engine.systems.spd_ballistica import PROJECTILE, Ballistica, char_lookup
    line = Ballistica((player.pos.x, player.pos.y), (tx, ty), PROJECTILE, floor,
                      char_lookup(game, floor, player.floor_id))
    return line.collision_pos == (tx, ty)


def _spend(game, player, turns: float) -> None:
    """`hero.spendAndNext(turns)`; in a real-time room it also holds back her next swing."""
    game.spend_hero(player, turns)
    if turns > 0:
        player.last_attack_time = time.time()


class WeaponAbility:
    """`MeleeWeapon.duelistAbility` of one weapon family."""

    id = "ability"
    targeted = True

    def charge_use(self, player, weapon) -> float:
        """`baseChargeUse`: one charge by default."""
        return 1.0

    def use(self, game, player, weapon, tx: Optional[int], ty: Optional[int]) -> bool:
        raise NotImplementedError

    # --- MeleeWeapon.beforeAbilityUsed / afterAbilityUsed / onAbilityKill ---

    def before_used(self, game, player, weapon) -> None:
        """Pay for the ability and let the weapon's own attacks begin."""
        player.belongings._ability_weapon = weapon
        spend_charge(player, self.charge_use(player, weapon))
        player.talents.fire("before_ability_used", game, weapon)

    def after_used(self, game, player, weapon) -> None:
        player.belongings._ability_weapon = None
        player.talents.fire("after_ability_used", game, weapon)

    def killed(self, game, player, floor, enemy) -> None:
        """`MeleeWeapon.onAbilityKill`: the kill's rewards."""
        player.talents.fire("on_ability_kill", game, enemy)
        game._finish_kill(player, enemy, floor, player.floor_id)

    def abort(self, player) -> None:
        player.belongings._ability_weapon = None

    # --- shared target checks ---

    def target_in_reach(self, game, player, weapon, tx, ty, *, not_adjacent: bool = False):
        """The foe on `(tx, ty)` if it can be hit, else a refusal reason."""
        floor = _floor(game, player)
        enemy = find_enemy(game, floor, player, tx, ty)
        if enemy is None:
            return None, NO_TARGET
        player.belongings._ability_weapon = weapon
        try:
            ok = can_attack(game, floor, player, weapon, enemy)
        finally:
            player.belongings._ability_weapon = None
        if not ok or (not_adjacent and max(abs(enemy.pos.x - player.pos.x), abs(enemy.pos.y - player.pos.y)) == 1):
            return None, TARGET_RANGE
        return enemy, None


class CleaveAbility(WeaponAbility):
    """Sword family (`Sword.cleaveAbility`): an unmissable strike; a kill is
    free and makes the next Cleave free too."""

    id = "cleave"

    def charge_use(self, player, weapon) -> float:
        return 0.0 if has_buff(player.buffs, CLEAVE_TRACKER) else 1.0

    def use(self, game, player, weapon, tx, ty) -> bool:
        enemy, err = self.target_in_reach(game, player, weapon, tx, ty)
        if enemy is None:
            return _refuse(game, player, err)
        floor = _floor(game, player)
        boost = augment_damage(weapon, CLEAVE_BOOST[weapon.name] + _lvl(player, weapon))
        try:
            self.before_used(game, player, weapon)
            hero_attack(game, player, floor, enemy, weapon, 1.0, boost)
            if not enemy.is_alive:
                _spend(game, player, 0.0)
                self.killed(game, player, floor, enemy)
                if has_buff(player.buffs, CLEAVE_TRACKER):
                    remove_buff(player.buffs, CLEAVE_TRACKER)
                else:
                    add_buff(player.buffs, CLEAVE_TRACKER, CLEAVE_TRACKER_DURATION, stack_mode="extend")
            else:
                _spend(game, player, player.get_attack_delay())
                remove_buff(player.buffs, CLEAVE_TRACKER)
        finally:
            self.after_used(game, player, weapon)
        return True


class HeavyBlowAbility(WeaponAbility):
    """Mace family (`Mace.heavyBlowAbility`): bonus damage only against a
    surprised foe, and it dazes a survivor."""

    id = "heavy_blow"

    def use(self, game, player, weapon, tx, ty) -> bool:
        enemy, err = self.target_in_reach(game, player, weapon, tx, ty)
        if enemy is None:
            return _refuse(game, player, err)
        floor = _floor(game, player)
        base, per_level = HEAVY_BLOW_BOOST[weapon.name]
        boost = augment_damage(weapon, base + java_round(per_level * _lvl(player, weapon)))
        floor_id = player.floor_id
        if isinstance(enemy, _MobBase) and not _is_surprise_attack(
                player, enemy, lambda a, b: game._is_in_los(a, b, floor_id=floor_id), weapon):
            boost = 0
        try:
            self.before_used(game, player, weapon)
            res = hero_attack(game, player, floor, enemy, weapon, 1.0, boost)
            if res.get("hit") and not res.get("missed"):
                if enemy.is_alive:
                    add_buff(enemy.buffs, "daze", HEAVY_BLOW_DAZE, level=1, stack_mode="extend")
                else:
                    self.killed(game, player, floor, enemy)
            _spend(game, player, player.get_attack_delay())
        finally:
            self.after_used(game, player, weapon)
        return True


class SpikeAbility(WeaponAbility):
    """Spear and Glaive (`Spear.spikeAbility`): a reach attack that shoves its foe back."""

    id = "spike"

    def use(self, game, player, weapon, tx, ty) -> bool:
        enemy, err = self.target_in_reach(game, player, weapon, tx, ty, not_adjacent=True)
        if enemy is None:
            return _refuse(game, player, err)
        floor = _floor(game, player)
        base, per_level = SPIKE_BOOST[weapon.name]
        boost = augment_damage(weapon, base + java_round(per_level * _lvl(player, weapon)))
        old_pos = (enemy.pos.x, enemy.pos.y)
        try:
            self.before_used(game, player, weapon)
            res = hero_attack(game, player, floor, enemy, weapon, 1.0, boost)
            if res.get("hit") and not res.get("missed"):
                if enemy.is_alive and (enemy.pos.x, enemy.pos.y) == old_pos:
                    from app.engine.entities.wands.base import knockback_char
                    knockback_char(floor, enemy, enemy.pos.x - player.pos.x, enemy.pos.y - player.pos.y,
                                   SPIKE_KNOCKBACK, damage_on_collision=False, add_event=game.add_event,
                                   floor_id=player.floor_id)
                elif not enemy.is_alive:
                    self.killed(game, player, floor, enemy)
            _spend(game, player, player.get_attack_delay())
        finally:
            self.after_used(game, player, weapon)
        return True


class ComboStrikeAbility(WeaponAbility):
    """Gloves, Sai and Gauntlet (`Sai.comboStrikeAbility`): each recent melee
    hit adds to a single unmissable blow."""

    id = "combo_strike"

    def use(self, game, player, weapon, tx, ty) -> bool:
        enemy, err = self.target_in_reach(game, player, weapon, tx, ty)
        if enemy is None:
            return _refuse(game, player, err)
        floor = _floor(game, player)
        boost = augment_damage(weapon, COMBO_STRIKE_BOOST[weapon.name] + _lvl(player, weapon))
        try:
            self.before_used(game, player, weapon)
            tracker = get_buff(player.buffs, COMBO_STRIKE_TRACKER)
            recent = tracker.level if tracker is not None else 0
            if tracker is not None:
                remove_buff(player.buffs, COMBO_STRIKE_TRACKER)
            res = hero_attack(game, player, floor, enemy, weapon, 1.0, boost * recent, hit_sound=False)
            hit = bool(res.get("hit")) and not res.get("missed")
            if hit and not enemy.is_alive:
                self.killed(game, player, floor, enemy)
            if recent >= 2 and hit:
                game.add_event("PLAY_SOUND", {"sound": "HIT_STRONG"}, floor_id=player.floor_id,
                               source_player_id=player.id, echo_to_source=True)
            _spend(game, player, player.get_attack_delay())
        finally:
            self.after_used(game, player, weapon)
        return True


def add_combo_hit(player) -> None:
    """`Sai.ComboStrikeTracker.addHit`: a landed melee hit of a Duelist."""
    tracker = get_buff(player.buffs, COMBO_STRIKE_TRACKER)
    hits = (tracker.level if tracker is not None else 0) + 1
    tracker = add_buff(player.buffs, COMBO_STRIKE_TRACKER, COMBO_STRIKE_DURATION)
    tracker.level = hits
    tracker.remaining = COMBO_STRIKE_DURATION


class HarvestAbility(WeaponAbility):
    """Sickle and War Scythe (`Sickle.harvestAbility`): the blow's damage is dealt as bleeding."""

    id = "harvest"

    def use(self, game, player, weapon, tx, ty) -> bool:
        enemy, err = self.target_in_reach(game, player, weapon, tx, ty)
        if enemy is None:
            return _refuse(game, player, err)
        floor = _floor(game, player)
        base, per_level = HARVEST_BLEED[weapon.name]
        bleed = augment_damage(weapon, java_round(base + per_level * _lvl(player, weapon)))
        try:
            self.before_used(game, player, weapon)
            tracker = add_buff(enemy.buffs, HARVEST_BLEED_TRACKER, 1.0, stack_mode="extend")
            tracker.source_id = f"harvest:{player.id}"
            hero_attack(game, player, floor, enemy, weapon, 0.0, bleed)
            remove_buff(enemy.buffs, HARVEST_BLEED_TRACKER)
            _spend(game, player, player.get_attack_delay())
            if not enemy.is_alive:
                self.killed(game, player, floor, enemy)
        finally:
            self.after_used(game, player, weapon)
        return True


class LungeAbility(WeaponAbility):
    """Rapier and Katana (`Rapier.lungeAbility`): leap beside a foe two cells
    or more away and strike it."""

    id = "lunge"

    def use(self, game, player, weapon, tx, ty) -> bool:
        if tx is None or ty is None:
            return False
        floor = _floor(game, player)
        fov = player_fov(game, player)
        enemy = None
        if (tx, ty) in fov:
            enemy = find_enemy(game, floor, player, tx, ty, fov)
            if enemy is None:
                return _refuse(game, player, NO_TARGET)
        reach = weapon.get_reach()
        dist = max(abs(tx - player.pos.x), abs(ty - player.pos.y))
        if has_buff(player.buffs, "roots") or dist < 2 or dist - 1 > reach:
            return _refuse(game, player, TARGET_RANGE)
        dest = self._lunge_cell(game, floor, player, tx, ty, reach)
        if dest is None:
            return _refuse(game, player, TARGET_RANGE)
        base, per_level = LUNGE_BOOST[weapon.name]
        boost = augment_damage(weapon, base + java_round(per_level * _lvl(player, weapon)))
        game.add_event("PLAY_SOUND", {"sound": "MISS", "rate": 1.0}, floor_id=player.floor_id, source_player_id=player.id)
        _relocate(game, player, floor, dest[0], dest[1])
        player.belongings._ability_weapon = weapon
        try:
            if enemy is not None and can_attack(game, floor, player, weapon, enemy):
                self.before_used(game, player, weapon)
                res = hero_attack(game, player, floor, enemy, weapon, 1.0, boost)
                if res.get("hit") and not res.get("missed") and not enemy.is_alive:
                    self.killed(game, player, floor, enemy)
                _spend(game, player, player.get_attack_delay())
                self.after_used(game, player, weapon)
            else:
                player.belongings._ability_weapon = None
                spend_charge(player, 1.0)
                _refuse(game, player, NO_TARGET)
                _spend(game, player, 1.0 / max(0.1, player.get_movement_speed()))
        finally:
            player.belongings._ability_weapon = None
        return True

    @staticmethod
    def _lunge_cell(game, floor, player, tx, ty, reach) -> Optional[Tuple[int, int]]:
        best = None
        flags = floor.flags
        for dx, dy in NEIGHBOURS8:
            nx, ny = player.pos.x + dx, player.pos.y + dy
            if not (0 <= nx < floor.width and 0 <= ny < floor.height):
                continue
            if max(abs(nx - tx), abs(ny - ty)) > reach or _blocked_by_char(game, floor, player, nx, ny):
                continue
            if flags is not None and not (flags.passable[ny][nx] or (flags.avoid[ny][nx] and player.flying)):
                continue
            if best is None or _true_distance(nx, ny, tx, ty) < _true_distance(best[0], best[1], tx, ty):
                best = (nx, ny)
        return best


class SneakAbility(WeaponAbility):
    """Dagger, Dirk and Assassin's Blade (`Dagger.sneakAbility`): step to a
    nearby cell in sight and turn invisible for a moment."""

    id = "sneak"

    def use(self, game, player, weapon, tx, ty) -> bool:
        if tx is None or ty is None:
            return False
        floor = _floor(game, player)
        max_dist = SNEAK_RANGE[weapon.name]
        if (has_buff(player.buffs, "roots") or (tx, ty) not in player_fov(game, player)
                or not self._within_walk(floor, player, tx, ty, max_dist)):
            return _refuse(game, player, TARGET_RANGE)
        if _blocked_by_char(game, floor, player, tx, ty):
            return _refuse(game, player, OCCUPIED)
        try:
            self.before_used(game, player, weapon)
            add_buff(player.buffs, "invisibility", SNEAK_INVISIBILITY_BASE + _lvl(player, weapon) - 1,
                     level=1, stack_mode="extend")
            _relocate(game, player, floor, tx, ty)
            game.add_event("PLAY_SOUND", {"sound": "PUFF", "rate": 1.0}, floor_id=player.floor_id,
                           source_player_id=player.id)
            _spend(game, player, 0.0)
        finally:
            self.after_used(game, player, weapon)
        return True

    @staticmethod
    def _within_walk(floor, player, tx: int, ty: int, max_dist: int) -> bool:
        flags = floor.flags
        seen = {(player.pos.x, player.pos.y)}
        frontier = [(player.pos.x, player.pos.y)]
        for _ in range(max_dist):
            nxt = []
            for cx, cy in frontier:
                for dx, dy in NEIGHBOURS8:
                    nx, ny = cx + dx, cy + dy
                    if (nx, ny) in seen or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                        continue
                    if flags is not None and not (flags.passable[ny][nx] or flags.avoid[ny][nx]):
                        continue
                    seen.add((nx, ny))
                    nxt.append((nx, ny))
            frontier = nxt
        return (tx, ty) in seen


class GuardAbility(WeaponAbility):
    """Round Shield and Greatshield (`RoundShield.guardAbility`): every attack
    on the hero misses for a few turns."""

    id = "guard"
    targeted = False

    def use(self, game, player, weapon, tx, ty) -> bool:
        try:
            self.before_used(game, player, weapon)
            duration = GUARD_DURATION[weapon.name] + _lvl(player, weapon)
            tracker = add_buff(player.buffs, GUARD_TRACKER, duration, stack_mode="extend")
            tracker.state.has_blocked = False
            game.add_event("PLAY_ANIMATION", {"player": player.id, "animation": "operate"}, floor_id=player.floor_id)
            _spend(game, player, 1.0)
        finally:
            self.after_used(game, player, weapon)
        return True


class StanceAbility(WeaponAbility):
    """Quarterstaff (`DefensiveStance`) and Scimitar (`SwordDance`): an instant buff."""

    id = "stance"
    targeted = False

    def __init__(self, buff_key: str) -> None:
        self.buff_key = buff_key

    def use(self, game, player, weapon, tx, ty) -> bool:
        try:
            self.before_used(game, player, weapon)
            add_buff(player.buffs, self.buff_key, STANCE_DURATION_BASE + _lvl(player, weapon), stack_mode="extend")
            game.add_event("PLAY_ANIMATION", {"player": player.id, "animation": "operate"}, floor_id=player.floor_id)
            _spend(game, player, 0.0)
        finally:
            self.after_used(game, player, weapon)
        return True


class LashAbility(WeaponAbility):
    """Whip (`Whip.duelistAbility`): strike every enemy in reach and sight."""

    id = "lash"
    targeted = False

    def use(self, game, player, weapon, tx, ty) -> bool:
        floor = _floor(game, player)
        fov = player_fov(game, player)
        player.belongings._ability_weapon = weapon
        try:
            targets = [
                m for m in list(floor.mobs.values()) + [p for p in game._players_on_floor(player.floor_id) if p is not player]
                if m.is_alive and m.faction != player.faction and (m.pos.x, m.pos.y) in fov
                and can_attack(game, floor, player, weapon, m)
            ]
        finally:
            player.belongings._ability_weapon = None
        if not targets:
            return _refuse(game, player, NO_TARGET)
        try:
            self.before_used(game, player, weapon)
            game.add_event("PLAY_SOUND", {"sound": "MISS", "rate": 1.0}, floor_id=player.floor_id, source_player_id=player.id)
            for enemy in targets:
                if not enemy.is_alive:
                    continue
                hero_attack(game, player, floor, enemy, weapon, 1.0, 0, hit_sound=False)
                if not enemy.is_alive:
                    self.killed(game, player, floor, enemy)
            _spend(game, player, player.get_attack_delay())
        finally:
            self.after_used(game, player, weapon)
        return True


class SpinAbility(WeaponAbility):
    """Flail (`Flail.duelistAbility`): wind up to three spins, 1 turn each, and
    the next attack is unmissable and hits harder per spin."""

    id = "spin"
    targeted = False

    def charge_use(self, player, weapon) -> float:
        return 0.0 if has_buff(player.buffs, SPIN_TRACKER) else 1.0

    def use(self, game, player, weapon, tx, ty) -> bool:
        spin = get_buff(player.buffs, SPIN_TRACKER)
        if spin is not None and spin.level >= FLAIL_MAX_SPINS:
            return _refuse(game, player, "spin_warn")
        try:
            self.before_used(game, player, weapon)
            spins = (spin.level if spin is not None else 0) + 1
            spin = add_buff(player.buffs, SPIN_TRACKER, FLAIL_SPIN_DURATION, stack_mode="extend")
            spin.level = spins
            spin.remaining = max(spin.remaining, FLAIL_SPIN_DURATION)
            game.add_event("PLAY_ANIMATION", {"player": player.id, "animation": "operate"}, floor_id=player.floor_id)
            _spend(game, player, 1.0)
        finally:
            self.after_used(game, player, weapon)
        return True


class ChargedShotAbility(WeaponAbility):
    """Crossbow (`Crossbow.duelistAbility`): the next shot cannot miss and flings its target."""

    id = "charged_shot"
    targeted = False

    def use(self, game, player, weapon, tx, ty) -> bool:
        if has_buff(player.buffs, CHARGED_SHOT):
            return _refuse(game, player, "ability_cant_use")
        try:
            self.before_used(game, player, weapon)
            add_buff(player.buffs, CHARGED_SHOT, PERMANENT_BUFF_DURATION, stack_mode="extend")
            game.add_event("PLAY_ANIMATION", {"player": player.id, "animation": "operate"}, floor_id=player.floor_id)
            _spend(game, player, 0.0)
        finally:
            self.after_used(game, player, weapon)
        return True


class RunicSlashAbility(WeaponAbility):
    """Runic Blade (`RunicBlade.duelistAbility`): an unmissable strike with a boosted enchantment."""

    id = "runic_slash"

    def use(self, game, player, weapon, tx, ty) -> bool:
        floor = _floor(game, player)
        enemy = find_enemy(game, floor, player, tx, ty)
        if enemy is None:
            return _refuse(game, player, NO_TARGET)
        boost = RUNIC_SLASH_BOOST + RUNIC_SLASH_BOOST_PER_LEVEL * _lvl(player, weapon)
        tracker = add_buff(player.buffs, RUNIC_SLASH_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
        tracker.level = boost * 2
        player.belongings._ability_weapon = weapon
        try:
            if not can_attack(game, floor, player, weapon, enemy):
                remove_buff(player.buffs, RUNIC_SLASH_TRACKER)
                return _refuse(game, player, TARGET_RANGE)
            self.before_used(game, player, weapon)
            res = hero_attack(game, player, floor, enemy, weapon, 1.0, 0)
            if res.get("hit") and not res.get("missed") and not enemy.is_alive:
                self.killed(game, player, floor, enemy)
            remove_buff(player.buffs, RUNIC_SLASH_TRACKER)
            _spend(game, player, player.get_attack_delay())
        finally:
            self.after_used(game, player, weapon)
        return True


class RetributionAbility(WeaponAbility):
    """Greataxe (`Greataxe.duelistAbility`): only below half health, one
    crushing unmissable blow; a kill is free."""

    id = "retribution"

    def use(self, game, player, weapon, tx, ty) -> bool:
        if player.hp / max(player.get_total_max_hp(), 1) >= GREATAXE_HP_LIMIT:
            return _refuse(game, player, "ability_cant_use")
        enemy, err = self.target_in_reach(game, player, weapon, tx, ty)
        if enemy is None:
            return _refuse(game, player, err)
        floor = _floor(game, player)
        boost = augment_damage(weapon, GREATAXE_BOOST + GREATAXE_BOOST_PER_LEVEL * _lvl(player, weapon))
        try:
            self.before_used(game, player, weapon)
            hero_attack(game, player, floor, enemy, weapon, 1.0, boost)
            if not enemy.is_alive:
                _spend(game, player, 0.0)
                self.killed(game, player, floor, enemy)
            else:
                _spend(game, player, player.get_attack_delay())
        finally:
            self.after_used(game, player, weapon)
        return True


class PierceAbility(WeaponAbility):
    """Pickaxe (`Pickaxe.duelistAbility`): a bonus against inorganic and tough-shelled foes, then Vulnerable."""

    id = "pierce"

    def use(self, game, player, weapon, tx, ty) -> bool:
        enemy, err = self.target_in_reach(game, player, weapon, tx, ty)
        if enemy is None:
            return _refuse(game, player, err)
        floor = _floor(game, player)
        boost = 0
        if "INORGANIC" in (getattr(enemy, "properties", None) or ()) or type(enemy).__name__ in PICKAXE_ORGANIC_EXCEPTIONS:
            boost = augment_damage(weapon, PICKAXE_BOOST + PICKAXE_BOOST_PER_LEVEL * _lvl(player, weapon))
        try:
            self.before_used(game, player, weapon)
            res = hero_attack(game, player, floor, enemy, weapon, 1.0, boost)
            if res.get("hit") and not res.get("missed"):
                if enemy.is_alive:
                    add_buff(enemy.buffs, "vulnerable", PICKAXE_VULNERABLE, level=1, stack_mode="extend")
                else:
                    self.killed(game, player, floor, enemy)
            _spend(game, player, player.get_attack_delay())
        finally:
            self.after_used(game, player, weapon)
        return True


class BrawlersStanceAbility(WeaponAbility):
    """Ring of Force (`RingOfForce.execute(AC_ABILITY)`): toggle Brawler's Stance; no charge, no time."""

    id = "brawlers_stance"
    targeted = False

    def charge_use(self, player, weapon) -> float:
        return 0.0

    def use(self, game, player, weapon, tx, ty) -> bool:
        stance = get_buff(player.buffs, BRAWLERS_STANCE)
        if stance is not None:
            if not stance.state.active:
                reset_brawlers_stance(player)
            else:
                stance.state.active = False
        else:
            reset_brawlers_stance(player)
        game.add_event("BRAWLER_STANCE_TOGGLE", {"player": player.id, "active": player.brawler_stance},
                       floor_id=player.floor_id)
        game.add_event("PLAY_ANIMATION", {"player": player.id, "animation": "operate"}, floor_id=player.floor_id)
        return True


CLEAVE = CleaveAbility()
HEAVY_BLOW = HeavyBlowAbility()
SPIKE = SpikeAbility()
COMBO_STRIKE = ComboStrikeAbility()
HARVEST = HarvestAbility()
LUNGE = LungeAbility()
SNEAK = SneakAbility()
GUARD = GuardAbility()
LASH = LashAbility()
SPIN = SpinAbility()
CHARGED_SHOT_ABILITY = ChargedShotAbility()
RUNIC_SLASH = RunicSlashAbility()
RETRIBUTION = RetributionAbility()
PIERCE = PierceAbility()
BRAWLERS_STANCE_ABILITY = BrawlersStanceAbility()

WEAPON_SKILL_MAP: Dict[str, WeaponAbility] = {
    "Worn Shortsword": CLEAVE, "Shortsword": CLEAVE, "Sword": CLEAVE, "Longsword": CLEAVE, "Greatsword": CLEAVE,
    "Cudgel": HEAVY_BLOW, "Hand Axe": HEAVY_BLOW, "Mace": HEAVY_BLOW, "Battle Axe": HEAVY_BLOW, "War Hammer": HEAVY_BLOW,
    "Spear": SPIKE, "Glaive": SPIKE,
    "Gloves": COMBO_STRIKE, "Sai": COMBO_STRIKE, "Gauntlet": COMBO_STRIKE,
    "Sickle": HARVEST, "War Scythe": HARVEST,
    "Rapier": LUNGE, "Katana": LUNGE,
    "Dagger": SNEAK, "Dirk": SNEAK, "Assassin's Blade": SNEAK,
    "Round Shield": GUARD, "Greatshield": GUARD,
    "Quarterstaff": StanceAbility(DEFENSIVE_STANCE), "Scimitar": StanceAbility(SWORD_DANCE),
    "Whip": LASH, "Flail": SPIN, "Crossbow": CHARGED_SHOT_ABILITY, "Runic Blade": RUNIC_SLASH,
    "Greataxe": RETRIBUTION, "Pickaxe": PIERCE,
    "Ring of Force": BRAWLERS_STANCE_ABILITY,
}


def get_weapon_skill_for_weapon(weapon) -> Optional[WeaponAbility]:
    """The ability of a wielded weapon; the Mage's Staff has none."""
    if weapon is None:
        return None
    return WEAPON_SKILL_MAP.get(getattr(weapon, "name", ""))
