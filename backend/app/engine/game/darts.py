# Copyright (C) 2026 ArtemNikov
#
"""Darts in play (SPD `Dart`, `TippedDart`, `Crossbow`): damage under a wielded
Crossbow, the durability of tipped darts, tipping with seeds and cleaning."""

import math
import time
import uuid
from typing import List, Optional, Tuple

from app.engine.entities.base import Position
from app.engine.entities.items.consumables import Seed
from app.engine.entities.items.darts import Dart, RotDart, TIPPED_DARTS, TippedDart, tipped_dart_for
from app.engine.game.buff_types.weapon_abilities import CHARGED_SHOT, augment_delay
from app.engine.game.constants import (
    CHARGED_SHOT_DART_BONUS,
    CHARGED_SHOT_EXTRA_USES,
    CROSSBOW_DART_MAX,
    CROSSBOW_DART_MAX_PER_LEVEL,
    CROSSBOW_DART_MIN,
    MISSILE_DURABILITY_EPSILON,
    MISSILE_MAX_DURABILITY,
    MISSILE_UNBREAKABLE_USES,
    MISSILE_USES_LEVEL_FACTOR,
    ROT_DART_USES,
    TIME_TO_TIP_DARTS,
)

CROSSBOW = "Crossbow"

_lost_darts = 0


def note_lost_darts(count: int) -> None:
    """`TippedDart.lostDarts`: tips a merge wore out, to come back as plain darts."""
    global _lost_darts
    if count > 0:
        _lost_darts += count


def take_lost_darts() -> int:
    global _lost_darts
    count, _lost_darts = _lost_darts, 0
    return count


def spill_lost_darts(game, player, floor) -> None:
    """`Item.collect` / `Heap.drop`: plain darts for the tips a merge lost go to the pack, or the floor if it is full."""
    count = take_lost_darts()
    if count <= 0:
        return
    darts = Dart(id=str(uuid.uuid4()), quantity=count)
    if not player.add_to_inventory(darts):
        darts.pos = Position(x=player.pos.x, y=player.pos.y)
        floor.items[darts.id] = darts


def crossbow_of(hero):
    """`Dart.updateCrossbow`: the Crossbow in either weapon slot."""
    belongings = getattr(hero, "belongings", None)
    if belongings is None:
        return None
    for weapon in (belongings.weapon, belongings.secondary_weapon):
        if weapon is not None and getattr(weapon, "name", "") == CROSSBOW:
            return weapon
    return None


def charged_shot_up(hero) -> bool:
    return hero.has_buff(CHARGED_SHOT)


def dart_damage_range(hero, dart) -> Tuple[int, int]:
    """`Dart.min` / `max`: a Crossbow replaces the dart's base damage with its own, and Charged Shot adds to it."""
    lvl = dart.buffed_lvl()
    bow = crossbow_of(hero)
    if bow is None:
        return max(0, dart.dmg_min(lvl)), max(0, dart.dmg_max(lvl))
    bow_lvl = hero.get_effective_weapon_level(bow)
    low = CROSSBOW_DART_MIN + bow_lvl + lvl
    high = CROSSBOW_DART_MAX + CROSSBOW_DART_MAX_PER_LEVEL * bow_lvl + 2 * lvl
    if charged_shot_up(hero) and not dart.tipped:
        bonus = CHARGED_SHOT_DART_BONUS + bow_lvl
        low += bonus
        high += bonus
    return max(0, low), max(0, high)


def dart_sure_hit(hero, dart) -> bool:
    """`Dart.accuracyFactor`: a Charged Shot dart cannot miss."""
    return isinstance(dart, Dart) and crossbow_of(hero) is not None and charged_shot_up(hero)


def _lotus_preserve(game, hero, cells) -> float:
    """`WandOfRegrowth.Lotus.seedPreservation` for the best lotus in range of any of `cells`."""
    floor = game.floors.get(hero.floor_id) if game is not None else None
    if floor is None:
        return 0.0
    best = 0.0
    for mob in floor.mobs.values():
        if getattr(mob, "mob_type", "") != "lotus" or not mob.is_alive:
            continue
        wand_level = getattr(mob, "_wand_level", 0)
        if any(math.hypot(mob.pos.x - x, mob.pos.y - y) <= wand_level for x, y in cells):
            best = max(best, min(1.0, 0.40 + 0.04 * wand_level))
    return best


def tipped_durability_per_use(item, hero, game=None, target_cell=None) -> float:
    """`TippedDart.durabilityPerUse`: rounded only after Durable Tips, Lotus and Charged Shot."""
    from app.engine.entities.rings import ring_bonus

    if isinstance(item, RotDart):
        return MISSILE_MAX_DURABILITY / ROT_DART_USES
    usages = item.base_uses() * MISSILE_USES_LEVEL_FACTOR ** item.level
    usages = hero.talents.fold("missile_uses", usages)
    usages /= augment_delay(item, 1.0)
    usages *= 1.2 ** ring_bonus(hero, "aim")
    if usages >= MISSILE_UNBREAKABLE_USES:
        return 0.0
    use = hero.talents.fold("tipped_dart_uses", MISSILE_MAX_DURABILITY / usages)
    cells = [(hero.pos.x, hero.pos.y)]
    if target_cell is not None:
        cells.append(target_cell)
    use *= 1.0 - _lotus_preserve(game, hero, cells)
    usages = math.floor(MISSILE_MAX_DURABILITY / use + 0.5)
    bow = crossbow_of(hero)
    if bow is not None and charged_shot_up(hero):
        usages += CHARGED_SHOT_EXTRA_USES + hero.get_effective_weapon_level(bow)
    if usages >= MISSILE_UNBREAKABLE_USES:
        return 0.0
    return MISSILE_MAX_DURABILITY / usages + MISSILE_DURABILITY_EPSILON


def dart_info_lines(dart, player) -> List[str]:
    """`MissileWeapon.info` for a dart: its damage and strength, and how long it lasts."""
    from app.engine.game.missile_weapons import durability_per_use, required_strength

    lines = []
    if player is not None:
        low, high = dart_damage_range(player, dart)
    else:
        low, high = dart.dmg_min(0), dart.dmg_max(0)
    low, high = max(0, round(low)), max(0, round(high))
    line = (f"This set of tier-{dart.tier} thrown weapons deals {low}-{high} damage "
            f"and requires {required_strength(dart)} strength.")
    if player is not None:
        short = required_strength(dart) - player.get_effective_strength()
        if short > 0:
            line += " Probably this weapon is too heavy for you."
        elif short < 0:
            line += f" Your excess strength ({-short}) adds damage."
    lines.append(line)
    if not dart.tipped:
        lines.append(dart.UNLIMITED_USES)
    elif player is not None:
        per_use = durability_per_use(dart, player)
        if per_use <= 0:
            lines.append(dart.UNLIMITED_USES)
        else:
            total = round(MISSILE_MAX_DURABILITY / per_use)
            left = round(dart.durability / per_use)
            lines.append(f"This stack of darts has {left}/{total} uses left before one tip wears off.")
    return lines


def tippable_seeds(player) -> List[Seed]:
    return [item for item in player.belongings.all_items()
            if isinstance(item, Seed) and item.plant_type in TIPPED_DARTS]


def tip_options(dart: Dart, seed: Seed) -> dict:
    """`Dart.itemSelector.onSelect`: how many darts one seed tips, and how many a whole stack of seeds does."""
    max_to_tip = min(dart.quantity, seed.quantity * 2)
    return {
        "max_to_tip": max_to_tip,
        "max_seeds": (max_to_tip + 1) // 2,
        "single_darts": 1 if dart.quantity == 1 else 2,
        "can_tip_all": dart.quantity > 1 and max_to_tip > 2,
    }


def _hand_over(game, player, tipped: TippedDart) -> None:
    if not player.add_to_inventory(tipped):
        tipped.pos = Position(x=player.pos.x, y=player.pos.y)
        game._get_or_create_floor(player.floor_id).items[tipped.id] = tipped
    spill_lost_darts(game, player, game._get_or_create_floor(player.floor_id))


def _use_up(player, item, count: int) -> None:
    """Removes `count` from a stack (the whole item when that empties it), keeping its quickslot."""
    from app.engine.entities.base import consume_backpack_item

    if count >= item.quantity:
        consume_backpack_item(player, item, detach_all=True)
    else:
        item.quantity -= count


def _spend(game, player) -> None:
    game.spend_hero(player, TIME_TO_TIP_DARTS)
    player.action_until = max(player.action_until, time.time() + TIME_TO_TIP_DARTS)


class DartsMixin:
    def select_dart_seed(self, player_id: str, dart_id: str, seed_id: str) -> None:
        """The seed picked for `Dart.AC_TIP`: asks how many darts to tip with it."""
        player = self.players.get(player_id)
        if player is None or not player.is_alive or player.is_downed:
            return
        dart = player.belongings.get_item(dart_id)
        seed = player.belongings.get_item(seed_id)
        if not isinstance(dart, Dart) or dart.tipped or not isinstance(seed, Seed) or seed.plant_type not in TIPPED_DARTS:
            return
        result = tipped_dart_for(seed.plant_type)
        self.add_event("DART_OPTIONS", {
            "player": player.id, "mode": "tip", "dart_id": dart.id, "seed_id": seed.id,
            "result_name": result.name, "result_locale_key": _locale_key(result),
            "result_desc": result.description(player), "dart_quantity": dart.quantity,
            **tip_options(dart, seed),
        }, floor_id=player.floor_id, player_id=player.id)

    def tip_darts(self, player_id: str, dart_id: str, seed_id: str, all_darts: bool) -> bool:
        """`Dart.itemSelector` option: tip the darts the seeds reach, or one seed's worth."""
        player = self.players.get(player_id)
        if player is None or not player.is_alive or player.is_downed:
            return False
        dart = player.belongings.get_item(dart_id)
        seed = player.belongings.get_item(seed_id)
        if not isinstance(dart, Dart) or dart.tipped or not isinstance(seed, Seed) or seed.plant_type not in TIPPED_DARTS:
            return False
        options = tip_options(dart, seed)
        if all_darts and not options["can_tip_all"]:
            return False
        if all_darts:
            tipped_count = options["max_to_tip"]
            _use_up(player, seed, options["max_seeds"])
        else:
            tipped_count = options["single_darts"]
            _use_up(player, seed, 1)
        _use_up(player, dart, tipped_count)
        _hand_over(self, player, tipped_dart_for(seed.plant_type, tipped_count))
        _spend(self, player)
        return True

    def offer_dart_clean(self, player, dart: TippedDart) -> None:
        """`TippedDart.AC_CLEAN`."""
        self.add_event("DART_OPTIONS", {
            "player": player.id, "mode": "clean", "dart_id": dart.id,
            "result_name": dart.name, "result_locale_key": _locale_key(dart),
            "result_desc": "", "dart_quantity": dart.quantity,
        }, floor_id=player.floor_id, player_id=player.id)

    def clean_darts(self, player_id: str, dart_id: str, all_darts: bool) -> bool:
        """`TippedDart.AC_CLEAN` option: strip the tips off the whole stack, or one dart."""
        player = self.players.get(player_id)
        if player is None or not player.is_alive or player.is_downed:
            return False
        dart = player.belongings.get_item(dart_id)
        if not isinstance(dart, TippedDart):
            return False
        if all_darts or dart.quantity == 1:
            count = dart.quantity
            _use_up(player, dart, count)
            _hand_over(self, player, Dart(id=str(uuid.uuid4()), quantity=count))
        else:
            dart.quantity -= 1
            dart.durability = MISSILE_MAX_DURABILITY
            _hand_over(self, player, Dart(id=str(uuid.uuid4()), quantity=1))
        _spend(self, player)
        return True


def _locale_key(item) -> Optional[str]:
    from app.engine.entities.locale_keys import item_locale_key
    return item_locale_key(item)
