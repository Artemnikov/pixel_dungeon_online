"""Ring of Wealth loot chance and chest drops, Cracked Spyglass at level generation, knockback along a
`Ballistica`, SPD shield priorities, the Explosive heat line and the Cleric leftovers, in real-time and turn rooms.

Java references: items/rings/RingOfWealth.java (dropChanceMultiplier, tryForBonusDrop), actors/mobs/Mob.java
(lootChance, rollToDropLoot), items/Heap.java (open), items/trinkets/CrackedSpyglass.java, levels/RegularLevel.java
(extra spyglass loot), items/wands/WandOfBlastWave.java (throwChar), actors/buffs/MonkEnergy.java (DragonKick),
actors/buffs/GravityChaosTracker.java, actors/buffs/ShieldBuff.java (shieldUsePriority, processDamage),
items/weapon/curses/Explosive.java (desc), items/armor/Armor.java (proc), actors/Char.java (defenseProc),
actors/hero/spells/MnemonicPrayer.java, items/artifacts/ChaliceOfBlood.java (prick)."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.consumables import Gold
from app.engine.entities.items.equip import MeleeWeapon
from app.engine.entities.items.union import Chest
from app.engine.entities.mobs import Rat
from app.engine.entities.player import DropEntry
from app.engine.entities.rings import RingOfWealth
from app.engine.entities.subclasses import Subclass
from app.engine.entities.trinkets import CrackedSpyglass
from app.engine.game.constants import ASCENDED_FORM_SHIELD_PRIORITY, BLOCKING_SHIELD_PRIORITY, SEAL_SHIELD_PRIORITY
from app.engine.game.throw_char import throw_away_wont_stop, throw_past
from app.engine.manager import GameInstance
from app.engine.systems import combat, wealth_drops
from app.engine.systems.loot import roll_drops
from app.engine.systems.spd_ballistica import MAGIC_BOLT, PROJECTILE, STOP_TARGET, WONT_STOP, Ballistica
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g = request.param("throws")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 24 for _ in range(24)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", "warrior")
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    p.hp = p.max_hp = 100
    g.flush_events()
    return g, floor, p


def _mob(g, floor, x=6, y=5, mid="m", hp=100, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=Faction.DUNGEON, ai_state="hunting", **kw)
    mob.floor_id = 1
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _wealth(hero, level):
    hero.belongings.ring = RingOfWealth(level=level)


def _wall(floor, x, y):
    floor.grid[y][x] = TileType.WALL
    floor.rebuild_flags()


# --- Ring of Wealth: Mob.lootChance, Heap.open --------------------------------------------------

def test_wealth_multiplies_a_mobs_loot_chance_by_1_2_per_level(room, monkeypatch):
    g, floor, p = room
    mob = _mob(g, floor, loot_table=[DropEntry(item_kind="gold", chance=0.5)])
    mob.is_alive = False
    monkeypatch.setattr(random, "random", lambda: 0.6)
    assert not [d for d in roll_drops(mob, {}, 3, 3, players=[p], killer=p) if isinstance(d, Gold)]
    _wealth(p, 2)
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 100.0, 5.0
    assert [d for d in roll_drops(mob, {}, 3, 3, players=[p], killer=p) if isinstance(d, Gold)]
    assert wealth_drops.drop_chance_multiplier(p) == pytest.approx(1.2 ** 3)


def test_only_the_killers_wealth_ring_counts(room, monkeypatch):
    g, floor, p = room
    other = g.add_player("o", "Other", "mage")
    other.floor_id = 1
    _wealth(other, 2)
    other._wealth_tries_to_drop, other._wealth_drops_to_equip = 100.0, 5.0
    mob = _mob(g, floor, loot_table=[DropEntry(item_kind="gold", chance=0.5)])
    monkeypatch.setattr(random, "random", lambda: 0.6)
    drops = roll_drops(mob, {}, 3, 3, players=[p, other], killer=p)
    assert not drops and other._wealth_tries_to_drop == 100.0
    assert [d for d in roll_drops(mob, {}, 3, 3, players=[p, other], killer=other) if isinstance(d, Gold)]
    assert not roll_drops(mob, {}, 3, 3, players=[p, other])


def test_an_allys_kill_credits_its_owner(room, monkeypatch):
    g, floor, p = room
    _wealth(p, 2)
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 100.0, 5.0
    ally = _mob(g, floor, x=6, y=6, mid="ally")
    ally.faction = Faction.PLAYER
    ally.owner_id = p.id
    assert g.kill_credit(ally) is p and g.kill_credit(p) is p and g.kill_credit(None) is None
    assert g.kill_credit(_mob(g, floor, x=9, y=9, mid="wild")) is None
    victim = _mob(g, floor, x=7, y=7, mid="victim", loot_table=[DropEntry(item_kind="gold", chance=0.5)])
    victim.hp = 0
    victim.is_alive = False
    monkeypatch.setattr(random, "random", lambda: 0.6)
    g._finish_kill(ally, victim, floor, 1)
    assert [i for i in floor.items.values() if isinstance(i, Gold)]
    assert p._wealth_tries_to_drop < 100.0


def test_a_cursed_wealth_ring_or_magic_immunity_gives_no_loot_bonus(room):
    g, floor, p = room
    _wealth(p, 3)
    assert wealth_drops.drop_chance_multiplier(p) == pytest.approx(1.2 ** 4)
    p.add_buff("magic_immune", duration=20.0)
    assert wealth_drops.drop_chance_multiplier(p) == 1.0


def _chest(floor, chest_type="CHEST", contents=1):
    chest = Chest(id="c", pos=Position(x=5, y=5), chest_type=chest_type, contents=[Gold(quantity=7)] * contents)
    floor.items[chest.id] = chest
    return chest


def test_opening_a_chest_rolls_the_openers_wealth_bonus_first(room, monkeypatch):
    g, floor, p = room
    _wealth(p, 1)
    bonus = Gold(quantity=99)
    asked = []
    monkeypatch.setattr(wealth_drops, "gen_consumable_drop", lambda level, depth, hero: (asked.append(level), bonus)[1])
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 1.0, 5.0
    g._try_open_chest(p, floor, 1, _chest(floor))
    assert sorted(i.quantity for i in floor.items.values()) == [7, 99]
    assert asked == [1] and p._wealth_tries_to_drop > 0


def test_opening_a_chest_without_a_ring_drops_only_its_contents(room):
    g, floor, p = room
    g._try_open_chest(p, floor, 1, _chest(floor))
    assert [i.quantity for i in floor.items.values()] == [7]
    assert p._wealth_tries_to_drop is None


@pytest.mark.parametrize("chest_type", ["TOMB", "SKELETON", "REMAINS"])
def test_every_heap_type_counts_as_a_try(room, monkeypatch, chest_type):
    g, floor, p = room
    _wealth(p, 1)
    monkeypatch.setattr(g, "_spawn_wraiths_around", lambda *a, **k: None)
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 10.0, 5.0
    g._try_open_chest(p, floor, 1, _chest(floor, chest_type))
    assert p._wealth_tries_to_drop == 9.0


def test_a_locked_chest_counts_the_unlocking_hero(room, monkeypatch):
    g, floor, p = room
    other = g.add_player("o", "Other", "mage")
    other.floor_id = 1
    _wealth(p, 1)
    _wealth(other, 1)
    chest = _chest(floor, "LOCKED_CHEST")
    p._wealth_tries_to_drop = other._wealth_tries_to_drop = 10.0
    p._wealth_drops_to_equip = other._wealth_drops_to_equip = 5.0
    g._finish_chest_unlock(floor, 1, 5, 5, {"chest_id": chest.id, "player": other.id})
    assert (p._wealth_tries_to_drop, other._wealth_tries_to_drop) == (10.0, 9.0)


# --- Cracked Spyglass: level generation only ----------------------------------------------------

def test_the_spyglass_no_longer_adds_loot_when_a_mob_dies(room, monkeypatch):
    g, floor, p = room
    p.add_to_inventory(CrackedSpyglass(level=3))
    mob = _mob(g, floor)
    mob.is_alive = False
    monkeypatch.setattr(random, "random", lambda: 0.0)
    assert roll_drops(mob, {}, 3, 3, players=[p]) == []


def test_the_spyglass_adds_hidden_loot_to_a_generated_floor():
    def floor_items(level):
        g = GameInstance("spyglass-seed")
        p = g.add_player("h", "Hero", "warrior")
        if level is not None:
            p.add_to_inventory(CrackedSpyglass(level=level))
        floor = g._get_or_create_floor(2)
        assert g.run_state.extra_loot_chance == 0.0
        return len(floor.items)

    assert floor_items(2) == floor_items(None) + 1


# --- throwChar along a Ballistica ---------------------------------------------------------------

def _along(floor, src, dst, params):
    return Ballistica(src, dst, params, floor)


def test_throw_past_follows_the_line_from_the_thrower_not_the_sign_vector(room):
    g, floor, p = room
    mob = _mob(g, floor, x=9, y=6)
    line = _along(floor, (5, 5), (9, 6), STOP_TARGET)
    past = _along(floor, line.collision_pos, line.path[-1], PROJECTILE)
    expected = past.path[3]
    throw_past(g, floor, 1, mob, (5, 5), 3, True, True, g.add_event)
    assert (mob.pos.x, mob.pos.y) == expected != (12, 9)


def test_throw_away_wont_stop_follows_the_line_through_the_target(room):
    g, floor, p = room
    mob = _mob(g, floor, x=7, y=6)
    aim = _along(floor, (5, 5), (7, 6), WONT_STOP)
    path = Ballistica((7, 6), aim.collision_pos, MAGIC_BOLT, floor).path
    throw_away_wont_stop(g, floor, 1, mob, (5, 5), 3, True, True, g.add_event)
    assert (mob.pos.x, mob.pos.y) == path[3]


def test_a_throw_into_a_wall_hurts_and_a_blocked_start_does_not_reverse_it(room):
    g, floor, p = room
    _wall(floor, 8, 5)
    mob = _mob(g, floor, x=7, y=5)
    throw_past(g, floor, 1, mob, (6, 5), 4, True, False, g.add_event)
    assert (mob.pos.x, mob.pos.y) == (7, 5) and mob.hp == 100 and not mob.has_buff("stagger")
    far = _mob(g, floor, x=6, y=8, mid="far")
    _wall(floor, 9, 8)
    throw_past(g, floor, 1, far, (4, 8), 5, True, True, g.add_event)
    assert (far.pos.x, far.pos.y) == (8, 8) and far.hp < 100 and far.has_buff("paralysis")


def test_gravity_chaos_does_not_bounce_a_char_that_has_a_wall_behind_it(room, monkeypatch):
    from app.engine.game import gravity_chaos
    g, floor, p = room
    _wall(floor, 10, 5)
    mob = _mob(g, floor, x=9, y=5)
    p.pos = Position(x=2, y=2)
    gravity_chaos.start_gravity_chaos(p, positive_only=False)
    p.get_buff("gravity_chaos").state.wait = 0
    monkeypatch.setattr(gravity_chaos.random, "choice", lambda seq: (1, 0))
    gravity_chaos.gravity_chaos_turn(g, p)
    assert (mob.pos.x, mob.pos.y) == (9, 5) and not mob.has_buff("stagger")
    assert (p.pos.x, p.pos.y) == (5, 2)


def test_dragon_kick_paralyses_for_the_trajectory_length(room):
    from app.engine.game.duelist_monk import DragonKickAbility
    g, floor, p = room
    _wall(floor, 9, 5)
    mob = _mob(g, floor, x=6, y=5)
    DragonKickAbility._fling(g, p, floor, mob, mob)
    assert (mob.pos.x, mob.pos.y) == (8, 5) and mob.hp == 100
    assert mob.get_buff("paralysis").remaining == pytest.approx(2.0)


def test_blast_wave_pushes_the_centre_target_along_the_bolt(room):
    from app.engine.entities.wands import WandOfBlastWave
    g, floor, p = room
    p.pos = Position(x=2, y=5)
    mob = _mob(g, floor, x=6, y=7)
    wand = WandOfBlastWave(id="w")
    p.add_to_inventory(wand)
    wand.charges = wand.max_charges = 10
    p.last_attack_time = 0.0
    bolt = Ballistica((2, 5), (6, 7), PROJECTILE, floor)
    thrown = Ballistica((6, 7), bolt.path[bolt.dist + 1], MAGIC_BOLT, floor)
    g.perform_ranged_attack(p.id, wand.id, 6, 7)
    assert (mob.pos.x, mob.pos.y) == thrown.path[3]


# --- ShieldBuff.shieldUsePriority ---------------------------------------------------------------

def test_shield_priorities_match_spd():
    assert (BLOCKING_SHIELD_PRIORITY, SEAL_SHIELD_PRIORITY, ASCENDED_FORM_SHIELD_PRIORITY) == (2, 2, 1)


def test_shields_are_used_in_priority_order(room):
    g, floor, p = room
    p.shields = []
    p.add_shield("barrier", 5, priority=0, decay=0)
    p.add_shield("divine_shield", 5, priority=1, decay=0)
    p.add_shield("block", 5, priority=BLOCKING_SHIELD_PRIORITY, decay=0)
    p.add_shield("berserk", 5, priority=-1, decay=0)
    p.take_damage(12)
    left = {s.name: s.amount for s in p.shields}
    assert left == {"barrier": 3, "berserk": 5}


def test_the_barrier_and_the_blocking_shield_use_their_spd_priority(room, monkeypatch):
    from app.engine.entities.weapons.weapon_enchants import ProcContext, apply_enchant_proc
    from app.engine.game.charm import set_barrier
    g, floor, p = room
    mob = _mob(g, floor)
    set_barrier(p, 10)
    monkeypatch.setattr(random, "random", lambda: 0.0)
    ctx = ProcContext(floor.mobs, 6, 5, floor, g.add_event, g)
    apply_enchant_proc("blocking", p, mob, p.belongings.weapon, 10, ctx)
    assert p.get_shield("barrier").priority == 0 and p.get_shield("block").priority == BLOCKING_SHIELD_PRIORITY
    block = p.get_shield("block").amount
    p.take_damage(block)
    assert p.get_shield("barrier").amount == 10


# --- Explosive.desc -----------------------------------------------------------------------------

def test_an_explosive_weapon_reports_how_hot_it_is(room):
    w = MeleeWeapon(name="Sword", enchantment="explosive", cursed_known=True)
    assert w.model_dump()["explosive_heat"] == "cool"
    w._explosive_durability = 50
    assert w.model_dump()["explosive_heat"] == "warm"
    w._explosive_durability = 10
    assert w.model_dump()["explosive_heat"] == "hot"
    w.cursed_known = False
    assert w.model_dump()["explosive_heat"] is None
    assert MeleeWeapon(name="Sword", cursed_known=True).model_dump()["explosive_heat"] is None


# --- Cleric leftovers ---------------------------------------------------------------------------

def _paladin_with_aura(g, p, holy_ward=True):
    from app.engine.entities.items.equip import ClothArmor
    from app.engine.entities.talent_enum import Talent
    p.belongings.armor = ClothArmor()
    p.subclass_info.subclass = Subclass.PALADIN
    p.talent_info.talents[Talent.AURA_OF_PROTECTION] = 1
    p.add_buff("aura_of_protection", duration=50.0)
    if holy_ward:
        p.add_buff("holy_ward", duration=50.0)


def _ally(g, floor, x=6, y=5):
    ally = _mob(g, floor, x=x, y=y, mid="ally")
    ally.faction = Faction.PLAYER
    return ally


def test_holy_ward_blocks_for_an_ally_under_the_aura(room):
    g, floor, p = room
    _paladin_with_aura(g, p)
    attacker = _mob(g, floor, x=7, y=5, mid="foe")
    ally = _ally(g, floor)
    from app.engine.game import cleric_spells_t3
    block = cleric_spells_t3.aura_holy_ward_block(g, ally)
    assert block == 5
    assert combat.defense_proc_stage(ally, attacker, 10, floor.mobs, 6, 5, floor=floor, game=g) == 10 - block
    ally.pos = Position(x=15, y=15)
    assert combat.defense_proc_stage(ally, attacker, 10, floor.mobs, 15, 15, floor=floor, game=g) == 10


def test_an_ally_gets_no_block_without_the_holy_ward_or_while_magic_immune(room):
    g, floor, p = room
    _paladin_with_aura(g, p, holy_ward=False)
    ally = _ally(g, floor)
    from app.engine.game import cleric_spells_t3
    assert cleric_spells_t3.aura_holy_ward_block(g, ally) == 0
    p.add_buff("holy_ward", duration=50.0)
    assert cleric_spells_t3.aura_holy_ward_block(g, ally) > 0
    ally.add_buff("magic_immune", duration=20.0)
    assert cleric_spells_t3.aura_holy_ward_block(g, ally) == 0


def test_mnemonic_prayer_extends_a_mobs_healing(room):
    from app.engine.game import mob_healing
    from app.engine.game.cleric_spells_t3 import _mnemonic_ally
    g, floor, p = room
    ally = _ally(g, floor)
    mob_healing.set_heal(ally, 10, 0.1, 1.0)
    _mnemonic_ally(ally, 3)
    assert ally.buffs.get("mob_healing").state.left == 13.0
    _mnemonic_ally(ally, 3)
    assert ally.buffs.get("mob_healing").state.left == 13.0


def test_chalice_prick_under_magic_immunity_and_holy_ward_is_blocked(room, monkeypatch):
    from app.engine.entities.artifact_actions import action_prick
    from app.engine.entities.items.artifacts import ChaliceOfBlood
    g, floor, p = room
    chalice = ChaliceOfBlood()
    p.add_to_inventory(chalice)
    monkeypatch.setattr("app.engine.entities.artifact_actions._roll_prick_damage", lambda level: 10)
    monkeypatch.setattr(type(p), "dr_roll", lambda self: 0)
    p.add_buff("holy_ward", duration=50.0)
    action_prick(g, p, chalice)
    assert p.hp == 100 - 10
    p.add_buff("magic_immune", duration=50.0)
    action_prick(g, p, chalice)
    assert p.hp == 100 - 10 - 9
    p.subclass_info.subclass = Subclass.PALADIN
    action_prick(g, p, chalice)
    assert p.hp == 100 - 10 - 9 - 7


def test_the_heros_own_holy_ward_block_counts_the_aura_in_its_multiplier(room):
    g, floor, p = room
    _paladin_with_aura(g, p)
    attacker = _mob(g, floor, x=7, y=5, mid="foe")
    assert combat.defense_proc_stage(p, attacker, 10, floor.mobs, 5, 5, floor=floor, game=g) == 5


def _doomed(g, floor, x, y, mid="victim"):
    victim = _mob(g, floor, x=x, y=y, mid=mid, hp=1, loot_table=[DropEntry(item_kind="gold", chance=0.5)])
    victim.dr_min = victim.dr_max = 0
    return victim


def _gold(floor):
    return [i for i in floor.items.values() if isinstance(i, Gold)]


def test_a_bomb_kill_credits_the_thrower_only(room, monkeypatch):
    from app.engine.entities.items.bombs import Bomb
    g, floor, p = room
    other = g.add_player("o", "Other", "mage")
    other.floor_id = 1
    other.pos = Position(x=1, y=1)
    _wealth(p, 2)
    _wealth(other, 2)
    p._wealth_tries_to_drop = other._wealth_tries_to_drop = 100.0
    p._wealth_drops_to_equip = other._wealth_drops_to_equip = 5.0
    monkeypatch.setattr(random, "random", lambda: 0.6)
    _doomed(g, floor, 12, 12)
    bomb = Bomb()
    g.light_bomb(p, floor, 1, bomb, 12, 12)
    bomb.fuse_ticks = 0
    g.tick_bombs(floor, 1)
    assert _gold(floor)
    assert p._wealth_tries_to_drop < 100.0 and other._wealth_tries_to_drop == 100.0

    floor.items.clear()
    _doomed(g, floor, 12, 12, mid="v2")
    unthrown = Bomb(pos=Position(x=12, y=12), fuse_ticks=0)
    unthrown.id = "b2"
    floor.items["b2"] = unthrown
    g.tick_bombs(floor, 1)
    assert not _gold(floor)


def test_a_dot_kill_credits_the_hero_who_applied_it(room, monkeypatch):
    from app.engine.game.dot_death import finish_dot_kill, tag_dot_source
    g, floor, p = room
    other = g.add_player("o", "Other", "mage")
    other.floor_id = 1
    _wealth(p, 2)
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 100.0, 5.0
    monkeypatch.setattr(random, "random", lambda: 0.6)
    victim = _doomed(g, floor, 9, 9)
    victim.add_buff("burning", duration=8.0, level=1, stack_mode="extend")
    tag_dot_source(victim, p.id, "burning")
    victim.hp, victim.is_alive = 0, False
    finish_dot_kill(g, victim, 1)
    assert _gold(floor) and p._wealth_tries_to_drop < 100.0

    floor.items.clear()
    p._wealth_tries_to_drop = 100.0
    nobody = _doomed(g, floor, 10, 10, mid="n")
    nobody.add_buff("poison", duration=8.0, level=1, stack_mode="extend")
    nobody.hp, nobody.is_alive = 0, False
    finish_dot_kill(g, nobody, 1)
    assert not _gold(floor) and p._wealth_tries_to_drop == 100.0


def test_a_bleeding_kill_credits_the_recorded_source(room, monkeypatch):
    from app.engine.game.bleeding import apply_bleeding
    from app.engine.game.dot_death import finish_dot_kill
    g, floor, p = room
    _wealth(p, 2)
    p._wealth_tries_to_drop, p._wealth_drops_to_equip = 100.0, 5.0
    monkeypatch.setattr(random, "random", lambda: 0.6)
    victim = _doomed(g, floor, 9, 9)
    apply_bleeding(victim, 5.0)
    victim.hp, victim.is_alive = 0, False
    finish_dot_kill(g, victim, 1, p.id)
    assert _gold(floor)
