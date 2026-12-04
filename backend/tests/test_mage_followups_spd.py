"""Mage follow-ups against SPD: wand zaps roll the wand's damage, wands identify
by use, wand procs reach every character, Soul Mark skips players, and
Artifact.charge(Hero, float).

Java references: items/wands/Wand.java (wandUsed, wandProc, onHeroGainExp),
items/wands/DamageWand.java, items/wands/Wand*.java (onZap), CursedWand.java
(tryForWandProc), items/weapon/melee/MagesStaff.java (proc),
actors/buffs/ArtifactRecharge.java, items/artifacts/*.java (charge),
actors/hero/Talent.java (itemIDSpeedFactor)."""

import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.artifacts import (
    AlchemistsToolkit,
    CapeOfThorns,
    ChaliceOfBlood,
    CloakOfShadows,
    EtherealChains,
    HolyTome,
    HornOfPlenty,
    SkeletonKey,
    TalismanOfForesight,
)
from app.engine.entities.mobs import Rat
from app.engine.entities.player import CharacterClass
from app.engine.entities.talent_enum import Subclass, Talent
from app.engine.entities.trinkets import ShardOfOblivion
from app.engine.entities.wands import (
    CursedWand,
    DamageWand,
    WandOfBlastWave,
    WandOfCorrosion,
    WandOfDisintegration,
    WandOfFireblast,
    WandOfLightning,
    WandOfMagicMissile,
)
from app.engine.game.artifact_charge import charge_artifacts
from app.engine.game.constants import TICK_DURATION
from app.engine.game.movement import ranged
from app.engine.game.tick_steps import run_buff_turn_upkeep
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance

SIZE = 20
GAME_CLASSES = [GameInstance, TurnBasedGameInstance]


def _room(cls=GameInstance):
    g = cls("followups")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(SIZE)] for _ in range(SIZE)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _hero(g, cls=CharacterClass.MAGE, pid="h", x=5, y=5):
    p = g.add_player(pid, "Hero", cls)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.last_attack_time = 0.0
    return p


def _mob(g, floor, mid="m1", x=8, y=5, hp=100000, faction=Faction.DUNGEON):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=hp, max_hp=hp, defense_skill=0,
              dr_min=0, dr_max=0, faction=faction)
    floor.mobs[mid] = mob
    g.mobs[mid] = mob
    return mob


def _loose(p, wand):
    wand.charges = wand.max_charges = 1000
    p.belongings.backpack.collect(wand)
    return wand


def _zap(g, p, wand, x=8, y=5):
    p.last_attack_time = 0.0
    g.perform_ranged_attack(p.id, wand.id, x, y)


def _staff(p):
    return p.belongings.weapon


def _pts(p, **talents):
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts


@pytest.fixture
def procs(monkeypatch):
    seen = []
    monkeypatch.setattr(ranged, "wand_proc", lambda game, hero, wand, target: seen.append(target.id))
    return seen


def _damage_dealt(mob, before):
    return before - mob.hp


# --- 1. Zaps roll the wand's damage ---------------------------------------------------------

@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_staff_zap_deals_the_wands_damage_not_the_staffs_melee_damage(cls):
    g, floor = _room(cls)
    p = _hero(g)
    mob = _mob(g, floor)
    staff = _staff(p)
    wand = staff.imbued_wand
    assert isinstance(wand, WandOfMagicMissile) and wand.level == 0
    seen = set()
    for _ in range(120):
        wand.charges = wand.max_charges
        before = mob.hp
        _zap(g, p, staff)
        seen.add(before - mob.hp)
    assert min(seen) >= wand.min(0) and max(seen) <= wand.max(0)
    assert max(seen) > staff.dmg_max(0)


def test_staff_zap_rolls_with_the_wands_buffed_level(monkeypatch):
    g, floor = _room()
    p = _hero(g)
    mob = _mob(g, floor)
    staff = _staff(p)
    staff.level = 2
    staff.update_wand()
    wand = staff.imbued_wand
    monkeypatch.setattr(DamageWand, "damage_roll", lambda self, lvl: lvl)
    before = mob.hp
    _zap(g, p, staff)
    assert _damage_dealt(mob, before) == wand.level


def test_scroll_empower_raises_the_level_a_staff_zap_rolls_at(monkeypatch):
    g, floor = _room()
    p = _hero(g)
    mob = _mob(g, floor)
    staff = _staff(p)
    wand = staff.imbued_wand
    p.add_buff("scroll_empower", duration=30.0, level=1)
    monkeypatch.setattr(DamageWand, "damage_roll", lambda self, lvl: lvl)
    before = mob.hp
    _zap(g, p, staff)
    assert _damage_dealt(mob, before) == wand.level + 2


def test_loose_wand_zap_ignores_the_equipped_melee_weapon(monkeypatch):
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    mob = _mob(g, floor)
    wand = _loose(p, WandOfMagicMissile(id="loose", level_known=True))
    monkeypatch.setattr(DamageWand, "damage_roll", lambda self, lvl: 7)
    before = mob.hp
    _zap(g, p, wand)
    assert _damage_dealt(mob, before) == 7


def test_loose_wand_range_matches_its_min_and_max():
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    mob = _mob(g, floor, hp=100000)
    wand = _loose(p, WandOfMagicMissile(id="loose", level=3, level_known=True))
    seen = set()
    for _ in range(150):
        before = mob.hp
        _zap(g, p, wand)
        seen.add(before - mob.hp)
    assert min(seen) >= wand.min(3) and max(seen) <= wand.max(3)
    assert len(seen) > 3


# --- 2. Identify by use ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("cls", GAME_CLASSES)
@pytest.mark.parametrize("hero_class", [CharacterClass.WARRIOR, CharacterClass.MAGE])
def test_an_unknown_wand_spends_one_available_use_per_zap(cls, hero_class):
    g, floor = _room(cls)
    p = _hero(g, hero_class)
    _mob(g, floor)
    wand = _loose(p, WandOfMagicMissile(id="w"))
    _zap(g, p, wand)
    assert (wand.uses_left_to_id, wand.available_uses_to_id) == (9.0, 4.0)
    assert not wand.is_identified()


def test_a_wand_identifies_once_all_ten_uses_are_spent():
    g, floor = _room()
    p = _hero(g, CharacterClass.ROGUE)
    _mob(g, floor)
    wand = _loose(p, WandOfMagicMissile(id="w"))
    for _ in range(5):
        _zap(g, p, wand)
    assert wand.available_uses_to_id == 0 and wand.uses_left_to_id == 5
    _zap(g, p, wand)
    assert wand.uses_left_to_id == 5
    p.earn_exp(p.max_exp())
    assert wand.available_uses_to_id == 5.0
    for _ in range(5):
        assert not wand.is_identified()
        _zap(g, p, wand)
    assert wand.uses_left_to_id <= 0
    assert wand.level_known and wand.cursed_known


def test_experience_refills_available_uses_in_proportion_to_the_level_gained():
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    wand = _loose(p, WandOfMagicMissile(id="w"))
    wand.available_uses_to_id = 0.0
    p.earn_exp(p.max_exp() // 5)
    assert wand.available_uses_to_id == pytest.approx(1.0)


def test_identified_wands_gain_no_uses():
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    wand = _loose(p, WandOfMagicMissile(id="w", level_known=True, cursed_known=True, cur_charge_known=True))
    wand.available_uses_to_id = 0.0
    p.earn_exp(p.max_exp() // 2)
    assert wand.available_uses_to_id == 0.0


def test_scholars_intuition_one_point_counts_each_zap_as_three_uses():
    g, floor = _room()
    p = _hero(g)
    _mob(g, floor)
    _pts(p, **{Talent.SCHOLARS_INTUITION: 1})
    wand = _loose(p, WandOfMagicMissile(id="w"))
    _zap(g, p, wand)
    assert (wand.uses_left_to_id, wand.available_uses_to_id) == (7.0, 2.0)
    _zap(g, p, wand)
    assert (wand.uses_left_to_id, wand.available_uses_to_id) == (5.0, 0.0)


def test_scholars_intuition_one_point_triples_the_experience_refill():
    g, floor = _room()
    p = _hero(g)
    _pts(p, **{Talent.SCHOLARS_INTUITION: 1})
    wand = _loose(p, WandOfMagicMissile(id="w"))
    wand.available_uses_to_id = 0.0
    p.earn_exp(p.max_exp() // 5)
    assert wand.available_uses_to_id == pytest.approx(3.0)


def test_scholars_intuition_two_points_identify_on_the_first_zap():
    g, floor = _room()
    p = _hero(g)
    _mob(g, floor)
    _pts(p, **{Talent.SCHOLARS_INTUITION: 2})
    wand = _loose(p, WandOfMagicMissile(id="w"))
    _zap(g, p, wand)
    assert wand.is_identified()


def test_scholars_intuition_does_not_speed_up_other_classes_items():
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    assert p.talents.fold("wand_id_speed", 1.0) == 1.0


def test_a_cursed_zap_counts_as_a_use():
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    _mob(g, floor)
    wand = _loose(p, WandOfMagicMissile(id="w", cursed=True))
    _zap(g, p, wand)
    assert wand.uses_left_to_id == 9.0


def test_with_a_shard_of_oblivion_the_wand_is_only_made_ready_to_identify():
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    _mob(g, floor)
    p.belongings.backpack.collect(ShardOfOblivion(id="shard"))
    wand = _loose(p, WandOfMagicMissile(id="w"))
    wand.uses_left_to_id = 1.0
    _zap(g, p, wand)
    assert not wand.is_identified() and wand.ready_to_identify()
    assert p.has_buff("wand_use_tracker")


def test_wand_id_progress_is_not_sent_to_the_client():
    wand = WandOfMagicMissile(id="w")
    dumped = wand.model_dump()
    assert "uses_left_to_id" not in dumped and "available_uses_to_id" not in dumped


# --- 3. Wand procs on every character the zap reaches ----------------------------------------------

def _loose_wand_game(wand, targets):
    g, floor = _room()
    p = _hero(g, CharacterClass.WARRIOR)
    mobs = [_mob(g, floor, mid, x, y) for mid, x, y in targets]
    return g, floor, p, mobs, _loose(p, wand)


def test_a_zap_procs_the_primary_target_once(procs):
    g, floor, p, mobs, wand = _loose_wand_game(WandOfMagicMissile(id="w"), [("a", 8, 5)])
    _zap(g, p, wand)
    assert procs == ["a"]


def test_lightning_procs_every_character_in_the_chain(procs):
    g, floor, p, mobs, wand = _loose_wand_game(
        WandOfLightning(id="w"), [("a", 8, 5), ("b", 9, 5), ("c", 10, 5), ("far", 15, 15)])
    _zap(g, p, wand)
    assert sorted(procs) == ["a", "b", "c"]


def test_fireblast_procs_characters_beside_the_target(procs):
    g, floor, p, mobs, wand = _loose_wand_game(
        WandOfFireblast(id="w"), [("a", 8, 5), ("b", 8, 6), ("far", 15, 15)])
    _zap(g, p, wand)
    assert sorted(procs) == ["a", "b"]


def test_blast_wave_procs_the_centre_and_everyone_around_it(procs):
    g, floor, p, mobs, wand = _loose_wand_game(
        WandOfBlastWave(id="w"), [("a", 8, 5), ("b", 9, 5), ("c", 8, 4), ("far", 15, 15)])
    _zap(g, p, wand)
    assert sorted(procs) == ["a", "b", "c"]


def test_blast_wave_procs_neighbours_of_an_empty_cell(procs):
    g, floor, p, mobs, wand = _loose_wand_game(WandOfBlastWave(id="w"), [("b", 9, 5)])
    _zap(g, p, wand, 8, 5)
    assert procs == ["b"]


def test_disintegration_procs_every_character_along_the_beam(procs):
    g, floor, p, mobs, wand = _loose_wand_game(
        WandOfDisintegration(id="w"), [("a", 7, 5), ("b", 9, 5), ("off", 9, 9)])
    _zap(g, p, wand, 9, 5)
    assert sorted(procs) == ["a", "b"]


def test_corrosion_procs_every_character_around_the_gas(procs):
    g, floor, p, mobs, wand = _loose_wand_game(
        WandOfCorrosion(id="w"), [("a", 8, 5), ("b", 9, 6), ("far", 15, 15)])
    _zap(g, p, wand)
    assert sorted(procs) == ["a", "b"]


def test_a_warlock_marks_every_character_a_chain_reaches(monkeypatch):
    g, floor, p, mobs, wand = _loose_wand_game(
        WandOfLightning(id="w"), [("a", 8, 5), ("b", 9, 5)])
    p.subclass_info.subclass = Subclass.WARLOCK
    monkeypatch.setattr(random, "random", lambda: 0.99)
    _zap(g, p, wand)
    assert all(m.get_buff("soul_mark") is not None for m in mobs)


def test_a_cursed_zap_procs_the_target_at_one_charge(monkeypatch):
    from app.engine.entities.wands import cursed_dispatcher
    from app.engine.game import wand_proc as wand_proc_module
    calls = []
    monkeypatch.setattr(wand_proc_module, "wand_proc",
                        lambda game, hero, wand, target, charges_used=None: calls.append((target.id, charges_used)))
    monkeypatch.setattr(cursed_dispatcher, "_pick_effect", lambda positive_only=False: "geyser")
    g, floor, p, mobs, wand = _loose_wand_game(WandOfFireblast(id="w", cursed=True), [("a", 8, 5)])
    _zap(g, p, wand)
    assert calls == [("a", 1)]


def test_a_cursed_zap_that_reaches_nothing_procs_nothing(monkeypatch):
    from app.engine.entities.wands import cursed_dispatcher
    from app.engine.game import wand_proc as wand_proc_module
    calls = []
    monkeypatch.setattr(wand_proc_module, "wand_proc", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(cursed_dispatcher, "_pick_effect", lambda positive_only=False: "geyser")
    g, floor, p, mobs, wand = _loose_wand_game(CursedWand(id="w"), [("a", 8, 5)])
    _zap(g, p, wand, 12, 12)
    assert calls == []


# --- 4. Soul Mark only on mobs ----------------------------------------------------------------------------

def test_soul_mark_never_lands_on_a_player(monkeypatch):
    from app.engine.game.wand_proc import wand_proc
    g, floor = _room()
    p = _hero(g)
    other = _hero(g, CharacterClass.WARRIOR, pid="other", x=7, y=7)
    p.subclass_info.subclass = Subclass.WARLOCK
    monkeypatch.setattr(random, "random", lambda: 0.99)
    wand = _staff(p).imbued_wand
    wand_proc(g, p, wand, other)
    wand_proc(g, p, wand, p)
    assert other.get_buff("soul_mark") is None and p.get_buff("soul_mark") is None


@pytest.mark.parametrize("faction", [Faction.PLAYER, Faction.NEUTRAL])
def test_soul_mark_still_lands_on_allied_and_neutral_mobs(monkeypatch, faction):
    from app.engine.game.wand_proc import wand_proc
    g, floor = _room()
    p = _hero(g)
    mob = _mob(g, floor, faction=faction)
    p.subclass_info.subclass = Subclass.WARLOCK
    monkeypatch.setattr(random, "random", lambda: 0.99)
    wand_proc(g, p, _staff(p).imbued_wand, mob)
    assert mob.get_buff("soul_mark") is not None


def test_a_chain_through_a_player_does_not_mark_them(monkeypatch):
    g, floor = _room()
    p = _hero(g)
    other = _hero(g, CharacterClass.WARRIOR, pid="other", x=8, y=6)
    _mob(g, floor)
    p.subclass_info.subclass = Subclass.WARLOCK
    monkeypatch.setattr(random, "random", lambda: 0.99)
    wand = _loose(p, WandOfBlastWave(id="w"))
    _zap(g, p, wand)
    assert other.get_buff("soul_mark") is None
    assert g.mobs["m1"].get_buff("soul_mark") is not None


# --- 5. Artifact.charge(Hero, float) -------------------------------------------------------------------------

def _wear(p, artifact):
    p.belongings.artifact = artifact
    return artifact


def test_mystical_charge_charges_artifacts_by_half_the_points_in_turns():
    g, floor = _room()
    p = _hero(g)
    _pts(p, **{Talent.MYSTICAL_CHARGE: 3})
    p.subclass_info.subclass = Subclass.BATTLEMAGE
    mob = _mob(g, floor, x=6, y=5)
    horn = _wear(p, HornOfPlenty(id="horn"))
    p.last_attack_time = 0.0
    g.attack_mob(p.id, mob.id)
    assert horn.partial_charge == pytest.approx(0.25 * 1.5)


@pytest.mark.parametrize("artifact,rate", [
    (HornOfPlenty, 0.25),
    (SkeletonKey, 0.133),
    (TalismanOfForesight, 2.0),
])
def test_charge_gains_the_artifacts_rate_per_turn(artifact, rate):
    g, floor = _room()
    p = _hero(g)
    item = _wear(p, artifact(id="a"))
    item.charge = 0
    item.recharge(p, 0.5, g)
    assert item.charge + item.partial_charge == pytest.approx(rate * 0.5)


def test_toolkit_charge_has_no_cap():
    g, floor = _room()
    p = _hero(g)
    kit = _wear(p, AlchemistsToolkit(id="kit"))
    kit.charge = kit.charge_cap
    kit.recharge(p, 4.0, g)
    assert kit.charge == kit.charge_cap + 1


def test_chains_overcharge_to_twice_the_target():
    g, floor = _room()
    p = _hero(g)
    chains = _wear(p, EtherealChains(id="c"))
    chains.charge = chains.charge_cap
    chains.recharge(p, 2.0, g)
    assert chains.charge == chains.charge_cap + 1
    chains.charge = chains.charge_cap * 2
    chains.recharge(p, 2.0, g)
    assert chains.charge == chains.charge_cap * 2


def test_cape_charge_adds_four_per_turn_and_a_full_cape_radiates():
    g, floor = _room()
    p = _hero(g)
    cape = _wear(p, CapeOfThorns(id="cape"))
    cape.recharge(p, 0.5, g)
    assert cape.charge == 2
    cape.charge_partial = 98.0
    cape.recharge(p, 0.5, g)
    assert cape.cooldown == 10 + cape.level and cape.charge == 0
    cape.recharge(p, 0.5, g)
    assert cape.charge == 0


def test_chalice_charge_heals_up_front_unless_starving():
    g, floor = _room()
    p = _hero(g)
    chalice = _wear(p, ChaliceOfBlood(id="ch"))
    p.hp = 1
    random.seed(1)
    for _ in range(20):
        chalice.recharge(p, 1.0, g)
    assert p.hp > 1
    healed = p.hp
    p.hunger = 450.0
    chalice.recharge(p, 1.0, g)
    assert p.hp == healed


def test_unequipped_holy_tome_charges_only_with_light_reading():
    g, floor = _room()
    p = _hero(g, CharacterClass.CLERIC)
    tome = HolyTome(id="tome")
    tome.charge = 0
    p.belongings.backpack.collect(tome)
    tome.recharge(p, 4.0, g)
    assert tome.charge == 0 and tome.partial_charge == 0
    _pts(p, **{Talent.LIGHT_READING: 3})
    tome.recharge(p, 4.0, g)
    assert tome.charge == 0 and tome.partial_charge == pytest.approx(0.75)


def test_unequipped_cloak_charges_at_light_cloak_speed():
    g, floor = _room()
    p = _hero(g, CharacterClass.ROGUE)
    cloak = CloakOfShadows(id="cloak")
    cloak.charge = 0
    cloak.charge_cap = 5
    p.belongings.backpack.collect(cloak)
    cloak.recharge(p, 4.0, g)
    assert cloak.charge == 0 and cloak.partial_charge == 0
    _pts(p, **{Talent.LIGHT_CLOAK: 3})
    cloak.recharge(p, 4.0, g)
    assert cloak.partial_charge == pytest.approx(0.75)


def test_cursed_artifacts_and_magic_immune_heroes_do_not_charge():
    g, floor = _room()
    p = _hero(g)
    horn = _wear(p, HornOfPlenty(id="horn", cursed=True))
    charge_artifacts(g, p, 4.0)
    assert horn.charge == 0 and horn.partial_charge == 0
    horn.cursed = False
    p.add_buff("magic_immune", duration=10.0)
    horn.recharge(p, 4.0, g)
    assert horn.charge == 0 and horn.partial_charge == 0


def test_charge_artifacts_reaches_every_carried_artifact():
    g, floor = _room()
    p = _hero(g)
    worn = _wear(p, HornOfPlenty(id="horn"))
    carried = SkeletonKey(id="key")
    carried.charge = 0
    p.belongings.backpack.collect(carried)
    charge_artifacts(g, p, 4.0)
    assert worn.charge == 1 and carried.partial_charge == pytest.approx(0.532)


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_artifact_recharge_buff_charges_artifacts_each_turn(cls):
    g, floor = _room(cls)
    p = _hero(g)
    horn = _wear(p, HornOfPlenty(id="horn"))
    p.add_buff("artifact_recharge", duration=8.0)
    for _ in range(4):
        run_buff_turn_upkeep(g, p, True)
    assert horn.charge == 1


def test_artifact_recharge_charges_a_fraction_on_its_last_turn():
    g, floor = _room()
    p = _hero(g)
    horn = _wear(p, HornOfPlenty(id="horn"))
    p.add_buff("artifact_recharge", duration=0.5)
    run_buff_turn_upkeep(g, p, True)
    assert horn.partial_charge == pytest.approx(0.125)
