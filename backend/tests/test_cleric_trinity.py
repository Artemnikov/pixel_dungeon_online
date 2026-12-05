"""Cleric Trinity (`Trinity.java`, `BodyForm` / `MindForm` / `SpiritForm`).

Supersedes the Trinity case of tests/test_cleric.py (`test_trinity_ability_borrows_item_forms`) and
tests/test_buff_mechanics.py::test_spirit_form_borrows_trinity_ring_bonus."""
import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.buff_type import buff_type
from app.engine.entities.buffs import get_buff, has_buff
from app.engine.entities.items.equip import ArmorEnchantment, ClothArmor, WornShortsword
from app.engine.entities.player import CharacterClass, Mob
from app.engine.entities.rings.rings import ring_bonus, ring_buffed_bonus
from app.engine.entities.subclasses import ArmorAbilityType
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.cleric_trinity import (
    BODY_FORM_BUFF, SPIRIT_FORM_BUFF, body_form_duration, trinity_forms,
)
from app.engine.game.cleric_armor_abilities import CLERIC_ARMOR_ABILITY_MAP
from app.engine.game.cleric_trinity import TrinityArmorAbility, charge_use
from app.engine.manager import GameInstance
from app.engine.systems.combat import hero_attack_proc
from app.engine.turn.instance import TurnBasedGameInstance

TRINITY = ArmorAbilityType.TRINITY


def _room(cls=GameInstance):
    g = cls("trinity-room")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(20)] for _ in range(20)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    return g, floor


def _cleric(g, **talents):
    p = g.add_player("c", "Cleric", CharacterClass.CLERIC)
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    p.armor_ability = TRINITY
    p.armor_charge = 100
    tome = p.belongings.artifact
    tome.charge = tome.charge_cap = 10
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts
    return p


def _mob(g, floor, x=7, y=5, hp=200):
    mob = Mob(id="m", name="Rat", pos=Position(x=x, y=y), hp=hp, max_hp=hp, attack=2, defense=0,
              defense_skill=0, dr_min=0, dr_max=0, faction=Faction.DUNGEON)
    floor.mobs["m"] = mob
    g.mobs["m"] = mob
    return mob


def _events(g, kind):
    return [e for e in g.events if e["type"] == kind]


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g, floor = _room(request.param)
    spent = []
    g.spend_hero = lambda player, turns: spent.append(turns)
    g.refund_hero_turn = lambda player: spent.append("refund")
    p = _cleric(g, **{Talent.BODY_FORM: 1, Talent.MIND_FORM: 1, Talent.SPIRIT_FORM: 1})
    return g, floor, p, spent


def _imbue(p, **forms):
    state = trinity_forms(p)
    for name, effect in forms.items():
        setattr(state, name, effect)


def test_current_trinity_forms_field_is_gone(room):
    _, _, p, _ = room
    assert not hasattr(p, "current_trinity_forms")


def test_trinity_is_mapped_with_base_cost_25():
    ability = CLERIC_ARMOR_ABILITY_MAP[TRINITY]
    assert isinstance(ability, TrinityArmorAbility) and ability.base_cost == 25


def test_form_spells_are_known_with_their_talents(room):
    from app.engine.game.cleric_spells import known_spells
    _, _, p, _ = room
    ids = {s.id for s in known_spells(p)}
    assert {"body_form", "mind_form", "spirit_form"} <= ids


# --- the spells ---------------------------------------------------------------

def test_cast_without_a_choice_lists_discovered_options_and_costs_nothing(room):
    g, _, p, spent = room
    p.item_types_discovered.update({"enchant:blazing", "glyph:flow", "wand_frost"})
    tome = p.belongings.artifact
    assert g.cast_spell(p, "body_form") is False
    event = _events(g, "TRINITY_SELECT")[-1]
    assert {o["id"] for o in event["data"]["options"]} == {"enchant:blazing", "glyph:flow"}
    assert tome.charge == 10 and trinity_forms(p).body is None


def test_body_form_imbues_for_two_charges_without_spending_time(room):
    g, _, p, spent = room
    p.item_types_discovered.add("enchant:blazing")
    assert g.cast_spell(p, "body_form", None, None, "enchant:blazing") is True
    assert trinity_forms(p).body == "enchant:blazing"
    assert p.belongings.artifact.charge == 8
    assert spent == [0.0]


@pytest.mark.parametrize("spell,effect,charge", [("mind_form", "wand_frost", 3), ("spirit_form", "ring_might", 4)])
def test_mind_and_spirit_form_imbue_their_slot(room, spell, effect, charge):
    g, _, p, _ = room
    p.item_types_discovered.add(effect)
    assert g.cast_spell(p, spell, None, None, effect) is True
    assert getattr(trinity_forms(p), spell.split("_")[0]) == effect
    assert p.belongings.artifact.charge == 10 - charge


def test_a_form_refuses_an_undiscovered_or_foreign_effect(room):
    g, _, p, _ = room
    assert g.cast_spell(p, "body_form", None, None, "enchant:blazing") is False
    p.item_types_discovered.update({"wand_frost", "enchant:blazing"})
    assert g.cast_spell(p, "body_form", None, None, "wand_frost") is False
    assert p.belongings.artifact.charge == 10


def test_identified_gear_in_the_pack_is_discovered(room):
    g, _, p, _ = room
    weapon = WornShortsword(enchantment="grim")
    weapon.level_known = weapon.cursed_known = True
    p.belongings.backpack.items.append(weapon)
    g.cast_spell(p, "body_form")
    assert "enchant:grim" in {o["id"] for o in _events(g, "TRINITY_SELECT")[-1]["data"]["options"]}


# --- the ability --------------------------------------------------------------

def test_using_trinity_with_no_form_is_refused(room):
    g, _, p, spent = room
    assert g.use_armor_ability(p.id, TRINITY) is False
    assert p.armor_charge == 100 and spent == ["refund"]


def test_using_trinity_lists_its_forms_for_free(room):
    g, _, p, spent = room
    _imbue(p, body="enchant:grim", spirit="ring_might")
    assert g.use_armor_ability(p.id, TRINITY) is False
    forms = _events(g, "TRINITY_USE")[-1]["data"]["forms"]
    assert set(forms) == {"body", "spirit"} and forms["body"]["use"]["charge"] == 50
    assert forms["spirit"]["enabled"] and p.armor_charge == 100 and spent == ["refund"]


def test_charge_use_per_effect_follows_trinity_java(room):
    _, _, p, _ = room
    assert charge_use(p, "enchant:blazing") == 25
    assert charge_use(p, "glyph:thorns") == 50
    assert charge_use(p, "wand_fireblast") == 50 and charge_use(p, "wand_frost") == 25
    assert charge_use(p, "dried_rose") == 50 and charge_use(p, "timekeepers_hourglass") == pytest.approx(35)


def test_heroic_energy_reduces_every_effect_cost(room):
    _, _, p, _ = room
    p.talent_info.talents[Talent.HEROIC_ENERGY] = 4
    assert charge_use(p, "enchant:blazing") == pytest.approx(15)
    assert charge_use(p, "enchant:grim") == pytest.approx(30)


def test_body_form_option_lasts_by_talent_and_takes_a_turn(room):
    g, _, p, spent = room
    _imbue(p, body="enchant:blazing")
    assert g.use_armor_ability(p.id, TRINITY, None, None, "body") is True
    buff = get_buff(p.buffs, BODY_FORM_BUFF)
    assert buff.remaining == 20 and buff.state.effect == "enchant:blazing"
    assert p.armor_charge == 75 and spent == [1.0]


@pytest.mark.parametrize("points,turns", [(1, 20), (2, 27), (3, 33), (4, 40)])
def test_body_form_duration(room, points, turns):
    _, _, p, _ = room
    p.talent_info.talents[Talent.BODY_FORM] = points
    assert body_form_duration(p) == turns


def test_body_form_refuses_to_duplicate_the_wielded_enchant_or_glyph(room):
    g, _, p, spent = room
    p.belongings.weapon.enchantment = "blazing"
    _imbue(p, body="enchant:blazing")
    assert g.use_armor_ability(p.id, TRINITY, None, None, "body") is False
    p.belongings.armor.enchantment = ArmorEnchantment(type="flow")
    _imbue(p, body="glyph:flow")
    assert g.use_armor_ability(p.id, TRINITY, None, None, "body") is False
    assert p.armor_charge == 100 and not has_buff(p.buffs, BODY_FORM_BUFF)


def test_body_form_needs_enough_charge_and_no_magic_immunity(room):
    g, _, p, _ = room
    _imbue(p, body="enchant:grim")
    p.armor_charge = 49
    assert g.use_armor_ability(p.id, TRINITY, None, None, "body") is False
    p.armor_charge = 100
    p.add_buff("magic_immune", duration=10.0)
    assert g.use_armor_ability(p.id, TRINITY, None, None, "body") is False


def test_body_form_dispels_invisibility(room):
    g, _, p, _ = room
    p.add_buff("invisibility", duration=10.0)
    _imbue(p, body="glyph:flow")
    g.use_armor_ability(p.id, TRINITY, None, None, "body")
    assert not has_buff(p.buffs, "invisibility")


# --- body form effects --------------------------------------------------------

@pytest.fixture
def procs(monkeypatch):
    from app.engine.entities.weapons import weapon_enchants
    calls = []

    def fake(name, attacker, defender, weapon, damage, ctx):
        calls.append((name, weapon))
        return damage

    monkeypatch.setattr(weapon_enchants, "apply_enchant_proc", fake)
    return calls


def _ctx(g, floor):
    from app.engine.entities.weapons.weapon_enchants import ProcContext
    return ProcContext(floor.mobs, 7, 5, floor, g.add_event, g)


def test_body_form_enchant_procs_after_the_weapons_own(room, procs):
    g, floor, p, _ = room
    mob = _mob(g, floor)
    p.belongings.weapon.enchantment = "grim"
    _imbue(p, body="enchant:blazing")
    g.use_armor_ability(p.id, TRINITY, None, None, "body")
    hero_attack_proc(p, mob, 10, _ctx(g, floor))
    assert [name for name, _ in procs] == ["grim", "blazing"]


def test_body_form_enchant_is_skipped_when_the_weapon_has_it(room, procs):
    g, floor, p, _ = room
    mob = _mob(g, floor)
    p.add_buff("body_form", duration=20.0)
    get_buff(p.buffs, BODY_FORM_BUFF).state.effect = "enchant:blazing"
    p.belongings.weapon.enchantment = "blazing"
    hero_attack_proc(p, mob, 10, _ctx(g, floor))
    assert [name for name, _ in procs] == ["blazing"]


def test_body_form_enchant_procs_unarmed_through_a_worn_shortsword(room, procs):
    g, floor, p, _ = room
    mob = _mob(g, floor)
    p.belongings.weapon = None
    p.add_buff("body_form", duration=20.0)
    get_buff(p.buffs, BODY_FORM_BUFF).state.effect = "enchant:blazing"
    hero_attack_proc(p, mob, 10, _ctx(g, floor))
    assert procs[0][0] == "blazing" and isinstance(procs[0][1], WornShortsword)


def test_body_form_enchant_needs_a_melee_weapon_and_no_magic_immunity(room, procs):
    from app.engine.game.buff_types.cleric_trinity import body_form_melee_proc
    from app.engine.entities.items.darts import Dart
    g, floor, p, _ = room
    mob = _mob(g, floor)
    p.add_buff("body_form", duration=20.0)
    get_buff(p.buffs, BODY_FORM_BUFF).state.effect = "enchant:blazing"
    assert body_form_melee_proc(Dart(), p, mob, 10, _ctx(g, floor)) == 10 and not procs
    p.add_buff("magic_immune", duration=10.0)
    body_form_melee_proc(p.belongings.weapon, p, mob, 10, _ctx(g, floor))
    assert not procs


def test_body_form_glyph_procs_on_hits_taken(room, monkeypatch):
    from app.engine.entities.armors import armor_glyphs
    from app.engine.systems.combat import defense_proc_stage
    g, floor, p, _ = room
    mob = _mob(g, floor)
    seen = []
    monkeypatch.setattr(armor_glyphs, "apply_glyph_proc",
                        lambda name, d, a, armor, dmg, *args, **kw: seen.append((name, armor)) or dmg)
    p.add_buff("body_form", duration=20.0)
    get_buff(p.buffs, BODY_FORM_BUFF).state.effect = "glyph:flow"
    p.belongings.armor = None
    assert defense_proc_stage(p, mob, 10, floor.mobs, 5, 5, floor=floor, add_event=g.add_event, game=g) == 10
    assert seen[0][0] == "flow" and isinstance(seen[0][1], ClothArmor)
    p.belongings.armor = ClothArmor(enchantment=ArmorEnchantment(type="flow"))
    seen.clear()
    defense_proc_stage(p, mob, 10, floor.mobs, 5, 5, floor=floor, add_event=g.add_event, game=g)
    assert [name for name, _ in seen] == ["flow"]


def test_body_form_glyph_gives_passive_speed_and_stealth(room):
    _, _, p, _ = room
    p.belongings.armor = ClothArmor()
    base_stealth = p.get_stealth()
    base_speed = p.get_movement_speed()
    p.add_buff("body_form", duration=20.0)
    get_buff(p.buffs, BODY_FORM_BUFF).state.effect = "glyph:obfuscation"
    assert p.get_stealth() > base_stealth
    get_buff(p.buffs, BODY_FORM_BUFF).state.effect = "glyph:swiftness"
    assert p.get_movement_speed() > base_speed


# --- spirit form --------------------------------------------------------------

def test_spirit_form_ring_lends_its_bonus_for_twenty_turns(room):
    g, _, p, spent = room
    _imbue(p, spirit="ring_accuracy")
    p.talent_info.talents[Talent.SPIRIT_FORM] = 2
    assert ring_bonus(p, "accuracy") == 0
    assert g.use_armor_ability(p.id, TRINITY, None, None, "spirit") is True
    assert get_buff(p.buffs, SPIRIT_FORM_BUFF).remaining == 20
    assert ring_bonus(p, "accuracy") == 3 and ring_bonus(p, "evasion") == 0
    p.add_buff("enhanced_rings", duration=10.0)
    assert ring_buffed_bonus(p, "accuracy") == 4
    assert p.armor_charge == 75 and spent == [1.0]


def test_spirit_form_ring_is_ignored_when_a_worn_ring_already_gives_it(room):
    from app.engine.entities.rings import RingOfAccuracy
    g, _, p, _ = room
    p.belongings.ring = RingOfAccuracy(level=0)
    _imbue(p, spirit="ring_accuracy")
    assert g.use_armor_ability(p.id, TRINITY, None, None, "spirit") is False


def test_spirit_form_ring_of_might_raises_max_hp_and_follows_the_talent(room):
    g, _, p, _ = room
    before = p.get_total_max_hp()
    _imbue(p, spirit="ring_might")
    g.use_armor_ability(p.id, TRINITY, None, None, "spirit")
    assert p.get_total_max_hp() > before
    lent = p.get_total_max_hp()
    p.talent_info.talents[Talent.SPIRIT_FORM] = 2
    p.update_ht()
    assert p.get_total_max_hp() > lent
    p.remove_buff(SPIRIT_FORM_BUFF)
    assert p.get_total_max_hp() == before


def test_spirit_form_ring_of_force_makes_unarmed_force(room):
    from app.engine.entities.rings.ring_mechanics import using_force
    g, _, p, _ = room
    _imbue(p, spirit="ring_force")
    assert not using_force(p)
    g.use_armor_ability(p.id, TRINITY, None, None, "spirit")
    assert using_force(p)


def test_spirit_form_chalice_regenerates_health(room):
    g, _, p, _ = room
    _imbue(p, spirit="chalice_of_blood")
    p.hp = 1
    g.use_armor_ability(p.id, TRINITY, None, None, "spirit")
    for _ in range(10):
        buff_type(SPIRIT_FORM_BUFF).player_turn(g, p, get_buff(p.buffs, SPIRIT_FORM_BUFF))
    assert p.hp > 1


def test_spirit_form_dried_rose_summons_a_corrupted_wraith(room):
    g, floor, p, spent = room
    p.talent_info.talents[Talent.SPIRIT_FORM] = 2
    _imbue(p, spirit="dried_rose")
    assert g.use_armor_ability(p.id, TRINITY, None, None, "spirit") is True
    wraith = next(m for m in floor.mobs.values() if m.name == "Wraith")
    assert wraith.hp == wraith.max_hp == 20 + 8 * 6
    assert has_buff(wraith.buffs, "corruption") and wraith.faction == Faction.PLAYER
    assert p.armor_charge == 50 and spent == [1.0]


def test_spirit_form_hourglass_opens_a_time_bubble(room):
    g, _, p, _ = room
    _imbue(p, spirit="timekeepers_hourglass")
    g.use_armor_ability(p.id, TRINITY, None, None, "spirit")
    assert get_buff(p.buffs, "time_bubble").remaining == 5
    assert p.armor_charge == pytest.approx(65)


def test_spirit_form_horn_feeds_the_hero(room):
    g, _, p, _ = room
    p.hunger = 300
    _imbue(p, spirit="horn_of_plenty")
    g.use_armor_ability(p.id, TRINITY, None, None, "spirit")
    assert p.hunger == 210


# --- mind form ----------------------------------------------------------------

def test_mind_form_wand_zaps_at_the_talent_level_and_costs_charge(room):
    g, floor, p, spent = room
    mob = _mob(g, floor)
    _imbue(p, mind="wand_magic_missile")
    n_items = len(p.belongings.backpack.items)
    assert g.use_armor_ability(p.id, TRINITY, 7, 5, "mind") is True
    assert mob.hp < 200
    assert p.armor_charge == 75 and 1.0 in spent
    assert len(p.belongings.backpack.items) == n_items


def test_mind_form_thrown_weapon_hits_and_is_not_kept(room):
    g, floor, p, spent = room
    mob = _mob(g, floor)
    _imbue(p, mind="dart")
    assert g.use_armor_ability(p.id, TRINITY, 7, 5, "mind") is True
    assert p.armor_charge == 75
    assert not any(getattr(i, "kind", "") == "dart" for i in floor.items.values())
    assert not any(getattr(i, "kind", "") == "dart" for i in p.belongings.backpack.items)


def test_mind_form_wand_needs_no_magic_immunity_and_a_target(room):
    g, floor, p, _ = room
    _mob(g, floor)
    _imbue(p, mind="wand_magic_missile")
    assert g.use_armor_ability(p.id, TRINITY, None, None, "mind") is False
    p.add_buff("magic_immune", duration=10.0)
    assert g.use_armor_ability(p.id, TRINITY, 7, 5, "mind") is False
    assert p.armor_charge == 100


def test_forms_can_all_be_active_at_once(room):
    g, _, p, _ = room
    _imbue(p, body="enchant:blazing", spirit="ring_accuracy")
    g.use_armor_ability(p.id, TRINITY, None, None, "body")
    g.use_armor_ability(p.id, TRINITY, None, None, "spirit")
    assert has_buff(p.buffs, BODY_FORM_BUFF) and has_buff(p.buffs, SPIRIT_FORM_BUFF)
    assert p.armor_charge == 50
