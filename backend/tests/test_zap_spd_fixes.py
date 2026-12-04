"""A wand zap is not an attack (Wand.onZap -> Char.damage), Transfusion and Frost
follow their onZap, an empty known wand offers no ZAP, Warlock/Shaman bolts use
NormalIntRange, refused abilities cost no turn, and the armor ability cost is
served to the client."""


import pytest

from app.engine.entities.base import Position
from app.engine.entities.buffs import add_buff
from app.engine.entities.mobs import Rat
from app.engine.entities.talent_enum import Talent
from app.engine.entities.wands import (
    WandOfFrost, WandOfMagicMissile, WandOfTransfusion,
)
from app.engine.entities.base import Action
from app.engine.manager import GameInstance
from app.engine.turn.actions import build_turn_action
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg

from test_spd_wand_fixes import ROOMS, _arena, _give, _mob, _zap


def _arena_turn():
    g, floor, hero = _arena(TurnBasedGameInstance)
    g.update_tick()
    return g, floor, hero


def _fixed_damage(monkeypatch, cls, value):
    monkeypatch.setattr(cls, "damage_roll_buffed", lambda self, lvl_bonus=0: value)


@pytest.mark.parametrize("cls", ROOMS)
def test_zap_has_no_surprise_crit_or_attack_procs(cls, monkeypatch):
    g, floor, hero = _arena(cls)
    mob = _mob(floor)
    mob.ai_state = "sleeping"
    hero.invisible = 10
    hero.crit_damage_bonus = 1.0
    hero.talent_info.talents[Talent.POINT_BLANK] = 3
    hero.talent_info.talents[Talent.SUCKER_PUNCH] = 3
    seen = []
    monkeypatch.setattr(type(mob), "defense_proc", lambda self, *a, **k: seen.append("defense") or a[0], raising=False)
    monkeypatch.setattr(g, "run_attack_proc", lambda *a, **k: seen.append("attack"))
    _fixed_damage(monkeypatch, WandOfMagicMissile, 8)
    _zap(g, hero, _give(hero, WandOfMagicMissile(id="w1")))
    assert mob.hp == 992
    assert seen == []
    assert not mob.has_buff("sucker_punch_tracker")
    assert not hero.has_buff("followup_strike_tracker")


@pytest.mark.parametrize("cls", ROOMS)
def test_zap_does_not_trigger_enemy_armor_glyph(cls, monkeypatch):
    from app.engine.entities.armors import armor_glyphs
    g, floor, hero = _arena(cls)
    _mob(floor)
    called = []
    monkeypatch.setattr(armor_glyphs, "apply_glyph_proc", lambda *a, **k: called.append(1) or a[4])
    _fixed_damage(monkeypatch, WandOfMagicMissile, 8)
    _zap(g, hero, _give(hero, WandOfMagicMissile(id="w1")))
    assert called == []


def _transfusion(cls, monkeypatch, props=None, faction=None):
    g, floor, hero = _arena(cls)
    mob = g._spawn_mob_at(Rat, 5, 5)
    mob.pos = Position(x=5, y=5)
    mob.floor_id = 1
    mob.hp = mob.max_hp = 100
    mob.ai_state = "hunting"
    floor.mobs[mob.id] = mob
    if props:
        mob.properties = list(props)
    if faction:
        mob.faction = faction
    _fixed_damage(monkeypatch, WandOfTransfusion, 7)
    wand = _give(hero, WandOfTransfusion(id="w1"))
    return g, floor, hero, mob, wand


@pytest.mark.parametrize("cls", ROOMS)
def test_transfusion_charms_living_enemy_without_damage(cls, monkeypatch):
    g, floor, hero, mob, wand = _transfusion(cls, monkeypatch)
    hp = hero.hp
    _zap(g, hero, wand)
    assert mob.hp == 100
    assert mob.has_buff("charm")
    assert hero.hp == hp
    assert hero.get_shield("transfusion_shield").amount == 5 + wand.level


@pytest.mark.parametrize("cls", ROOMS)
def test_transfusion_damages_undead_once(cls, monkeypatch):
    g, floor, hero, mob, wand = _transfusion(cls, monkeypatch, props=["UNDEAD"])
    _zap(g, hero, wand)
    assert mob.hp == 93
    assert not mob.has_buff("charm")
    assert hero.get_shield("transfusion_shield") is not None


@pytest.mark.parametrize("cls", ROOMS)
def test_transfusion_heals_charmed_enemy_and_hurts_hero(cls, monkeypatch):
    g, floor, hero, mob, wand = _transfusion(cls, monkeypatch)
    mob.hp = 50
    add_buff(mob.buffs, "charm", duration=5.0, level=1, source_id=hero.id)
    hero.hp = hero.max_hp = 100
    _zap(g, hero, wand)
    self_dmg = 5
    assert hero.hp == 100 - self_dmg
    assert mob.hp == 50 + self_dmg + 3 * wand.buffed_lvl()
    assert hero.get_shield("transfusion_shield") is None


@pytest.mark.parametrize("cls", ROOMS)
def test_transfusion_overheal_becomes_barrier(cls, monkeypatch):
    g, floor, hero, mob, wand = _transfusion(cls, monkeypatch)
    mob.hp = 98
    add_buff(mob.buffs, "charm", duration=5.0, level=1, source_id=hero.id)
    hero.hp = hero.max_hp = 100
    _zap(g, hero, wand)
    assert mob.hp == 100
    assert mob.get_shield("barrier").amount == 98 + 5 + 0 - 100


@pytest.mark.parametrize("cls", ROOMS)
@pytest.mark.parametrize("chill,expected", [(0, 10), (5, 7), (10, 5), (20, 5)])
def test_frost_damage_drops_with_chill(cls, chill, expected, monkeypatch):
    g, floor, hero = _arena(cls)
    mob = _mob(floor)
    if chill:
        add_buff(mob.buffs, "chill", duration=float(chill), level=1)
    _fixed_damage(monkeypatch, WandOfFrost, 10)
    _zap(g, hero, _give(hero, WandOfFrost(id="w1")))
    assert 1000 - mob.hp == expected


def test_wand_hides_zap_only_when_known_empty():
    wand = WandOfMagicMissile(id="w1")
    wand.charges = 0
    wand.cur_charge_known = False
    assert Action.ZAP in wand.actions()
    wand.cur_charge_known = True
    assert Action.ZAP not in wand.actions()
    wand.charges = 1
    assert Action.ZAP in wand.actions()


def test_zap_with_empty_wand_is_rejected_for_free_in_turn_room():
    g, floor, hero = _arena_turn()
    _mob(floor)
    wand = _give(hero, WandOfMagicMissile(id="w1"))
    wand.charges = 0
    wand.cur_charge_known = True
    assert _zap(g, hero, wand) is None
    assert wand.charges == 0
    action = build_turn_action(g, hero, msg.RangedAttack(type="RANGED_ATTACK", item_id="w1", target_x=5, target_y=5))
    assert action.execute(g, hero) == action.cost
    assert g._player_actors[hero.id].spent == 0.0


def test_zap_with_charges_still_costs_time_in_turn_room():
    g, floor, hero = _arena_turn()
    _mob(floor)
    _give(hero, WandOfMagicMissile(id="w1"))
    action = build_turn_action(g, hero, msg.RangedAttack(type="RANGED_ATTACK", item_id="w1", target_x=5, target_y=5))
    hero.last_attack_time = 0.0
    action.execute(g, hero)
    assert g._player_actors[hero.id].spent is None


@pytest.mark.parametrize("module,name,lo,hi", [
    ("ai_shaman", "_shaman_zap", 6, 15),
    ("ai_warlock", "_warlock_zap", 12, 18),
])
def test_mob_bolt_damage_is_normal_int_range(module, name, lo, hi, monkeypatch):
    import importlib
    from app.engine.entities.mobs import RedShaman, Warlock
    mod = importlib.import_module(f"app.engine.game.{module}")
    g, floor, hero = _arena(GameInstance)
    hero.hp = hero.max_hp = 500
    mob = (RedShaman if module == "ai_shaman" else Warlock)(id="m1", pos=Position(x=5, y=5))
    floor.mobs[mob.id] = mob
    monkeypatch.setattr(mod, "ranged_accuracy_roll", lambda *a, **k: True)
    calls = []
    monkeypatch.setattr(mod, "normal_int_range", lambda a, b: calls.append((a, b)) or a)
    getattr(mod, name)(g, mob, hero, floor, 1)
    assert calls == [(lo, hi)]
    assert hero.hp == 500 - lo


def test_mob_bolt_damage_is_bell_shaped(monkeypatch):
    from app.engine.entities.base import normal_int_range
    rolls = [normal_int_range(6, 15) for _ in range(4000)]
    assert min(rolls) >= 6 and max(rolls) <= 15
    assert rolls.count(10) + rolls.count(11) > 2 * (rolls.count(6) + rolls.count(15))


def _refused_message(name):
    return {
        "armor": msg.UseArmorAbility(type="USE_ARMOR_ABILITY", ability="heroic_leap", target_x=6, target_y=5),
        "weapon": msg.UseWeaponAbility(type="USE_WEAPON_ABILITY", target_x=6, target_y=5),
        "combo": msg.UseComboMove(type="USE_COMBO_MOVE", move="clobber", target_x=6, target_y=5),
        "monk": msg.UseMonkAbility(type="USE_MONK_ABILITY", ability="flurry", target_x=6, target_y=5),
        "spell": msg.CastClericSpell(type="CAST_CLERIC_SPELL", spell="shield_of_light", target_x=6, target_y=5),
    }[name]


@pytest.mark.parametrize("name", ["armor", "weapon", "combo", "monk", "spell"])
def test_refused_ability_costs_no_time_in_turn_room(name):
    g, floor, hero = _arena_turn()
    hero.armor_ability = "heroic_leap"
    hero.armor_charge = 0.0
    action = build_turn_action(g, hero, _refused_message(name))
    assert action is not None and action.cost > 0
    action.execute(g, hero)
    assert g._player_actors[hero.id].spent == 0.0


def test_accepted_ability_still_costs_time_in_turn_room():
    g, floor, hero = _arena_turn()
    _mob(floor, x=8)
    hero.armor_ability = "heroic_leap"
    hero.armor_charge = 100.0
    action = build_turn_action(g, hero, msg.UseArmorAbility(
        type="USE_ARMOR_ABILITY", ability="heroic_leap", target_x=4, target_y=5))
    g._player_actors[hero.id].spent = None
    action.execute(g, hero)
    assert hero.armor_charge < 100.0
    assert g._player_actors[hero.id].spent is None


def test_serialized_hero_carries_armor_ability_cost():
    g, floor, hero = _arena(GameInstance)
    hero.armor_ability = "heroic_leap"
    ability = g.ARMOR_ABILITY_MAP["heroic_leap"]
    assert g._serialize_player(hero)["armor_ability_cost"] == ability.get_cost(hero)
    hero.armor_ability = ""
    assert g._serialize_player(hero)["armor_ability_cost"] is None


def test_armor_ability_cost_includes_heroic_energy():
    g, floor, hero = _arena(GameInstance)
    hero.armor_ability = "heroic_leap"
    base = g._serialize_player(hero)["armor_ability_cost"]
    hero.talent_info.talents[Talent.HEROIC_ENERGY] = 2
    assert g._serialize_player(hero)["armor_ability_cost"] < base
