"""Huntress talents (SPD `Talent` entries and their call sites)."""

import random

from app.engine.dungeon.constants import TileType
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.items.equip import SpiritBow
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register, register_for
from app.engine.game.barkskin import apply_barkskin
from app.engine.game.buff_types.huntress import (
    FOLLOWUP_STRIKE_TRACKER,
    NATURE_BERRIES_DROPPED,
    REJUVENATING_STEPS_COOLDOWN,
    REJUVENATING_STEPS_FURROW,
    REVEALED_AREA,
    SEER_SHOT_COOLDOWN,
    SPIRIT_BLADES_TRACKER,
    counter,
    count_up,
)
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import (
    DURABLE_PROJECTILES_BASE,
    DURABLE_PROJECTILES_PER_LEVEL,
    FARSIGHT_VIEW_FACTOR_PER_LEVEL,
    FOLLOWUP_STRIKE_BASE_DAMAGE,
    FOLLOWUP_STRIKE_DURATION,
    floor_depth,
    HEIGHTENED_SENSES_RANGE_BASE,
    INVIGORATING_MEAL_BASE_HASTE,
    LIQUID_NATURE_CELLS_BASE,
    LIQUID_NATURE_CELLS_PER_LEVEL,
    NATURES_AID_BARKSKIN_LEVEL,
    NATURES_AID_INTERVAL_BASE,
    NATURES_AID_INTERVAL_PER_LEVEL,
    NATURES_BOUNTY_BERRIES_BASE,
    NATURES_BOUNTY_BERRIES_PER_LEVEL,
    NATURES_BOUNTY_FIRST_FLOOR_GAP,
    NATURES_BOUNTY_LATE_FLOOR_FROM,
    NATURES_BOUNTY_LATE_FLOOR_GAP,
    NATURES_BOUNTY_ODDS_AHEAD,
    NATURES_BOUNTY_ODDS_BEHIND,
    NATURES_BOUNTY_ODDS_ON_PAGE,
    POINT_BLANK_ACCURACY_PER_LEVEL,
    REJUVENATING_STEPS_COOLDOWN_BASE,
    REJUVENATING_STEPS_COOLDOWN_PER_LEVEL,
    REJUVENATING_STEPS_FURROW_BASE,
    REJUVENATING_STEPS_FURROW_CAP,
    SEER_SHOT_COOLDOWN as SEER_SHOT_COOLDOWN_TURNS,
    SEER_SHOT_TURNS_PER_LEVEL,
    SHARED_ENCHANTMENT_ODDS,
    SPIRIT_BLADES_CHANCE_PER_POINT,
    SPIRIT_BLADES_ODDS,
    SHARED_ENCHANTMENT_PROJECTING_REACH,
    SHARED_UPGRADES_LEVELS_PER_POINT,
    SHIELDING_DEW_SHIELD_PER_LEVEL,
    SURVIVALISTS_INTUITION_ID_PER_LEVEL,
    BARKSKIN_TALENT_INTERVAL,
)
from app.engine.game.eating_time import MealTalent
from app.engine.game.locked_floor import regen_on

_NEIGHBOURS9 = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
_EMPTY_FLOORS = (TileType.FLOOR, TileType.EMPTY_DECO, TileType.EMBERS)
_GRASSY_FLOORS = _EMPTY_FLOORS + (TileType.FLOOR_GRASS, TileType.FURROWED_GRASS)


def _spirit_bow(hero):
    return next((i for i in hero.belongings.all_items() if isinstance(i, SpiritBow)), None)


def _patch(game, floor, tiles) -> None:
    floor.rebuild_flags()
    game._invalidate_fov_cache()
    game.add_event("MAP_PATCH", {"tiles": [{"x": x, "y": y, "tile": floor.grid[y][x]} for x, y in tiles]},
                   floor_id=floor.floor_id)


@register
class NaturesBounty(TalentType):
    """Trampling high grass may drop a berry: up to 4/6, spread over the first floors."""

    key = Talent.NATURES_BOUNTY

    def on_high_grass_trampled(self, hero, pts, floor, pos):
        available = NATURES_BOUNTY_BERRIES_BASE + NATURES_BOUNTY_BERRIES_PER_LEVEL * pts - counter(hero, NATURE_BERRIES_DROPPED)
        if available <= 0:
            return
        target = NATURES_BOUNTY_BERRIES_BASE + NATURES_BOUNTY_BERRIES_PER_LEVEL * pts - available
        target += NATURES_BOUNTY_LATE_FLOOR_GAP if target >= NATURES_BOUNTY_LATE_FLOOR_FROM else NATURES_BOUNTY_FIRST_FLOOR_GAP
        depth = floor_depth(floor.floor_id)
        if depth > target:
            odds = NATURES_BOUNTY_ODDS_BEHIND
        elif depth == target:
            odds = NATURES_BOUNTY_ODDS_ON_PAGE
        else:
            odds = NATURES_BOUNTY_ODDS_AHEAD
        if random.randrange(odds) == 0:
            from app.engine.game.terrain_effects import _drop_berry
            count_up(hero, NATURE_BERRIES_DROPPED, 1)
            _drop_berry(floor, (pos[0], pos[1]))


@register
class SurvivalistsIntuition(TalentType):
    """Thrown weapons identify 3x/5x faster, and at once at +2."""

    key = Talent.SURVIVALISTS_INTUITION

    def missile_id_speed(self, hero, pts, mult):
        return mult * (1.0 + SURVIVALISTS_INTUITION_ID_PER_LEVEL * pts)

    def missile_instant_id(self, hero, pts, value):
        return value or pts == 2


@register
class FollowupStrike(TalentType):
    """A thrown weapon marks its target; the next melee hit on it deals 2/3 extra."""

    key = Talent.FOLLOWUP_STRIKE

    def on_attack_proc(self, hero, pts, dmg, enemy, surprise=False, missile=False, spirit_arrow=False):
        if not enemy.is_alive or enemy.faction == hero.faction:
            return dmg
        if missile:
            tracker = add_buff(hero.buffs, FOLLOWUP_STRIKE_TRACKER, FOLLOWUP_STRIKE_DURATION, stack_mode="extend")
            tracker.source_id = enemy.id
            return dmg
        tracker = get_buff(hero.buffs, FOLLOWUP_STRIKE_TRACKER)
        if tracker is not None and tracker.source_id == enemy.id:
            remove_buff(hero.buffs, FOLLOWUP_STRIKE_TRACKER)
            return dmg + FOLLOWUP_STRIKE_BASE_DAMAGE + pts
        return dmg


@register
class NaturesAid(TalentType):
    """A plant triggering in sight grants 3/5 turns of barkskin."""

    key = Talent.NATURES_AID

    def on_plant_triggered(self, hero, pts, floor, pos):
        apply_barkskin(hero, NATURES_AID_BARKSKIN_LEVEL, NATURES_AID_INTERVAL_BASE + NATURES_AID_INTERVAL_PER_LEVEL * pts)


@register
class InvigoratingMeal(MealTalent):
    """Eating is quicker and hastes the hero for 1/2 turns."""

    key = Talent.INVIGORATING_MEAL
    hook_priority = {"on_food_eaten": 6}

    def on_food_eaten(self, hero, pts, game, food_item):
        add_buff(hero.buffs, "haste", duration=INVIGORATING_MEAL_BASE_HASTE + pts, level=1, stack_mode="extend")


@register
class LiquidNature(TalentType):
    """A potion's splash roots nearby foes for 1/2 turns and grows grass around it."""

    key = Talent.LIQUID_NATURE

    def on_potion_used(self, hero, pts, game, potion_item, cell, factor):
        floor = game.floors[hero.floor_id]
        around = [(cell[0] + dx, cell[1] + dy) for dx, dy in _NEIGHBOURS9
                  if 0 <= cell[0] + dx < floor.width and 0 <= cell[1] + dy < floor.height]
        random.shuffle(around)
        changed = []
        for x, y in around:
            foe = game._entity_at(floor, hero.floor_id, x, y, exclude_id=hero.id)
            if foe is not None and foe.is_alive and foe.faction != hero.faction:
                add_buff(foe.buffs, "roots", duration=factor * pts, level=1, stack_mode="stack")
            if floor.grid[y][x] in _EMPTY_FLOORS:
                floor.grid[y][x] = TileType.FLOOR_GRASS
                changed.append((x, y))
        total = int(factor * (LIQUID_NATURE_CELLS_BASE + LIQUID_NATURE_CELLS_PER_LEVEL * pts))
        for x, y in around[max(0, len(around) - total):] if total > 0 else ():
            if floor.grid[y][x] in _GRASSY_FLOORS and (x, y) not in floor.plants:
                floor.grid[y][x] = TileType.HIGH_GRASS
                changed.append((x, y))
        game.add_event("LEAF_BURST", {"x": cell[0], "y": cell[1]}, floor_id=floor.floor_id)
        if changed:
            _patch(game, floor, changed)


@register
class RejuvenatingSteps(TalentType):
    """Walking on short grass grows it tall (a furrow where the hero is not regenerating), once per cooldown."""

    key = Talent.REJUVENATING_STEPS

    def on_cell_occupied(self, hero, pts, game, floor):
        x, y = hero.pos.x, hero.pos.y
        if hero.has_buff("levitation") or floor.grid[y][x] not in (TileType.FLOOR_GRASS, TileType.EMBERS):
            return
        if get_buff(hero.buffs, REJUVENATING_STEPS_COOLDOWN) is not None:
            return
        if not regen_on(hero) or counter(hero, REJUVENATING_STEPS_FURROW) >= REJUVENATING_STEPS_FURROW_CAP:
            floor.grid[y][x] = TileType.FURROWED_GRASS
        else:
            floor.grid[y][x] = TileType.HIGH_GRASS
            count_up(hero, REJUVENATING_STEPS_FURROW, REJUVENATING_STEPS_FURROW_BASE - pts)
        _patch(game, floor, [(x, y)])
        add_buff(hero.buffs, REJUVENATING_STEPS_COOLDOWN,
                 REJUVENATING_STEPS_COOLDOWN_BASE - REJUVENATING_STEPS_COOLDOWN_PER_LEVEL * pts, level=1)


@register
class HeightenedSenses(TalentType):
    """Foes within 2/3 tiles are sensed through walls."""

    key = Talent.HEIGHTENED_SENSES

    def mind_vision_range(self, hero, pts, value):
        return HEIGHTENED_SENSES_RANGE_BASE + pts


@register
class DurableProjectiles(TalentType):
    """Thrown weapons last 50%/75% longer."""

    key = Talent.DURABLE_PROJECTILES

    def missile_uses(self, hero, pts, usages):
        return usages * (DURABLE_PROJECTILES_BASE + DURABLE_PROJECTILES_PER_LEVEL * pts)


@register
class PointBlank(TalentType):
    """Thrown weapons and arrows are less clumsy against adjacent foes."""

    key = Talent.POINT_BLANK

    def missile_adjacent_accuracy(self, hero, pts, factor):
        return factor + POINT_BLANK_ACCURACY_PER_LEVEL * pts


def _reveal_area(hero, pts, game, cell) -> None:
    if get_buff(hero.buffs, SEER_SHOT_COOLDOWN) is not None:
        return
    area = add_buff(hero.buffs, REVEALED_AREA, SEER_SHOT_TURNS_PER_LEVEL * pts, level=1, stack_mode="extend")
    area.state.depth, area.state.x, area.state.y = hero.floor_id, cell[0], cell[1]
    add_buff(hero.buffs, SEER_SHOT_COOLDOWN, SEER_SHOT_COOLDOWN_TURNS, level=1, stack_mode="extend")


@register_for("huntress")
class SeerShot(TalentType):
    """A Spirit Bow arrow landing on empty ground reveals the area for 5/10 turns (20-turn cooldown)."""

    key = Talent.SEER_SHOT

    def on_bow_cast(self, hero, pts, game, cell, target):
        if target is None:
            _reveal_area(hero, pts, game, cell)


@register
class MetamorphedSeerShot(TalentType):
    """Without the Spirit Bow, a thrown weapon landing on empty ground does the same."""

    key = Talent.SEER_SHOT

    def on_missile_landed(self, hero, pts, game, cell):
        _reveal_area(hero, pts, game, cell)


@register
class Farsight(TalentType):
    """The hero sees 25%/50%/75% further."""

    key = Talent.FARSIGHT

    def view_distance(self, hero, pts, value):
        return java_round(value * (1.0 + FARSIGHT_VIEW_FACTOR_PER_LEVEL * pts))


@register
class SharedEnchantment(TalentType):
    """Thrown weapons sometimes carry the Spirit Bow's enchantment (1/3, 2/3 of the time)."""

    key = Talent.SHARED_ENCHANTMENT

    def missile_projecting(self, hero, pts, bonus):
        bow = _spirit_bow(hero)
        if random.randrange(SHARED_ENCHANTMENT_ODDS) < pts and bow is not None and bow.enchantment == "projecting":
            return bonus + SHARED_ENCHANTMENT_PROJECTING_REACH
        return bonus

    def on_missile_hit(self, hero, pts, damage, game, item, defender, ctx):
        bow = _spirit_bow(hero)
        if random.randrange(SHARED_ENCHANTMENT_ODDS) < pts and bow is not None:
            from app.engine.systems.combat import proc_weapon_enchantment
            return proc_weapon_enchantment(bow, hero, defender, damage, ctx)
        return damage


@register
class SharedUpgrades(TalentType):
    """The Sniper's Mark carries the thrown weapon's level, up to 2/4/6, as bonus damage."""

    key = Talent.SHARED_UPGRADES

    def snipers_mark_level_bonus(self, hero, pts, bonus, weapon):
        return min(SHARED_UPGRADES_LEVELS_PER_POINT * pts, weapon.buffed_lvl())


@register
class DurableTips(TalentType):
    """Tipped darts last twice/thrice as long."""

    key = Talent.DURABLE_TIPS

    def tipped_dart_uses(self, hero, pts, per_use):
        return per_use / (1 + pts)


@register
class Barkskin(TalentType):
    """Standing on furrowed grass grants barkskin of a level-and-points fraction of the hero's level."""

    key = Talent.BARKSKIN

    def on_hero_act(self, hero, pts, game):
        floor = game.floors.get(hero.floor_id)
        if floor is not None and floor.grid[hero.pos.y][hero.pos.x] == TileType.FURROWED_GRASS:
            apply_barkskin(hero, hero.level * pts // 2, BARKSKIN_TALENT_INTERVAL)


@register
class ShieldingDew(TalentType):
    """Dew beyond a full heal shields the hero, up to 20%/40%/60% of its health."""

    key = Talent.SHIELDING_DEW

    def dew_shield_fraction(self, hero, pts, value):
        return SHIELDING_DEW_SHIELD_PER_LEVEL * pts


@register
class SpiritBlades(TalentType):
    """A Spectral Blade sometimes procs the Spirit Bow's enchantment before its own weapon's."""

    key = Talent.SPIRIT_BLADES

    def before_weapon_proc(self, hero, pts, dmg, enemy, ctx):
        if get_buff(hero.buffs, SPIRIT_BLADES_TRACKER) is None:
            return dmg
        if random.randrange(SPIRIT_BLADES_ODDS) >= SPIRIT_BLADES_CHANCE_PER_POINT * pts:
            return dmg
        bow = _spirit_bow(hero)
        if bow is not None:
            from app.engine.systems.combat import proc_weapon_enchantment
            dmg = proc_weapon_enchantment(bow, hero, enemy, dmg, ctx)
        remove_buff(hero.buffs, SPIRIT_BLADES_TRACKER)
        return dmg
