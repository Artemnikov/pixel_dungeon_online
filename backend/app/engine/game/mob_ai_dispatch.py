# Copyright (C) 2026 ArtemNikov
#
"""Per-mob tick entry point: skip/ally handling and dispatch to boss-specific
AI update methods (defined in the various ai_*.py mixins), falling through to
generic mob AI (see mob_ai_movement.py) when no special case applies.
"""

import time
from typing import Optional

from app.engine.entities.base import Faction, Position, is_hostile
from app.engine.entities.mobs import (
    CrystalMimic, GhostHeroMob, HawkAlly, LightAlly, MirrorImage, ShadowClone, Goo, DwarfKing, YogDzewa, DM300,
    DemonSpawner, Pylon, Sentry, BurningFist, SoiledFist, RottingFist, RustedFist,
    BrightFist, DarkFist, Guard, Necromancer, Tengu, Eye, RedShaman,
    BlueShaman, PurpleShaman, Warlock, Spinner, DM200, DM100, Scorpio, RipperDemon,
    RatKing,
)
from app.engine.entities.mobs.sewers import SpdRat
from app.engine.entities.blacksmith_quest import (
    CrystalGuardian, CrystalSpire, CrystalWisp, GnollGeomancer, GnollGuard, GnollSapper,
)
from app.engine.entities.wandmaker_quest import NewbornFireElemental
from app.engine.game.constants import AUTO_MOVE_INTERVAL, GAME_MODE_TURNBASED, SURPRISE_WINDOW_SECONDS
from app.engine.game.ally_pathing import ally_step_to
from app.engine.game.floor_state import FloorState
from app.engine.game.ai_demon_spawner import _update_demon_spawner
from app.engine.game.ai_rat_king import _update_rat_king
from app.engine.game.ai_dm100 import _update_dm100
from app.engine.game.ai_dm200 import _update_dm200
from app.engine.game.ai_dm300 import _update_dm300, _tick_dm300_pending_rockfall
from app.engine.game.ai_dwarf_king import _update_dwarf_king
from app.engine.game.ai_eye import _update_eye
from app.engine.game.ai_goo import _update_goo
from app.engine.game.ai_guard import _update_guard
from app.engine.game.ai_mirror_image import _refresh_mirror_image_stats
from app.engine.game.ai_shadow_clone import update_shadow_clone
from app.engine.game.ai_spirit_hawk import update_spirit_hawk
from app.engine.game.ai_necromancer import _update_necromancer
from app.engine.game.ai_newborn_elemental import _update_newborn_elemental
from app.engine.game.ai_pylon import _activate_pylon, _update_pylon
from app.engine.game.ai_sentry import _update_sentry
from app.engine.game.ai_shaman import _update_shaman
from app.engine.game.ai_spinner import _update_spinner
from app.engine.game.ai_warlock import _update_warlock
from app.engine.game.ai_yog_dzewa import _update_yog_dzewa
from app.engine.game.ai_yog_fists import _update_yog_fist
from app.engine.game.ai_ripper import _update_ripper
from app.engine.game.ai_scorpio import _update_scorpio
from app.engine.game.ai_mining import (
    _tick_gnoll_pending_abilities,
    _update_crystal_guardian,
    _update_crystal_spire,
    _update_crystal_wisp,
    _update_gnoll_geomancer,
    _update_gnoll_guard,
    _update_gnoll_sapper,
)


class MobAIDispatchMixin:
    def _tick_mob(self, mob, floor: FloorState, floor_id: int) -> None:
        if not mob.is_alive:
            return

        if self._ascension_mob_tick(mob, floor, floor_id):
            return

        if isinstance(mob, CrystalMimic) and mob.disguised:
            return

        if isinstance(mob, SpdRat):
            mob.update_ratmogrify_alignment(self, floor_id)

        if isinstance(mob, RatKing):
            _update_rat_king(self, mob, floor, floor_id)
            return

        if mob.faction == Faction.PLAYER or getattr(mob, "owner_id", None) is not None:
            if isinstance(mob, GhostHeroMob):
                owner = self.players.get(mob.owner_id)
                self._refresh_ghost_hero_stats(mob, owner, floor, floor_id)
                if not mob.is_alive:
                    return
            if isinstance(mob, MirrorImage):
                owner = self.players.get(mob.owner_id)
                _refresh_mirror_image_stats(self, mob, owner, floor, floor_id)
                if not mob.is_alive:
                    return
            if isinstance(mob, (ShadowClone, LightAlly)):
                update_shadow_clone(self, mob, floor, floor_id)
                return
            if isinstance(mob, HawkAlly):
                update_spirit_hawk(self, mob, floor, floor_id)
                return
            if mob.type not in ("ninja_log", "npc", "afterimage"):
                self._update_shadow_ally(mob, floor, floor_id)
            return

        if isinstance(mob, DM300):
            _tick_dm300_pending_rockfall(self, mob, floor, floor_id)

        if isinstance(mob, (GnollGeomancer, GnollSapper)) and mob.has_buff("stagger"):
            _tick_gnoll_pending_abilities(self, mob, floor, floor_id)

        if isinstance(mob, DM300):
            if getattr(mob, "pending_invuln_hint", False):
                mob.pending_invuln_hint = False
                self.add_event("MESSAGE", {
                    "text": "DM-300 is invulnerable while it is being energized by a pylon!",
                }, floor_id=floor_id)
            if mob.pending_pylon_activation:
                mob.pending_pylon_activation = False
                is_stronger = "stronger_bosses" in getattr(self, "challenges", set())
                stagger_dur = 1.0 if is_stronger else 1.5
                self.add_event("DM300_SUPERCHARGE", {
                    "mob": mob.id,
                    "x": mob.pos.x,
                    "y": mob.pos.y,
                    "duration_ms": int(stagger_dur * 1000),
                }, floor_id=floor_id)
                target_p = self._find_nearest_player(mob.pos, floor_id)
                _activate_pylon(self, floor, floor_id, near_pos=target_p.pos if target_p else mob.pos)
                mob.add_buff("stagger", duration=stagger_dur)
                self.add_event("BOSS_YELL", {"mob": mob.id, "text": "SUSTAINING DAMAGE! ACTIVATING POWER PYLON!",
                                             "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)

        if mob.has_buff("stagger"):
            return

        self._track_mob_surprise_windows(mob, floor, floor_id)

        if isinstance(mob, Goo):
            if _update_goo(self, mob, floor, floor_id):
                return

        if isinstance(mob, DwarfKing):
            if _update_dwarf_king(self, mob, floor, floor_id):
                return

        if isinstance(mob, YogDzewa):
            _update_yog_dzewa(self, mob, floor, floor_id)
            return

        if isinstance(mob, DM300):
            if _update_dm300(self, mob, floor, floor_id):
                return

        if isinstance(mob, DemonSpawner):
            _update_demon_spawner(self, mob, floor, floor_id)
            return

        if isinstance(mob, Pylon):
            _update_pylon(self, mob, floor, floor_id)
            return

        if isinstance(mob, Sentry):
            _update_sentry(self, mob, floor, floor_id)
            return

        if isinstance(mob, (BurningFist, SoiledFist, RottingFist,
                             RustedFist, BrightFist, DarkFist)):
            if _update_yog_fist(self, mob, floor, floor_id):
                return

        if isinstance(mob, Guard):
            if _update_guard(self, mob, floor, floor_id):
                return

        if isinstance(mob, Necromancer):
            if _update_necromancer(self, mob, floor, floor_id):
                return

        if isinstance(mob, Tengu):
            if self._update_tengu(mob, floor, floor_id):
                return

        if isinstance(mob, Eye):
            if _update_eye(self, mob, floor, floor_id):
                return

        if isinstance(mob, Scorpio):
            if _update_scorpio(self, mob, floor, floor_id):
                return

        if isinstance(mob, RipperDemon):
            if _update_ripper(self, mob, floor, floor_id):
                return

        if isinstance(mob, (RedShaman, BlueShaman, PurpleShaman)):
            if _update_shaman(self, mob, floor, floor_id):
                return

        if isinstance(mob, Warlock):
            if _update_warlock(self, mob, floor, floor_id):
                return

        if isinstance(mob, Spinner):
            if _update_spinner(self, mob, floor, floor_id):
                return

        if isinstance(mob, DM200):
            if _update_dm200(self, mob, floor, floor_id):
                return

        if isinstance(mob, DM100):
            if _update_dm100(self, mob, floor, floor_id):
                return

        if isinstance(mob, NewbornFireElemental):
            if _update_newborn_elemental(self, mob, floor, floor_id):
                return

        if isinstance(mob, CrystalSpire):
            _update_crystal_spire(self, mob, floor, floor_id)
            return

        if isinstance(mob, CrystalGuardian):
            if _update_crystal_guardian(self, mob, floor, floor_id):
                return

        if isinstance(mob, CrystalWisp):
            if _update_crystal_wisp(self, mob, floor, floor_id):
                return

        if isinstance(mob, GnollGeomancer):
            _update_gnoll_geomancer(self, mob, floor, floor_id)
            return

        if isinstance(mob, GnollSapper):
            if _update_gnoll_sapper(self, mob, floor, floor_id):
                return

        if isinstance(mob, GnollGuard):
            if _update_gnoll_guard(self, mob, floor, floor_id):
                return

        return self._tick_generic_mob_ai(mob, floor, floor_id)

    def _refresh_ghost_hero_stats(self, mob, owner, floor: FloorState, floor_id: int) -> None:
        from app.engine.entities.items.artifacts import DriedRose
        if owner is None or not owner.is_alive or owner.floor_id != floor_id:
            mob.is_alive = False
            mob.hp = 0
            floor.mobs.pop(mob.id, None)
            self.add_event("DEATH", {"target": mob.id}, floor_id=floor_id)
            return

        rose: Optional[DriedRose] = None
        for item in owner.belongings.all_items():
            if isinstance(item, DriedRose):
                rose = item
                break

        mhp = 20 if rose is None else 20 + 8 * rose.level
        mob.max_hp = mhp
        mob.hp = min(mob.hp, mhp)
        mob.defense_skill = owner.level + 4
        mob.attack_skill = owner.level + 9
        if rose and rose.weapon:
            mob.attack_skill = int(mob.attack_skill * getattr(rose.weapon, "acc_factor", 1.0))
            mob.damage_min = rose.weapon.dmg_min(rose.weapon.level)
            mob.damage_max = rose.weapon.dmg_max(rose.weapon.level)
        else:
            mob.damage_min = 0
            mob.damage_max = 5

    def _update_shadow_ally(self, ally, floor: FloorState, floor_id: int):
        from app.engine.entities.mobs import GhostHeroMob
        move_times = getattr(self, "_ally_move_times", None)
        if move_times is None:
            move_times = self._ally_move_times = {}
        now = time.time()
        if now - move_times.get(ally.id, 0.0) < AUTO_MOVE_INTERVAL:
            return

        enemies = [m for m in floor.mobs.values()
                   if m.is_alive and is_hostile(ally, m)]
        enemies.extend(
            p for p in self._players_on_floor(floor_id)
            if p.is_alive and not p.is_downed and is_hostile(ally, p) and p.invisible == 0
        )

        # If GhostHeroMob has a direct position, prioritize it
        if isinstance(ally, GhostHeroMob) and ally.direct_x is not None:
            dx, dy = ally.direct_x, ally.direct_y
            # Find nearest enemy to the direct position
            target = None
            best = 999
            for m in enemies:
                d = self._get_distance(Position(x=dx, y=dy), m.pos)
                if d < best and self._is_in_los(ally.pos, m.pos, floor_id=floor_id):
                    best, target = d, m
            if target is not None and best <= 1:
                move_times[ally.id] = now
                ally.last_attack_time = now - ally.attack_cooldown
                adx = (target.pos.x > ally.pos.x) - (target.pos.x < ally.pos.x)
                ady = (target.pos.y > ally.pos.y) - (target.pos.y < ally.pos.y)
                self.move_entity(ally.id, adx, ady)
                return
            if ally.pos.x != dx or ally.pos.y != dy:
                move_times[ally.id] = now
                step = ally_step_to(self, ally, floor, floor_id, Position(x=dx, y=dy))
                if step:
                    self.move_entity(ally.id, step[0], step[1])
                return
            # Already at direct position, defend it (attack adjacent enemies)
            if target is not None and best <= ally.attack_range:
                move_times[ally.id] = now
                ally.last_attack_time = now - ally.attack_cooldown
                adx = (target.pos.x > ally.pos.x) - (target.pos.x < ally.pos.x)
                ady = (target.pos.y > ally.pos.y) - (target.pos.y < ally.pos.y)
                self.move_entity(ally.id, adx, ady)
            return

        target = None
        best = 999
        for m in enemies:
            d = self._get_distance(ally.pos, m.pos)
            if d < best and self._is_in_los(ally.pos, m.pos, floor_id=floor_id):
                best, target = d, m

        if target is not None:
            move_times[ally.id] = now
            if best <= getattr(ally, "attack_range", 1):
                ally.last_attack_time = now - ally.attack_cooldown
                adx = (target.pos.x > ally.pos.x) - (target.pos.x < ally.pos.x)
                ady = (target.pos.y > ally.pos.y) - (target.pos.y < ally.pos.y)
                self.move_entity(ally.id, adx, ady)
            else:
                step = ally_step_to(self, ally, floor, floor_id, target.pos, hunting=True)
                if step:
                    self.move_entity(ally.id, step[0], step[1])
            return

        # No enemy visible: mirror images wander randomly (SPD MirrorImage
        # wanders like any mob when idle), other allies return to owner.
        if isinstance(ally, MirrorImage):
            step = self._pick_wander_step(ally, floor, floor_id, now)
            if step:
                move_times[ally.id] = now
                self.move_entity(ally.id, *step)
        else:
            owner = self.players.get(getattr(ally, "owner_id", None) or "")
            if owner is not None and owner.floor_id == floor_id:
                if self._get_distance(ally.pos, owner.pos) > 1:
                    move_times[ally.id] = now
                    step = ally_step_to(self, ally, floor, floor_id, owner.pos)
                    if step:
                        self.move_entity(ally.id, step[0], step[1])

    def _track_mob_surprise_windows(self, mob, floor: FloorState, floor_id: int) -> None:
        """Arm per-player surprise-attack windows on LOS reacquisition.

        Mirrors SPD Mob.surprisedBy: a mob that saw a player, lost sight of
        them, then sees them again has a stale enemySeen — strikes land as
        surprise attacks. The real-time loop makes that stale-tick window an
        explicit SURPRISE_WINDOW_SECONDS timer, armed on the lost→reacquired
        transition of each player's per-tick LOS state. In turn-based mode,
        `enemy_seen` directly tracks whether the mob has line of sight on the
        player on its turn."""
        now = time.time()
        for target in self._players_on_floor(floor_id):
            if not target.is_alive or target.is_downed or target.is_afk or target.invisible > 0:
                mob.enemy_seen[target.id] = False
                mob.los_prev_seen[target.id] = False
                continue
            in_los = self._is_in_los(mob.pos, target.pos, floor_id, distance=self._view_distance(mob))
            prev = mob.los_prev_seen.get(target.id)
            if getattr(self, "game_mode", None) != GAME_MODE_TURNBASED and prev is False and in_los:
                mob.surprise_windows[target.id] = now + SURPRISE_WINDOW_SECONDS
            mob.los_prev_seen[target.id] = in_los

            if mob.ai_state in ("hunting", "fleeing"):
                mob.enemy_seen[target.id] = in_los
            else:
                mob.enemy_seen[target.id] = False
