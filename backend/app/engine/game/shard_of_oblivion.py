# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `items/trinkets/ShardOfOblivion.java` and the `passiveIDDisabled()` branches of
Weapon/Armor/Ring/Wand/MissileWeapon/ScrollOfIdentify/Talent/Belongings.

While the hero carries the Shard, items that would identify themselves are only made
ready to identify; the Shard's IDENTIFY action finishes the job.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from app.engine.entities.items.equip import Armor, EquipableItem, KindOfWeapon, Ring
from app.engine.entities.trinkets import trinket_level
from app.engine.entities.wands import Wand

IDENTIFY_READY = "An item is ready to identify: {name}. Use your Shard of Oblivion on it to identify it."
IDENTIFY_READY_WORN = "Your worn items are now all ready to identify. Use your Shard of Oblivion on items to identify them."
IDENTIFY_NOT_YET = "That item isn't ready to be identified yet."
IDENTIFY_DONE = "You identify the item!"

Notify = Optional[Callable[[str], None]]


def passive_id_disabled(hero: Any) -> bool:
    """`ShardOfOblivion.passiveIDDisabled()`."""
    return trinket_level(hero, "shard_of_oblivion") >= 0


def _is_idable(item: Any) -> bool:
    return isinstance(item, (KindOfWeapon, Armor, Ring, Wand))


def _remaining(item: Any) -> float:
    return item.levels_to_id if isinstance(item, Ring) else item.uses_left_to_id


def set_id_ready(item: Any) -> None:
    """`setIDReady()`: Weapon/Armor/Wand `usesLeftToID = -1`, Ring `levelsToID = -1`."""
    if isinstance(item, Ring):
        item.levels_to_id = -1.0
    else:
        item.uses_left_to_id = -1.0


def ready_to_identify(item: Any) -> bool:
    """`readyToIdentify()`."""
    return not item.is_identified() and _remaining(item) <= 0


def identify(item: Any) -> None:
    """`Item.identify()`."""
    if isinstance(item, Wand):
        item.identify()
    else:
        item.level_known = True
        item.cursed_known = True


def identify_or_ready(hero: Any, item: Any, notify: Notify = None) -> bool:
    """The passive-ID branch: ready to identify while the Shard is carried, else identified now.
    Returns whether the item was identified."""
    if passive_id_disabled(hero):
        if notify is not None and _remaining(item) > -1:
            notify(IDENTIFY_READY.format(name=item.name))
        set_id_ready(item)
        return False
    identify(item)
    return True


def ready_chosen(hero: Any, item: Any, notify: Notify = None) -> bool:
    """`ScrollOfIdentify.IDItem` under the Shard: a weapon, armor, ring or wand is only made ready to
    identify. Returns whether that happened; otherwise the item identifies as usual."""
    if not (passive_id_disabled(hero) and _is_idable(item)):
        return False
    set_id_ready(item)
    if notify is not None:
        notify(IDENTIFY_READY.format(name=item.name))
    return True


def observe_worn(hero: Any, notify: Notify = None) -> None:
    """`Belongings.observe()`: worn gear identifies (with the Shard it is only made ready to identify;
    an artifact still identifies), and every carried piece of equipment or wand is known for curses."""
    belongings = hero.belongings
    disabled = passive_id_disabled(hero)
    for item in (belongings.weapon, belongings.secondary_weapon, belongings.armor, belongings.misc, belongings.ring):
        if item is None:
            continue
        if disabled and _is_idable(item):
            set_id_ready(item)
        else:
            identify(item)
    if belongings.artifact is not None:
        identify(belongings.artifact)
    for item in belongings.all_items():
        if isinstance(item, (EquipableItem, Wand)) and not belongings.is_equipped(item.id):
            item.cursed_known = True
    if disabled and notify is not None:
        notify(IDENTIFY_READY_WORN)


def _is_shard_target(item: Any) -> bool:
    from app.engine.entities.scroll_predicates import is_upgradable
    return not item.is_identified() and is_upgradable(item, None)


def candidates(hero: Any) -> list:
    """`identifySelector.itemSelectable`: unidentified upgradable items."""
    return [it.id for it in hero.belongings.all_items() if _is_shard_target(it)]


def apply_identify_selection(game: Any, hero: Any, item: Any) -> None:
    """`identifySelector.onSelect`."""
    if not _is_shard_target(item):
        return
    ready = ready_to_identify(item) if _is_idable(item) else False
    if ready:
        identify(item)
        game.add_event("PLAY_SOUND", {"sound": "TELEPORT"}, floor_id=hero.floor_id)
        game.add_event("MESSAGE", {"text": IDENTIFY_DONE, "color": "positive"}, player_id=hero.id)
    else:
        game.add_event("MESSAGE", {"text": IDENTIFY_NOT_YET, "color": "warning"}, player_id=hero.id)
