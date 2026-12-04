"""Real-time game-tick steps, decomposed out of TickMixin.update_tick.

These are the per-tick world/actor upkeep functions for the *real-time* game
mode, where the server ticks at GAME_LOOP_HZ and each call advances the
simulation by GameInstance.sim_unit seconds.

The turn-based mode does not use these entry points: it drives the same
mechanics from app/engine/turn/world.py, once per completed SPD time unit.
"""

import random
from typing import List, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import chebyshev_distance
from app.engine.entities.buff_type import buff_type
from app.engine.entities.buffs import get_buff
from app.engine.entities.items.consumables import Gold
from app.engine.entities.player import CharacterClass, Player
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.warrior import hold_fast_factor
from app.engine.game.bleeding import tick_bleeding
from app.engine.game.blobs import tick_blob_areas
from app.engine.game.deferred_damage import tick_deferred_damage
from app.engine.entities.rings import energy_armor_charge_multiplier
from app.engine.game.constants import ARMOR_CHARGE_MAX, ARMOR_CHARGE_PER_TURN, TICKS_PER_TURN
from app.engine.game.locked_floor import regen_on
from app.engine.systems.loot import roll_drops

_TURN_ACCUM_ATTR = '_turn_accum'


def tick_barrier(entity, dt: float) -> None:
    """SPD Barrier.act: each turn loses `min(1, shielding/20)` of a point
    (scaled by Hold Fast), dropping 1 shield whenever a whole point is lost."""
    shield = entity.get_shield("barrier") if hasattr(entity, "get_shield") else None
    if shield is None:
        return
    if shield.amount <= 0:
        entity.shields.remove(shield)
        return
    factor = hold_fast_factor(entity)
    shield.partial += min(1.0, shield.amount / 20.0) * factor * dt
    if shield.partial >= 1.0:
        shield.amount -= 1
        shield.partial = 0.0
        if shield.amount <= 0:
            entity.shields.remove(shield)


def run_buff_upkeep(game, entity, floor, floor_id: int, is_player: bool, dt: float) -> bool:
    expire = "expire_player" if is_player else "expire_mob"
    for buff in entity.buffs.tick(dt):
        if getattr(buff_type(buff.type), expire)(game, entity, buff, floor, floor_id):
            return False
    if not is_player:
        for _p, _s, bt, buff in tuple(entity.buffs.hooked("mob_act")):
            bt.mob_act(game, entity, buff, floor, floor_id)
    tick_bleeding(game, entity, floor_id)
    tick_deferred_damage(game, entity, floor_id)
    tick_barrier(entity, dt)
    if not entity.is_alive:
        return False
    if not is_player:
        game._apply_sungrass_heal(entity, dt, floor_id=floor_id)
    return True


def run_blob_round_upkeep(game, active_ids) -> None:
    if not active_ids:
        return
    active_floors = {fid: game.floors[fid] for fid in active_ids}
    blob_events = tick_blob_areas(active_floors, game.players, game.sim_unit, game.sim_ticks,
                                  game.scaling_depth)
    for ev in blob_events:
        data = ev.get("data", {})
        if ev["type"] == "DAMAGE" and data.pop("_pylon_energy_hit", False):
            dm_supercharged = data.pop("_dm300_supercharged", False)
            if hasattr(game, "boss_scores") and len(game.boss_scores) > 2:
                game.boss_scores[2] -= 200
            if dm_supercharged:
                game.qualified_for_boss_challenge = False
        game.add_event(ev["type"], data,
                       floor_id=ev.get("_floor_id"),
                       source_player_id=ev.get("_source_player_id"))
    for ev in blob_events:
        if ev["type"] == "DEATH" and "target" in ev.get("data", {}):
            target_id = ev["data"]["target"]
            for fid in active_ids:
                f = game.floors[fid]
                mob = f.mobs.get(target_id)
                if mob is not None and not mob.is_alive:
                    game.handle_mob_death(mob, f, fid)
                    drops = roll_drops(mob, game.drop_counters,
                                       mob.pos.x, mob.pos.y,
                                       players=list(game._players_on_floor(fid)))
                    for item in drops:
                        f.items[item.id] = item
                    if any(isinstance(d, Gold) for d in drops):
                        game.add_event("GOLD_DROP",
                                       {"x": mob.pos.x, "y": mob.pos.y},
                                       floor_id=fid)
                    break


def run_hazard_round_upkeep(game, floor_id: int) -> None:
    game._tick_tengu_blobs(game.floors[floor_id], floor_id)
    game.tick_bombs(game.floors[floor_id], floor_id)


def finalize_dead_players(game) -> None:
    for player in game.players.values():
        if not player.is_alive and not player.death_processed:
            game._kill_player(player, game._get_or_create_floor(player.floor_id), player.floor_id)


def sync_all_effects(game) -> None:
    for player in game.players.values():
        game._sync_effects(player)


def run_dot_upkeep(game, floor_id: int, active_players: List[Player]) -> None:
    game._process_dots(floor_id, active_players)


def run_respawn_upkeep(game, floor_id: int, floor, active_players: List[Player]) -> None:
    game._process_respawns(floor_id, floor, active_players)
    game._process_item_respawns(floor_id, floor, active_players)
    game._process_boss_respawns(floor_id, floor, active_players)
    game._process_chest_respawns(floor_id, floor, active_players)


def run_world_round_upkeep(game) -> None:
    for floor in list(game.floors.values()):
        game._process_pending_unlocks(floor, floor.floor_id)
    game._evict_empty_floors()


def run_player_heal_upkeep(game, player: Player, dt: float) -> None:
    game._apply_heal_tick(player, dt)
    game._apply_aqua_heal_tick(player)
    game._apply_rest_regen(player, dt)
    game._apply_passive_regen(player, dt)
    game._apply_sungrass_heal(player, dt)
    heal_buff = get_buff(player.buffs, "healing")
    if heal_buff and player.hp < player.get_total_max_hp():
        player.set_heal(float(heal_buff.level * 2), 0.1, 1.0)
    game._tick_passive_wand_recharge(player, dt)


def advance_turn_accumulator(player: Player, ticks: float = 1.0) -> bool:
    turn_accum = getattr(player, _TURN_ACCUM_ATTR, 0.0) + ticks
    is_turn = turn_accum >= TICKS_PER_TURN
    if is_turn:
        turn_accum -= TICKS_PER_TURN
    setattr(player, _TURN_ACCUM_ATTR, turn_accum)
    return is_turn


def run_armor_charge_upkeep(player: Player, is_turn: bool) -> None:
    """SPD `ClassArmor.Charger.act`: 500 turns to full charge, scaled by Ring
    of Energy, paused while a sealed arena stops regeneration."""
    if not (is_turn and player.armor_ability and regen_on(player)):
        return
    gain = ARMOR_CHARGE_PER_TURN * energy_armor_charge_multiplier(player)
    player.armor_charge = min(ARMOR_CHARGE_MAX, player.armor_charge + gain)


def run_class_tick_upkeep(game, player: Player, dt: float, moved: bool) -> None:
    game.tick_rogue(player, dt, moved=moved)
    game.tick_artifacts(player, dt)
    game.tick_duelist(player, dt)
    game.tick_cleric(player, dt)


def run_stationary_upkeep(player: Player, moved: bool, ticks: int = 1) -> None:
    if moved:
        player.stationary_ticks = 0
        if getattr(player, "patient_strike_tile", None) != (player.pos.x, player.pos.y):
            player.patient_strike_ready = False
    else:
        player.stationary_ticks += ticks
        if player.class_type == CharacterClass.DUELIST and player.talent_info.level(Talent.PATIENT_STRIKE) > 0:
            player.patient_strike_tile = (player.pos.x, player.pos.y)
            player.patient_strike_ready = True


def roll_hold_fast(player: Player) -> Tuple[float, bool]:
    hf_factor = hold_fast_factor(player)
    return hf_factor, hf_factor >= 1.0 or random.random() < hf_factor


def run_shield_decay_upkeep(player: Player, hf_tick: bool) -> None:
    player.decay_shields(hf_tick)


def run_ascension_upkeep(game, player: Player, is_turn: bool) -> None:
    """SPD AscensionChallenge.act(): once per game turn while ascending."""
    if is_turn:
        game._ascension_player_turn(player)


def run_barkskin_talent_upkeep(game, player: Player, is_turn: bool) -> None:
    """SPD Hero.act: the Barkskin talent grants `lvl * points / 2` barkskin
    (1-turn interval) each turn the hero stands on furrowed grass."""
    if not is_turn:
        return
    pts = player.talent_info.level("barkskin")
    if pts <= 0:
        return
    floor = game.floors.get(player.floor_id)
    if floor is None:
        return
    x, y = player.pos.x, player.pos.y
    if 0 <= y < len(floor.grid) and 0 <= x < len(floor.grid[0]) \
            and floor.grid[y][x] == TileType.FURROWED_GRASS:
        from app.engine.game.barkskin import apply_barkskin
        apply_barkskin(player, (player.level * pts) // 2, 1)


def run_thorns_upkeep(game, player: Player, is_turn: bool) -> None:
    if is_turn:
        from app.engine.game.cape_of_thorns import thorns_turn
        thorns_turn(player)


def run_buff_turn_upkeep(game, player: Player, is_turn: bool) -> None:
    """Once per hero turn: every attached buff's `player_turn` (SPD Buff.act)."""
    if is_turn:
        for _p, _s, bt, buff in tuple(player.buffs.hooked("player_turn")):
            if player.buffs.get(buff.type) is buff:
                bt.player_turn(game, player, buff)


def run_chaotic_censer_upkeep(game, player: Player, is_turn: bool) -> None:
    from app.engine.entities.trinkets import ChaoticCenser as _CC
    from app.engine.entities.trinkets import trinket_level
    cc_lvl = trinket_level(player, "chaotic_censer")
    if not (is_turn and cc_lvl >= 0):
        return
    player._cc_turns = getattr(player, "_cc_turns", 0) + 1
    avg_interval = _CC.average_turns_until_gas(cc_lvl)
    if avg_interval <= 0 or player._cc_turns < avg_interval:
        return
    player._cc_turns = 0
    floor = game._get_or_create_floor(player.floor_id)
    nearby_mobs = [
        m for m in floor.mobs.values()
        if m.is_alive and m.faction != player.faction
        and chebyshev_distance(m.pos.x, m.pos.y, player.pos.x, player.pos.y) <= 4
    ]
    if not nearby_mobs:
        return
    target = random.choice(nearby_mobs)
    gas_type = random.choice(["toxic_gas", "fire", "paralytic_gas"])
    from app.engine.game.terrain_effects import _create_gas
    _create_gas(floor, (target.pos.x, target.pos.y), 4, gas_type)


def run_player_turn_upkeep(game, player: Player, is_turn: bool) -> None:
    """The once-per-hero-turn upkeep shared by both game modes."""
    run_chaotic_censer_upkeep(game, player, is_turn)
    run_ascension_upkeep(game, player, is_turn)
    run_barkskin_talent_upkeep(game, player, is_turn)
    run_thorns_upkeep(game, player, is_turn)
    run_buff_turn_upkeep(game, player, is_turn)


def run_class_ability_upkeep(game, player: Player, dt: float, is_turn: bool, hf_factor: float) -> None:
    game._tick_player_by_class_type(player, dt, is_turn, hf_factor)
