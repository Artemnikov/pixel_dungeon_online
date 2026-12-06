"""Cleric follow-ups against SPD: Holy Weapon / Holy Ward (Weapon.proc, Armor.proc), artifactProc, foreign Bless /
Shield of Light / Satiated Spells, Recall Inscription of inventory stones, Trinity's Spirit Form artifacts,
itemTypesDiscovered, Mnemonic Prayer, Ascended Form reach, Life Link deaths, Power of Many on a player,
Holy Lance and Smite through allies, in real-time and turn rooms."""
import random

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import add_buff, get_buff, has_buff
from app.engine.entities.items.equip import ArmorEnchantment, ClothArmor, WornShortsword
from app.engine.entities.items.scrolls import ScrollOfIdentify
from app.engine.entities.player import CharacterClass, Mob
from app.engine.entities.runestones import StoneOfDetectMagic, StoneOfEnchantment
from app.engine.entities.subclasses import ArmorAbilityType, Subclass
from app.engine.entities.talent_enum import Talent
from app.engine.entities.weapons import weapon_enchants
from app.engine.game.buff_types.cleric_trinity import trinity_forms
from app.engine.game.cleric_spell_base import life_linked_ally, powered_ally
from app.engine.game.cleric_spells import known_spells
from app.engine.game.tick_steps import tick_barrier
from app.engine.manager import GameInstance
from app.engine.systems import combat
from app.engine.turn.instance import TurnBasedGameInstance

W, H = 30, 12


def _room(cls=GameInstance):
    g = cls("followups")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * W for _ in range(H)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def game(request):
    g = _room(request.param)
    g.spend_hero = lambda player, turns: None
    g.refund_hero_turn = lambda player: None
    return g


def _hero(g, cls=CharacterClass.CLERIC, pid="c", x=3, y=3, subclass=None, **talents):
    p = g.add_player(pid, "Hero", cls)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts
    if subclass:
        p.subclass_info.subclass = subclass
    tome = p.get_holy_tome()
    if tome is not None:
        tome.charge = tome.charge_cap = 10
    return p


def _mob(g, x=6, y=3, hp=100, mid="m", faction=Faction.DUNGEON, **kw):
    m = Mob(id=mid, name="Rat", pos=Position(x=x, y=y), hp=hp, max_hp=hp, attack=2, defense=0,
            defense_skill=0, dr_min=0, dr_max=0, faction=faction, **kw)
    g._get_or_create_floor(1).mobs[mid] = m
    g.mobs[mid] = m
    return m


def _ctx(g):
    return weapon_enchants.ProcContext(g._get_or_create_floor(1).mobs, 6, 3, g._get_or_create_floor(1), g.add_event, g)


# --- Holy Weapon / Holy Ward --------------------------------------------------------------------

def _count_enchant_procs(monkeypatch):
    calls = []
    monkeypatch.setattr(weapon_enchants, "apply_enchant_proc", lambda *a, **k: calls.append(a[0]) or a[4])
    return calls


def test_holy_weapon_suppresses_the_enchantment_and_adds_magic_damage(game, monkeypatch):
    p = _hero(game)
    mob = _mob(game)
    weapon = WornShortsword(enchantment="shocking")
    add_buff(p.buffs, "holy_weapon", 50.0)
    calls = _count_enchant_procs(monkeypatch)
    assert combat.melee_weapon_proc(weapon, p, mob, 10, _ctx(game)) == 10
    assert calls == [] and mob.hp == 98


def test_holy_weapon_keeps_curses_and_a_paladins_enchantment(game, monkeypatch):
    p = _hero(game, subclass=Subclass.PALADIN)
    mob = _mob(game)
    add_buff(p.buffs, "holy_weapon", 50.0)
    calls = _count_enchant_procs(monkeypatch)
    combat.melee_weapon_proc(WornShortsword(enchantment="shocking"), p, mob, 10, _ctx(game))
    assert calls == ["shocking"] and mob.hp == 94
    q = _hero(game, pid="q", subclass=None)
    add_buff(q.buffs, "holy_weapon", 50.0)
    combat.melee_weapon_proc(WornShortsword(enchantment="annoying"), q, mob, 10, _ctx(game))
    assert calls == ["shocking", "annoying"]


def test_without_holy_weapon_the_enchantment_procs_and_unarmed_gets_the_damage(game, monkeypatch):
    p = _hero(game)
    mob = _mob(game)
    calls = _count_enchant_procs(monkeypatch)
    combat.melee_weapon_proc(WornShortsword(enchantment="shocking"), p, mob, 10, _ctx(game))
    assert calls == ["shocking"] and mob.hp == 100
    add_buff(p.buffs, "holy_weapon", 50.0)
    assert combat.melee_weapon_proc(None, p, mob, 10, _ctx(game)) == 10
    assert mob.hp == 98


def test_holy_ward_blocks_and_suppresses_the_glyph(game, monkeypatch):
    p = _hero(game)
    attacker = _mob(game)
    calls = []
    from app.engine.entities.armors import armor_glyphs
    monkeypatch.setattr(armor_glyphs, "apply_glyph_proc", lambda *a, **k: calls.append(a[0]) or a[4])
    p.belongings.armor = ClothArmor(enchantment=ArmorEnchantment(type="thorns"))
    floor = game._get_or_create_floor(1)
    assert combat.defense_proc_stage(p, attacker, 10, floor.mobs, 3, 3, floor=floor, game=game) == 10
    assert calls == ["thorns"]
    add_buff(p.buffs, "holy_ward", 50.0)
    assert combat.defense_proc_stage(p, attacker, 10, floor.mobs, 3, 3, floor=floor, game=game) == 9
    assert calls == ["thorns"]
    p.subclass_info.subclass = Subclass.PALADIN
    assert combat.defense_proc_stage(p, attacker, 10, floor.mobs, 3, 3, floor=floor, game=game) == 7
    assert calls == ["thorns", "thorns"]


# --- artifactProc -------------------------------------------------------------------------------

def test_artifact_proc_detonates_for_a_priest_and_foreign_talents_proc(game):
    from app.engine.game.artifact_proc import artifact_proc
    priest = _hero(game, subclass=Subclass.PRIEST)
    mob = _mob(game)
    add_buff(mob.buffs, "illuminated", 999.0)
    artifact_proc(game, priest, mob)
    assert not has_buff(mob.buffs, "illuminated") and mob.hp == 100 - (5 + priest.level)
    warrior = _hero(game, CharacterClass.WARRIOR, pid="w", **{Talent.SEARING_LIGHT: 1, Talent.SUNRAY: 2})
    other = _mob(game, mid="o")
    random.seed(1)
    for _ in range(20):
        artifact_proc(game, warrior, other)
    assert has_buff(other.buffs, "illuminated") and has_buff(other.buffs, "blindness")


def test_ethereal_chains_pull_procs_the_enemy(game, monkeypatch):
    from app.engine.entities.artifact_actions import action_cast_chains
    from app.engine.entities.items.artifacts import EtherealChains
    p = _hero(game)
    mob = _mob(game, x=9)
    seen = []
    from app.engine.game import artifact_proc as module
    monkeypatch.setattr(module, "artifact_proc", lambda g, hero, target: seen.append(target.id))
    chains = EtherealChains(charge=10)
    action_cast_chains(game, p, chains, 9, 3)
    assert seen == ["m"]


# --- foreign Bless / Shield of Light / Satiated Spells -----------------------------------------

def test_foreign_bless_scales_accuracy_and_evasion_of_the_hero_and_her_allies(game):
    warrior = _hero(game, CharacterClass.WARRIOR, pid="w", **{Talent.BLESS: 2})
    ally = _mob(game, mid="a", faction=Faction.PLAYER, owner_id=warrior.id)
    foe = _mob(game, mid="f")
    assert combat.allied_hit_factor(warrior, game) == pytest.approx(1.05)
    assert combat.allied_hit_factor(ally, game) == pytest.approx(1.05)
    assert combat.allied_hit_factor(foe, game) == 1.0
    cleric = _hero(game, pid="c2", **{Talent.BLESS: 2})
    assert combat.allied_hit_factor(cleric, game) == 1.0


def test_foreign_shield_of_light_lightens_hits_of_the_targeted_foe(game, monkeypatch):
    warrior = _hero(game, CharacterClass.WARRIOR, pid="w", **{Talent.SHIELD_OF_LIGHT: 2})
    foe = _mob(game, mid="f")
    other = _mob(game, mid="o")
    monkeypatch.setattr(random, "randrange", lambda n: 0)
    assert warrior.defense_proc(10, foe, {}, 0, 0, game=game) == 10
    warrior.target_id = "f"
    assert warrior.defense_proc(10, foe, {}, 0, 0, game=game) == 9
    assert warrior.defense_proc(10, other, {}, 0, 0, game=game) == 10


def test_a_ranged_attack_marks_the_heros_current_target(game):
    from app.engine.entities.items.darts import Dart
    p = _hero(game, CharacterClass.WARRIOR, pid="w")
    mob = _mob(game, x=6)
    dart = Dart(id="d", quantity=3)
    p.belongings.backpack.collect(dart)
    game.perform_ranged_attack(p.id, "d", 6, 3)
    assert p.target_id == "m"


def test_foreign_satiated_spells_shield_decays_after_ten_turns(game):
    p = _hero(game, CharacterClass.WARRIOR, pid="w", **{Talent.SATIATED_SPELLS: 2})
    p.talents.fire("on_food_eaten", game, None)
    shield = p.get_shield("barrier")
    assert shield.amount == 5 and shield.delay == 10
    shield.amount = 40
    for _ in range(9):
        tick_barrier(p, 1.0)
    assert shield.amount == 40
    for _ in range(3):
        tick_barrier(p, 1.0)
    assert shield.amount < 40


# --- Recall Inscription of inventory stones -----------------------------------------------------

def test_inventory_stones_set_the_recall_tracker_and_the_recalled_one_is_anonymous(game):
    p = _hero(game, **{Talent.RECALL_INSCRIPTION: 1})
    stone = StoneOfEnchantment(id="st")
    sword = WornShortsword(id="sw")
    p.belongings.backpack.collect(stone)
    p.belongings.backpack.collect(sword)
    game.select_stone_target(p.id, "st", "sw")
    tracker = get_buff(p.buffs, "used_item_tracker")
    assert tracker is not None and tracker.state.item is StoneOfEnchantment
    assert p.belongings.get_item("st") is None
    spell = [s for s in known_spells(p) if s.id == "recall_inscription"][0]
    assert spell.charge_use(p) == 4
    game.events.clear()
    assert game.cast_spell(p, "recall_inscription")
    assert not has_buff(p.buffs, "used_item_tracker")
    select = [e for e in game.events if e["type"] == "STONE_SELECT_TARGET"][-1]["data"]
    assert "sw" in select["candidates"]
    game.select_stone_target(p.id, select["stone_id"], "sw")
    assert not has_buff(p.buffs, "used_item_tracker") and not p.recalled_stones


def test_foreign_recall_refunds_detect_magic(game):
    p = _hero(game, CharacterClass.WARRIOR, pid="w", **{Talent.RECALL_INSCRIPTION: 2})
    random.seed(0)
    for i in range(80):
        stone = StoneOfDetectMagic(id=f"s{i}")
        p.belongings.backpack.collect(stone)
        from app.engine.entities.runestone_actions import _consume_stone
        _consume_stone(game, p, stone)
    assert sum(i.quantity for i in p.belongings.all_items() if isinstance(i, StoneOfDetectMagic)) > 0


# --- Spirit Form artifacts ----------------------------------------------------------------------

def test_every_artifact_can_be_a_spirit_form():
    from app.engine.game.cleric_trinity import SPIRIT_CATALOG
    for kind in ("alchemists_toolkit", "ethereal_chains", "master_thieves_armband", "sandals_of_nature",
                 "talisman_of_foresight", "unstable_spellbook", "skeleton_key"):
        assert kind in SPIRIT_CATALOG


def _trinity(g, effect):
    p = _hero(g, **{Talent.SPIRIT_FORM: 2})
    p.armor_ability = ArmorAbilityType.TRINITY
    p.armor_charge = 100
    trinity_forms(p).spirit = effect
    return p


def test_spirit_form_chains_pull_an_enemy_and_a_missed_target_costs_nothing(game):
    p = _trinity(game, "ethereal_chains")
    mob = _mob(game, x=9)
    assert not game.use_armor_ability(p.id, ArmorAbilityType.TRINITY, None, None, "spirit")
    assert game.use_armor_ability(p.id, ArmorAbilityType.TRINITY, 9, 3, "spirit")
    assert mob.pos.x < 9 and p.armor_charge == pytest.approx(65)
    charge = p.armor_charge
    assert not game.use_armor_ability(p.id, ArmorAbilityType.TRINITY, 12, 8, "spirit")
    assert p.armor_charge == charge


def test_spirit_form_toolkit_opens_alchemy_with_the_borrowed_toolkit(game):
    p = _trinity(game, "alchemists_toolkit")
    assert game.use_armor_ability(p.id, ArmorAbilityType.TRINITY, None, None, "spirit")
    assert p.spirit_toolkit is not None and game.alchemy_gate_ok(p)
    p.pos = Position(x=8, y=8)
    assert game._equipped_toolkit(p) is None


def test_spirit_form_spellbook_and_key(game, monkeypatch):
    from app.engine.entities import artifact_actions
    monkeypatch.setattr(artifact_actions, "_roll_book_scroll_kind", lambda book: "scroll_of_lullaby")
    p = _trinity(game, "unstable_spellbook")
    assert game.use_armor_ability(p.id, ArmorAbilityType.TRINITY, None, None, "spirit")
    assert p.armor_charge == pytest.approx(50)
    q = _trinity(game, "skeleton_key")
    q.id = "c"
    assert game.use_armor_ability(q.id, ArmorAbilityType.TRINITY, 7, 3, "spirit")
    assert any(b.get("type") == "key_wall" for b in game._get_or_create_floor(1).blob_areas.values())


# --- itemTypesDiscovered ------------------------------------------------------------------------

def test_using_an_item_up_and_identifying_a_kind_record_the_type(game):
    from app.engine.entities.base import consume_backpack_item
    p = _hero(game)
    from app.engine.entities.items.scrolls import ScrollOfLullaby, ScrollOfTerror
    scroll = ScrollOfTerror(id="s")
    p.belongings.backpack.collect(scroll)
    assert "scroll_of_terror" not in p.item_types_discovered
    consume_backpack_item(p, scroll)
    assert "scroll_of_terror" in p.item_types_discovered
    game.identify_kind(ScrollOfLullaby(id="l"), p)
    assert "scroll_of_lullaby" in p.item_types_discovered


# --- Mnemonic Prayer ----------------------------------------------------------------------------

def test_mnemonic_prayer_extends_shields_heals_and_conserved_damage(game):
    from app.engine.game.cleric_spells_t3 import MnemonicPrayer
    p = _hero(game)
    p.add_shield("barrier", 10, priority=1, decay=0)
    p.set_heal(10, 0.25, 0)
    p.conserved_damage = 5.0
    add_buff(p.buffs, "barkskin", 4.0, level=3)
    MnemonicPrayer._affect(game, p, p, 3.0)
    assert p.get_shield("barrier").delay == 3.0
    assert p.heal_left == 13
    assert p.conserved_ticks == -3 * 1000 or p.conserved_ticks < 0
    assert get_buff(p.buffs, "barkskin").remaining == pytest.approx(7.0)
    MnemonicPrayer._affect(game, p, p, 3.0)
    assert p.get_shield("barrier").delay == 3.0 and p.heal_left == 13


# --- Ascended Form reach ------------------------------------------------------------------------

def test_ascended_form_lets_an_unarmed_hero_strike_from_three_cells(game):
    from app.engine.game.buff_types.cleric_ascended import reset_ascended
    p = _hero(game, **{Talent.FLASH: 1})
    p.belongings.weapon = None
    mob = _mob(game, x=6, hp=500)
    game.attack_mob(p.id, "m")
    assert mob.hp == 500
    buff = add_buff(p.buffs, "ascended_form", 999999.0, 1, p.id)
    reset_ascended(p, buff)
    p.last_attack_time = 0
    game.attack_mob(p.id, "m")
    assert mob.hp < 500
    far = _mob(game, x=8, mid="far", hp=500)
    p.last_attack_time = 0
    game.attack_mob(p.id, "far")
    assert far.hp == 500


# --- Life Link ----------------------------------------------------------------------------------

def test_an_ally_killed_by_split_damage_is_finished_like_any_dead_mob():
    g = _room()
    p = _hero(g, **{Talent.LIFE_LINK: 1})
    ally = _mob(g, x=4, hp=2, mid="a", faction=Faction.PLAYER, owner_id=p.id)
    from app.engine.game.buff_types.cleric_power import LIFE_LINK_PACT
    for a, b in ((p, ally), (ally, p)):
        pact = a.add_buff(LIFE_LINK_PACT, duration=20.0, stack_mode="extend")
        pact.state.partner = b
    p.take_damage(10)
    assert not ally.is_alive and ally.split_death
    g.events.clear()
    g.update_tick()
    assert not ally.split_death
    assert any(e["type"] == "DEATH" and e["data"]["target"] == "a" for e in g.events)


# --- Power of Many on a player ------------------------------------------------------------------

def _two_players(g):
    cleric = _hero(g, **{Talent.LIFE_LINK: 2, Talent.STASIS: 1, Talent.BEAMING_RAY: 2})
    cleric._kings_crown_worn = True
    g.choose_armor_ability(cleric.id, ArmorAbilityType.POWER_OF_MANY)
    cleric.armor_charge = 100
    friend = _hero(g, CharacterClass.WARRIOR, pid="w", x=5, y=3)
    g._invalidate_fov_cache()
    return cleric, friend


def test_power_of_many_empowers_an_allied_player(game):
    cleric, friend = _two_players(game)
    assert game.use_armor_ability(cleric.id, ArmorAbilityType.POWER_OF_MANY, 5, 3)
    buff = friend.get_buff("power_of_many")
    assert buff is not None and buff.remaining == pytest.approx(100.0)
    assert friend.get_shield("barrier").amount == 25
    assert powered_ally(game, cleric) is friend
    assert not game.use_armor_ability(cleric.id, ArmorAbilityType.POWER_OF_MANY, 5, 5)
    assert not [m for m in game._get_or_create_floor(1).mobs.values() if m.type == "light_ally"]


def test_power_of_many_still_refuses_self_and_enemies(game):
    cleric, friend = _two_players(game)
    _mob(game, x=7, mid="foe")
    assert not game.use_armor_ability(cleric.id, ArmorAbilityType.POWER_OF_MANY, 3, 3)
    assert not game.use_armor_ability(cleric.id, ArmorAbilityType.POWER_OF_MANY, 7, 3)
    assert powered_ally(game, cleric) is None


def test_life_link_and_beaming_ray_work_on_a_player_but_stasis_does_not(game):
    cleric, friend = _two_players(game)
    assert game.use_armor_ability(cleric.id, ArmorAbilityType.POWER_OF_MANY, 5, 3)
    assert game.cast_spell(cleric, "life_link")
    assert life_linked_ally(game, cleric) is friend
    shield = friend.get_shield("barrier").amount
    cleric.take_damage(8)
    assert friend.get_shield("barrier").amount < shield
    stasis = [s for s in known_spells(cleric) if s.id == "stasis"][0]
    assert not stasis.can_cast(game, cleric)
    assert game.cast_spell(cleric, "beaming_ray", 8, 3)
    assert friend.pos.x == 8 and friend.has_buff("beaming_ray_boost")


# --- Holy Lance and Smite through allies --------------------------------------------------------

def test_holy_lance_flies_past_allies_to_the_first_enemy(game):
    p = _hero(game, **{Talent.HOLY_LANCE: 1})
    ally = _mob(game, x=4, mid="a", hp=20, faction=Faction.PLAYER)
    foe = _mob(game, x=7, mid="f", hp=500)
    assert game.cast_spell(p, "holy_lance", 7, 3)
    assert ally.hp == 20 and foe.hp < 500
    p.remove_buff("lance_cooldown")
    p.belongings.artifact.charge = 10
    foe.hp = 500
    assert game.cast_spell(p, "holy_lance", 4, 3)
    assert ally.hp == 20 and foe.hp < 500


def test_smite_refuses_an_ally_target_for_free_and_strikes_past_allies(game):
    p = _hero(game, subclass=Subclass.PALADIN)
    ally = _mob(game, x=4, mid="a", hp=20, faction=Faction.PLAYER)
    assert not game.cast_spell(p, "smite", 4, 3)
    assert p.belongings.artifact.charge == 10 and ally.hp == 20
    from app.engine.game.duelist_weapon_skills import can_attack
    from app.engine.entities.items.equip import make_named_melee_weapon
    spear = make_named_melee_weapon("Spear")
    foe = _mob(game, x=5, mid="f")
    floor = game._get_or_create_floor(1)
    for x in range(2, 7):
        floor.grid[2][x] = floor.grid[4][x] = TileType.WALL
    floor.rebuild_flags()
    assert spear.get_reach() == 2
    assert not can_attack(game, floor, p, spear, foe)
    assert can_attack(game, floor, p, spear, foe, through_allies=True)
