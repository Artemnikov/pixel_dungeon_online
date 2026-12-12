from app.engine.entities.buffs import has_buff
from app.engine.game.constants import TICK_DURATION
from app.engine.game.tick_steps import (
    finalize_dead_players,
    run_blob_round_upkeep,
    run_buff_upkeep,
    run_dot_upkeep,
    run_hazard_round_upkeep,
    run_respawn_upkeep,
    run_world_round_upkeep,
    sync_all_effects,
)

from app.engine.game.spawning import _universal_extra_pool  # noqa: F401


class TickMixin:
    def update_tick(self):
        self._invalidate_fov_cache()
        self._mob_effects.clear()

        dt = TICK_DURATION
        active_ids = self.active_floor_ids
        preserve_afk = getattr(self, "_preserve_afk_players", False)

        for player in self.players.values():
            if preserve_afk and player.is_afk and player.is_alive:
                continue
            run_buff_upkeep(
                self, player,
                self._get_or_create_floor(player.floor_id),
                player.floor_id, True, dt,
            )
            self._tick_dust_ghost_spawner(player)

        for floor_id in active_ids:
            floor = self.floors[floor_id]
            for mob in list(floor.mobs.values()):
                if not mob.is_alive:
                    if mob.split_death:
                        mob.split_death = False
                        self._finish_kill(None, mob, floor, floor_id)
                    continue
                run_buff_upkeep(self, mob, floor, floor_id, False, dt)

        run_blob_round_upkeep(self, active_ids)

        for floor_id in active_ids:
            run_hazard_round_upkeep(self, floor_id)

        self._emit_state_effects()

        finalize_dead_players(self)
        sync_all_effects(self)

        for player in self.players.values():
            if preserve_afk and player.is_afk and player.is_alive:
                continue
            self._tick_player(player, dt)

        for floor_id in active_ids:
            floor = self.floors[floor_id]
            active_players = [
                p for p in self._players_on_floor(floor_id)
                if p.is_alive and not p.is_downed and not (preserve_afk and p.is_afk)
            ]
            if not active_players:
                continue

            run_dot_upkeep(self, floor_id, active_players)
            run_respawn_upkeep(self, floor_id, floor, active_players)
            self._update_prison_boss(floor, floor_id)

            time_frozen = any(has_buff(p.buffs, "time_bubble") for p in active_players)
            if not time_frozen:
                for mob in list(floor.mobs.values()):
                    self._tick_mob(mob, floor, floor_id)

        run_world_round_upkeep(self)
