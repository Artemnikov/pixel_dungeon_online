# Copyright (C) 2026 ArtemNikov
#
"""Buff classes with side effects when they run out (`Buff.detach` from
`act()` in SPD). An `expire_*` hook returning True means the character left
play, so the caller stops its upkeep."""

from dataclasses import dataclass

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import is_immune
from app.engine.entities.buff_type import BuffType, Immobilizing, register
from app.engine.entities.player import Player
from app.engine.game.constants import MAGICAL_SLEEP_DURATION, MAX_FLOOR_ID, POWER_OF_MANY_MULT_PRIORITY


def _kill(game, mob, floor, floor_id) -> bool:
    if not mob.is_alive:
        return False
    mob.is_alive = False
    game.add_event("DEATH", {"target": mob.id}, floor_id=floor_id)
    game.handle_mob_death(mob, floor, floor_id)
    return True


@register
class Frost(Immobilizing):
    key = "frost"
    aliases = ("frozen",)
    cleanses = ("burning", "chill")
    state_effect = "frozen"

    @staticmethod
    def thaw(entity, floor) -> None:
        """Frost.detach: thawing in water leaves the character chilled (Chill
        for half of Frost's 10-turn duration)."""
        if floor is None:
            return
        x, y = entity.pos.x, entity.pos.y
        if 0 <= y < len(floor.grid) and 0 <= x < len(floor.grid[0]) \
                and floor.grid[y][x] == TileType.FLOOR_WATER:
            entity.add_buff("chill", duration=5.0, level=1, stack_mode="extend")

    def expire_player(self, game, entity, buff, floor, floor_id):
        self.thaw(entity, floor)
        return False

    expire_mob = expire_player


@dataclass(slots=True)
class LevitationState:
    was_flying: bool = False


@register
class Levitation(BuffType):
    key = "levitation"
    state_effect = "levitation"
    State = LevitationState

    def on_attach(self, entity, buff):
        """`Levitation.attachTo`: a mob lifts off the ground (a hero's `flying` follows the buff)."""
        if not isinstance(entity, Player):
            buff.state.was_flying = entity.flying
            entity.flying = True

    def on_detach(self, entity, buff):
        """A hero's landing (`Levitation.detach`) is settled by the next upkeep, whatever removed the buff."""
        if isinstance(entity, Player):
            entity._levitation_landing_pending = True
        else:
            entity.flying = buff.state.was_flying

    def expire_player(self, game, player, buff, floor, floor_id):
        """`Levitation.detach` -> `Level.occupyCell`: a hero left hovering over a chasm falls
        (`Chasm.heroFall`), otherwise she presses the trap or plant under her."""
        player._levitation_landing_pending = False
        if not player.is_alive:
            return False
        x, y = player.pos.x, player.pos.y
        if floor.grid[y][x] == TileType.CHASM and floor_id < MAX_FLOOR_ID:
            game._perform_chasm_fall(player, floor_id, x, y)
            return True
        game._process_cell_press(floor, player, floor_id)
        game._trigger_trap_if_needed(floor, player, floor_id)
        return False

    def expire_mob(self, game, mob, buff, floor, floor_id):
        """`Level.occupyCell` for a mob: over a chasm it falls (`Chasm.mobFall`); else a 'soft'
        press triggers plants and visible traps but not hidden ones."""
        if not mob.is_alive or mob.flying:
            return False
        x, y = mob.pos.x, mob.pos.y
        if floor.grid[y][x] == TileType.CHASM:
            from app.engine.game.world import mob_chasm_fall
            mob_chasm_fall(game, mob, floor, floor_id)
            return True
        game._process_cell_press(floor, mob, floor_id)
        if floor.grid[y][x] != TileType.SECRET_TRAP:
            game._trigger_trap_if_needed(floor, mob, floor_id)
        return False


@register
class Drowsy(BuffType):
    key = "drowsy"

    def expire_player(self, game, player, buff, floor, floor_id):
        """Drowsy.act -> MagicalSleep.attachTo for an ally (the hero): a hero
        at full HP shrugs it off, otherwise falls asleep."""
        if is_immune(player, "sleep") or is_immune(player, "magical_sleep"):
            return False
        if player.hp >= player.get_total_max_hp():
            game.add_event("MESSAGE", {"key": "buffs.magical_sleep.toohealthy"}, player_id=player.id)
            return False
        player.add_buff("magical_sleep", duration=MAGICAL_SLEEP_DURATION, level=1)
        game.add_event("MESSAGE", {"key": "buffs.magical_sleep.fallasleep"}, player_id=player.id)
        return False

    def expire_mob(self, game, mob, buff, floor, floor_id):
        if mob.ai_state in ("idle", "wandering"):
            mob.ai_state = "sleeping"
        return False


@register
class Terror(BuffType):
    key = "terror"

    def expire_mob(self, game, mob, buff, floor, floor_id):
        if mob.ai_state == "fleeing":
            mob.ai_state = "hunting"
        return False


@register
class SheepTimer(BuffType):
    key = "sheep_timer"

    def expire_mob(self, game, mob, buff, floor, floor_id):
        return _kill(game, mob, floor, floor_id)


@register
class PowerOfMany(BuffType):
    key = "power_of_many"
    hook_priority = {"attack_mult": POWER_OF_MANY_MULT_PRIORITY}

    def expire_mob(self, game, mob, buff, floor, floor_id):
        """PowerOfMany.LightAlly.act: without its PowerBuff the ally dies."""
        if getattr(mob, "mob_type", "") != "light_ally":
            return False
        return _kill(game, mob, floor, floor_id)

    def attack_mult(self, attacker, buff, dmg, defender):
        """Char.attack: PowerBuff +25%, or +30% + 5%/point of Beaming Ray
        against the BeamingRayBoost target."""
        boost = attacker.get_buff("beaming_ray_boost")
        if boost is None or defender is None or boost.source_id != defender.id:
            return int(dmg * 1.25)
        owner = getattr(attacker, "_owner_ref", None)
        pts = owner.talent_info.level("beaming_ray") if owner is not None else 0
        return int(dmg * (1.3 + 0.05 * pts))


@register
class TransmogTimer(BuffType):
    key = "transmog_timer"

    def expire_mob(self, game, mob, buff, floor, floor_id):
        if not mob.is_alive or not hasattr(mob, "revert"):
            return False
        return mob.revert(game, floor, floor_id)
