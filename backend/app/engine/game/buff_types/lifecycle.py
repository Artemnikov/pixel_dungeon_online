# Copyright (C) 2026 ArtemNikov
#
"""Buff classes whose behaviour is attach/detach bookkeeping, aliases,
cleanses, immunities and the STATE_EFFECT particle they show."""

from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, Immobilizing, register


def _state(key: str, effect: str, *aliases: str) -> None:
    cls = type(f"{key.title().replace('_', '')}Buff", (BuffType,),
               {"key": key, "state_effect": effect, "aliases": aliases})
    register(cls)


for _key, _effect in (
    ("illuminated", "illuminated"),
    ("marked", "marked"),
    ("shocked", "shocked"),
    ("lightning_charge", "shocked"),
    ("barrier", "hearts"),
):
    _state(_key, _effect)

register(type("BlindnessBuff", (BuffType,), {"key": "blindness", "aliases": ("blinded",)}))


@register
class Roots(Immobilizing):
    key = "roots"
    aliases = ("rooted", "root")


@register
class Paralysis(Immobilizing):
    key = "paralysis"


@register
class MagicalSleep(Immobilizing):
    key = "magical_sleep"
    hook_priority = {"player_turn": 1}

    def player_turn(self, game, player, buff):
        """MagicalSleep.act on the hero: +1 HP per turn, waking at full HP."""
        max_hp = player.get_total_max_hp()
        player.hp = min(max_hp, player.hp + 1)
        if player.hp >= max_hp:
            player.remove_buff("magical_sleep")
            game.add_event("MESSAGE", {"key": "buffs.magical_sleep.wakeup"}, player_id=player.id)


@register
class Stagger(Immobilizing):
    key = "stagger"
    state_effect = "stagger"


@register
class Chill(BuffType):
    key = "chill"
    aliases = ("chilled",)
    cleanses = ("burning",)
    state_effect = "chilled"

    def time_scale(self, entity, buff):
        """`Chill.speedFactor()`: `max(0.5, 1 - cooldown()*0.1)`."""
        return max(0.5, 1.0 - max(0.0, buff.remaining) * 0.1)


class _Invisible(BuffType):
    """Invisibility / Shadows: `Char.invisible++` while attached."""

    def on_attach(self, entity, buff):
        from app.engine.game.buff_types.rogue import attach_invisibility_followers
        entity.invisible += 1
        attach_invisibility_followers(entity)

    def on_detach(self, entity, buff):
        entity.invisible = max(0, entity.invisible - 1)


@register
class Invisibility(_Invisible):
    key = "invisibility"


@register
class Shadows(_Invisible):
    key = "shadows"


@dataclass(slots=True)
class BleedState:
    level: float = 0.0
    ticks: int = 0


@dataclass(slots=True)
class HealState:
    left: float = 0.0
    percent: float = 0.0
    flat: float = 0.0
    ticks: int = 0


@register
class MobHealing(BuffType):
    """`Healing` on a character without the hero's heal fields (`game/mob_healing.py`)."""
    key = "mob_healing"
    State = HealState


@register
class Bleeding(BuffType):
    key = "bleeding"
    state_effect = "bleeding"
    State = BleedState


@register
class Cleanse(BuffType):
    """PotionOfCleansing.Cleanse: immune to every negative buff."""
    key = "cleanse"

    def blocks(self, buff_key):
        from app.engine.game.cleanse import negative_buff_types
        return buff_key in negative_buff_types()
