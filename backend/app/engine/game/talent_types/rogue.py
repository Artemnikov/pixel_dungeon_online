"""Rogue talents (SPD `Talent` entries and their call sites)."""

from app.engine.entities.base import Faction
from app.engine.entities.buffs import add_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register
from app.engine.game.constants import (
    CACHED_RATIONS_BASE_HEAL,
    CACHED_RATIONS_HEAL_PER_LEVEL,
    LIGHT_CLOAK_RANKS,
    LIGHT_CLOAK_UNEQUIPPED_RECHARGE,
    MOMENTUM_MAX,
    SPEEDY_STEALTH_SPEED_MULT,
)


@register
class CachedRations(TalentType):
    key = Talent.CACHED_RATIONS
    hook_priority = {"on_food_eaten": 2}

    def on_food_eaten(self, hero, pts, game, food_item):
        heal_amt = float(CACHED_RATIONS_BASE_HEAL + CACHED_RATIONS_HEAL_PER_LEVEL * pts)
        hero.set_heal(heal_amt, 0.25, 0)


@register
class MysticalMeal(TalentType):
    key = Talent.MYSTICAL_MEAL
    hook_priority = {"on_food_eaten": 4}

    def on_food_eaten(self, hero, pts, game, food_item):
        cloak = hero.belongings.artifact if hasattr(hero, "belongings") else None
        if cloak is not None and getattr(cloak, "kind", "") == "cloak_of_shadows":
            cloak.charge = min(cloak.charge_cap, cloak.charge + pts)


@register
class LightCloak(TalentType):
    """The Cloak of Shadows charges at up to 75% speed unequipped."""

    key = Talent.LIGHT_CLOAK

    def unequipped_recharge(self, hero, pts, factor, artifact):
        if getattr(artifact, "kind", "") == "cloak_of_shadows":
            return factor + LIGHT_CLOAK_UNEQUIPPED_RECHARGE * pts / LIGHT_CLOAK_RANKS
        return factor


@register
class SpeedyStealth(TalentType):
    key = Talent.SPEEDY_STEALTH

    def movement_speed(self, hero, pts, mult):
        if pts >= 3 and getattr(hero, "invisible", 0) > 0:
            return mult * SPEEDY_STEALTH_SPEED_MULT
        return mult

    def tick_momentum(self, hero, pts):
        if pts >= 1 and getattr(hero, "invisible", 0) > 0:
            hero.momentum_stacks = min(hero.momentum_stacks + 2, MOMENTUM_MAX)
            hero._momentum_decay_accum = 0.0


@register
class DeathlyDurability(TalentType):
    key = Talent.DEATHLY_DURABILITY

    def on_death_mark_kill(self, hero, pts, game, mob, floor, floor_id):
        if mob is not None:
            shield = round(mob.max_hp * 0.125 * pts)
            if shield > 0:
                hero.add_shield("death_mark", shield, priority=1, decay=600)
                if hasattr(game, "add_event"):
                    game.add_event(
                        "SHIELD",
                        {"player": hero.id, "amount": shield},
                        floor_id=floor_id,
                        source_player_id=hero.id,
                    )


@register
class FearTheReaper(TalentType):
    key = Talent.FEAR_THE_REAPER
    hook_priority = {"on_death_mark_kill": 1}

    def on_death_mark_kill(self, hero, pts, game, mob, floor, floor_id):
        if mob is None:
            return

        add_buff(mob.buffs, "cripple", duration=5.0, level=1)
        if pts >= 2:
            add_buff(mob.buffs, "terror", duration=5.0, level=1)
        if pts >= 3 and floor is not None and hasattr(floor, "mobs"):
            for other in floor.mobs.values():
                if other is mob or not other.is_alive or other.faction == Faction.PLAYER:
                    continue
                dist_fn = getattr(game, "_get_distance", None)
                dist = dist_fn(mob.pos, other.pos) if dist_fn else max(abs(mob.pos.x - other.pos.x), abs(mob.pos.y - other.pos.y))
                if dist <= 3:
                    add_buff(other.buffs, "cripple", duration=5.0, level=1)
                    if pts == 4:
                        add_buff(other.buffs, "terror", duration=5.0, level=1)
