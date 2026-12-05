"""Darts and tipped darts, tipping and cleaning, their stats under a Crossbow and Charged Shot,
in real-time and turn rooms.

Java references: items/weapon/missiles/darts/{Dart,TippedDart,*Dart}.java,
items/weapon/melee/Crossbow.java (dartMin/dartMax, ChargedShot), items/weapon/missiles/MissileWeapon.java
(durabilityPerUse, decrementDurability, rangedHit), items/Generator.java (MIS_T1 gives Dart no weight),
levels/rooms/special/ShopRoom.java (TippedDart.randomTipped), items/scrolls/ScrollOfTransmutation.java."""

import uuid

import pytest
from pydantic import TypeAdapter

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.catalog import make_catalog_item, TRANSMUTE_GROUPS
from app.engine.entities.items.consumables import Seed
from app.engine.entities.items.darts import (
    AdrenalineDart, BlindingDart, ChillingDart, CleansingDart, Dart, DisplacingDart, HealingDart, HolyDart,
    IncendiaryDart, ParalyticDart, PoisonDart, RotDart, ShockingDart, TIPPED_DARTS, TippedDart, tipped_dart_for,
)
from app.engine.entities.items.equip import MissileWeapon, make_named_melee_weapon
from app.engine.entities.items.union import AnyItem
from app.engine.entities.mobs import Rat
from app.engine.entities.scroll_predicates import transmute_group
from app.engine.entities.talent_enum import Talent
from app.engine.game.constants import MISSILE_MAX_DURABILITY
from app.engine.game.darts import dart_damage_range, take_lost_darts
from app.engine.game.missile_weapons import durability_per_use, item_damage_range
from app.engine.manager import GameInstance
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg

SEED_TO_DART = {
    "rotberry": RotDart, "sungrass": HealingDart, "fadeleaf": DisplacingDart, "icecap": ChillingDart,
    "firebloom": IncendiaryDart, "sorrowmoss": PoisonDart, "swiftthistle": AdrenalineDart,
    "blindweed": BlindingDart, "stormvine": ShockingDart, "earthroot": ParalyticDart,
    "mageroyal": CleansingDart, "starflower": HolyDart,
}


def _room(cls):
    g = cls("darts")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 24 for _ in range(12)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", "warrior")
    p.pos = Position(x=2, y=5)
    p.floor_id = 1
    p.attack_skill = 1000
    p.hp = p.max_hp = 200
    g.flush_events()
    return g, floor, p


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    return _room(request.param)


def _mob(g, floor, x, y=5, mid="m1", hp=500, faction=Faction.DUNGEON, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0, dr_min=0, dr_max=0,
              faction=faction, ai_state="hunting", **kw)
    mob.enemy_seen["h"] = True
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _give(p, item):
    item.id = str(uuid.uuid4())
    assert p.belongings.backpack.collect(item)
    return item


def _throw(g, p, dart, x=8, y=5):
    p.last_attack_time = 0.0
    return g.perform_ranged_attack(p.id, dart.id, x, y)


def _events(g, kind):
    return [e for e in g.flush_events() if e["type"] == kind]


def _heal_over_turns(g, ch, turns=None):
    """Runs `mob_healing` upkeep one SPD turn at a time until the buff is spent (or `turns` have passed)."""
    from types import SimpleNamespace
    from app.engine.game.constants import TICKS_PER_TURN
    from app.engine.game.mob_healing import tick_healing
    game = SimpleNamespace(sim_ticks=TICKS_PER_TURN, add_event=g.add_event)
    for _ in range(turns or 60):
        if not ch.has_buff("mob_healing"):
            break
        tick_healing(game, ch, 1)


def _floor_darts(floor):
    return [i for i in floor.items.values() if isinstance(i, Dart)]


def _wield_crossbow(p, level=0):
    bow = make_named_melee_weapon("Crossbow")
    bow.level = level
    bow.id = str(uuid.uuid4())
    p.belongings.weapon = bow
    return bow


# --- the items ----------------------------------------------------------------

def test_a_plain_dart_is_a_known_stack_of_two_that_can_be_tipped():
    dart = Dart()
    assert dart.quantity == 2 and dart.is_identified() and dart.level_known
    assert dart.actions(None) == ["THROW", "DROP", "TIP"]
    assert dart.default_action() == "THROW"
    assert (dart.dmg_min(0), dart.dmg_max(0), dart.tier) == (1, 2, 1)
    assert not dart.tipped and not dart.allied_effect


@pytest.mark.parametrize("seed, cls", SEED_TO_DART.items())
def test_each_seed_tips_a_dart_of_its_own_kind(seed, cls):
    dart = tipped_dart_for(seed, 3)
    assert type(dart) is cls and dart.quantity == 3 and dart.tipped and dart.tier == 2
    assert dart.actions(None) == ["THROW", "DROP", "CLEAN"]
    assert (dart.dmg_min(0), dart.dmg_max(0)) == (1, 2)
    assert TIPPED_DARTS[seed] is cls and len(TIPPED_DARTS) == 12


def test_the_four_darts_that_help_allies_deal_them_no_damage():
    helpers = {cls for cls in SEED_TO_DART.values() if cls.allied_effect}
    assert helpers == {AdrenalineDart, HealingDart, CleansingDart, HolyDart}


@pytest.mark.parametrize("cls", [Dart, *SEED_TO_DART.values()])
def test_every_dart_round_trips_through_the_item_union_and_the_catalog(cls):
    item = cls(id="d1", quantity=4)
    back = TypeAdapter(AnyItem).validate_python(item.model_dump())
    assert type(back) is cls and back.quantity == 4
    assert type(make_catalog_item(item.kind)) is cls


def test_a_tipped_dart_is_worth_seven_and_a_half_a_dart_and_a_dart_half_a_missile():
    assert tipped_dart_for("sungrass", 2).value() == 15
    assert Dart(quantity=2).value() == round(MissileWeapon(tier=1, quantity=2).value() / 2)


def test_darts_never_wear_out_and_tipped_darts_last_one_use_or_a_rot_darts_five(room):
    g, floor, p = room
    assert durability_per_use(Dart(), p) == 0.0
    assert durability_per_use(tipped_dart_for("sungrass"), p) == pytest.approx(100.001)
    assert durability_per_use(tipped_dart_for("rotberry"), p) == pytest.approx(20.0)


def test_durable_tips_stretch_a_tipped_dart_and_leave_a_rot_dart_alone(room):
    g, floor, p = room
    p.talent_info.talents[Talent.DURABLE_TIPS] = 3
    assert 100 / durability_per_use(tipped_dart_for("sorrowmoss"), p) == pytest.approx(4, abs=0.01)
    assert durability_per_use(tipped_dart_for("rotberry"), p) == pytest.approx(20.0)


def test_a_lotus_in_range_stretches_a_tipped_dart(room):
    g, floor, p = room
    lotus = _mob(g, floor, x=3, mid="lotus", faction=Faction.PLAYER)
    lotus.mob_type = "lotus"
    lotus._wand_level = 5
    dart = tipped_dart_for("sungrass")
    plain = durability_per_use(dart, p)
    near = durability_per_use(dart, p, g, (8, 5))
    assert plain == pytest.approx(100.001)
    assert 100 / near == pytest.approx(3, abs=0.01)


# --- stats under a Crossbow ---------------------------------------------------

def test_a_dart_with_no_crossbow_deals_one_to_two(room):
    g, floor, p = room
    assert dart_damage_range(p, Dart()) == (1, 2)
    assert item_damage_range(p, Dart()) == (1, 2)


@pytest.mark.parametrize("level", [0, 2, 5])
def test_a_wielded_crossbow_gives_its_darts_their_stats(room, level):
    g, floor, p = room
    _wield_crossbow(p, level)
    assert dart_damage_range(p, Dart()) == (4 + level, 12 + 3 * level)
    assert dart_damage_range(p, tipped_dart_for("sorrowmoss")) == (4 + level, 12 + 3 * level)


def test_a_crossbow_in_the_second_slot_counts_too(room):
    g, floor, p = room
    bow = _wield_crossbow(p, 1)
    p.belongings.weapon, p.belongings.secondary_weapon = make_named_melee_weapon("Sword"), bow
    assert dart_damage_range(p, Dart()) == (5, 15)


def test_charged_shot_adds_to_plain_darts_only(room):
    g, floor, p = room
    _wield_crossbow(p, 2)
    p.add_buff("charged_shot", duration=999.0)
    assert dart_damage_range(p, Dart()) == (4 + 2 + 4 + 2, 12 + 6 + 4 + 2)
    assert dart_damage_range(p, tipped_dart_for("sorrowmoss")) == (6, 18)


def test_a_degraded_crossbow_gives_its_darts_the_degraded_level(room):
    g, floor, p = room
    _wield_crossbow(p, 6)
    p.add_buff("degrade", duration=30.0, level=1)
    assert dart_damage_range(p, Dart()) == (4 + 4, 12 + 3 * 4)


# --- throwing -----------------------------------------------------------------

def test_a_thrown_dart_hits_for_its_damage_and_the_rest_of_the_stack_stays(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    stack = _give(p, Dart(quantity=5))
    assert _throw(g, p, stack) is not None
    assert 1 <= 500 - mob.hp <= 3
    assert stack.quantity == 4
    assert mob.pin_cushion and mob.pin_cushion[0].quantity == 1


def test_a_dart_that_hits_sticks_in_a_living_enemy_and_a_miss_lands_whole(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    mob.defense_skill = 10 ** 9
    stack = _give(p, Dart(quantity=2))
    _throw(g, p, stack)
    assert mob.hp == 500 and not mob.pin_cushion
    landed = _floor_darts(floor)
    assert len(landed) == 1 and landed[0].quantity == 1 and landed[0].durability == MISSILE_MAX_DURABILITY


def test_a_dart_thrown_at_empty_ground_lands_there(room):
    g, floor, p = room
    stack = _give(p, Dart(quantity=2))
    _throw(g, p, stack, x=9)
    landed = _floor_darts(floor)
    assert len(landed) == 1 and (landed[0].pos.x, landed[0].pos.y) == (9, 5)


def test_a_crossbow_dart_hits_for_the_crossbows_damage(room):
    g, floor, p = room
    _wield_crossbow(p, 0)
    mob = _mob(g, floor, x=8)
    _throw(g, p, _give(p, Dart(quantity=2)))
    assert 4 <= 500 - mob.hp <= 13


def test_a_crossbows_enchantment_procs_on_its_darts(room, monkeypatch):
    g, floor, p = room
    bow = _wield_crossbow(p, 0)
    bow.enchantment = "vampiric"
    mob = _mob(g, floor, x=8)
    seen = []
    import app.engine.systems.combat as combat
    real = combat.proc_weapon_enchantment
    monkeypatch.setattr(combat, "proc_weapon_enchantment",
                        lambda weapon, *a, **k: (seen.append(weapon), real(weapon, *a, **k))[1])
    _throw(g, p, _give(p, Dart(quantity=2)))
    assert seen == [bow]


def test_charged_shot_cannot_miss_and_ends_on_the_first_hit(room):
    g, floor, p = room
    _wield_crossbow(p, 0)
    mob = _mob(g, floor, x=8)
    mob.defense_skill = 100000
    p.add_buff("charged_shot", duration=999.0)
    _throw(g, p, _give(p, Dart(quantity=2)))
    assert mob.hp < 500
    assert not p.has_buff("charged_shot")


def test_charged_shot_kept_when_the_dart_lands_on_nothing(room):
    g, floor, p = room
    _wield_crossbow(p, 0)
    p.add_buff("charged_shot", duration=999.0)
    _throw(g, p, _give(p, Dart(quantity=2)), x=9)
    assert p.has_buff("charged_shot")


def test_charged_shot_without_a_crossbow_does_not_make_a_dart_sure(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    mob.defense_skill = 100000
    p.add_buff("charged_shot", duration=999.0)
    _throw(g, p, _give(p, Dart(quantity=2)))
    assert mob.hp == 500


def test_a_charged_shot_kill_counts_as_an_ability_kill(room, monkeypatch):
    g, floor, p = room
    _wield_crossbow(p, 0)
    mob = _mob(g, floor, x=8, hp=3)
    p.add_buff("charged_shot", duration=999.0)
    kills = []
    real = type(p.talents).fire
    monkeypatch.setattr(type(p.talents), "fire", lambda self, hook, *a, **k: (kills.append(hook), real(self, hook, *a, **k))[1])
    _throw(g, p, _give(p, Dart(quantity=2)))
    assert not mob.is_alive and "on_ability_kill" in kills


# --- what each tip does -------------------------------------------------------

def test_a_tipped_dart_is_spent_and_a_plain_dart_takes_its_place(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    stack = _give(p, tipped_dart_for("earthroot", 2))
    _throw(g, p, stack)
    assert stack.quantity == 1
    assert [type(d) for d in mob.pin_cushion] == [Dart]
    assert mob.has_buff("paralysis")


def test_a_rot_dart_breaks_only_on_its_fifth_hit(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    stack = _give(p, tipped_dart_for("rotberry", 6))
    for _ in range(4):
        _throw(g, p, stack)
    assert stack.quantity == 2 and stack.durability == pytest.approx(20.0)
    assert not any(type(d) is Dart for d in mob.pin_cushion)
    _throw(g, p, stack)
    assert stack.quantity == 1 and stack.durability == MISSILE_MAX_DURABILITY
    assert any(type(d) is Dart for d in mob.pin_cushion)


def test_rot_darts_corrode_enemies_and_ease_up_on_bosses(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    boss = _mob(g, floor, x=8, y=8, mid="boss")
    boss.properties = ["BOSS"]
    stack = _give(p, tipped_dart_for("rotberry", 4))
    _throw(g, p, stack, x=8)
    _throw(g, p, stack, x=8, y=8)
    assert mob.get_buff("corrosion").remaining == pytest.approx(10.0, abs=0.5)
    assert boss.get_buff("corrosion").remaining == pytest.approx(5.0, abs=0.5)


def test_incendiary_darts_set_the_target_alight(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    _throw(g, p, _give(p, tipped_dart_for("firebloom", 2)))
    assert mob.has_buff("burning")


def test_an_incendiary_dart_on_flammable_ground_lights_it_and_wears(room):
    g, floor, p = room
    floor.grid[5][9] = TileType.FLOOR_GRASS
    floor.rebuild_flags()
    stack = _give(p, tipped_dart_for("firebloom", 2))
    _throw(g, p, stack, x=9)
    assert any(b["type"] == "fire" and (9, 5) in b["cells"] for b in floor.blob_areas.values())
    assert [type(d) for d in _floor_darts(floor)] == [Dart]


def test_an_incendiary_dart_on_bare_floor_just_lands(room):
    g, floor, p = room
    _throw(g, p, _give(p, tipped_dart_for("firebloom", 2)), x=9)
    assert not floor.blob_areas
    assert [type(d) for d in _floor_darts(floor)] == [IncendiaryDart]


def test_adrenaline_darts_cripple_enemies_and_hurt_them(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    _throw(g, p, _give(p, tipped_dart_for("swiftthistle", 2)))
    assert mob.has_buff("cripple") and not mob.has_buff("adrenaline")
    assert mob.hp < 500


def test_adrenaline_darts_rush_allies_without_hurting_them(room):
    g, floor, p = room
    ally = _mob(g, floor, x=8, faction=Faction.PLAYER)
    _throw(g, p, _give(p, tipped_dart_for("swiftthistle", 2)))
    assert ally.has_buff("adrenaline") and not ally.has_buff("cripple")
    assert ally.hp == 500


def test_healing_darts_heal_allies_and_cure_them(room):
    g, floor, p = room
    ally = _mob(g, floor, x=8, faction=Faction.PLAYER, hp=100)
    ally.hp = 10
    ally.add_buff("poison", duration=10.0, level=1)
    _throw(g, p, _give(p, tipped_dart_for("sungrass", 2)))
    assert ally.hp == 10 and not ally.has_buff("poison") and ally.has_buff("mob_healing")
    _heal_over_turns(g, ally)
    assert ally.hp == 90


def test_healing_darts_heal_a_player_ally_over_time_without_hurting_them(room):
    g, floor, p = room
    other = g.add_player("o", "Other", "mage")
    other.pos = Position(x=8, y=5)
    other.floor_id = 1
    other.hp, other.max_hp = 10, 100
    _throw(g, p, _give(p, tipped_dart_for("sungrass", 2)))
    assert other.hp == 10 and other.heal_left == pytest.approx(80.0)


def _other_player(g, x=8, y=5):
    other = g.add_player("o", "Other", "mage")
    other.pos = Position(x=x, y=y)
    other.floor_id = 1
    other.hp, other.max_hp = 50, 100
    return other


def test_adrenaline_darts_rush_another_player_without_hurting_them(room):
    g, floor, p = room
    other = _other_player(g)
    _throw(g, p, _give(p, tipped_dart_for("swiftthistle", 2)))
    assert other.has_buff("adrenaline") and not other.has_buff("cripple") and other.hp == 50


def test_cleansing_darts_cleanse_another_player_without_hurting_them(room):
    g, floor, p = room
    other = _other_player(g)
    other.add_buff("poison", duration=10.0, level=1)
    _throw(g, p, _give(p, tipped_dart_for("mageroyal", 2)))
    assert not other.has_buff("poison") and other.has_buff("cleanse") and other.hp == 50


def test_holy_darts_bless_another_player_without_hurting_them(room):
    g, floor, p = room
    other = _other_player(g)
    _throw(g, p, _give(p, tipped_dart_for("starflower", 2)))
    assert other.has_buff("bless") and other.hp == 50


def test_a_beneficial_dart_at_an_allied_mob_does_no_damage_and_spends_a_use(room):
    g, floor, p = room
    ally = _mob(g, floor, x=8, faction=Faction.PLAYER)
    stack = _give(p, tipped_dart_for("starflower", 2))
    _throw(g, p, stack)
    assert ally.has_buff("bless") and ally.hp == 500


def test_a_harmful_dart_never_lands_on_another_player(room):
    g, floor, p = room
    other = _other_player(g)
    _throw(g, p, _give(p, tipped_dart_for("firebloom", 2)))
    assert not other.has_buff("burning") and other.hp == 50


def test_healing_darts_also_heal_the_enemy_they_hit(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8, hp=100)
    mob.hp = 50
    _throw(g, p, _give(p, tipped_dart_for("sungrass", 2)))
    hit_hp = mob.hp
    assert mob.has_buff("mob_healing")
    _heal_over_turns(g, mob)
    assert mob.hp == min(100, hit_hp + 80)


def test_chilling_darts_chill_for_six_turns_or_ten_in_water(room):
    g, floor, p = room
    dry = _mob(g, floor, x=8)
    wet = _mob(g, floor, x=8, y=8, mid="wet")
    floor.grid[8][8] = TileType.FLOOR_WATER
    floor.rebuild_flags()
    stack = _give(p, tipped_dart_for("icecap", 4))
    _throw(g, p, stack, x=8)
    _throw(g, p, stack, x=8, y=8)
    assert dry.get_buff("chill").remaining == pytest.approx(6.0, abs=0.5)
    assert wet.get_buff("chill").remaining == pytest.approx(10.0, abs=0.5)


def test_shocking_darts_add_a_shock_to_the_hit(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    _throw(g, p, _give(p, tipped_dart_for("stormvine", 2)))
    assert 5 + 1 <= 500 - mob.hp <= 10 + 2


def test_poison_darts_poison_for_three_plus_half_the_depth(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    _throw(g, p, _give(p, tipped_dart_for("sorrowmoss", 2)))
    assert mob.get_buff("poison").remaining == pytest.approx(3.0, abs=0.5)


def test_paralytic_darts_paralyse_for_five_turns(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    _throw(g, p, _give(p, tipped_dart_for("earthroot", 2)))
    assert mob.get_buff("paralysis").remaining == pytest.approx(5.0, abs=0.5)


def test_blinding_darts_blind_for_ten_turns(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    _throw(g, p, _give(p, tipped_dart_for("blindweed", 2)))
    assert mob.get_buff("blindness").remaining == pytest.approx(10.0, abs=0.5)


def test_cleansing_darts_strip_an_enemys_positive_buffs_and_make_it_forget_you(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    mob.add_buff("adrenaline", duration=10.0, level=1)
    mob.add_buff("poison", duration=10.0, level=1)
    _throw(g, p, _give(p, tipped_dart_for("mageroyal", 2)))
    assert not mob.has_buff("adrenaline") and mob.has_buff("poison")
    assert mob.ai_state == "wandering"


def test_cleansing_darts_shield_an_ally_from_bad_effects_without_hurting_it(room):
    g, floor, p = room
    ally = _mob(g, floor, x=8, faction=Faction.PLAYER)
    ally.add_buff("poison", duration=10.0, level=1)
    _throw(g, p, _give(p, tipped_dart_for("mageroyal", 2)))
    assert not ally.has_buff("poison") and ally.has_buff("cleanse")
    assert ally.hp == 500


def test_holy_darts_bless_an_enemy_and_burn_the_undead(room):
    g, floor, p = room
    mob = _mob(g, floor, x=8)
    undead = _mob(g, floor, x=8, y=8, mid="u")
    undead.properties = ["UNDEAD"]
    stack = _give(p, tipped_dart_for("starflower", 4))
    _throw(g, p, stack, x=8)
    _throw(g, p, stack, x=8, y=8)
    assert mob.has_buff("bless")
    assert not undead.has_buff("bless")
    assert 10 <= 500 - undead.hp <= 22


def test_holy_darts_bless_an_ally_twice_over_and_do_not_hurt_it(room):
    g, floor, p = room
    ally = _mob(g, floor, x=8, faction=Faction.PLAYER)
    _throw(g, p, _give(p, tipped_dart_for("starflower", 2)))
    assert ally.get_buff("bless").remaining == pytest.approx(60.0, abs=0.5)
    assert ally.hp == 500


def test_displacing_darts_send_the_target_eight_to_ten_steps_from_the_hero(room):
    g, floor, p = room
    mob = _mob(g, floor, x=5)
    _throw(g, p, _give(p, tipped_dart_for("fadeleaf", 2)), x=5)
    assert 8 <= max(abs(mob.pos.x - p.pos.x), abs(mob.pos.y - p.pos.y)) <= 10
    assert _events(g, "TELEPORT")


def test_displacing_darts_cannot_move_an_immovable_target(room):
    g, floor, p = room
    mob = _mob(g, floor, x=5)
    mob.properties = ["IMMOVABLE"]
    _throw(g, p, _give(p, tipped_dart_for("fadeleaf", 2)), x=5)
    assert (mob.pos.x, mob.pos.y) == (5, 5)


# --- Charged Shot with a tipped dart ------------------------------------------

def test_a_charged_tipped_dart_spreads_its_tip_to_every_enemy_nearby(room):
    g, floor, p = room
    _wield_crossbow(p, 0)
    target = _mob(g, floor, x=8)
    near = _mob(g, floor, x=10, mid="near")
    far = _mob(g, floor, x=14, mid="far")
    p.add_buff("charged_shot", duration=999.0)
    _throw(g, p, _give(p, tipped_dart_for("earthroot", 2)))
    assert target.has_buff("paralysis") and near.has_buff("paralysis")
    assert not far.has_buff("paralysis")


def test_a_charged_shot_tip_leaves_the_hero_and_allies_alone_when_it_would_hurt(room):
    g, floor, p = room
    _wield_crossbow(p, 0)
    target = _mob(g, floor, x=4)
    ally = _mob(g, floor, x=5, mid="ally", faction=Faction.PLAYER)
    p.add_buff("charged_shot", duration=999.0)
    _throw(g, p, _give(p, tipped_dart_for("firebloom", 2)), x=4)
    assert target.has_buff("burning")
    assert not ally.has_buff("burning") and not p.has_buff("burning")


def test_a_charged_healing_dart_heals_the_target_and_allies_nearby_but_not_other_enemies_or_the_hero(room):
    g, floor, p = room
    _wield_crossbow(p, 0)
    target = _mob(g, floor, x=4, hp=100)
    target.hp = 40
    other = _mob(g, floor, x=5, y=6, mid="other", hp=100)
    other.hp = 40
    ally = _mob(g, floor, x=5, y=4, mid="ally", faction=Faction.PLAYER, hp=100)
    ally.hp = 40
    p.hp = 20
    p.add_buff("charged_shot", duration=999.0)
    _throw(g, p, _give(p, tipped_dart_for("sungrass", 2)), x=4)
    assert target.has_buff("mob_healing") and ally.has_buff("mob_healing")
    assert not other.has_buff("mob_healing")
    _heal_over_turns(g, target)
    _heal_over_turns(g, ally)
    assert target.hp > 40
    assert ally.hp > 40
    assert other.hp == 40
    assert p.hp == 20


def test_a_charged_tipped_dart_lasts_longer(room):
    g, floor, p = room
    bow = _wield_crossbow(p, 2)
    dart = tipped_dart_for("sorrowmoss")
    assert 100 / durability_per_use(dart, p) == pytest.approx(1.0, abs=0.01)
    p.add_buff("charged_shot", duration=999.0)
    assert 100 / durability_per_use(dart, p) == pytest.approx(1 + 3 + 2, abs=0.01)


# --- tipping and cleaning -----------------------------------------------------

def _seed(p, plant_type, quantity):
    return _give(p, Seed(plant_type=plant_type, quantity=quantity))


def test_tipping_options_reflect_the_stack_and_the_seeds(room):
    g, floor, p = room
    darts = _give(p, Dart(quantity=7))
    seeds = _seed(p, "sungrass", 2)
    g.select_dart_seed(p.id, darts.id, seeds.id)
    (event,) = _events(g, "DART_OPTIONS")
    data = event["data"]
    assert data["mode"] == "tip" and data["max_to_tip"] == 4 and data["max_seeds"] == 2
    assert data["can_tip_all"] and data["single_darts"] == 2 and data["result_name"] == "Healing Dart"


@pytest.mark.parametrize("darts, seeds, can_all, single", [(1, 5, False, 1), (2, 5, False, 2), (3, 1, False, 2), (3, 2, True, 2)])
def test_the_tip_all_option_only_exists_when_more_than_two_darts_can_be_tipped(room, darts, seeds, can_all, single):
    g, floor, p = room
    d = _give(p, Dart(quantity=darts))
    s = _seed(p, "sungrass", seeds)
    g.select_dart_seed(p.id, d.id, s.id)
    data = _events(g, "DART_OPTIONS")[0]["data"]
    assert data["can_tip_all"] is can_all and data["single_darts"] == single


def test_tipping_one_seed_tips_two_darts(room):
    g, floor, p = room
    darts = _give(p, Dart(quantity=5))
    seed = _seed(p, "icecap", 3)
    assert g.tip_darts(p.id, darts.id, seed.id, False)
    assert darts.quantity == 3 and seed.quantity == 2
    tipped = [i for i in p.belongings.all_items() if isinstance(i, ChillingDart)]
    assert len(tipped) == 1 and tipped[0].quantity == 2


def test_tipping_a_single_dart_uses_a_seed_on_it(room):
    g, floor, p = room
    dart = _give(p, Dart(quantity=1))
    seed = _seed(p, "icecap", 1)
    assert g.tip_darts(p.id, dart.id, seed.id, False)
    assert p.belongings.get_item(dart.id) is None and p.belongings.get_item(seed.id) is None
    (tipped,) = [i for i in p.belongings.all_items() if isinstance(i, ChillingDart)]
    assert tipped.quantity == 1


def test_tipping_all_uses_seeds_for_every_dart_it_can(room):
    g, floor, p = room
    darts = _give(p, Dart(quantity=7))
    seed = _seed(p, "firebloom", 2)
    assert g.tip_darts(p.id, darts.id, seed.id, True)
    assert darts.quantity == 3
    assert p.belongings.get_item(seed.id) is None
    (tipped,) = [i for i in p.belongings.all_items() if isinstance(i, IncendiaryDart)]
    assert tipped.quantity == 4


def test_tipping_all_with_seeds_to_spare_keeps_the_rest(room):
    g, floor, p = room
    darts = _give(p, Dart(quantity=3))
    seed = _seed(p, "firebloom", 9)
    assert g.tip_darts(p.id, darts.id, seed.id, True)
    assert p.belongings.get_item(darts.id) is None
    assert seed.quantity == 7
    (tipped,) = [i for i in p.belongings.all_items() if isinstance(i, IncendiaryDart)]
    assert tipped.quantity == 3


def test_tipping_is_refused_for_the_wrong_items(room):
    g, floor, p = room
    darts = _give(p, Dart(quantity=2))
    seed = _seed(p, "sungrass", 1)
    tipped = _give(p, tipped_dart_for("icecap", 2))
    knife_stack = _give(p, make_named_melee_weapon("Dagger"))
    assert not g.tip_darts(p.id, tipped.id, seed.id, False)
    assert not g.tip_darts(p.id, darts.id, knife_stack.id, False)
    assert not g.tip_darts(p.id, darts.id, seed.id, True)
    assert darts.quantity == 2 and seed.quantity == 1


def test_a_rotberry_seed_tips_a_rot_dart(room):
    g, floor, p = room
    from app.engine.entities.wands.wandmaker_quest_items import RotberrySeed
    darts = _give(p, Dart(quantity=2))
    seed = _give(p, RotberrySeed())
    assert g.tip_darts(p.id, darts.id, seed.id, False)
    assert any(isinstance(i, RotDart) for i in p.belongings.all_items())


def test_the_tip_action_offers_only_seeds_that_tip_a_dart(room):
    g, floor, p = room
    darts = _give(p, Dart(quantity=2))
    good = _seed(p, "sungrass", 1)
    g.execute_item_action(p.id, darts.id, "TIP")
    (event,) = _events(g, "STONE_SELECT_TARGET")
    assert event["data"]["stone_kind"] == "dart" and event["data"]["candidates"] == [good.id]


def test_the_tip_action_without_seeds_says_so(room):
    g, floor, p = room
    darts = _give(p, Dart(quantity=2))
    g.execute_item_action(p.id, darts.id, "TIP")
    assert not _events(g, "STONE_SELECT_TARGET")


def test_cleaning_all_turns_every_tipped_dart_back_into_a_plain_dart(room):
    g, floor, p = room
    tipped = _give(p, tipped_dart_for("icecap", 4))
    g.execute_item_action(p.id, tipped.id, "CLEAN")
    (event,) = _events(g, "DART_OPTIONS")
    assert event["data"]["mode"] == "clean" and event["data"]["dart_quantity"] == 4
    assert g.clean_darts(p.id, tipped.id, True)
    assert p.belongings.get_item(tipped.id) is None
    (plain,) = [i for i in p.belongings.all_items() if type(i) is Dart]
    assert plain.quantity == 4


def test_cleaning_one_restores_the_rest_of_the_stack_to_full_durability(room):
    g, floor, p = room
    tipped = _give(p, tipped_dart_for("icecap", 3))
    tipped.durability = 30.0
    assert g.clean_darts(p.id, tipped.id, False)
    assert tipped.quantity == 2 and tipped.durability == MISSILE_MAX_DURABILITY
    (plain,) = [i for i in p.belongings.all_items() if type(i) is Dart]
    assert plain.quantity == 1


def test_a_turn_room_charges_a_turn_for_tipping_and_cleaning_but_not_for_choosing_the_seed():
    g, floor, p = _room(TurnBasedGameInstance)
    darts = _give(p, Dart(quantity=2))
    seed = _seed(p, "icecap", 1)
    pick = build_turn_action(g, p, msg.SelectDartSeed(type="SELECT_DART_SEED", dart_id=darts.id, seed_id=seed.id))
    tip = build_turn_action(g, p, msg.TipDarts(type="TIP_DARTS", dart_id=darts.id, seed_id=seed.id, all=False))
    clean = build_turn_action(g, p, msg.CleanDarts(type="CLEAN_DARTS", dart_id=darts.id, all=True))
    assert pick is None or pick.cost == 0
    assert tip.cost == 1.0 and clean.cost == 1.0
    assert tip.execute(g, p) == 1.0
    assert any(isinstance(i, ChillingDart) for i in p.belongings.all_items())


def test_the_tip_and_clean_item_actions_are_free_in_a_turn_room():
    g, floor, p = _room(TurnBasedGameInstance)
    darts = _give(p, Dart(quantity=2))
    tipped = _give(p, tipped_dart_for("icecap", 2))
    for item, action in ((darts, "TIP"), (tipped, "CLEAN")):
        built = build_turn_action(g, p, msg.ExecuteItemAction(type="EXECUTE_ITEM_ACTION", item_id=item.id, action=action))
        assert built is None or built.cost == 0


# --- merging, loot, transmutation ---------------------------------------------

def test_tips_a_merge_wears_out_come_back_as_plain_darts(room):
    g, floor, p = room
    stack = _give(p, tipped_dart_for("icecap", 3))
    stack.durability = 30.0
    extra = tipped_dart_for("icecap", 1)
    extra.id = str(uuid.uuid4())
    extra.durability = 40.0
    floor.items[extra.id] = extra
    extra.pos = Position(x=p.pos.x, y=p.pos.y)
    assert extra.do_pickup(g, p, floor, extra.id)
    assert stack.quantity == 3
    plains = [i for i in p.belongings.all_items() if type(i) is Dart]
    assert sum(i.quantity for i in plains) == 1 and take_lost_darts() == 0


def test_a_darts_transmutation_group(room):
    g, floor, p = room
    assert transmute_group(Dart()) is None
    assert transmute_group(tipped_dart_for("icecap")) == "tipped_dart"
    assert sorted(TRANSMUTE_GROUPS["tipped_dart"]) == sorted(cls().kind for cls in SEED_TO_DART.values())


def test_darts_are_never_generated_as_loot():
    from app.engine.dungeon.spd_levelgen.generator import _CAT_TABLE
    assert all(row[0] != "DART" for row in _CAT_TABLE)
