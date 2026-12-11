"""Char.defenseProc: an ally under the Aura of Protection triggers the hero's armor glyph (Armor.proc)."""

import pytest

from app.engine.entities.armors.armor_glyphs import GLYPHS, CURSE_GLYPHS
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.equip import ArmorEnchantment, ClothArmor
from app.engine.entities.mobs import Rat
from app.engine.entities.player import CharacterClass
from app.engine.entities.talent_enum import Talent
from app.engine.systems import combat
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    g = make_open_game(14, 14) if request.param == "realtime" else TurnBasedGameInstance("aura")
    g.players = {}
    floor = g._get_or_create_floor(1)
    if request.param == "turn":
        from app.engine.dungeon.constants import TileType
        floor.grid = [[TileType.FLOOR] * 14 for _ in range(14)]
        floor.mobs.clear()
        floor.rebuild_flags()
    p = g.add_player("h", "Cleric", CharacterClass.CLERIC)
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    p.talent_info.talents[Talent.AURA_OF_PROTECTION] = 1
    p.add_buff("aura_of_protection", duration=50.0)
    return g, floor, p


def _glyph(p, name):
    armor = ClothArmor()
    armor.enchantment = ArmorEnchantment(type=name)
    p.belongings.armor = armor


def _ally(floor, x=6, y=5):
    ally = Rat(id="ally", pos=Position(x=x, y=y), hp=100, max_hp=100, faction=Faction.PLAYER)
    floor.mobs["ally"] = ally
    return ally


def _foe(floor, x=7, y=5):
    foe = Rat(id="foe", pos=Position(x=x, y=y), hp=100, max_hp=100)
    floor.mobs["foe"] = foe
    return foe


def test_the_heros_glyph_procs_for_an_ally_in_the_aura(room, monkeypatch):
    g, floor, p = room
    _glyph(p, "repulsion")
    monkeypatch.setattr("app.engine.entities.armors.armor_glyphs.random.random", lambda: 0.0)
    ally, foe = _ally(floor), _foe(floor, 7, 5)
    combat.defense_proc_stage(ally, foe, 10, floor.mobs, 6, 5, floor=floor, game=g)
    assert foe.pos.x > 7


def test_no_glyph_proc_outside_the_aura_or_for_an_ally_that_is_magic_immune(room, monkeypatch):
    g, floor, p = room
    _glyph(p, "repulsion")
    monkeypatch.setattr("app.engine.entities.armors.armor_glyphs.random.random", lambda: 0.0)
    ally, foe = _ally(floor, 10, 5), _foe(floor, 11, 5)
    combat.defense_proc_stage(ally, foe, 10, floor.mobs, 10, 5, floor=floor, game=g)
    assert foe.pos.x == 11
    ally.pos = Position(x=6, y=5)
    foe.pos = Position(x=7, y=5)
    ally.add_buff("magic_immune", duration=20.0)
    combat.defense_proc_stage(ally, foe, 10, floor.mobs, 6, 5, floor=floor, game=g)
    assert foe.pos.x == 7


@pytest.mark.parametrize("glyph", GLYPHS + CURSE_GLYPHS)
def test_every_glyph_can_proc_on_a_mob_ally(room, glyph, monkeypatch):
    g, floor, p = room
    _glyph(p, glyph)
    monkeypatch.setattr("app.engine.entities.armors.armor_glyphs.random.random", lambda: 0.01)
    ally, foe = _ally(floor), _foe(floor)
    out = combat.defense_proc_stage(ally, foe, 10, floor.mobs, 6, 5, floor=floor, game=g, add_event=g.add_event)
    assert isinstance(out, int)
