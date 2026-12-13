"""Bows without a range stat, weapon augments, flying characters, ally pathing,
wand fizzles, MagicImmune, Degrade on wands and Wondrous Resin, against SPD,
in real-time and turn rooms.

Java references: items/weapon/SpiritBow.java, items/weapon/Weapon.java (Augment),
items/weapon/melee/MeleeWeapon.java, items/weapon/missiles/MissileWeapon.java,
actors/Char.java (flying), levels/Level.java (occupyCell, pressCell),
actors/mobs/Mob.java (getCloser), items/wands/Wand.java (tryToZap, buffedLvl),
actors/buffs/Degrade.java, items/wands/CursedWand.java, items/trinkets/WondrousResin.java."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities import degrade
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.equip import SpiritBow, ThrowingKnife
from app.engine.entities.mobs import Bat, Rat
from app.engine.entities.mobs.npcs import GhostHeroMob
from app.engine.entities.trinkets import WondrousResin
from app.engine.entities.wands import WandOfMagicMissile
from app.engine.entities.wands import cursed_dispatcher
from app.engine.game import terrain_effects
from app.engine.game.ally_pathing import ally_step_to
from app.engine.game.buff_types.weapon_abilities import augment_damage
from app.engine.manager import GameInstance
from app.engine.systems.combat import _roll_damage
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg

SIZE = 24


def _room(cls=GameInstance, grid=None):
    g = cls("fixes-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = grid or [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _hero(g, cls="warrior", x=2, y=5):
    p = g.add_player("h", "Hero", cls)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.attack_skill = 1000
    return p


def _mob(g, floor, x, y=5, mid="m1", hp=500, cls=Rat, **kw):
    mob = cls(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON, ai_state="hunting", **kw)
    mob.enemy_seen["h"] = True
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def either(request):
    g, floor = _room(request.param)
    return g, floor, _hero(g)


def _bow(p):
    return next(i for i in p.belongings.all_items() if isinstance(i, SpiritBow))


def _shoot(g, p, item, x, y=5):
    p.last_attack_time = 0.0
    return g.perform_ranged_attack(p.id, item.id, x, y)


def _fixed_roll(monkeypatch, value):
    monkeypatch.setattr(random, "randint", lambda a, b: value)


# --- 1. bows have no range ---------------------------------------------------

def test_the_spirit_bow_shoots_a_visible_target_at_any_distance(either):
    g, floor, _ = either
    g.players.pop("h")
    p = _hero(g, "huntress", x=1)
    mob = _mob(g, floor, x=21)
    assert _shoot(g, p, _bow(p), 21) is not None
    assert mob.hp < mob.max_hp


def test_the_spirit_bow_still_needs_a_clear_line_to_the_target(either):
    g, floor, _ = either
    g.players.pop("h")
    p = _hero(g, "huntress", x=1)
    mob = _mob(g, floor, x=15)
    floor.grid[5][8] = TileType.WALL
    floor.rebuild_flags()
    assert _shoot(g, p, _bow(p), 15) is None
    assert mob.hp == mob.max_hp


def test_bows_carry_no_range_stat():
    assert SpiritBow().get_reach() == 1


# --- 2. weapon augments ------------------------------------------------------

@pytest.mark.parametrize("augment, expected", [(None, 10), ("speed", 7), ("damage", 15)])
def test_a_melee_roll_is_scaled_by_the_augment(either, monkeypatch, augment, expected):
    g, _, p = either
    p.belongings.weapon.augment = augment
    _fixed_roll(monkeypatch, 10)
    assert _roll_damage(p, {}) == expected


@pytest.mark.parametrize("augment, expected", [(None, 10), ("speed", 7), ("damage", 15)])
def test_a_thrown_weapon_roll_is_scaled_by_the_augment(either, monkeypatch, augment, expected):
    g, _, p = either
    knife = ThrowingKnife(quantity=3)
    knife.augment = augment
    _fixed_roll(monkeypatch, 10)
    monkeypatch.setattr("app.engine.game.missile_weapons.item_damage_range", lambda a, i: (10, 10))
    assert _roll_damage(p, {}, item=knife) == expected


@pytest.mark.parametrize("augment, expected", [(None, 10), ("speed", 7), ("damage", 15)])
def test_a_spirit_bow_roll_is_scaled_by_the_augment(either, monkeypatch, augment, expected):
    g, _, p = either
    bow = SpiritBow()
    bow.augment = augment
    _fixed_roll(monkeypatch, 10)
    monkeypatch.setattr("app.engine.game.missile_weapons.item_damage_range", lambda a, i: (10, 10))
    assert _roll_damage(p, {}, item=bow) == expected


def test_a_sniper_special_shot_starts_from_the_augmented_roll(monkeypatch):
    from app.engine.game.sniper import SniperShot, roll_special
    g, floor = _room()
    p = _hero(g, "huntress")
    bow = _bow(p)
    bow.augment = "damage"
    _fixed_roll(monkeypatch, 10)
    assert roll_special(bow, p, SniperShot(0.0, "damage"), (3, 5)) == round(augment_damage(bow, 10) * 1.2)


def test_the_augment_rule_is_one_function_for_every_weapon():
    bow = SpiritBow()
    assert augment_damage(bow, 10) == 10
    bow.augment = "speed"
    assert augment_damage(bow, 10) == 7 and augment_damage(bow, 5) == 4
    bow.augment = "damage"
    assert augment_damage(bow, 7) == 11


def test_a_melee_swing_delay_follows_the_augment():
    g, floor = _room()
    p = _hero(g)
    weapon = p.belongings.weapon
    weapon.augment = None
    base = p.get_attack_delay()
    weapon.augment = "speed"
    assert p.get_attack_delay() == pytest.approx(base * 2 / 3)
    weapon.augment = "damage"
    assert p.get_attack_delay() == pytest.approx(base * 5 / 3)


@pytest.mark.parametrize("augment, factor", [(None, 1.0), ("speed", 2 / 3), ("damage", 5 / 3)])
def test_a_shot_at_a_character_is_delayed_by_the_augment(either, augment, factor):
    g, floor, _ = either
    g.players.pop("h")
    p = _hero(g, "huntress")
    bow = _bow(p)
    bow.augment = augment
    _mob(g, floor, x=8)
    from app.engine.game.missile_weapons import cast_delay
    assert cast_delay(g, p, bow, 1.0, 8, 5) == pytest.approx(factor)
    assert cast_delay(g, p, bow, 1.0, 12, 5) == 1.0


def test_a_turn_room_charges_a_shot_the_augments_delay():
    g, floor = _room(TurnBasedGameInstance)
    p = _hero(g, "huntress")
    bow = _bow(p)
    bow.augment = "speed"
    _mob(g, floor, x=8)
    action = build_turn_action(g, p, msg.RangedAttack(type="RANGED_ATTACK", item_id=bow.id, target_x=8, target_y=5))
    assert action.cost == pytest.approx(2 / 3)
    action = build_turn_action(g, p, msg.RangedAttack(type="RANGED_ATTACK", item_id=bow.id, target_x=12, target_y=5))
    assert action.cost == 1.0


# --- 3. flying ---------------------------------------------------------------

def _chasm_room(cls=GameInstance):
    g, floor = _room(cls)
    floor.grid[5][6] = TileType.CHASM
    floor.rebuild_flags()
    return g, floor


def test_a_flying_mob_crosses_a_chasm_and_a_walking_one_does_not(either):
    g, floor = _chasm_room(type(either[0]))
    _hero(g)
    bat = _mob(g, floor, x=5, mid="bat", cls=Bat)
    rat = _mob(g, floor, x=5, y=7, mid="rat")
    floor.grid[7][6] = TileType.CHASM
    floor.rebuild_flags()
    g.move_entity("bat", 1, 0)
    g.move_entity("rat", 1, 0)
    assert (bat.pos.x, bat.pos.y) == (6, 5) and bat.is_alive
    assert (rat.pos.x, rat.pos.y) == (5, 7)


def test_a_flying_mob_does_not_set_off_a_trap():
    from app.engine.game.floor_state import TrapInfo
    g, floor = _room()
    _hero(g)
    _mob(g, floor, x=5, mid="bat", cls=Bat)
    _mob(g, floor, x=5, y=7, mid="rat")
    for x, y in ((6, 5), (6, 7)):
        floor.grid[y][x] = TileType.TRAP
        floor.traps[(x, y)] = TrapInfo(x=x, y=y, trap_type="burning_trap", hidden=False, active=True)
    floor.rebuild_flags()
    g.move_entity("bat", 1, 0)
    g.move_entity("rat", 1, 0)
    assert floor.traps[(6, 5)].active
    assert not floor.traps[(6, 7)].active


def test_a_flying_mob_tramples_neither_grass_nor_plants():
    g, floor = _room()
    floor.grid[5][5] = TileType.HIGH_GRASS
    floor.grid[6][5] = TileType.HIGH_GRASS
    floor.plants[(5, 6)] = {"pos": (5, 6), "plant_type": "sungrass", "triggered": False}
    floor.rebuild_flags()
    bat = _mob(g, floor, x=5, mid="bat", cls=Bat)
    result = terrain_effects.press_cell(floor, (5, 5), bat)
    assert floor.grid[5][5] == TileType.HIGH_GRASS and not result["grass_trampled"]
    terrain_effects.press_cell(floor, (5, 6), bat)
    assert not floor.plants[(5, 6)]["triggered"]
    rat = _mob(g, floor, x=5, y=6, mid="rat")
    terrain_effects.press_cell(floor, (5, 5), rat)
    assert floor.grid[5][5] == TileType.FLOOR_GRASS


def test_a_levitating_hero_is_flying_and_presses_nothing():
    g, floor = _room()
    p = _hero(g)
    assert not p.flying
    p.add_buff("levitation", duration=10.0)
    assert p.flying
    floor.grid[5][5] = TileType.HIGH_GRASS
    floor.rebuild_flags()
    terrain_effects.press_cell(floor, (5, 5), p)
    assert floor.grid[5][5] == TileType.HIGH_GRASS


def test_only_the_java_flying_mobs_fly():
    from app.engine.entities.mobs import Eye, FireElemental, Succubus, Swarm, Wraith, Bee, YogDzewa
    assert all(c().flying for c in (Bat, Swarm, Wraith, Bee, Eye, FireElemental))
    assert not Succubus().flying and not YogDzewa().flying and not Rat().flying


# --- 4. ally pathing ---------------------------------------------------------

def _corridor(cls=GameInstance, length=14):
    grid = [[TileType.WALL for _ in range(length)] for _ in range(7)]
    for x in range(length):
        grid[3][x] = TileType.FLOOR
    return _room(cls, grid)


def _ally(g, floor, x, mid="ally", cls=Rat):
    ally = cls(id=mid, pos=Position(x=x, y=3), hp=50, max_hp=50, faction=Faction.PLAYER, owner_id="h")
    floor.mobs[mid] = ally
    g.mobs[mid] = ally
    return ally


def test_an_ally_steps_toward_an_enemy_standing_on_the_goal(either):
    g, floor = _room(type(either[0]))
    _hero(g, x=1)
    ally = _ally(g, floor, 3)
    enemy = _mob(g, floor, x=9)
    step = ally_step_to(g, ally, floor, 1, enemy.pos, hunting=True)
    assert step == (1, 0)
    assert g._get_next_step_to(ally.pos, enemy.pos, floor_id=1) is None


def test_an_ally_behind_the_hero_in_a_corridor_still_paths_to_the_enemy():
    g, floor = _corridor()
    p = _hero(g, x=4)
    p.pos = Position(x=4, y=3)
    ally = _ally(g, floor, 3)
    enemy = _mob(g, floor, x=10, y=3)
    assert ally_step_to(g, ally, floor, 1, enemy.pos, hunting=True) == (1, 0)


def test_a_follower_in_the_open_goes_around_a_blocker():
    g, floor = _room()
    _hero(g, x=1)
    ally = _ally(g, floor, 3)
    ally.pos = Position(x=3, y=5)
    _mob(g, floor, x=4, y=5, mid="blocker")
    step = ally_step_to(g, ally, floor, 1, Position(x=8, y=5))
    assert step in {(1, -1), (1, 1)}


def test_an_adjacent_goal_is_stepped_into_directly():
    g, floor = _room()
    _hero(g, x=1)
    ally = _ally(g, floor, 3)
    ally.pos = Position(x=3, y=5)
    assert ally_step_to(g, ally, floor, 1, Position(x=4, y=4)) == (1, -1)


def test_a_flying_ally_paths_over_a_chasm():
    g, floor = _corridor()
    floor.grid[3][5] = TileType.CHASM
    floor.rebuild_flags()
    _hero(g, x=1)
    ghost = _ally(g, floor, 4, mid="ghost", cls=GhostHeroMob)
    assert ally_step_to(g, ghost, floor, 1, Position(x=8, y=3)) == (1, 0)
    walker = _ally(g, floor, 4, mid="walker")
    assert ally_step_to(g, walker, floor, 1, Position(x=8, y=3)) is None


def test_the_ghost_hero_attacks_through_the_shared_ally_update():
    g, floor = _room()
    _hero(g, x=1)
    ghost = _ally(g, floor, 3, cls=GhostHeroMob)
    ghost.pos = Position(x=3, y=5)
    _mob(g, floor, x=9)
    g.tick_mob_timer = 0
    g._update_shadow_ally(ghost, floor, 1)
    assert ghost.pos.x == 4


# --- 5/6. fizzles and magic immunity ----------------------------------------

def _wand(p, charges):
    wand = WandOfMagicMissile(id="w1")
    p.add_to_inventory(wand)
    wand.max_charges = 10
    wand.charges = charges
    return wand


def test_a_wand_fizzles_when_it_lacks_the_charges_for_a_cast(either, monkeypatch):
    g, floor, p = either
    mob = _mob(g, floor, x=6)
    wand = _wand(p, 1)
    monkeypatch.setattr(WandOfMagicMissile, "charges_per_cast", lambda self: 2)
    events = []
    add_event = g.add_event
    monkeypatch.setattr(g, "add_event", lambda name, data=None, **kw: (events.append((name, data)), add_event(name, data, **kw))[1])
    assert _shoot(g, p, wand, 6) is None
    assert wand.charges == 1 and mob.hp == mob.max_hp
    assert ("MESSAGE", {"text": "Your wand fizzles; it must not have enough charge."}) in events


def test_a_wand_with_enough_charges_for_the_cast_zaps(either, monkeypatch):
    g, floor, p = either
    mob = _mob(g, floor, x=6)
    wand = _wand(p, 2)
    monkeypatch.setattr(WandOfMagicMissile, "charges_per_cast", lambda self: 2)
    _shoot(g, p, wand, 6)
    assert mob.hp < mob.max_hp and wand.charges == 0


def test_a_magic_immune_hero_cannot_zap_and_loses_no_charge(either):
    g, floor, p = either
    mob = _mob(g, floor, x=6)
    wand = _wand(p, 5)
    p.add_buff("magic_immune", duration=20.0)
    assert _shoot(g, p, wand, 6) is None
    assert wand.charges == 5 and mob.hp == mob.max_hp
    p.remove_buff("magic_immune")
    _shoot(g, p, wand, 6)
    assert wand.charges == 4


def test_the_refusal_names_its_reason():
    from app.engine.game.wand_proc import wand_refusal
    g, floor = _room()
    p = _hero(g)
    wand = _wand(p, 0)
    assert "enough charge" in wand_refusal(p, wand)
    p.add_buff("magic_immune", duration=20.0)
    assert "magic immune" in wand_refusal(p, wand)


# --- 7. Degrade --------------------------------------------------------------

def test_degrade_reduce_level_table():
    assert [degrade.reduce_level(n) for n in range(-1, 13)] == [-1, 0, 1, 2, 3, 3, 4, 4, 4, 5, 5, 5, 5, 6]


def test_degrade_lowers_the_level_of_a_held_wand_only_while_it_lasts():
    g, floor = _room()
    p = _hero(g)
    wand = _wand(p, 3)
    wand.level = 8
    stranger = WandOfMagicMissile(id="w2")
    stranger.level = 8
    assert wand.buffed_lvl() == 8
    p.add_buff("degrade", duration=30.0, level=1)
    assert wand.buffed_lvl() == 5
    assert stranger.buffed_lvl() == 8
    p.remove_buff("degrade")
    assert wand.buffed_lvl() == 8


def test_degrade_lowers_a_wielded_weapon_and_worn_armor_level():
    g, floor = _room()
    p = _hero(g)
    p.belongings.weapon.level = 8
    p.belongings.armor.level = 8
    p.add_buff("degrade", duration=30.0, level=1)
    assert p.belongings.weapon.buffed_lvl() == 5
    assert p.belongings.armor.buffed_lvl() == 5


def test_degrade_reaches_a_wand_inside_a_mages_staff():
    g, floor = _room()
    p = _hero(g, "mage")
    staff = p.belongings.weapon
    staff.imbued_wand.level = 8
    p.add_buff("degrade", duration=30.0, level=1)
    assert staff.imbued_wand.buffed_lvl() == 5


# --- 8. Wondrous Resin -------------------------------------------------------

def _resin(p, level=0):
    resin = WondrousResin()
    resin.level = level
    p.belongings.backpack.collect(resin)
    return resin


def test_a_cursed_zap_is_positive_only_with_resins_chance(monkeypatch):
    g, floor = _room()
    p = _hero(g)
    wand = _wand(p, 3)
    seen = []
    monkeypatch.setattr(cursed_dispatcher, "_pick_effect", lambda positive_only=False: seen.append(positive_only) or "bubbles")
    monkeypatch.setitem(cursed_dispatcher._EFFECTS, "bubbles", lambda *a: None)
    fire = lambda: cursed_dispatcher.fire_cursed_wand(g, p, wand, 6, 5, consume_charge=False)

    monkeypatch.setattr(cursed_dispatcher.R, "random", lambda: 0.0)
    fire()
    assert seen == [False]

    _resin(p, 0)
    monkeypatch.setattr(cursed_dispatcher.R, "random", lambda: 0.24)
    fire()
    monkeypatch.setattr(cursed_dispatcher.R, "random", lambda: 0.26)
    fire()
    assert seen == [False, True, False]

    cursed_dispatcher.fire_cursed_wand(g, p, wand, 6, 5, consume_charge=False, force_positive=True)
    assert seen[-1] is True


def _extra_zaps(monkeypatch):
    calls = []
    monkeypatch.setattr("app.engine.game.movement.ranged.fire_cursed_wand",
                        lambda *a, **kw: calls.append(kw))
    return calls


def test_resin_adds_a_positive_cursed_effect_to_an_ordinary_zap(either, monkeypatch):
    g, floor, p = either
    _mob(g, floor, x=6)
    wand = _wand(p, 5)
    _resin(p, 0)
    calls = _extra_zaps(monkeypatch)
    monkeypatch.setattr("app.engine.game.movement.ranged.random.random", lambda: 0.12)
    _shoot(g, p, wand, 6)
    assert calls == [{"consume_charge": False, "force_positive": True}]
    assert wand.charges == 4


def test_resin_rolls_the_extra_effect_against_its_chance(either, monkeypatch):
    g, floor, p = either
    _mob(g, floor, x=6)
    wand = _wand(p, 5)
    _resin(p, 0)
    calls = _extra_zaps(monkeypatch)
    monkeypatch.setattr("app.engine.game.movement.ranged.random.random", lambda: 0.13)
    _shoot(g, p, wand, 6)
    assert calls == []
    assert WondrousResin.extra_curse_effect_chance(0) == 0.125
    assert WondrousResin.extra_curse_effect_chance(2) == 0.375


def test_no_resin_means_no_extra_effect(either, monkeypatch):
    g, floor, p = either
    _mob(g, floor, x=6)
    wand = _wand(p, 5)
    calls = _extra_zaps(monkeypatch)
    monkeypatch.setattr("app.engine.game.movement.ranged.random.random", lambda: 0.0)
    _shoot(g, p, wand, 6)
    assert calls == []


def test_a_random_enemy_on_a_mining_floor_comes_from_its_depths_pool(monkeypatch):
    from app.engine.entities.armors import armor_glyphs
    from app.engine.entities.mobs import DM200, Spinner, Warlock, Monk, Bat, Brute

    g, floor = _room()
    floor.floor_id = 1012
    monkeypatch.setattr(armor_glyphs.random, "choice", lambda pool: pool[0])
    mob = armor_glyphs._spawn_random_enemy(floor, 1012)
    assert type(mob) is DM200

    seen = []
    monkeypatch.setattr(armor_glyphs.random, "choice", lambda pool: seen.append(pool) or pool[0])
    armor_glyphs._spawn_random_enemy(floor, 1012)
    assert seen == [[DM200, Spinner, Warlock, Monk, Bat, Brute]]
