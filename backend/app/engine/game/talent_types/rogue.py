"""Rogue talents (SPD `Talent` entries and their call sites)."""

import random
from collections import deque

from app.engine.entities.buffs import add_buff
from app.engine.entities.items.equip import Ring
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register
from app.engine.dungeon.dungeon_seed import seed_for_depth
from app.engine.dungeon.spd_random import SPDRandom
from app.engine.game.artifact_charge import charge_artifacts
from app.engine.game.buff_types.rogue import (
    PROTECTIVE_SHADOWS_TRACKER,
    SUCKER_PUNCH_TRACKER,
)
from app.engine.game.constants import (
    ENHANCED_RINGS_TURNS_PER_LEVEL,
    FEAR_THE_REAPER_DURATION,
    FEAR_THE_REAPER_RANGE,
    INSCRIBED_STEALTH_BASE_TURNS,
    INSCRIBED_STEALTH_TURNS_PER_LEVEL,
    LIGHT_CLOAK_RANKS,
    LIGHT_CLOAK_UNEQUIPPED_RECHARGE,
    MEAL_TALENT_EATING_TIME_REDUCTION,
    MYSTICAL_MEAL_BASE_TURNS,
    MYSTICAL_MEAL_TURNS_PER_LEVEL,
    PERMANENT_BUFF_DURATION,
    ROGUES_FORESIGHT_BASE_CHANCE,
    ROGUES_FORESIGHT_ROLL_RANGE,
    ROGUES_FORESIGHT_SEED_OFFSET,
    SHORT_FOOD_EATING_TIME,
    SHORT_FOOD_KINDS,
    SILENT_STEPS_NOTICE_DISTANCE,
    SUCKER_PUNCH_MAX_BONUS,
    TIME_TO_EAT,
)

_NEIGHBOURS8 = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _identify(item) -> None:
    item.level_known = True
    item.cursed_known = True


def _know_kind(hero, item) -> None:
    hero.discovered_kinds.add(item.kind)


@register
class ThiefsIntuition(TalentType):
    """Rings are recognised on sight, and identify faster (at once at +2)."""

    key = Talent.THIEFS_INTUITION

    def ring_id_speed(self, hero, pts, mult):
        return mult * (1.0 + pts)

    def on_item_equipped(self, hero, pts, item):
        if isinstance(item, Ring):
            _know_kind(hero, item)
            if pts == 2:
                _identify(item)

    def on_item_collected(self, hero, pts, item):
        if pts == 2 and isinstance(item, Ring):
            _know_kind(hero, item)

    def on_upgraded(self, hero, pts, game):
        worn = [r for r in hero.belongings.equipped_slots() if isinstance(r, Ring)]
        for ring in worn:
            _know_kind(hero, ring)
            if pts == 2:
                _identify(ring)
        if pts == 2:
            for item in hero.belongings.all_items():
                if isinstance(item, Ring):
                    _know_kind(hero, item)


@register
class SuckerPunch(TalentType):
    """A surprise attack hits harder, once per foe."""

    key = Talent.SUCKER_PUNCH

    def on_attack_proc(self, hero, pts, dmg, enemy, surprise=False):
        if surprise and enemy.get_buff(SUCKER_PUNCH_TRACKER) is None:
            add_buff(enemy.buffs, SUCKER_PUNCH_TRACKER, PERMANENT_BUFF_DURATION)
            return dmg + random.randint(pts, SUCKER_PUNCH_MAX_BONUS)
        return dmg


@register
class ProtectiveShadows(TalentType):
    """While invisible, a barrier grows around the hero (its tracker runs from
    `Invisibility.attachTo`)."""

    key = Talent.PROTECTIVE_SHADOWS

    def on_upgraded(self, hero, pts, game):
        if hero.invisible > 0:
            add_buff(hero.buffs, PROTECTIVE_SHADOWS_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")


@register
class MysticalMeal(TalentType):
    """Eating is quicker and recharges every artifact for 3/5 turns."""

    key = Talent.MYSTICAL_MEAL
    hook_priority = {"on_food_eaten": 4}

    def eating_time(self, hero, pts, value, food_item):
        base = SHORT_FOOD_EATING_TIME if getattr(food_item, "kind", "") in SHORT_FOOD_KINDS else TIME_TO_EAT
        return min(value, max(0.0, base - MEAL_TALENT_EATING_TIME_REDUCTION))

    def on_food_eaten(self, hero, pts, game, food_item):
        horn = getattr(food_item, "kind", "") == "horn_of_plenty"
        charge_artifacts(game, hero, MYSTICAL_MEAL_BASE_TURNS + MYSTICAL_MEAL_TURNS_PER_LEVEL * pts,
                         ignore_kind="horn_of_plenty" if horn else "")


@register
class InscribedStealth(TalentType):
    """Using a scroll hides the hero for 3/5 turns (twice that for the
    scrolls that count double)."""

    key = Talent.INSCRIBED_STEALTH

    def on_scroll_used(self, hero, pts, game, factor):
        turns = factor * (INSCRIBED_STEALTH_BASE_TURNS + INSCRIBED_STEALTH_TURNS_PER_LEVEL * pts)
        add_buff(hero.buffs, "invisibility", duration=turns, level=1, stack_mode="stack")
        game.add_event("PLAY_SOUND", {"sound": "MELD"}, floor_id=hero.floor_id, player_id=hero.id)


@register
class WideSearch(TalentType):
    """Searching reaches one tile further, in a circle at +1."""

    key = Talent.WIDE_SEARCH

    def search_distance(self, hero, pts, distance):
        return distance + 1

    def search_circular(self, hero, pts, circular):
        return pts == 1


@register
class SilentSteps(TalentType):
    """Sleeping monsters do not notice the hero from 4/3 tiles away or more."""

    key = Talent.SILENT_STEPS

    def mob_notice_chance(self, hero, pts, chance, distance):
        return 0.0 if distance >= SILENT_STEPS_NOTICE_DISTANCE - pts else chance


@register
class RoguesForesight(TalentType):
    """Arriving on a floor with a secret room hints at it (75%/always)."""

    key = Talent.ROGUES_FORESIGHT

    def on_floor_entered(self, hero, pts, game, floor_id):
        meta = game.floors[floor_id].generation_meta
        if not meta.get("spd_generated"):
            return
        required = (2 if meta.get("secrets_feeling") else 1) - meta.get("secret_rooms", 0)
        if required > 0:
            return
        rng = SPDRandom()
        rng.push_generator(seed_for_depth(game.master_seed, floor_id, 0) + ROGUES_FORESIGHT_SEED_OFFSET)
        hinted = rng.IntMax(ROGUES_FORESIGHT_ROLL_RANGE) < ROGUES_FORESIGHT_BASE_CHANCE + pts
        rng.pop_generator()
        if hinted:
            game.add_event("MESSAGE", {"text": "You're certain that there's a secret room somewhere on this floor.",
                                       "color": "positive"}, player_id=hero.id)


@register
class EnhancedRings(TalentType):
    """Using an artifact makes the hero's rings stronger for 3 turns per point."""

    key = Talent.ENHANCED_RINGS

    def on_artifact_used(self, hero, pts, game):
        add_buff(hero.buffs, "enhanced_rings", duration=ENHANCED_RINGS_TURNS_PER_LEVEL * pts,
                 level=1, stack_mode="extend")


@register
class LightCloak(TalentType):
    """The Cloak of Shadows is usable, and charges at up to 75% speed, unequipped."""

    key = Talent.LIGHT_CLOAK

    def unequipped_recharge(self, hero, pts, factor, artifact):
        if getattr(artifact, "kind", "") == "cloak_of_shadows":
            return factor + LIGHT_CLOAK_UNEQUIPPED_RECHARGE * pts / LIGHT_CLOAK_RANKS
        return factor


def _within_path_distance(floor, origin, limit: int) -> set:
    """Cells within `limit` steps of `origin` through non-solid cells
    (`PathFinder.buildDistanceMap(pos, !solid, limit)`)."""
    solid = floor.flags.solid
    seen = {origin: 0}
    queue = deque([origin])
    while queue:
        x, y = queue.popleft()
        if seen[(x, y)] >= limit:
            continue
        for dx, dy in _NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen or not (0 <= nx < floor.width and 0 <= ny < floor.height) or solid[ny][nx]:
                continue
            seen[(nx, ny)] = seen[(x, y)] + 1
            queue.append((nx, ny))
    return set(seen)


@register
class FearTheReaper(TalentType):
    """A death-marked foe that reaches 0 HP is crippled and, from +2, terrified;
    from +3 so are the enemies near it (terrified only at +4)."""

    key = Talent.FEAR_THE_REAPER

    def on_death_mark_kill(self, hero, pts, game, mob, floor, floor_id):
        if pts >= 2:
            add_buff(mob.buffs, "terror", duration=FEAR_THE_REAPER_DURATION, level=1,
                     source_id=hero.id, stack_mode="extend")
        add_buff(mob.buffs, "cripple", duration=FEAR_THE_REAPER_DURATION, level=1, stack_mode="extend")
        if pts < 3:
            return
        near = _within_path_distance(floor, (mob.pos.x, mob.pos.y), FEAR_THE_REAPER_RANGE)
        for other in floor.mobs.values():
            if other is mob or not other.is_alive or other.faction == hero.faction:
                continue
            if (other.pos.x, other.pos.y) not in near:
                continue
            if pts == 4:
                add_buff(other.buffs, "terror", duration=FEAR_THE_REAPER_DURATION, level=1,
                         source_id=hero.id, stack_mode="extend")
            add_buff(other.buffs, "cripple", duration=FEAR_THE_REAPER_DURATION, level=1, stack_mode="extend")
