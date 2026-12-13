# Copyright (C) 2026 ArtemNikov
#
"""Phase 4 tests for the Troll Blacksmith quest:
NPC dialogue phases (intro/active/smith/services/done), group multiplayer
MiningLevel entry/exit/completion, all 6 Blacksmith services
(pickaxe, reforge, harden, upgrade, smith/smith_choose, cashout),
and WebSocket message/event schema + dispatcher integration."""

import asyncio
import logging
import pytest
from pydantic import ValidationError

from app.api import ws_handlers  # noqa: F401
from app.api.dispatcher import dispatcher
from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState, SmithReward
from app.engine.dungeon.spd_random import SPDRandom
from app.engine.entities.base import Position
from app.engine.entities.blacksmith_quest import Blacksmith
from app.engine.entities.items.artifacts import DriedRose
from app.engine.entities.items.broken_seal import BrokenSeal
from app.engine.entities.items.consumables import DarkGold
from app.engine.entities.items.equip import (
    ArmorEnchantment,
    MailArmor,
    MeleeWeapon,
    MissileWeapon,
    ScaleArmor,
    SpiritBow,
    make_named_melee_weapon,
)
from app.engine.entities.items.union import Bag
from app.engine.entities.player import CharacterClass, Player
from app.engine.entities.rings import RingOfHaste, RingOfMight
from app.engine.entities.wands import WandOfLightning
from app.engine.game.constants import DARK_GOLD_QUEST_TARGET, is_mining_floor, mining_floor_id
from app.engine.game.mining import is_pickaxe
from app.engine.game.run_score import QUEST_BLACKSMITH
from app.schemas import CLIENT_MESSAGE_ADAPTER
from app.schemas import messages as msg
from app.schemas.events import (
    EVENT_MODELS,
    BlacksmithDialogueData,
    BlacksmithExitPromptData,
    BlacksmithMinePromptData,
    BlacksmithResultData,
)
from tests.conftest import make_game_with_floors, make_open_floor


def _make_caves_and_mine(
    depth: int = 12,
    quest_type: int = BlacksmithQuestState.CRYSTAL,
    *,
    num_players: int = 1,
    class_type: str = CharacterClass.WARRIOR,
):
    caves = make_open_floor(floor_id=depth, w=12, h=12, region="caves")
    caves.branch_exit_pos = (6, 5)
    caves.grid[5][6] = TileType.STAIRS_DOWN
    caves.rebuild_flags()

    npc = Blacksmith(id="blacksmith-1", pos=Position(x=5, y=5))
    caves.mobs[npc.id] = npc

    mine_fid = mining_floor_id(depth)
    mine = make_open_floor(floor_id=mine_fid, w=12, h=12, region="caves_crystal")
    mine.branch_entrance_pos = (4, 4)
    mine.grid[4][4] = TileType.STAIRS_UP
    mine.rebuild_flags()

    game = make_game_with_floors(caves, mine)
    quest = game.run_state.blacksmith_quest
    quest.spawned = True
    quest.depth = depth
    quest.quest_type = quest_type
    rng = SPDRandom()
    rng.push_generator(12345)
    quest.generate_rewards(rng)

    players = []
    for idx in range(num_players):
        p = Player(
            id=f"p{idx + 1}",
            name=f"Hero{idx + 1}",
            class_type=class_type,
            pos=Position(x=5, y=6) if idx == 0 else Position(x=4, y=5),
            floor_id=depth,
            hp=100,
            max_hp=100,
            strength=16,
        )
        game.players[p.id] = p
        players.append(p)

    return game, caves, mine, npc, players


def _events_of(game, event_type: str, player_id=None):
    out = []
    for ev in game.events:
        if ev["type"] != event_type:
            continue
        if player_id is not None and ev.get("_player_id") not in (None, player_id):
            continue
        out.append(ev["data"])
    return out


def _make_identified_weapon(name: str = "Longsword", level: int = 0, item_id: str = "w1", **kwargs):
    return make_named_melee_weapon(
        name,
        id=item_id,
        level=level,
        level_known=True,
        cursed=kwargs.pop("cursed", False),
        cursed_known=True,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# 1. Dialogue Phases: Intro & Active (Class Greetings + Group Pickaxe Grants)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "hero_class,expected_snippet",
    [
        (CharacterClass.WARRIOR, "tough one"),
        (CharacterClass.MAGE, "smart one"),
        (CharacterClass.ROGUE, "sneaky one"),
        (CharacterClass.HUNTRESS, "quick one"),
        (CharacterClass.DUELIST, "brave one"),
        (CharacterClass.CLERIC, "important one"),
    ],
)
def test_intro_dialogue_class_greetings_and_pickaxe(hero_class, expected_snippet):
    game, _caves, _mine, npc, [p1] = _make_caves_and_mine(
        quest_type=BlacksmithQuestState.CRYSTAL, class_type=hero_class
    )

    game.npc_interact(p1.id, npc.id)

    quest = game.run_state.blacksmith_quest
    assert quest.given is True
    assert quest.completed is False

    pick = game.player_has_pickaxe(p1)
    assert pick is not None
    assert pick.is_identified()
    assert not pick.cursed
    assert pick.level == 0

    dialogues = _events_of(game, "BLACKSMITH_DIALOGUE", p1.id)
    assert len(dialogues) == 1
    d = dialogues[0]
    assert d["phase"] == "intro"
    assert d["quest_type"] == BlacksmithQuestState.CRYSTAL
    assert d["can_enter_mine"] is True
    assert d["favor"] == 0
    assert expected_snippet in d["text"]
    assert "giant crystal" in d["text"]


def test_active_dialogue_gnoll_variant_and_group_pickaxe_grant():
    game, _caves, _mine, npc, [p1, p2] = _make_caves_and_mine(
        quest_type=BlacksmithQuestState.GNOLL, num_players=2
    )

    game.npc_interact(p1.id, npc.id)
    assert game.player_has_pickaxe(p1) is not None
    assert game.player_has_pickaxe(p2) is None
    intro_events = _events_of(game, "BLACKSMITH_DIALOGUE", p1.id)
    assert intro_events[0]["phase"] == "intro"
    assert "geomancer" in intro_events[0]["text"]

    game.flush_events()
    game.npc_interact(p2.id, npc.id)

    # Group mode: second player receives their own Pickaxe on active interaction.
    p2_pick = game.player_has_pickaxe(p2)
    assert p2_pick is not None
    assert p2_pick.id != game.player_has_pickaxe(p1).id
    active_events = _events_of(game, "BLACKSMITH_DIALOGUE", p2.id)
    assert len(active_events) == 1
    assert active_events[0]["phase"] == "active"
    assert active_events[0]["can_enter_mine"] is True
    assert "geomancer" in active_events[0]["text"]

    # Re-interacting does not duplicate Pickaxe.
    game.flush_events()
    game.npc_interact(p1.id, npc.id)
    picks = [it for it in p1.belongings.all_items() if is_pickaxe(it)]
    assert len(picks) == 1


# ---------------------------------------------------------------------------
# 2. Ladder Stepping Prompts (branch_exit_pos & branch_entrance_pos)
# ---------------------------------------------------------------------------


def test_step_branch_exit_blocked_before_given_prompt_active_blocked_after_completed():
    game, caves, _mine, npc, [p1] = _make_caves_and_mine()
    p1.pos = Position(x=6, y=6)

    # Before quest is given: blocked, stays on caves floor.
    game.move_entity(p1.id, 0, -1)
    assert (p1.pos.x, p1.pos.y) == caves.branch_exit_pos
    assert p1.floor_id == 12
    msgs = _events_of(game, "MESSAGE", p1.id)
    assert any("The way down is blocked." in m["text"] for m in msgs)
    assert not _events_of(game, "BLACKSMITH_MINE_PROMPT", p1.id)

    # Give quest, step off and back on: emits BLACKSMITH_MINE_PROMPT.
    p1.pos = Position(x=6, y=6)
    game.run_state.blacksmith_quest.given = True
    game.flush_events()
    game.move_entity(p1.id, 0, -1)
    assert p1.floor_id == 12
    prompts = _events_of(game, "BLACKSMITH_MINE_PROMPT", p1.id)
    assert len(prompts) == 1
    assert prompts[0]["player"] == p1.id
    assert prompts[0]["npc"] == npc.id
    assert prompts[0]["quest_type"] == BlacksmithQuestState.CRYSTAL
    assert "only lettin' you down der once" in prompts[0]["text"]

    # After quest completed: blocked again.
    p1.pos = Position(x=6, y=6)
    game.run_state.blacksmith_quest.completed = True
    game.flush_events()
    game.move_entity(p1.id, 0, -1)
    assert p1.floor_id == 12
    msgs = _events_of(game, "MESSAGE", p1.id)
    assert any("The way down is blocked." in m["text"] for m in msgs)
    assert not _events_of(game, "BLACKSMITH_MINE_PROMPT", p1.id)


@pytest.mark.parametrize(
    "gold_amt,boss_beaten,quest_type,expected_gold_phrase,expect_boss_warn",
    [
        (0, False, BlacksmithQuestState.CRYSTAL, "hardly got any gold", True),
        (15, False, BlacksmithQuestState.CRYSTAL, "got a lot of gold", True),
        (25, False, BlacksmithQuestState.GNOLL, "definitely more in the mine", True),
        (35, False, BlacksmithQuestState.GNOLL, "good amount of gold", True),
        (42, True, BlacksmithQuestState.CRYSTAL, "lots of gold", False),
    ],
)
def test_step_branch_entrance_exit_prompt_tiers_and_boss_warning(
    gold_amt, boss_beaten, quest_type, expected_gold_phrase, expect_boss_warn
):
    game, _caves, mine, _npc, [p1, p2] = _make_caves_and_mine(
        quest_type=quest_type, num_players=2
    )
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.started = True
    quest.boss_beaten = boss_beaten

    p1.floor_id = mine.floor_id
    p2.floor_id = mine.floor_id
    p1.pos = Position(x=4, y=5)
    p2.pos = Position(x=8, y=8)

    # Split gold across both players to verify group total is used in prompt.
    if gold_amt > 0:
        half = gold_amt // 2
        rem = gold_amt - half
        if half > 0:
            p1.belongings.backpack.collect(DarkGold(id="dg1", quantity=half))
        if rem > 0:
            p2.belongings.backpack.collect(DarkGold(id="dg2", quantity=rem))

    game.move_entity(p1.id, 0, -1)
    assert (p1.pos.x, p1.pos.y) == mine.branch_entrance_pos
    assert p1.floor_id == mine.floor_id

    prompts = _events_of(game, "BLACKSMITH_EXIT_PROMPT", p1.id)
    assert len(prompts) == 1
    pr = prompts[0]
    assert pr["dark_gold"] == gold_amt
    assert pr["dark_gold_max"] == DARK_GOLD_QUEST_TARGET
    assert pr["boss_beaten"] is boss_beaten
    assert pr["quest_type"] == quest_type
    assert expected_gold_phrase in pr["text"]
    if expect_boss_warn:
        expected_boss = "giant crystal" if quest_type == BlacksmithQuestState.CRYSTAL else "gnoll geomancer"
        assert expected_boss in pr["text"]
    else:
        assert "still down there" not in pr["text"]


# ---------------------------------------------------------------------------
# 3. Group Multiplayer Mine Entry & Exit / Completion
# ---------------------------------------------------------------------------


def test_group_mine_entry_and_exit_completion():
    game, caves, mine, _npc, [p1, p2] = _make_caves_and_mine(num_players=2)
    quest = game.run_state.blacksmith_quest

    # Cannot enter before quest is given.
    game.blacksmith_enter_mine(p1.id)
    assert p1.floor_id == 12

    quest.given = True
    game.blacksmith_enter_mine(p1.id)
    game.blacksmith_enter_mine(p2.id)

    assert quest.started is True
    assert p1.floor_id == mine.floor_id
    assert p2.floor_id == mine.floor_id
    assert (p1.pos.x, p1.pos.y) == mine.branch_entrance_pos
    assert (p2.pos.x, p2.pos.y) == mine.branch_entrance_pos
    assert game.player_has_pickaxe(p1) is not None
    assert game.player_has_pickaxe(p2) is not None

    # Equip p1's pickaxe (even cursed!) to verify forced unequip + strip on exit.
    p1_pick = game.player_has_pickaxe(p1)
    assert p1.equip_item(p1_pick.id)
    p1_pick.cursed = True
    p1_pick.cursed_known = True

    # Collect DarkGold across both players (20 + 25 = 45 -> capped at 2000 favor).
    p1.belongings.backpack.collect(DarkGold(id="dg-p1", quantity=20))
    p2.belongings.backpack.collect(DarkGold(id="dg-p2", quantity=25))
    quest.boss_beaten = True

    game.flush_events()
    game.blacksmith_exit_mine(p1.id)

    assert quest.completed is True
    assert quest.favor == 3000  # min(2000, 45*50) + 1000
    assert quest.free_pickaxe is True
    assert quest.pickaxe_available is True
    assert game.quest_scores[QUEST_BLACKSMITH] == 3000

    # Both players' DarkGold and Pickaxes are completely removed.
    for p in (p1, p2):
        assert not any(isinstance(it, DarkGold) for it in p.belongings.all_items())
        assert game.player_has_pickaxe(p) is None
        assert p.floor_id == 12
        assert (p.pos.x, p.pos.y) == caves.branch_exit_pos

    results = _events_of(game, "BLACKSMITH_RESULT")
    assert len(results) == 1
    res = results[0]
    assert res["action"] == "complete"
    assert res["favor"] == 3000
    assert res["dark_gold"] == 45
    assert res["boss_beaten"] is True
    assert res["free_pickaxe"] is True
    assert res["player"] == p1.id

    # Mine is now sealed: re-entry is ignored.
    game.blacksmith_enter_mine(p2.id)
    assert p2.floor_id == 12


def test_exit_mine_below_2500_favor_sets_paid_pickaxe():
    game, _caves, _mine, _npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    game.blacksmith_enter_mine(p1.id)
    sub_bag = Bag(id="sub-bag-1", name="Pouch")
    sub_bag.items.append(DarkGold(id="dg-sub", quantity=4))
    p1.belongings.backpack.items.append(sub_bag)
    p1.belongings.backpack.collect(DarkGold(id="dg1", quantity=6))
    quest.boss_beaten = False

    game.blacksmith_exit_mine(p1.id)
    assert quest.completed is True
    assert quest.favor == 500  # (4 + 6) * 50
    assert quest.free_pickaxe is False
    assert quest.pickaxe_available is True
    assert not any(isinstance(it, DarkGold) for it in p1.belongings.all_items())


def test_blacksmith_leaves_on_ascension():
    game, caves, _mine, npc, [_p1] = _make_caves_and_mine()
    game.ascending = True
    gone = game._ascension_mob_tick(npc, caves, caves.floor_id)
    assert gone is True
    assert npc.id not in caves.mobs
    assert npc.is_alive is False


# ---------------------------------------------------------------------------
# 4. Blacksmith Services: Pickaxe, Reforge, Harden, Upgrade, Smith, Cashout
# ---------------------------------------------------------------------------


def test_service_pickaxe_free_and_paid():
    # Free pickaxe (>= 2500 favor)
    game, _caves, _mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 2500
    quest.free_pickaxe = True
    quest.pickaxe_available = True

    game.blacksmith_action(p1.id, npc.id, "pickaxe")
    assert quest.favor == 2500
    assert quest.pickaxe_available is False
    assert game.player_has_pickaxe(p1) is not None
    assert any(s["sound"] == "EVOKE" for s in _events_of(game, "PLAY_SOUND"))
    # Cannot claim pickaxe twice.
    game.flush_events()
    game.blacksmith_action(p1.id, npc.id, "pickaxe")
    assert not _events_of(game, "BLACKSMITH_RESULT", p1.id)

    # Paid pickaxe (250 favor)
    game2, _c2, _m2, npc2, [p2] = _make_caves_and_mine()
    q2 = game2.run_state.blacksmith_quest
    q2.given = True
    q2.completed = True
    q2.favor = 200
    q2.free_pickaxe = False
    q2.pickaxe_available = True

    # Insufficient favor -> rejected
    game2.blacksmith_action(p2.id, npc2.id, "pickaxe")
    assert q2.pickaxe_available is True
    assert game2.player_has_pickaxe(p2) is None

    q2.favor = 250
    game2.blacksmith_action(p2.id, npc2.id, "pickaxe")
    assert q2.favor == 0
    assert q2.pickaxe_available is False
    assert game2.player_has_pickaxe(p2) is not None
    dialogues = _events_of(game2, "BLACKSMITH_DIALOGUE", p2.id)
    assert dialogues[-1]["phase"] == "done"


def test_service_reforge_rules_cost_scaling_seal_drop_and_preservation():
    game, caves, _mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 3000

    # Enchanted high-level weapon (+6) keeps its good enchant on reforge.
    w_high = _make_identified_weapon("Longsword", level=6, item_id="ls-high", enchantment="blazing")
    w_low = _make_identified_weapon("Longsword", level=1, item_id="ls-low")
    w_other = _make_identified_weapon("Battle Axe", level=0, item_id="axe-1")
    w_unid = make_named_melee_weapon("Longsword", id="ls-unid", level=0, level_known=False, cursed_known=False)
    w_cursed = _make_identified_weapon("Longsword", level=0, item_id="ls-cursed", cursed=True)
    for w in (w_high, w_low, w_other, w_unid, w_cursed):
        p1.belongings.backpack.collect(w)

    # Rejections: same id, mismatched weapon name, unidentified, cursed
    for a, b in [
        (w_high.id, w_high.id),
        (w_high.id, w_other.id),
        (w_high.id, w_unid.id),
        (w_high.id, w_cursed.id),
    ]:
        game.blacksmith_action(p1.id, npc.id, "reforge", item_id=a, item_id_2=b)
    assert quest.favor == 3000
    assert quest.reforges == 0

    # First valid reforge (cost 500): w_low passed first, w_high second -> keeps w_high (+7) with blazing intact!
    game.blacksmith_action(p1.id, npc.id, "reforge", item_id=w_low.id, item_id_2=w_high.id)
    assert quest.favor == 2500
    assert quest.reforges == 1
    assert w_high.level == 7
    assert w_high.enchantment == "blazing"
    assert p1.belongings.get_item(w_low.id) is None
    assert p1.belongings.get_item(w_high.id) is w_high

    # Second reforge (cost 1500): tie on level keeps item1; consuming sealed equipped armor drops BrokenSeal on player tile
    # and preserves good glyph on surviving +6 armor.
    a1 = ScaleArmor(
        id="arm-1",
        level=6,
        level_known=True,
        cursed=False,
        cursed_known=True,
        enchantment=ArmorEnchantment(type="swiftness"),
    )
    a2 = ScaleArmor(id="arm-2", level=5, level_known=True, cursed=False, cursed_known=True)
    seal = BrokenSeal(id="seal-1", level=1)
    a2.affix_seal(seal)  # a2.level is now 6 (tie with a1!)
    assert a2.level == 6
    p1.belongings.backpack.collect(a1)
    p1.belongings.armor = a2  # equipped second item

    game.flush_events()
    game.blacksmith_action(p1.id, npc.id, "reforge", item_id=a1.id, item_id_2=a2.id)
    assert quest.favor == 1000  # 2500 - 1500
    assert quest.reforges == 2
    assert p1.belongings.get_item(a1.id) is a1  # tie kept item1
    assert p1.belongings.get_item(a2.id) is None
    assert p1.belongings.armor is None
    assert a1.level == 7
    assert a1.enchantment.type == "swiftness"
    assert seal.id in caves.items
    assert (caves.items[seal.id].pos.x, caves.items[seal.id].pos.y) == (p1.pos.x, p1.pos.y)

    # Third reforge requires 2500 favor -> rejected when favor == 1000.
    w_a = _make_identified_weapon("Longsword", level=0, item_id="ls-a")
    w_b = _make_identified_weapon("Longsword", level=0, item_id="ls-b")
    p1.belongings.backpack.collect(w_a)
    p1.belongings.backpack.collect(w_b)
    game.blacksmith_action(p1.id, npc.id, "reforge", item_id=w_a.id, item_id_2=w_b.id)
    assert quest.favor == 1000
    assert quest.reforges == 2


def test_service_harden_weapon_armor_cost_scaling_and_rejections():
    game, _caves, _mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 2500

    w = _make_identified_weapon("Longsword", level=1, item_id="w-1")
    a = MailArmor(id="a-1", level=1, level_known=True, cursed=False, cursed_known=True)
    ring = RingOfHaste(id="r-1", level=0, level_known=True, cursed=False, cursed_known=True)
    p1.belongings.backpack.collect(w)
    p1.belongings.backpack.collect(a)
    p1.belongings.backpack.collect(ring)

    # Non-weapon/armor rejected.
    game.blacksmith_action(p1.id, npc.id, "harden", item_id=ring.id)
    assert quest.hardens == 0
    assert quest.favor == 2500

    # Harden weapon: cost 500.
    game.blacksmith_action(p1.id, npc.id, "harden", item_id=w.id)
    assert w.enchant_hardened is True
    assert quest.hardens == 1
    assert quest.favor == 2000

    # Already hardened weapon rejected.
    game.blacksmith_action(p1.id, npc.id, "harden", item_id=w.id)
    assert quest.hardens == 1
    assert quest.favor == 2000

    # Harden armor: cost 1500.
    game.blacksmith_action(p1.id, npc.id, "harden", item_id=a.id)
    assert a.glyph_hardened is True
    assert quest.hardens == 2
    assert quest.favor == 500

    # Already hardened armor rejected.
    game.blacksmith_action(p1.id, npc.id, "harden", item_id=a.id)
    assert quest.hardens == 2
    assert quest.favor == 500


def test_service_upgrade_allows_0_and_1_rejects_2_and_scales_cost():
    game, _caves, _mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 3000

    wand = WandOfLightning(id="wand-1", level=0)
    wand.identify()
    ring = RingOfMight(id="ring-1", level=1, level_known=True, cursed=False, cursed_known=True)
    w_plus2 = _make_identified_weapon("Longsword", level=2, item_id="w-2")
    bow = SpiritBow(id="bow-1", level=0, level_known=True, cursed=False, cursed_known=True)
    rose = DriedRose(id="rose-1", level=0, level_known=True, cursed=False, cursed_known=True)
    for it in (wand, ring, w_plus2, bow, rose):
        p1.belongings.backpack.collect(it)

    # Rejects +2, SpiritBow, Artifact.
    for bad in (w_plus2, bow, rose):
        game.blacksmith_action(p1.id, npc.id, "upgrade", item_id=bad.id)
    assert quest.upgrades == 0
    assert quest.favor == 3000

    # First upgrade (cost 1000): +0 wand -> +1.
    game.blacksmith_action(p1.id, npc.id, "upgrade", item_id=wand.id)
    assert wand.level == 1
    assert quest.upgrades == 1
    assert quest.favor == 2000

    # Second upgrade (cost 2000): +1 ring -> +2.
    game.blacksmith_action(p1.id, npc.id, "upgrade", item_id=ring.id)
    assert ring.level == 2
    assert quest.upgrades == 2
    assert quest.favor == 0

    # Now ring is +2 -> even with favor restored, upgrading +2 is rejected.
    quest.favor = 5000
    game.blacksmith_action(p1.id, npc.id, "upgrade", item_id=ring.id)
    assert ring.level == 2
    assert quest.upgrades == 2


def test_service_smith_and_smith_choose_persistence_and_enchant_glyph():
    game, _caves, _mine, npc, [p1, p2] = _make_caves_and_mine(num_players=2)
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 2500
    quest.smith_rewards = [
        SmithReward("weapon", "Battle Axe", 4, 2),
        SmithReward("weapon", "Katana", 4, 2),
        SmithReward("missile", "Javelin", 4, 2),
        SmithReward("armor", "Scale Armor", 4, 2),
    ]
    quest.smith_enchant = "vampiric"
    quest.smith_glyph = "thorns"

    # Pay 2000 favor to fire up the forge.
    game.blacksmith_action(p1.id, npc.id, "smith")
    assert quest.favor == 500
    assert quest.smiths == 1
    assert quest.smith_pending is True

    dialogues = _events_of(game, "BLACKSMITH_DIALOGUE", p1.id)
    assert dialogues[-1]["phase"] == "smith"
    assert len(dialogues[-1]["smith_rewards"]) == 4
    # Enchant/glyph is NOT revealed early on preview (matches SPD WndSmith).
    assert dialogues[-1]["smith_rewards"][0].get("enchantment") is None

    # Close and re-interact: still shows "smith" pending selection!
    game.flush_events()
    game.npc_interact(p1.id, npc.id)
    reopened = _events_of(game, "BLACKSMITH_DIALOGUE", p1.id)
    assert reopened[-1]["phase"] == "smith"
    assert len(reopened[-1]["smith_rewards"]) == 4

    # Invalid index rejected.
    game.flush_events()
    game.blacksmith_action(p1.id, npc.id, "smith_choose", choice_index=9)
    assert quest.smith_pending is True
    assert quest.smith_rewards is not None

    # Choose weapon (index 0): receives +2 vampiric Battle Axe.
    game.blacksmith_action(p1.id, npc.id, "smith_choose", choice_index=0)
    assert quest.smith_pending is False
    assert quest.smith_rewards is None

    axes = [it for it in p1.belongings.all_items() if isinstance(it, MeleeWeapon) and it.name == "Battle Axe"]
    assert len(axes) == 1
    assert axes[0].level == 2
    assert axes[0].enchantment == "vampiric"
    assert axes[0].is_identified()
    assert not axes[0].cursed

    # Subsequent dialogue shows remaining 500 favor in "services" with can_smith=False.
    after_dialogues = _events_of(game, "BLACKSMITH_DIALOGUE", p1.id)
    assert after_dialogues[-1]["phase"] == "services"
    assert after_dialogues[-1]["favor"] == 500
    assert after_dialogues[-1]["can_smith"] is False

    # Also verify armor choice applies smith_glyph and missile choice builds MissileWeapon.
    quest.favor = 2000
    quest.smith_rewards = [
        SmithReward("missile", "Tomahawk", 4, 1),
        SmithReward("armor", "Scale Armor", 4, 1),
    ]
    quest.smith_pending = True
    game.blacksmith_action(p2.id, npc.id, "smith_choose", choice_index=1)
    armors = [it for it in p2.belongings.all_items() if isinstance(it, ScaleArmor)]
    assert len(armors) == 1
    assert armors[0].level == 1
    assert armors[0].enchantment.type == "thorns"
    assert armors[0].is_identified()

    quest.smith_rewards = [SmithReward("missile", "Tomahawk", 4, 1)]
    quest.smith_pending = True
    game.blacksmith_action(p2.id, npc.id, "smith_choose", choice_index=0)
    missiles = [it for it in p2.belongings.all_items() if isinstance(it, MissileWeapon) and it.name == "Tomahawk"]
    assert len(missiles) == 1
    assert missiles[0].level == 1
    assert missiles[0].enchantment == "vampiric"
    assert missiles[0].quantity == 3


def test_service_cashout_grants_gold_zeros_favor_and_transitions_to_done():
    game, _caves, _mine, npc, [p1, p2] = _make_caves_and_mine(num_players=2)
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 1250
    quest.free_pickaxe = False
    quest.pickaxe_available = True

    # Any group player can spend from shared favor pool (p2 cashes out).
    p2.gold = 100
    game.blacksmith_action(p2.id, npc.id, "cashout")

    assert p2.gold == 1350
    assert p2.gold_collected == 1250
    assert quest.favor == 0
    assert any(s["sound"] == "GOLD" for s in _events_of(game, "PLAY_SOUND"))

    dialogues = _events_of(game, "BLACKSMITH_DIALOGUE", p2.id)
    assert dialogues[-1]["phase"] == "done"
    assert dialogues[-1]["text"] == "I'm busy. Get lost!"

    # Subsequent interaction by p1 also returns "done".
    game.flush_events()
    game.npc_interact(p1.id, npc.id)
    p1_dialogues = _events_of(game, "BLACKSMITH_DIALOGUE", p1.id)
    assert len(p1_dialogues) == 1
    assert p1_dialogues[0]["phase"] == "done"
    assert p1_dialogues[0]["text"] == "I'm busy. Get lost!"


def test_blacksmith_action_rejects_out_of_range_npc():
    game, _caves, _mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 1000

    p1.pos = Position(x=0, y=0)  # distance 5 from npc at (5, 5)
    game.blacksmith_action(p1.id, npc.id, "cashout")
    assert quest.favor == 1000
    assert p1.gold == 0


# ---------------------------------------------------------------------------
# 5. WebSocket Schemas, Event Models & Dispatcher Smoke Tests
# ---------------------------------------------------------------------------


def test_ws_message_and_event_schemas():
    assert EVENT_MODELS["BLACKSMITH_DIALOGUE"] is BlacksmithDialogueData
    assert EVENT_MODELS["BLACKSMITH_MINE_PROMPT"] is BlacksmithMinePromptData
    assert EVENT_MODELS["BLACKSMITH_EXIT_PROMPT"] is BlacksmithExitPromptData
    assert EVENT_MODELS["BLACKSMITH_RESULT"] is BlacksmithResultData

    m1 = CLIENT_MESSAGE_ADAPTER.validate_python({"type": "BLACKSMITH_ENTER_MINE", "npc_id": "bs1"})
    assert isinstance(m1, msg.BlacksmithEnterMine)
    assert m1.npc_id == "bs1"

    m2 = CLIENT_MESSAGE_ADAPTER.validate_python({"type": "BLACKSMITH_EXIT_MINE"})
    assert isinstance(m2, msg.BlacksmithExitMine)

    m3 = CLIENT_MESSAGE_ADAPTER.validate_python({
        "type": "BLACKSMITH_ACTION",
        "npc_id": "bs1",
        "action": "reforge",
        "item_id": "i1",
        "item_id_2": "i2",
    })
    assert isinstance(m3, msg.BlacksmithAction)
    assert m3.action == "reforge"

    with pytest.raises(ValidationError):
        CLIENT_MESSAGE_ADAPTER.validate_python({
            "type": "BLACKSMITH_ACTION",
            "npc_id": "bs1",
            "action": "invalid_action",
        })


def test_ws_dispatcher_end_to_end_with_event_validation(caplog):
    game, _caves, mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True

    with caplog.at_level(logging.WARNING, logger="app.engine.game.events"):
        enter_msg = CLIENT_MESSAGE_ADAPTER.validate_python(
            {"type": "BLACKSMITH_ENTER_MINE", "npc_id": npc.id}
        )
        asyncio.run(dispatcher.dispatch(game, p1.id, enter_msg, None))
        assert is_mining_floor(p1.floor_id)

        p1.belongings.backpack.collect(DarkGold(id="dg-ws", quantity=10))
        exit_msg = CLIENT_MESSAGE_ADAPTER.validate_python({"type": "BLACKSMITH_EXIT_MINE"})
        asyncio.run(dispatcher.dispatch(game, p1.id, exit_msg, None))
        assert p1.floor_id == 12
        assert quest.completed is True
        assert quest.favor == 500

        p1.pos = Position(x=5, y=6)
        act_msg = CLIENT_MESSAGE_ADAPTER.validate_python(
            {"type": "BLACKSMITH_ACTION", "npc_id": npc.id, "action": "cashout"}
        )
        asyncio.run(dispatcher.dispatch(game, p1.id, act_msg, None))
        assert quest.favor == 0
        assert p1.gold == 500

        # Validate every emitted event against EVENT_MODELS directly too.
        for ev in game.events:
            model = EVENT_MODELS.get(ev["type"])
            assert model is not None, f"Unregistered event type: {ev['type']}"
            model.model_validate(ev["data"])

    assert not any("failed validation" in r.message or "Unknown event type" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# 6. Regression Tests: Proximity Guards, Group Exit LostBackpacks/Dead/Ankh,
#    smith_pending Lock & Stale-Favor Modal Refresh
# ---------------------------------------------------------------------------


def test_enter_mine_proximity_validation():
    game, caves, mine, _npc, [p1, p2, p3] = _make_caves_and_mine(num_players=3)
    quest = game.run_state.blacksmith_quest
    quest.given = True

    # Move ladder away from Blacksmith (at (5, 5)) to test each proximity clause separately.
    caves.branch_exit_pos = (10, 10)
    caves.grid[10][10] = TileType.STAIRS_DOWN
    caves.rebuild_flags()

    # p1 far from both Blacksmith and ladder -> rejected.
    p1.pos = Position(x=0, y=0)
    game.blacksmith_enter_mine(p1.id)
    assert p1.floor_id == 12
    assert quest.started is False

    # p1 standing directly on ladder (far from Blacksmith) -> allowed.
    p1.pos = Position(x=10, y=10)
    game.blacksmith_enter_mine(p1.id)
    assert p1.floor_id == mine.floor_id
    assert quest.started is True

    # p2 within Chebyshev distance 2 of Blacksmith (5, 5) -> allowed.
    p2.pos = Position(x=3, y=3)
    game.blacksmith_enter_mine(p2.id)
    assert p2.floor_id == mine.floor_id

    # p3 at Chebyshev distance 3 from Blacksmith (and not on ladder) -> rejected.
    p3.pos = Position(x=2, y=5)
    game.blacksmith_enter_mine(p3.id)
    assert p3.floor_id == 12


def test_exit_mine_proximity_validation():
    game, _caves, mine, _npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    game.blacksmith_enter_mine(p1.id)
    assert p1.floor_id == mine.floor_id

    # Distance 2 from branch_entrance_pos (4, 4) -> rejected.
    p1.pos = Position(x=6, y=4)
    game.blacksmith_exit_mine(p1.id)
    assert p1.floor_id == mine.floor_id
    assert quest.completed is False

    # Missing branch_entrance_pos -> rejected even at (4, 4).
    saved_entrance = mine.branch_entrance_pos
    mine.branch_entrance_pos = None
    p1.pos = Position(x=4, y=4)
    game.blacksmith_exit_mine(p1.id)
    assert p1.floor_id == mine.floor_id
    assert quest.completed is False

    # Distance 1 from branch_entrance_pos -> accepted.
    mine.branch_entrance_pos = saved_entrance
    p1.pos = Position(x=5, y=5)
    game.blacksmith_exit_mine(p1.id)
    assert p1.floor_id == 12
    assert quest.completed is True


def test_exit_mine_relocates_lost_backpacks_and_dead_or_pending_ankh_players():
    from app.engine.entities.items.consumables import Ankh, LostBackpack

    game, caves, mine, _npc, [p1, p2, p3] = _make_caves_and_mine(num_players=3)
    quest = game.run_state.blacksmith_quest
    quest.given = True
    for p in (p1, p2, p3):
        p.pos = Position(x=5, y=6)
        game.blacksmith_enter_mine(p.id)

    # p1 alive at ladder with 5 DarkGold.
    p1.pos = Position(x=4, y=4)
    p1.belongings.backpack.collect(DarkGold(id="dg-p1", quantity=5))

    # p2 dead on mine with a LostBackpack holding DarkGold + Pickaxe + Longsword.
    p2.pos = Position(x=9, y=9)
    p2.is_alive = False
    p2.is_downed = True
    p2.add_buff("lost_inventory", duration=1.0e9, level=1)
    p2_pick = game.player_has_pickaxe(p2)
    p2.belongings.backpack.detach_all(p2_pick.id)
    sword = _make_identified_weapon("Longsword", level=1, item_id="bp-sword")
    bp_p2 = LostBackpack(
        id="bp-p2",
        pos=Position(x=9, y=9),
        owner_id=p2.id,
        stored_items=[DarkGold(id="dg-bp2", quantity=10), p2_pick, sword],
        quickslot_map={p2_pick.id: 0, sword.id: 1},
    )
    mine.items[bp_p2.id] = bp_p2

    # p3 awaiting ankh_choice on mine carrying 5 DarkGold + Pickaxe + Ankh,
    # plus a LostBackpack containing ONLY DarkGold + Pickaxe (emptied on exit).
    p3.pos = Position(x=10, y=10)
    p3.is_alive = False
    p3.is_downed = True
    p3.pending_ankh = True
    p3.add_buff("lost_inventory", duration=1.0e9, level=1)
    p3.belongings.backpack.collect(DarkGold(id="dg-p3", quantity=5))
    p3.belongings.backpack.collect(Ankh(id="ankh-p3", blessed=False))
    bp_p3 = LostBackpack(
        id="bp-p3",
        pos=Position(x=10, y=10),
        owner_id=p3.id,
        stored_items=[
            DarkGold(id="dg-bp3", quantity=3),
            make_named_melee_weapon("Pickaxe", id="bp3-pick"),
        ],
    )
    mine.items[bp_p3.id] = bp_p3

    game.blacksmith_exit_mine(p1.id)

    assert quest.completed is True
    # 5 (p1) + 10 (bp_p2) + 5 (p3) + 3 (bp_p3) = 23 -> 1150 favor
    assert quest.favor == 1150

    # No LostBackpacks left on MiningLevel.
    assert not any(isinstance(it, LostBackpack) for it in mine.items.values())

    # p2's non-empty LostBackpack relocated to caves at branch_exit_pos with only sword.
    assert bp_p2.id in caves.items
    relocated = caves.items[bp_p2.id]
    assert (relocated.pos.x, relocated.pos.y) == caves.branch_exit_pos
    assert [it.id for it in relocated.stored_items] == [sword.id]
    assert p2_pick.id not in relocated.quickslot_map
    assert sword.id in relocated.quickslot_map

    # p3's emptied LostBackpack deleted and lost_inventory buff cleared.
    assert bp_p3.id not in caves.items
    assert not p3.has_buff("lost_inventory")

    # All 3 players (living, dead, and pending-Ankh) relocated to caves at branch_exit_pos.
    for p in (p1, p2, p3):
        assert p.floor_id == 12
        assert (p.pos.x, p.pos.y) == caves.branch_exit_pos
        assert not any(isinstance(it, DarkGold) for it in p.belongings.all_items())
        assert game.player_has_pickaxe(p) is None


def test_resurrect_and_ankh_choice_on_sealed_mining_floor_spawn_at_branch_exit():
    from app.engine.entities.items.consumables import Ankh, LostBackpack
    from app.engine.entities.player import Difficulty

    game, caves, mine, _npc, [p1, p2] = _make_caves_and_mine(num_players=2)
    game.difficulty = Difficulty.EASY
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True

    # p1 somehow dead on sealed mining floor -> resurrect_player moves to caves branch_exit_pos.
    p1.floor_id = mine.floor_id
    p1.pos = Position(x=7, y=7)
    p1.is_alive = False
    p1.is_downed = True
    assert game.resurrect_player(p1.id) is True
    assert p1.is_alive is True
    assert p1.floor_id == 12
    assert (p1.pos.x, p1.pos.y) == caves.branch_exit_pos

    # p2 somehow pending_ankh on sealed mining floor -> ankh_choice moves hero & LostBackpack to caves.
    p2.floor_id = mine.floor_id
    p2.pos = Position(x=8, y=8)
    p2.is_alive = False
    p2.is_downed = True
    p2.pending_ankh = True
    w1 = _make_identified_weapon("Longsword", item_id="keep-1")
    w2 = _make_identified_weapon("Battle Axe", item_id="keep-2")
    w3 = _make_identified_weapon("Dagger", item_id="drop-3")
    p2.belongings.backpack.collect(Ankh(id="ankh-sealed", blessed=False))
    p2.belongings.backpack.collect(w1)
    p2.belongings.backpack.collect(w2)
    p2.belongings.backpack.collect(w3)

    assert game.ankh_choice(p2.id, [w1.id, w2.id]) is True
    assert p2.is_alive is True
    assert p2.floor_id == 12
    assert (p2.pos.x, p2.pos.y) == caves.branch_exit_pos
    assert not any(isinstance(it, LostBackpack) for it in mine.items.values())
    caves_bps = [it for it in caves.items.values() if isinstance(it, LostBackpack) and it.owner_id == p2.id]
    assert len(caves_bps) == 1
    assert (caves_bps[0].pos.x, caves_bps[0].pos.y) == caves.branch_exit_pos
    assert [it.id for it in caves_bps[0].stored_items] == [w3.id]


def test_smith_pending_locks_other_actions_and_refreshes_modal():
    game, _caves, _mine, npc, [p1, p2] = _make_caves_and_mine(num_players=2)
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 3000
    quest.pickaxe_available = True
    quest.smith_rewards = [
        SmithReward("weapon", "Battle Axe", 4, 2),
        SmithReward("armor", "Scale Armor", 4, 2),
    ]

    w1 = _make_identified_weapon("Longsword", level=0, item_id="sw1")
    w2 = _make_identified_weapon("Longsword", level=0, item_id="sw2")
    p2.belongings.backpack.collect(w1)
    p2.belongings.backpack.collect(w2)

    # p1 starts smithing -> smith_pending = True, favor = 1000.
    game.blacksmith_action(p1.id, npc.id, "smith")
    assert quest.smith_pending is True
    assert quest.favor == 1000

    # Every non-smith_choose action from p2 is rejected and re-emits the "smith" dialogue.
    for action, kwargs in [
        ("cashout", {}),
        ("pickaxe", {}),
        ("upgrade", {"item_id": w1.id}),
        ("harden", {"item_id": w1.id}),
        ("reforge", {"item_id": w1.id, "item_id_2": w2.id}),
        ("smith", {}),
    ]:
        game.flush_events()
        game.blacksmith_action(p2.id, npc.id, action, **kwargs)
        assert quest.favor == 1000
        assert not _events_of(game, "BLACKSMITH_RESULT", p2.id)
        dialogues = _events_of(game, "BLACKSMITH_DIALOGUE", p2.id)
        assert len(dialogues) == 1
        assert dialogues[0]["phase"] == "smith"

    assert p2.gold == 0
    assert quest.pickaxe_available is True


def test_stale_favor_or_pickaxe_or_smith_rewards_reemits_dialogue():
    game, _caves, _mine, npc, [p1, p2] = _make_caves_and_mine(num_players=2)
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 500
    quest.free_pickaxe = False
    quest.pickaxe_available = True

    w1 = _make_identified_weapon("Longsword", level=0, item_id="stale-w1")
    w2 = _make_identified_weapon("Longsword", level=0, item_id="stale-w2")
    p2.belongings.backpack.collect(w1)
    p2.belongings.backpack.collect(w2)

    # p1 claims pickaxe (costs 250 -> favor now 250, pickaxe_available = False).
    game.blacksmith_action(p1.id, npc.id, "pickaxe")
    assert quest.favor == 250
    assert quest.pickaxe_available is False

    # p2 sends stale pickaxe action -> rejected, re-emits refreshed services dialogue.
    game.flush_events()
    game.blacksmith_action(p2.id, npc.id, "pickaxe")
    assert not _events_of(game, "BLACKSMITH_RESULT", p2.id)
    d_pick = _events_of(game, "BLACKSMITH_DIALOGUE", p2.id)
    assert len(d_pick) == 1
    assert d_pick[0]["phase"] == "services"
    assert d_pick[0]["pickaxe_available"] is False
    assert d_pick[0]["favor"] == 250

    # p1 cashes out remaining 250 -> favor now 0.
    game.blacksmith_action(p1.id, npc.id, "cashout")
    assert quest.favor == 0

    # p2 sends stale actions -> all rejected and re-emit refreshed "done" dialogue.
    for action, kwargs in [
        ("cashout", {}),
        ("reforge", {"item_id": w1.id, "item_id_2": w2.id}),
        ("harden", {"item_id": w1.id}),
        ("upgrade", {"item_id": w1.id}),
        ("smith", {}),
        ("smith_choose", {"choice_index": 0}),
    ]:
        game.flush_events()
        game.blacksmith_action(p2.id, npc.id, action, **kwargs)
        assert not _events_of(game, "BLACKSMITH_RESULT", p2.id)
        dialogues = _events_of(game, "BLACKSMITH_DIALOGUE", p2.id)
        assert len(dialogues) == 1
        assert dialogues[0]["phase"] == "done"
        assert dialogues[0]["favor"] == 0



def test_blacksmith_upgrade_and_reforge_keep_the_degrade_buff():
    game, _caves, _mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 5000
    p1.add_buff("degrade", duration=30.0, level=1)

    w1 = _make_identified_weapon("Longsword", level=0, item_id="ls-1")
    w2 = _make_identified_weapon("Longsword", level=1, item_id="ls-2")
    wand = WandOfLightning(id="wand-d", level=0)
    wand.identify()
    for it in (w1, w2, wand):
        p1.belongings.backpack.collect(it)

    game.blacksmith_action(p1.id, npc.id, "upgrade", item_id=wand.id)
    assert quest.upgrades == 1
    assert wand.level == 1
    assert p1.has_buff("degrade")

    game.blacksmith_action(p1.id, npc.id, "reforge", item_id=w1.id, item_id_2=w2.id)
    assert quest.reforges == 1
    assert p1.has_buff("degrade")


def test_scroll_of_upgrade_still_detaches_degrade():
    from app.engine.entities.scroll_actions import _apply_upgrade_target

    game, _caves, _mine, _npc, [p1] = _make_caves_and_mine()
    p1.add_buff("degrade", duration=30.0, level=1)
    w = _make_identified_weapon("Longsword", level=0, item_id="ls-s")
    _apply_upgrade_target(game, p1, w)
    assert w.level == 1
    assert not p1.has_buff("degrade")


# ---------------------------------------------------------------------------
# Quest state transitions and services payload eligibility lists
# ---------------------------------------------------------------------------


def test_quest_cost_spend_and_complete():
    quest = BlacksmithQuestState()
    assert [quest.cost(a) for a in ("pickaxe", "reforge", "harden", "upgrade", "smith")] == [
        250, 500, 500, 1000, 2000,
    ]

    quest.favor = 10000
    assert quest.spend("reforge") == 500
    assert quest.spend("reforge") == 1500
    assert quest.reforges == 2
    assert quest.spend("harden") == 500
    assert quest.cost("harden") == 1500
    assert quest.spend("upgrade") == 1000
    assert quest.cost("upgrade") == 2000
    assert quest.spend("smith") == 2000
    assert quest.smiths == 1 and quest.smith_pending is True
    quest.pickaxe_available = True
    assert quest.spend("pickaxe") == 250
    assert quest.pickaxe_available is False
    assert quest.favor == 10000 - 500 - 1500 - 500 - 1000 - 2000 - 250

    quest.free_pickaxe = True
    assert quest.cost("pickaxe") == 0


@pytest.mark.parametrize(
    "gold,boss,favor,free",
    [(0, False, 0, False), (10, False, 500, False), (40, False, 2000, False),
     (40, True, 3000, True), (5, True, 1250, False)],
)
def test_quest_complete_favor_formula(gold, boss, favor, free):
    quest = BlacksmithQuestState()
    if boss:
        quest.mark_boss_beaten()
    assert quest.complete(gold) == favor
    assert quest.favor == favor
    assert quest.free_pickaxe is free
    assert quest.pickaxe_available is True
    assert quest.completed is True


def test_services_dialogue_lists_only_acceptable_item_ids():
    game, _caves, _mine, npc, [p1] = _make_caves_and_mine()
    quest = game.run_state.blacksmith_quest
    quest.given = True
    quest.completed = True
    quest.favor = 5000

    sword1 = _make_identified_weapon("Longsword", level=0, item_id="s1")
    sword2 = _make_identified_weapon("Longsword", level=1, item_id="s2")
    lonely = _make_identified_weapon("Shortsword", level=2, item_id="lonely")
    cursed = _make_identified_weapon("Longsword", level=0, item_id="cursed", cursed=True)
    unknown = make_named_melee_weapon(
        "Longsword", id="unknown", level=0, level_known=False, cursed=False, cursed_known=False
    )
    ring = RingOfHaste(id="r-1", level=0, level_known=True, cursed=False, cursed_known=True)
    for it in (sword1, sword2, lonely, cursed, unknown, ring):
        p1.belongings.backpack.collect(it)
    sword2.enchant_hardened = True

    game.events.clear()
    game._emit_blacksmith_dialogue(p1, npc)
    d = _events_of(game, "BLACKSMITH_DIALOGUE")[-1]

    assert d["phase"] == "services"
    assert d["dark_gold_max"] == 40
    assert set(d["reforge_item_ids"]) == {"s1", "s2"}
    assert set(d["harden_item_ids"]) == {"s1", "lonely"}
    assert set(d["upgrade_item_ids"]) == {"s1", "s2", "r-1"}
    for ids in (d["reforge_item_ids"], d["harden_item_ids"], d["upgrade_item_ids"]):
        assert "cursed" not in ids and "unknown" not in ids
    BlacksmithDialogueData.model_validate(d)

    quest.favor = 5000
    for item_id in d["harden_item_ids"]:
        before = quest.hardens
        game.blacksmith_action(p1.id, npc.id, "harden", item_id=item_id)
        assert quest.hardens == before + 1
    for item_id in ("cursed", "unknown", "r-1", "s2"):
        before = quest.hardens
        game.blacksmith_action(p1.id, npc.id, "harden", item_id=item_id)
        assert quest.hardens == before
