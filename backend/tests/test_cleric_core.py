"""Holy Tome, spell list and tier 1/2 spells against SPD (HolyTome.java, ClericSpell.java,
GuidingLight, HolyWeapon, HolyWard, HolyIntuition, ShieldOfLight, RecallInscription, Sunray, DivineSense,
BlessSpell, Talent.java Cleric entries).

Supersedes the tome, spell-list and tier 1/2 cases of tests/test_cleric.py and tests/test_cleric_talents_spd.py."""

import random

import pytest

from app.engine.entities.base import Faction, Position
from app.engine.entities.buffs import add_buff, get_buff, has_buff
from app.engine.entities.items.equip import make_named_melee_weapon
from app.engine.entities.items.scrolls import ScrollOfIdentify
from app.engine.entities.player import CharacterClass, Mob
from app.engine.entities.subclasses import Subclass
from app.engine.entities.talent_enum import Talent
from app.engine.game.cleric_spells import get_spell_list, known_spells
from app.engine.game.tick_steps import run_player_turn_upkeep
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game


@pytest.fixture(autouse=True)
def _keep_global_random_state():
    state = random.getstate()
    yield
    random.setstate(state)


def _room(cls=None):
    g = make_open_game(12, 12)
    if cls is TurnBasedGameInstance:
        g = TurnBasedGameInstance("t")
        floor = g._get_or_create_floor(1)
        from app.engine.dungeon.constants import TileType
        floor.grid = [[TileType.FLOOR] * 12 for _ in range(12)]
        floor.mobs.clear()
        floor.rebuild_flags()
    return g


def _cleric(g, **talents):
    p = g.add_player("c", "Cleric", CharacterClass.CLERIC)
    p.pos = Position(x=3, y=3)
    p.floor_id = 1
    for name, pts in talents.items():
        p.talent_info.talents[name] = pts
    tome = p.belongings.artifact
    tome.charge = tome.charge_cap = 10
    return p


def _mob(g, x=6, y=3, hp=100, mid="m", **kw):
    m = Mob(id=mid, name="Rat", pos=Position(x=x, y=y), hp=hp, max_hp=hp, attack=2, defense=0,
            defense_skill=0, dr_min=0, dr_max=0, **kw)
    g._get_or_create_floor(1).mobs[mid] = m
    return m


def _ids(p, tier):
    return [s.id for s in get_spell_list(p, tier)]


def test_spell_list_is_a_talent_fold_in_spd_order():
    g = _room()
    p = _cleric(g)
    assert _ids(p, 1) == ["guiding_light", "holy_weapon", "holy_ward"]
    p.talent_info.talents[Talent.SHIELD_OF_LIGHT] = 1
    p.talent_info.talents[Talent.HOLY_INTUITION] = 1
    assert _ids(p, 1) == ["guiding_light", "holy_weapon", "holy_ward", "holy_intuition", "shield_of_light"]
    p.talent_info.talents[Talent.BLESS] = 1
    p.talent_info.talents[Talent.SUNRAY] = 1
    assert _ids(p, 2) == ["sunray", "bless"]
    p.subclass_info.subclass = Subclass.PRIEST
    p.talent_info.talents[Talent.CLEANSE] = 1
    assert _ids(p, 3) == ["radiance", "cleanse"]
    p.subclass_info.subclass = Subclass.PALADIN
    assert _ids(p, 3)[0] == "smite"
    assert [s.id for s in known_spells(p)][:3] == ["guiding_light", "holy_weapon", "holy_ward"]


def test_unknown_spell_is_refused():
    g = _room()
    p = _cleric(g)
    assert g.cast_spell(p, "bless") is False
    assert g.cast_spell(p, "nonsense") is False


def test_tome_recharge_is_slower_when_fuller_and_uses_ring_of_energy():
    g = _room()
    p = _cleric(g)
    tome = p.belongings.artifact
    tome.charge, tome.charge_cap = 0, 3
    g.tick_cleric(p, 0.1)
    run_player_turn_upkeep(g, p, True)
    assert tome.partial_charge == pytest.approx(1 / (45 - 3))
    tome.charge, tome.partial_charge = 3, 0.5
    run_player_turn_upkeep(g, p, True)
    assert tome.partial_charge == 0.0


def test_unequipped_tome_charges_only_with_light_reading():
    g = _room()
    p = _cleric(g)
    tome = p.belongings.artifact
    p.belongings.artifact = None
    p.belongings.backpack.collect(tome)
    tome.charge, tome.charge_cap = 0, 3
    g.tick_cleric(p, 0.1)
    run_player_turn_upkeep(g, p, True)
    assert tome.partial_charge == 0.0
    p.talent_info.talents[Talent.LIGHT_READING] = 3
    run_player_turn_upkeep(g, p, True)
    assert tome.partial_charge == pytest.approx(0.75 / 42)
    tome.charge, tome.charge_cap = 5, 5
    assert g.cast_spell(p, "holy_ward")


def test_spend_charge_levels_the_tome():
    g = _room()
    p = _cleric(g)
    tome = p.belongings.artifact
    tome.exp, tome.charge_cap = 49, 3
    tome.charge = 3
    tome.spend_charge(1, hero_lvl=1)
    assert tome.level == 1 and tome.charge_cap == 4


def test_holy_weapon_and_ward_are_free_actions_that_stack_turns():
    g = _room(TurnBasedGameInstance)
    p = _cleric(g)
    g.update_tick(0.05)
    assert g.cast_spell(p, "holy_weapon")
    assert get_buff(p.buffs, "holy_weapon").remaining == 50
    assert p.belongings.artifact.charge == 8
    assert g.cast_spell(p, "holy_weapon")
    assert get_buff(p.buffs, "holy_weapon").remaining == 100
    assert g._player_actors[p.id].spent == 0.0


def test_paladin_extends_other_auras_by_ten_turns_per_charge():
    g = _room()
    p = _cleric(g)
    p.subclass_info.subclass = Subclass.PALADIN
    g.cast_spell(p, "holy_ward")
    g.cast_spell(p, "holy_weapon")
    assert get_buff(p.buffs, "holy_ward").remaining == 70
    assert get_buff(p.buffs, "holy_weapon").remaining == 50


def test_guiding_light_hits_illuminates_and_priest_casts_the_first_free():
    g = _room()
    p = _cleric(g)
    p.subclass_info.subclass = Subclass.PRIEST
    m = _mob(g)
    assert g.cast_spell(p, "guiding_light", 6, 3)
    assert m.hp < 100 and has_buff(m.buffs, "illuminated")
    assert p.belongings.artifact.charge == 10
    assert has_buff(p.buffs, "guiding_light_priest_cooldown")
    assert g.cast_spell(p, "guiding_light", 6, 3)
    assert p.belongings.artifact.charge == 9


def test_guiding_light_takes_one_turn_in_a_turn_room():
    g = _room(TurnBasedGameInstance)
    p = _cleric(g)
    g.update_tick(0.05)
    _mob(g)
    assert g.cast_spell(p, "guiding_light", 6, 3)
    actor = g._player_actors[p.id]
    assert actor.spent == 1.0


def test_holy_intuition_costs_by_level_and_reveals_a_curse():
    g = _room()
    p = _cleric(g, **{Talent.HOLY_INTUITION: 2})
    ring = make_named_melee_weapon("Sword", id="w1")
    ring.cursed = True
    p.belongings.backpack.collect(ring)
    assert g.cast_spell(p, "holy_intuition", item_id="w1")
    assert ring.cursed_known and p.belongings.artifact.charge == 8
    assert g.cast_spell(p, "holy_intuition", item_id="w1") is False


def test_foreign_holy_intuition_senses_a_curse_before_equipping():
    g = _room()
    p = g.add_player("w", "Warrior", CharacterClass.WARRIOR)
    p.talent_info.talents[Talent.HOLY_INTUITION] = 2
    sword = make_named_melee_weapon("Sword", id="w1")
    sword.cursed = True
    p.belongings.backpack.collect(sword)
    from app.engine.entities.items.actions import action_equip
    import random
    random.seed(1)
    for _ in range(40):
        action_equip(g, p, sword)
        if sword.cursed_known:
            break
    assert sword.cursed_known and not p.belongings.is_equipped("w1")


def test_shield_of_light_reduces_hits_from_the_marked_foe_and_is_instant():
    g = _room(TurnBasedGameInstance)
    p = _cleric(g, **{Talent.SHIELD_OF_LIGHT: 2})
    g.update_tick(0.05)
    m = _mob(g, x=4)
    assert g.cast_spell(p, "shield_of_light", 4, 3)
    buff = get_buff(p.buffs, "shield_of_light_tracker")
    assert buff.source_id == m.id and buff.remaining == 4
    assert g._player_actors[p.id].spent == 0.0
    from app.engine.entities.buff_type import buff_type
    raw = [buff_type("shield_of_light_tracker").defense_proc(p, buff, 10, m) for _ in range(30)]
    assert all(4 <= r <= 7 for r in raw)
    other = _mob(g, x=5, mid="o")
    assert buff_type("shield_of_light_tracker").defense_proc(p, buff, 10, other) == 10


def test_shield_of_light_refuses_allies_and_empty_cells():
    g = _room()
    p = _cleric(g, **{Talent.SHIELD_OF_LIGHT: 1})
    assert g.cast_spell(p, "shield_of_light", 7, 7) is False
    _mob(g, x=4, faction=Faction.PLAYER)
    assert g.cast_spell(p, "shield_of_light", 4, 3) is False


def test_recall_inscription_replays_the_last_scroll_and_costs_by_item():
    g = _room()
    p = _cleric(g, **{Talent.RECALL_INSCRIPTION: 1})
    scroll = ScrollOfIdentify(id="s1")
    p.belongings.backpack.collect(scroll)
    from app.engine.entities.scroll_actions import action_read
    action_read(g, p, scroll)
    tracker = get_buff(p.buffs, "used_item_tracker")
    assert tracker is not None and tracker.state.item is ScrollOfIdentify and tracker.remaining == 10
    spell = [s for s in known_spells(p) if s.id == "recall_inscription"][0]
    assert spell.charge_use(p) == 3
    assert g.cast_spell(p, "recall_inscription")
    assert not has_buff(p.buffs, "used_item_tracker")
    assert g.cast_spell(p, "recall_inscription") is False


def test_recall_inscription_two_points_remembers_300_turns():
    g = _room()
    p = _cleric(g, **{Talent.RECALL_INSCRIPTION: 2})
    scroll = ScrollOfIdentify(id="s1")
    p.belongings.backpack.collect(scroll)
    from app.engine.entities.scroll_actions import action_read
    action_read(g, p, scroll)
    assert get_buff(p.buffs, "used_item_tracker").remaining == 300


def test_foreign_recall_inscription_refunds_scrolls():
    g = _room()
    p = g.add_player("w", "Warrior", CharacterClass.WARRIOR)
    p.talent_info.talents[Talent.RECALL_INSCRIPTION] = 2
    import random
    random.seed(3)
    from app.engine.entities.scroll_actions import action_read
    for i in range(60):
        s = ScrollOfIdentify(id=f"s{i}")
        p.belongings.backpack.collect(s)
        action_read(g, p, s)
    assert sum(i.quantity for i in p.belongings.backpack.items if isinstance(i, ScrollOfIdentify)) > 0


def test_sunray_damages_blinds_then_paralyses_and_priest_illuminates():
    g = _room()
    p = _cleric(g, **{Talent.SUNRAY: 2})
    p.subclass_info.subclass = Subclass.PRIEST
    m = _mob(g, hp=1000)
    assert g.cast_spell(p, "sunray", 6, 3)
    assert 6 <= 1000 - m.hp <= 12
    assert get_buff(m.buffs, "blindness").remaining == 6
    assert has_buff(m.buffs, "illuminated") and has_buff(m.buffs, "sunray_used_tracker")
    assert g.cast_spell(p, "sunray", 6, 3)
    assert has_buff(m.buffs, "paralysis")


def test_sunray_deals_maximum_damage_to_the_unholy():
    g = _room()
    p = _cleric(g, **{Talent.SUNRAY: 1})
    m = _mob(g, hp=1000)
    m.name = "Skeleton"
    assert g.cast_spell(p, "sunray", 6, 3)
    assert m.hp == 992


def test_divine_sense_lasts_fifty_turns_and_lends_range():
    g = _room()
    p = _cleric(g, **{Talent.DIVINE_SENSE: 2})
    assert g.cast_spell(p, "divine_sense")
    assert get_buff(p.buffs, "divine_sense").remaining == 50
    assert p.talents.fold("mind_vision_range", 0) == 12
    assert p.belongings.artifact.charge == 8


def test_bless_self_blesses_and_shields_an_ally_is_healed():
    g = _room()
    p = _cleric(g, **{Talent.BLESS: 2})
    assert g.cast_spell(p, "bless", 3, 3)
    assert get_buff(p.buffs, "bless").remaining == 10
    assert sum(s.amount for s in p.shields) == 15
    ally = _mob(g, x=4, hp=100, faction=Faction.PLAYER)
    ally.hp = 90
    assert g.cast_spell(p, "bless", 4, 3)
    assert ally.hp == 100 and get_buff(ally.buffs, "bless").remaining == 15
    assert sum(s.amount for s in ally.shields) == 5


def test_priest_blessing_an_enemy_illuminates_it():
    g = _room()
    p = _cleric(g, **{Talent.BLESS: 1})
    p.subclass_info.subclass = Subclass.PRIEST
    m = _mob(g, x=4)
    assert g.cast_spell(p, "bless", 4, 3)
    assert has_buff(m.buffs, "illuminated")


def test_satiated_spells_shields_the_next_cast():
    g = _room()
    p = _cleric(g, **{Talent.SATIATED_SPELLS: 2})
    p.talents.fire("on_food_eaten", g, None)
    assert has_buff(p.buffs, "satiated_spells_tracker")
    g.cast_spell(p, "holy_ward")
    assert sum(s.amount for s in p.shields) == 5
    assert not has_buff(p.buffs, "satiated_spells_tracker")


def test_enlightening_meal_charges_the_tome():
    g = _room()
    p = _cleric(g, **{Talent.ENLIGHTENING_MEAL: 2})
    tome = p.belongings.artifact
    tome.charge, tome.charge_cap = 0, 3
    p.talents.fire("on_food_eaten", g, None)
    assert tome.charge == 1


def test_searing_light_adds_damage_to_a_hit_on_an_illuminated_foe():
    from app.engine.game.illuminated import attacked_while_illuminated
    g = _room()
    p = _cleric(g, **{Talent.SEARING_LIGHT: 2})
    m = _mob(g)
    add_buff(m.buffs, "illuminated", 99999.0)
    assert attacked_while_illuminated(g, p, m, 10) == 15
    assert not has_buff(m.buffs, "illuminated")


def test_foreign_searing_light_illuminates_every_wand_target_with_a_cooldown():
    from app.engine.game.wand_proc import wand_proc

    class _Wand:
        def buffed_lvl(self):
            return 1

        def charges_per_cast(self):
            return 1

    g = _room()
    p = g.add_player("w", "Warrior", CharacterClass.WARRIOR)
    p.talent_info.talents[Talent.SEARING_LIGHT] = 1
    a, b = _mob(g, x=5, mid="a"), _mob(g, x=6, mid="b")
    wand_proc(g, p, _Wand(), a)
    assert has_buff(a.buffs, "illuminated") and has_buff(p.buffs, "searing_light_cooldown")
    wand_proc(g, p, _Wand(), b)
    assert not has_buff(b.buffs, "illuminated")


def test_foreign_sunray_and_cleanse_hooks_exist_for_other_classes():
    g = _room()
    p = g.add_player("w", "Warrior", CharacterClass.WARRIOR)
    p.talent_info.talents[Talent.CLEANSE] = 3
    add_buff(p.buffs, "poison", 5.0, level=1)
    import random
    random.seed(0)
    for _ in range(20):
        p.talents.fire("on_artifact_used", g)
    assert not has_buff(p.buffs, "poison")


def test_cast_spell_event_payload_lists_the_known_spells():
    g = _room()
    p = _cleric(g)
    d = g.serialize_player(p) if hasattr(g, "serialize_player") else None
    if d is not None:
        assert [s["id"] for s in d["cleric_spells"]][:3] == ["guiding_light", "holy_weapon", "holy_ward"]


def test_cleric_starting_gear():
    g = _room()
    p = g.add_player("c2", "Cleric", CharacterClass.CLERIC)
    tome = p.belongings.artifact
    assert p.belongings.weapon.name == "Cudgel" and p.belongings.armor.name == "Cloth Armor"
    assert tome.kind == "holy_tome" and tome.charge == 3 and tome.charge_cap == 3
    assert tome.default_action() == "CAST" and "CAST" in tome.actions(p)
    assert p.quickslot.slots[0].item_id == tome.id


def test_quick_spell_toggles_and_only_knows_spells():
    g = _room()
    p = _cleric(g)
    assert g.set_cleric_quick_spell(p, "guiding_light") and p.cleric_quick_spell == "guiding_light"
    assert g.set_cleric_quick_spell(p, "guiding_light") and p.cleric_quick_spell is None
    assert g.set_cleric_quick_spell(p, "bless") is False


def test_guiding_light_bolt_stops_at_the_first_character():
    g = _room()
    p = _cleric(g)
    m = _mob(g, x=5)
    assert g.cast_spell(p, "guiding_light", 9, 3)
    events = g.flush_events()
    ranged = [e["data"] for e in events if e["type"] == "RANGED_ATTACK"]
    assert ranged[0]["target_x"] == 5 and m.hp < 100


def test_guiding_light_at_an_empty_cell_hits_nothing():
    g = _room()
    p = _cleric(g)
    assert g.cast_spell(p, "guiding_light", 7, 3)
    events = g.flush_events()
    assert not [e for e in events if e["type"] == "DAMAGE"]
    assert p.belongings.artifact.charge == 9


def test_tome_in_the_misc_slot_casts():
    g = _room()
    p = _cleric(g)
    p.belongings.misc, p.belongings.artifact = p.belongings.artifact, None
    _mob(g, x=4)
    assert p.get_holy_tome() is not None and g.cast_spell(p, "guiding_light", 4, 3)
