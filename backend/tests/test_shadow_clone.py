"""Rogue Shadow Clone against SPD (actors/hero/abilities/rogue/ShadowClone.java,
actors/mobs/npcs/DirectableAlly.java): summon stats, directing with a second
cast, per-attack damage (Shadow Blade), armor (Cloned Armor) and the Perfect
Copy swap, in real-time and turn rooms."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.mobs import Rat, ShadowClone
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import ACTOR_TICK, TICK_DURATION
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance

SIZE = 20


def _room(cls=GameInstance):
    g = cls("clone-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _rogue(g, x=5, y=5, pid="r"):
    p = g.add_player(pid, "Rogue", "rogue")
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.last_attack_time = 0.0
    p.armor_charge = 100
    return p


def _pts(p, **talents):
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts


def _tick(g):
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(TICK_DURATION)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def either(request):
    g, floor = _room(request.param)
    p = _rogue(g)
    _tick(g)
    return g, floor, p


@pytest.fixture
def room():
    g, floor = _room()
    return g, floor, _rogue(g)


def _spent(g, p):
    return g._player_actors[p.id].spent


def _summon(g, floor, p):
    assert g.use_armor_ability(p.id, "shadow_clone") is True
    return next(m for m in floor.mobs.values() if isinstance(m, ShadowClone) and m.owner_id == p.id)


def _rat(g, floor, x, y, hp=500, mid="e1"):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0)
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _act(g, floor, clone, n=1):
    for _ in range(n):
        getattr(g, "_ally_move_times", {}).clear()
        g._tick_mob(clone, floor, 1)


def test_clone_stats_follow_the_java_ally(room):
    g, floor, p = room
    p.level = 7
    clone = _summon(g, floor, p)
    assert (clone.max_hp, clone.hp) == (80, 80)
    assert clone.defense_skill == 11 and clone.attack_skill == 16
    assert (clone.dr_min, clone.dr_max) == (0, 0)
    assert clone.attack_cooldown == 1.0 and "INORGANIC" in clone.properties
    assert clone.owner_id == p.id and clone.faction == p.faction


def test_perfect_copy_hp_is_rounded_like_java(room):
    g, floor, p = room
    p.level = 10
    _pts(p, **{Talent.PERFECT_COPY: 1})
    clone = _summon(g, floor, p)
    assert clone.max_hp == 80 + java_round(0.1 * 1 * (15 + 5 * 10)) == 87


def test_second_cast_directs_for_free_without_a_second_clone(either):
    g, floor, p = either
    clone = _summon(g, floor, p)
    assert p.armor_charge == 65
    p.armor_charge = 0
    if isinstance(g, TurnBasedGameInstance):
        g._player_actors[p.id].spent = None
    assert g.use_armor_ability(p.id, "shadow_clone", 9, 5) is True
    assert p.armor_charge == 0
    assert len([m for m in floor.mobs.values() if isinstance(m, ShadowClone)]) == 1
    assert clone.defend_pos == (9, 5) and clone.moving_to_defend
    if isinstance(g, TurnBasedGameInstance):
        assert _spent(g, p) == 0.0


def test_second_cast_without_a_cell_is_refused(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    assert g.use_armor_ability(p.id, "shadow_clone") is False
    assert clone.defend_pos is None


def test_directing_the_heros_cell_follows_and_an_enemy_attacks(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    rat = _rat(g, floor, 9, 5)
    g.use_armor_ability(p.id, "shadow_clone", 9, 5)
    assert clone.directed_target_id == rat.id and clone.hunting and clone.defend_pos is None
    g.use_armor_ability(p.id, "shadow_clone", 3, 3)
    assert clone.defend_pos == (3, 3) and clone.directed_target_id is None
    g.use_armor_ability(p.id, "shadow_clone", p.pos.x, p.pos.y)
    assert clone.defend_pos is None and not clone.moving_to_defend and not clone.hunting


def test_an_unseen_enemy_cell_is_only_a_cell_to_defend(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    for y in range(SIZE):
        floor.grid[y][8] = TileType.WALL
    floor.rebuild_flags()
    g._invalidate_fov_cache()
    rat = _rat(g, floor, 12, 5)
    g.use_armor_ability(p.id, "shadow_clone", rat.pos.x, rat.pos.y)
    assert clone.defend_pos == (12, 5) and clone.directed_target_id is None


def test_only_the_owner_directs_their_clone():
    g, floor = _room()
    a, b = _rogue(g, 5, 5, "a"), _rogue(g, 12, 12, "b")
    clone_a = _summon(g, floor, a)
    clone_b = _summon(g, floor, b)
    g.use_armor_ability("b", "shadow_clone", 14, 12)
    assert clone_b.defend_pos == (14, 12) and clone_a.defend_pos is None
    assert len([m for m in floor.mobs.values() if isinstance(m, ShadowClone)]) == 2


def test_a_dead_clone_can_be_summoned_again(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    clone.is_alive = False
    clone.hp = 0
    p.armor_charge = 100
    assert g.use_armor_ability(p.id, "shadow_clone") is True
    assert p.armor_charge == 65


def test_clone_walks_to_the_cell_it_defends(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    g.use_armor_ability(p.id, "shadow_clone", 9, 9)
    _act(g, floor, clone, 20)
    assert (clone.pos.x, clone.pos.y) == (9, 9) and not clone.moving_to_defend


def test_clone_that_cannot_reach_its_cell_holds_where_it_stands(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    for y in range(SIZE):
        floor.grid[y][8] = TileType.WALL
    floor.rebuild_flags()
    g.use_armor_ability(p.id, "shadow_clone", 12, 5)
    _act(g, floor, clone, 3)
    assert not clone.moving_to_defend and clone.defend_pos == (clone.pos.x, clone.pos.y)


def test_clone_follows_the_hero_twice_as_fast_while_returning(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    clone.pos = Position(x=12, y=5)
    _act(g, floor, clone)
    assert clone.speed == 2.0
    clone.pos = Position(x=6, y=5)
    _act(g, floor, clone)
    assert clone.speed == 1.0


def test_clone_attacks_what_it_sees_but_holds_a_visible_cell_out_of_reach(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    clone.pos = Position(x=5, y=6)
    rat = _rat(g, floor, 9, 6)
    _act(g, floor, clone)
    assert clone.hunting
    clone.pos = Position(x=5, y=6)
    g.use_armor_ability(p.id, "shadow_clone", 5, 6)
    _act(g, floor, clone)
    assert not clone.hunting and (clone.pos.x, clone.pos.y) == (5, 6)
    rat.pos = Position(x=6, y=6)
    _act(g, floor, clone)
    assert clone.hunting


def test_clone_closes_in_on_a_directed_enemy_and_hits_it(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    rat = _rat(g, floor, 12, 5, hp=500)
    g.use_armor_ability(p.id, "shadow_clone", 12, 5)
    _act(g, floor, clone, 40)
    assert rat.hp < 500


def test_clone_walks_around_the_hero_standing_in_its_way(room):
    g, floor, p = room
    clone = _summon(g, floor, p)
    clone.pos = Position(x=4, y=5)
    g.use_armor_ability(p.id, "shadow_clone", 6, 5)
    _act(g, floor, clone, 6)
    assert (clone.pos.x, clone.pos.y) == (6, 5)


def test_clone_hits_for_the_ten_to_twenty_roll_per_attack(room, monkeypatch):
    g, floor, p = room
    clone = _summon(g, floor, p)
    rolls = {clone.adjust_damage_roll(0) for _ in range(300)}
    assert min(rolls) >= 10 and max(rolls) <= 20 and len(rolls) > 3


def test_shadow_blade_adds_a_share_of_the_heros_normalised_roll(room, monkeypatch):
    g, floor, p = room
    clone = _summon(g, floor, p)
    monkeypatch.setattr(type(p), "get_damage_min", lambda self: 20)
    monkeypatch.setattr(type(p), "get_damage_max", lambda self: 20)
    monkeypatch.setattr(type(p), "get_attack_delay", lambda self: 0.5)
    _pts(p, **{Talent.SHADOW_BLADE: 3})
    bonus = java_round(0.08 * 3 * int(20 / 0.5))
    assert bonus == 10
    assert {clone.adjust_damage_roll(0) for _ in range(200)} <= set(range(10 + bonus, 20 + bonus + 1))
    _pts(p, **{Talent.SHADOW_BLADE: 0})
    assert max(clone.adjust_damage_roll(0) for _ in range(200)) <= 20


def test_clone_damage_follows_the_hero_after_the_summon(room, monkeypatch):
    g, floor, p = room
    clone = _summon(g, floor, p)
    _pts(p, **{Talent.SHADOW_BLADE: 4})
    monkeypatch.setattr(type(p), "get_damage_min", lambda self: 100)
    monkeypatch.setattr(type(p), "get_damage_max", lambda self: 100)
    assert min(clone.adjust_damage_roll(0) for _ in range(100)) >= 10 + java_round(0.08 * 4 * 100)


def test_shadow_blade_procs_the_heros_weapon_with_chance_points_in_four(room, monkeypatch):
    g, floor, p = room
    clone = _summon(g, floor, p)
    weapon = p.belongings.weapon
    assert clone.delegated_weapon() is None
    _pts(p, **{Talent.SHADOW_BLADE: 4})
    assert all(clone.delegated_weapon() is weapon for _ in range(50))
    _pts(p, **{Talent.SHADOW_BLADE: 2})
    hits = sum(clone.delegated_weapon() is weapon for _ in range(2000))
    assert 800 < hits < 1200
    p.belongings.weapon = None
    assert clone.delegated_weapon() is None


def test_shadow_blade_enchantment_procs_through_a_clone_hit(room, monkeypatch):
    from app.engine.entities.weapons import weapon_enchants
    from app.engine.systems.combat import resolve_melee_attack
    g, floor, p = room
    clone = _summon(g, floor, p)
    p.belongings.weapon.enchantment = "vampiric"
    _pts(p, **{Talent.SHADOW_BLADE: 4})
    rat = _rat(g, floor, 4, 5)
    clone.pos = Position(x=3, y=5)
    procs = []
    monkeypatch.setattr(weapon_enchants, "apply_enchant_proc",
                        lambda name, attacker, defender, weapon, damage, ctx: (procs.append((name, attacker, defender)), damage)[1])
    resolve_melee_attack(clone, rat, floor.mobs, rat.pos.x, rat.pos.y, guaranteed_hit=True, floor=floor, game=g)
    assert procs == [("vampiric", clone, rat)]


def test_cloned_armor_adds_a_share_of_the_heros_armor_roll(room, monkeypatch):
    g, floor, p = room
    clone = _summon(g, floor, p)
    assert clone.dr_roll() == 0
    monkeypatch.setattr(type(p), "dr_roll", lambda self: 10)
    _pts(p, **{Talent.CLONED_ARMOR: 2})
    assert clone.dr_roll() == java_round(0.12 * 2 * 10) == 2


def test_cloned_armor_procs_the_heros_glyph_with_chance_points_in_four(room, monkeypatch):
    from app.engine.entities.armors import armor_glyphs
    g, floor, p = room
    clone = _summon(g, floor, p)
    armor = p.belongings.armor

    class Glyph:
        type = "thorns"

    armor.enchantment = Glyph()
    seen = []
    monkeypatch.setattr(armor_glyphs, "apply_glyph_proc",
                        lambda name, defender, attacker, a, dmg, *rest, **kw: seen.append((name, defender, a)) or dmg - 1)
    assert clone.defense_proc(10, None, {}, 0, 0, floor=floor, game=g) == 10 and not seen
    _pts(p, **{Talent.CLONED_ARMOR: 4})
    assert clone.defense_proc(10, None, {}, 0, 0, floor=floor, game=g) == 9
    assert seen == [("thorns", clone, armor)]
    armor.enchantment = None
    assert clone.defense_proc(10, None, {}, 0, 0, floor=floor, game=g) == 10


def test_perfect_copy_swaps_places_from_a_distance_for_free(either):
    g, floor, p = either
    clone = _summon(g, floor, p)
    clone.pos = Position(x=8, y=5)
    g.ally_interact(p.id, clone.id)
    assert (p.pos.x, clone.pos.x) == (5, 8)
    _pts(p, **{Talent.PERFECT_COPY: 3})
    g.ally_interact(p.id, clone.id)
    assert (p.pos.x, clone.pos.x) == (8, 5)
    clone.pos = Position(x=12, y=5)
    g.ally_interact(p.id, clone.id)
    assert (p.pos.x, clone.pos.x) == (8, 12)


def test_perfect_copy_bump_swap_costs_no_time():
    g, floor = _room(TurnBasedGameInstance)
    p = _rogue(g)
    _tick(g)
    clone = _summon(g, floor, p)
    _pts(p, **{Talent.PERFECT_COPY: 1})
    clone.pos = Position(x=6, y=5)
    g._player_actors[p.id].spent = None
    g.move_entity(p.id, 1, 0)
    assert (p.pos.x, clone.pos.x) == (6, 5)
    assert g._player_actors[p.id].spent == 0.0


def test_perfect_copy_does_not_open_other_heroes_clones():
    g, floor = _room()
    a, b = _rogue(g, 5, 5, "a"), _rogue(g, 9, 9, "b")
    clone_b = _summon(g, floor, b)
    clone_b.pos = Position(x=6, y=5)
    _pts(a, **{Talent.PERFECT_COPY: 3})
    g.ally_interact("a", clone_b.id)
    assert (a.pos.x, clone_b.pos.x) == (5, 6)
