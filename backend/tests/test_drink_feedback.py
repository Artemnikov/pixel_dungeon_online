"""DRINK feedback reaches the drinker for every drink source: potions (via the
PotionEffect template), the waterskin and magic wells (SPD Potion.drink /
Waterskin.execute / WellWater.affectHero all play Sounds.DRINK)."""
import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.items.actions import action_drink
from app.engine.entities.items.consumables import Waterskin
from app.engine.entities.items.potions import ElixirOfMight, PotionOfHaste, PotionOfToxicGas, RevivingPotion
from app.engine.game.potion_effects.base import _EFFECTS


def _drinks_seen_by(game, player):
    return [e for e in game.filter_events_for_player(game.events, player.id) if e["type"] == "DRINK"]


def _drink(game, player, item):
    player.add_to_inventory(item)
    game.events.clear()
    action_drink(game, player, item)


_PRE_EXISTING_BROKEN = {
    "shielding": pytest.mark.xfail(raises=ValueError, strict=True, reason="Player has no shield_hp field"),
}


# Divine Inspiration drinks only once its tier window is answered (tests/test_divine_inspiration.py).
_DRINKS_AFTER_A_CHOICE = {"divine_inspiration"}


@pytest.mark.parametrize("key", [pytest.param(k, marks=_PRE_EXISTING_BROKEN.get(k, ()))
                                 for k in sorted(_EFFECTS) if k not in _DRINKS_AFTER_A_CHOICE])
def test_every_potion_effect_echoes_drink_to_drinker(game, key):
    player = game.add_player("p1", "Bob")
    potion = PotionOfHaste(id="pot")
    potion.effect = key
    _drink(game, player, potion)

    drinks = _drinks_seen_by(game, player)
    assert [d["data"]["type"] for d in drinks] == [key]
    assert player.belongings.get_item("pot") is None


def test_harmful_potion_now_plays_drink(game):
    player = game.add_player("p1", "Bob")
    _drink(game, player, PotionOfToxicGas(id="pot"))
    assert [d["data"]["type"] for d in _drinks_seen_by(game, player)] == ["toxic_gas"]


def test_might_drink_carries_extra_fields(game):
    player = game.add_player("p1", "Bob")
    _drink(game, player, ElixirOfMight(id="pot"))
    (drink,) = _drinks_seen_by(game, player)
    assert drink["data"]["str_gained"] == 1
    assert drink["data"]["hp_gained"] >= 0


def test_unregistered_effect_is_inert(game):
    player = game.add_player("p1", "Bob")
    _drink(game, player, RevivingPotion(id="pot"))
    assert _drinks_seen_by(game, player) == []
    assert player.belongings.get_item("pot") is not None


def test_waterskin_echoes_drink_to_drinker(game):
    player = game.add_player("p1", "Bob")
    player.hp = 1
    ws = Waterskin(id="ws", volume=5)
    game.events.clear()
    action_drink(game, player, ws)
    assert [d["data"]["type"] for d in _drinks_seen_by(game, player)] == ["waterskin"]


def test_well_plays_drink_once_for_drinker(game):
    player = game.add_player("p1", "Bob")
    floor = game._get_or_create_floor(player.floor_id)
    x, y = player.pos.x + 1, player.pos.y
    floor.generation_meta["magic_wells"] = [{"pos": (x, y), "water_type": "health", "used": False}]
    floor.grid[y][x] = TileType.WELL
    game.events.clear()

    game._drink_from_well(player, floor, player.floor_id, x, y)

    seen = game.filter_events_for_player(game.events, player.id)
    assert [e["data"]["type"] for e in seen if e["type"] == "DRINK"] == ["well_of_health"]
    assert not [e for e in seen if e["type"] == "PLAY_SOUND" and e["data"].get("sound") == "DRINK"]
