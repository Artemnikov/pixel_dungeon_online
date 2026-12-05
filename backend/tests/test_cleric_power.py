"""Power of Many against SPD: the armor ability, the Light Ally, PowerBuff and
the Beaming Ray / Life Link / Stasis spells, in real-time and turn rooms.

Java references: actors/hero/abilities/cleric/PowerOfMany.java,
actors/hero/spells/{BeamingRay,LifeLinkSpell,Stasis}.java, actors/buffs/LifeLink.java,
actors/Char.java (attack, damage), actors/mobs/Mob.java."""

import pytest

from app.engine.entities.base import Faction, Position
from app.engine.entities.mobs import LightAlly, Rat
from app.engine.entities.player import CharacterClass
from app.engine.entities.subclasses import ArmorAbilityType
from app.engine.entities.talent_enum import Talent
from app.engine.game.cleric_spell_base import life_linked_ally, powered_ally
from app.engine.game.cleric_power_of_many import stasis_ally
from app.engine.turn.instance import TurnBasedGameInstance
from app.engine.manager import GameInstance
from tests.conftest import make_open_game


def _room(cls=GameInstance):
    g = make_open_game(20, 20)
    if cls is TurnBasedGameInstance:
        g = TurnBasedGameInstance("test-game")
        floor = g._get_or_create_floor(1)
        from app.engine.dungeon.constants import TileType
        floor.grid = [[TileType.FLOOR for _ in range(20)] for _ in range(20)]
        floor.mobs.clear()
        floor.items.clear()
        floor.traps.clear()
        floor.plants.clear()
        floor.rebuild_flags()
    return g, g._get_or_create_floor(1)


def _cleric(g, **talents):
    p = g.add_player("c", "Cleric", CharacterClass.CLERIC)
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    p._kings_crown_worn = True
    g.choose_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY)
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts
    tome = p.belongings.artifact
    tome.charge = tome.charge_cap = 10
    p.armor_charge = 100
    return p


def _mob(g, floor, mid="m1", x=8, y=5, hp=500):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON)
    floor.mobs[mid] = mob
    return mob


def _summon(g, p, x=6, y=5):
    g._invalidate_fov_cache()
    assert g.use_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY, x, y)
    return powered_ally(g, p)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g, floor = _room(request.param)
    p = _cleric(g, **{Talent.BEAMING_RAY: 2, Talent.LIFE_LINK: 2, Talent.STASIS: 2})
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(0.05)
    return g, floor, p


def _spent(g, p):
    actor = getattr(g, "_player_actors", {}).get(p.id)
    return None if actor is None else actor.spent


def _clear_spent(g, p):
    if p.id in getattr(g, "_player_actors", {}):
        g._player_actors[p.id].spent = None


def test_empty_cell_summons_a_powered_light_ally(room):
    g, floor, p = room
    ally = _summon(g, p)
    assert isinstance(ally, LightAlly) and ally.max_hp == 80
    assert ally.pos == Position(x=6, y=5)
    assert ally.get_buff("power_of_many").remaining == pytest.approx(100.0)
    assert ally.get_shield("barrier").amount == 25
    assert ally.defense_skill == p.level + 4 and ally.attack_skill == p.level + 9
    assert p.armor_charge == pytest.approx(65)
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == pytest.approx(1.0)


def test_directing_the_light_ally_is_free(room):
    g, floor, p = room
    ally = _summon(g, p)
    g._invalidate_fov_cache()
    charge = p.armor_charge
    assert g.use_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY, 9, 9)
    assert p.armor_charge == charge
    assert ally.defend_pos == (9, 9)
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 0.0


def test_ability_refuses_while_another_ally_is_empowered_or_in_stasis(room):
    g, floor, p = room
    _summon(g, p)
    assert g.cast_spell(p, "stasis")
    charge = p.armor_charge
    assert not g.use_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY, 7, 5)
    assert p.armor_charge == charge


def test_ability_refuses_walls_unseen_cells_and_non_allies():
    g, floor = _room()
    p = _cleric(g)
    floor.grid[5][7] = floor.grid[5][8]
    from app.engine.dungeon.constants import TileType
    floor.grid[5][7] = TileType.WALL
    floor.rebuild_flags()
    g._invalidate_fov_cache()
    assert not g.use_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY, 7, 5)
    assert not g.use_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY, 5, 5)
    _mob(g, floor, x=6, y=6)
    assert not g.use_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY, 6, 6)
    assert p.armor_charge == 100 and powered_ally(g, p) is None


def test_existing_ally_is_empowered_not_replaced():
    g, floor = _room()
    p = _cleric(g)
    other = LightAlly(id="a", pos=Position(x=7, y=5), owner_id=p.id)
    floor.mobs["a"] = other
    g._invalidate_fov_cache()
    assert g.use_armor_ability(p.id, ArmorAbilityType.POWER_OF_MANY, 7, 5)
    assert powered_ally(g, p) is other and len(floor.mobs) == 1


def test_power_buff_scales_damage_dealt_and_taken():
    g, floor = _room()
    p = _cleric(g)
    ally = _summon(g, p)
    victim = _mob(g, floor)
    from app.engine.systems.combat import attack_multipliers
    assert attack_multipliers(ally, victim, 100, g) == 125
    ally.get_shield("barrier").amount = 0
    ally.hp = 80
    ally.take_damage(40)
    assert ally.hp == 80 - 30


def test_beaming_ray_boost_raises_damage_against_its_target():
    g, floor = _room()
    p = _cleric(g, **{Talent.BEAMING_RAY: 2})
    ally = _summon(g, p)
    foe = _mob(g, floor, x=10, y=5)
    other = _mob(g, floor, "m2", x=10, y=7)
    g._invalidate_fov_cache()
    assert g.cast_spell(p, "beaming_ray", 10, 5)
    boost = ally.get_buff("beaming_ray_boost")
    assert boost.state.target_id == foe.id and boost.remaining == pytest.approx(10.0)
    from app.engine.systems.combat import attack_multipliers
    assert attack_multipliers(ally, foe, 100, g) == 140
    assert attack_multipliers(ally, other, 100, g) == 125
    assert ally.directed_target_id == foe.id and ally.hunting


def test_beaming_ray_teleports_beside_the_cell_and_respects_range(room):
    g, floor, p = room
    p.talent_info.talents[Talent.BEAMING_RAY] = 1
    ally = _summon(g, p)
    g._invalidate_fov_cache()
    assert g.cast_spell(p, "beaming_ray", 12, 5) is False
    assert ally.pos == Position(x=6, y=5)
    assert g.cast_spell(p, "beaming_ray", 12, 12) is False
    _clear_spent(g, p)
    assert g.cast_spell(p, "beaming_ray", 10, 8) is True
    assert ally.pos == Position(x=10, y=8)
    assert ally.has_buff("beaming_ray_boost") and ally.get_buff("beaming_ray_boost").state.target_id is None
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == pytest.approx(1.0)


def test_beaming_ray_needs_an_ally():
    g, floor = _room()
    p = _cleric(g, **{Talent.BEAMING_RAY: 2})
    assert g.cast_spell(p, "beaming_ray", 8, 5) is False


def test_beaming_ray_cell_occupied_picks_nearest_free_neighbour():
    g, floor = _room()
    p = _cleric(g, **{Talent.BEAMING_RAY: 3})
    ally = _summon(g, p)
    _mob(g, floor, x=9, y=5)
    g._invalidate_fov_cache()
    assert g.cast_spell(p, "beaming_ray", 9, 5)
    assert ally.pos == Position(x=8, y=5)


def test_life_link_shares_damage_and_reduces_ally_damage(room):
    g, floor, p = room
    ally = _summon(g, p)
    ally.get_shield("barrier").amount = 0
    _clear_spent(g, p)
    assert g.cast_spell(p, "life_link") is True
    assert life_linked_ally(g, p) is ally
    assert ally.get_buff("life_link_spell").remaining == pytest.approx(round(6.67 + 3.33 * 2))
    assert p.has_buff("life_link_pact") and ally.has_buff("life_link_pact")
    hp, ally_hp = p.hp, ally.hp
    p.take_damage(10)
    assert p.hp == hp - 5
    assert ally.hp == ally_hp - round(5 * (0.70 - 0.05 * 2))
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == pytest.approx(1.0)
    assert p.belongings.artifact.charge == pytest.approx(8)


def test_life_link_damage_does_not_recurse_and_rounds_up():
    g, floor = _room()
    p = _cleric(g, **{Talent.LIFE_LINK: 1})
    ally = _summon(g, p)
    ally.get_shield("barrier").amount = 0
    g.cast_spell(p, "life_link")
    hp = p.hp
    p.take_damage(5)
    assert p.hp == hp - 3


def test_power_buff_cannot_expire_while_a_boost_or_link_is_active():
    g, floor = _room()
    p = _cleric(g, **{Talent.LIFE_LINK: 2})
    ally = _summon(g, p)
    g.cast_spell(p, "life_link")
    ally.get_buff("power_of_many").remaining = 0.5
    from app.engine.game.tick_steps import run_buff_upkeep
    assert run_buff_upkeep(g, ally, floor, 1, False, 1.0)
    assert ally.is_alive and ally.has_buff("power_of_many")
    ally.remove_buff("life_link_spell")
    ally.get_buff("power_of_many").remaining = 0.5
    run_buff_upkeep(g, ally, floor, 1, False, 1.0)
    assert not ally.is_alive


def test_stasis_stores_and_releases_the_ally(room):
    g, floor, p = room
    ally = _summon(g, p)
    ally.take_damage(1)
    ally.add_buff("poison", 5.0, 1)
    _clear_spent(g, p)
    assert g.cast_spell(p, "stasis") is True
    assert ally.id not in floor.mobs and stasis_ally(p) is ally
    assert p.get_buff("stasis").remaining == pytest.approx(90)
    assert ally.has_buff("power_of_many") and not ally.has_buff("poison")
    assert p.belongings.artifact.charge == pytest.approx(8)
    assert powered_ally(g, p) is None
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == pytest.approx(1.0)
    _clear_spent(g, p)
    assert g.cast_spell(p, "stasis") is True
    assert p.belongings.artifact.charge == pytest.approx(8)
    assert ally.id in floor.mobs and not p.has_buff("stasis")
    assert max(abs(ally.pos.x - p.pos.x), abs(ally.pos.y - p.pos.y)) == 1
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == pytest.approx(0.0)


def test_stasis_ends_on_its_own_and_keeps_the_life_link():
    g, floor = _room()
    p = _cleric(g, **{Talent.STASIS: 1, Talent.LIFE_LINK: 2})
    ally = _summon(g, p)
    g.cast_spell(p, "life_link")
    g.cast_spell(p, "stasis")
    assert not p.has_buff("life_link_pact")
    p.get_buff("stasis").remaining = 0.5
    from app.engine.game.tick_steps import run_buff_upkeep
    run_buff_upkeep(g, p, floor, 1, True, 1.0)
    assert ally.id in floor.mobs
    assert p.has_buff("life_link_pact") and p.get_buff("life_link_pact").state.partner is ally


def test_life_link_on_a_stored_ally_and_beaming_ray_recall():
    g, floor = _room()
    p = _cleric(g, **{Talent.BEAMING_RAY: 3, Talent.LIFE_LINK: 2, Talent.STASIS: 2})
    ally = _summon(g, p)
    g.cast_spell(p, "stasis")
    assert g.cast_spell(p, "life_link")
    assert ally.has_buff("life_link_spell") and not p.has_buff("life_link_pact")
    g._invalidate_fov_cache()
    assert g.cast_spell(p, "beaming_ray", 9, 5)
    assert ally.id in floor.mobs and ally.pos == Position(x=9, y=5)
    assert not p.has_buff("stasis") and p.has_buff("life_link_pact")


def test_spells_need_a_powered_or_stored_ally():
    g, floor = _room()
    p = _cleric(g, **{Talent.LIFE_LINK: 2, Talent.STASIS: 2})
    assert g.cast_spell(p, "life_link") is False
    assert g.cast_spell(p, "stasis") is False
    assert p.belongings.artifact.charge == 10


def test_dwarf_king_life_link_buff_is_separate():
    from app.engine.entities.buff_type import buff_type
    assert buff_type("life_link") is not buff_type("life_link_pact")
