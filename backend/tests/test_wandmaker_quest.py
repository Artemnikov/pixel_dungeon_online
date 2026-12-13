"""Tests for the Wandmaker quest chain: Corpse Dust variant (MassGraveRoom,
CorpseDust pickup/buff, DustWraith spawner), Rotberry variant (RotGardenRoom,
RotHeart/RotLasher, RotberrySeed drop), and Ceremonial Candle variant
(RitualSiteRoom, 4-candle ritual completion, NewbornFireElemental, Embers
drop) -- all three via WandmakerClaimReward.

Seeds "2" (type 1, Corpse Dust), "0" (type 2, Ceremonial Candle), and "1"
(type 3, Rotberry) are known seeds where WandmakerQuestState rolls that
quest_type by depth 7-9 -- see run_state.WandmakerQuestState's docstring."""
import uuid

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.items.actions import action_drop
from app.engine.entities.items.union import Chest
from app.engine.entities.items.consumables import CorpseDust
from app.engine.entities.items.wands import Wand
from app.engine.entities.wandmaker_quest import DustWraith, NewbornFireElemental, RotHeart, RotLasher, Wandmaker
from app.engine.entities.wands.wandmaker_quest_items import CeremonialCandle, Embers, RotberrySeed
from app.engine.game.ai_newborn_elemental import _update_newborn_elemental
from app.engine.manager import GameInstance


def _place_corpse_dust(floor, pos: Position) -> CorpseDust:
    dust = CorpseDust(id=str(uuid.uuid4()), pos=pos)
    floor.items[dust.id] = dust
    return dust


def test_mass_grave_room_spawns_wandmaker_and_corpse_dust_chest():
    g = GameInstance("wandmaker-spawn", seed="2")
    wandmaker = None
    dust_chest = None
    for depth in (6, 7, 8, 9):
        floor = g._get_or_create_floor(depth)
        found = next((m for m in floor.mobs.values() if isinstance(m, Wandmaker)), None)
        if found:
            wandmaker = found
        chest = next(
            (i for i in floor.items.values()
             if isinstance(i, Chest) and any(isinstance(c, CorpseDust) for c in i.contents)),
            None,
        )
        if chest:
            dust_chest = chest

    assert wandmaker is not None
    assert dust_chest is not None
    quest = g.run_state.wandmaker_quest
    assert quest.spawned is True
    assert quest.wand1_index is not None
    assert quest.wand2_index is not None
    assert quest.wand1_index != quest.wand2_index


def test_npc_interact_with_wandmaker_gives_quest():
    g = GameInstance("wandmaker-give")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc

    g.npc_interact("p1", npc.id)

    quest = g.run_state.wandmaker_quest
    assert quest.given is True
    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert len(events) == 1
    assert events[0]["data"]["can_claim"] is False


def test_npc_interact_wandmaker_reminder_without_dust():
    g = GameInstance("wandmaker-reminder")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    g.run_state.wandmaker_quest.given = True

    g.npc_interact("p1", npc.id)

    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert events[-1]["data"]["can_claim"] is False
    assert "corpse dust" in events[-1]["data"]["text"].lower()


def test_npc_interact_wandmaker_offers_wands_with_dust():
    g = GameInstance("wandmaker-offer")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.wand1_index = 0
    quest.wand1_level = 2
    quest.wand2_index = 3
    quest.wand2_level = 1
    p.inventory.append(CorpseDust(id="dust1"))

    g.npc_interact("p1", npc.id)

    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert events[-1]["data"]["can_claim"] is True
    assert events[-1]["data"]["wand1"] is not None
    assert events[-1]["data"]["wand2"] is not None


def test_wandmaker_claim_reward_grants_wand_and_clears_dust():
    g = GameInstance("wandmaker-claim")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.wand1_index = 0
    quest.wand1_level = 2
    quest.wand2_index = 3
    quest.wand2_level = 1
    dust = CorpseDust(id="dust1")
    p.inventory.append(dust)
    p.add_buff("dust_ghost_spawner", duration=999999.0)
    wraith = DustWraith(id="wraith1", pos=Position(x=5, y=5))
    floor.mobs[wraith.id] = wraith

    g.wandmaker_claim_reward("p1", npc.id, "wand1")

    assert not any(isinstance(i, CorpseDust) for i in p.inventory)
    assert not p.has_buff("dust_ghost_spawner")
    assert wraith.id not in floor.mobs
    assert npc.id not in floor.mobs
    death_events = [e for e in g.events if e["type"] == "DEATH" and e["data"].get("target") == npc.id]
    assert len(death_events) == 1

    wands = [i for i in p.inventory if isinstance(i, Wand)]
    assert len(wands) == 1
    assert wands[0].cursed is False
    assert wands[0].level == 2

    reward_events = [e for e in g.events if e["type"] == "WANDMAKER_REWARD"]
    assert len(reward_events) == 1


def test_wandmaker_claim_reward_fails_without_dust():
    g = GameInstance("wandmaker-claim-fail")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.wand1_index = 0
    quest.wand1_level = 2

    g.wandmaker_claim_reward("p1", npc.id, "wand1")

    assert not any(isinstance(i, Wand) for i in p.inventory)
    reward_events = [e for e in g.events if e["type"] == "WANDMAKER_REWARD"]
    assert len(reward_events) == 0


def test_corpse_dust_pickup_attaches_buff():
    g = GameInstance("wandmaker-pickup")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    _place_corpse_dust(floor, Position(x=p.pos.x + 1, y=p.pos.y))

    g.move_entity("p1", 1, 0)

    assert any(isinstance(i, CorpseDust) for i in p.inventory)
    assert p.has_buff("dust_ghost_spawner")


def test_dust_ghost_spawner_summons_wraith_once_power_threshold_reached():
    g = GameInstance("wandmaker-spawner")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    p.inventory.append(CorpseDust(id="dust1"))
    buff = p.add_buff("dust_ghost_spawner", duration=999999.0)
    buff.level = 10  # comfortably above the 1-wraith power_needed of 1

    g._tick_dust_ghost_spawner(p)

    wraiths = [m for m in floor.mobs.values() if isinstance(m, DustWraith)]
    assert len(wraiths) == 1
    assert wraiths[0].ai_state == "hunting"
    assert buff.level == 10  # 10 + 1 (tick increment) - 1 (power_needed for the first wraith)


def test_dust_ghost_spawner_resets_power_when_dust_dropped():
    g = GameInstance("wandmaker-spawner-reset")
    p = g.add_player("p1", "Bob")
    g._get_or_create_floor(p.floor_id)
    buff = p.add_buff("dust_ghost_spawner", duration=999999.0)
    buff.level = 5

    g._tick_dust_ghost_spawner(p)  # no CorpseDust in inventory

    assert buff.level == 0


# ---------------------------------------------------------------------------
# Rotberry variant (RotGardenRoom, RotHeart/RotLasher, RotberrySeed)
# ---------------------------------------------------------------------------

def test_rot_garden_room_spawns_heart_and_lashers():
    g = GameInstance("wandmaker-rotgarden", seed="1")
    hearts = []
    lashers = []
    for depth in (6, 7, 8, 9):
        floor = g._get_or_create_floor(depth)
        hearts += [m for m in floor.mobs.values() if isinstance(m, RotHeart)]
        lashers += [m for m in floor.mobs.values() if isinstance(m, RotLasher)]

    assert len(hearts) == 1
    assert 1 <= len(lashers) <= 6
    quest = g.run_state.wandmaker_quest
    assert quest.quest_type == 3
    assert quest.spawned is True


def test_rot_heart_death_drops_rotberry_seed():
    g = GameInstance("wandmaker-heart-death")
    floor = g._get_or_create_floor(1)
    heart = RotHeart(id="heart1", pos=Position(x=5, y=5))
    floor.mobs[heart.id] = heart

    g.handle_mob_death(heart, floor, 1)

    seeds = [i for i in floor.items.values() if isinstance(i, RotberrySeed)]
    assert len(seeds) == 1
    assert seeds[0].pos == Position(x=5, y=5)


def test_rot_lasher_attack_proc_cripples_target():
    g = GameInstance("wandmaker-lasher-cripple")
    p = g.add_player("p1", "Bob")
    lasher = RotLasher(id="lasher1", pos=Position(x=5, y=5))

    lasher.attack_proc(p)

    assert p.has_buff("cripple")


def test_rot_lasher_heals_when_not_adjacent_to_enemy():
    g = GameInstance("wandmaker-lasher-heal")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    lasher = RotLasher(id="lasher1", pos=Position(x=p.pos.x + 5, y=p.pos.y), hp=50)
    floor.mobs[lasher.id] = lasher

    g.update_tick()

    assert lasher.hp == 55


def test_immovable_mob_never_chases_distant_player():
    g = GameInstance("wandmaker-immovable")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    start_pos = Position(x=p.pos.x + 5, y=p.pos.y)
    lasher = RotLasher(id="lasher1", pos=Position(x=start_pos.x, y=start_pos.y))
    floor.mobs[lasher.id] = lasher

    for _ in range(20):
        g.update_tick()

    assert lasher.pos == start_pos


def test_npc_interact_wandmaker_rotberry_reminder_and_reward():
    g = GameInstance("wandmaker-berry-dialogue")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.quest_type = 3
    quest.wand1_index = 0
    quest.wand1_level = 2
    quest.wand2_index = 3
    quest.wand2_level = 1

    g.npc_interact("p1", npc.id)
    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert events[-1]["data"]["can_claim"] is False
    assert "rotberry" in events[-1]["data"]["text"].lower()

    p.inventory.append(RotberrySeed(id="seed1"))
    g.npc_interact("p1", npc.id)
    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert events[-1]["data"]["can_claim"] is True
    assert events[-1]["data"]["wand1"] is not None


def test_wandmaker_claim_reward_rotberry_grants_wand():
    g = GameInstance("wandmaker-berry-claim")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.quest_type = 3
    quest.wand1_index = 5
    quest.wand1_level = 3
    quest.wand2_index = 7
    quest.wand2_level = 2
    p.inventory.append(RotberrySeed(id="seed1"))

    g.wandmaker_claim_reward("p1", npc.id, "wand2")

    assert not any(isinstance(i, RotberrySeed) for i in p.inventory)
    wands = [i for i in p.inventory if isinstance(i, Wand)]
    assert len(wands) == 1
    assert wands[0].level == 2
    reward_events = [e for e in g.events if e["type"] == "WANDMAKER_REWARD"]
    assert len(reward_events) == 1


def test_wandmaker_dialogue_and_reward_with_rotberry_in_velvet_pouch():
    from app.engine.entities.items.union import VelvetPouch
    g = GameInstance("wandmaker-berry-pouch")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.quest_type = 3
    quest.wand1_index = 5
    quest.wand1_level = 3
    quest.wand2_index = 7
    quest.wand2_level = 2

    p.add_to_inventory(RotberrySeed(id="seed1"))
    pouch = next(i for i in p.belongings.backpack.items if isinstance(i, VelvetPouch))
    assert pouch.contains("seed1")

    g.npc_interact("p1", npc.id)
    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert events[-1]["data"]["can_claim"] is True

    g.wandmaker_claim_reward("p1", npc.id, "wand1")
    assert not pouch.contains("seed1")
    assert any(isinstance(i, Wand) for i in p.belongings.backpack.items)


# ---------------------------------------------------------------------------
# Ceremonial Candle variant (RitualSiteRoom, NewbornFireElemental, Embers)
# ---------------------------------------------------------------------------

def test_ritual_site_room_spawns_wandmaker_and_four_candles():
    g = GameInstance("wandmaker-ritual", seed="0")
    wandmaker = None
    candle_count = 0
    ritual_pos = ritual_floor = None
    for depth in (6, 7, 8, 9):
        floor = g._get_or_create_floor(depth)
        found = next((m for m in floor.mobs.values() if isinstance(m, Wandmaker)), None)
        if found:
            wandmaker = found
        candle_count += sum(1 for i in floor.items.values() if isinstance(i, CeremonialCandle))
        for i in floor.items.values():
            if isinstance(i, Chest):
                candle_count += sum(1 for c in i.contents if isinstance(c, CeremonialCandle))

    quest = g.run_state.wandmaker_quest
    assert wandmaker is not None
    assert quest.quest_type == 2
    assert quest.spawned is True
    assert quest.ritual_pos is not None
    assert quest.ritual_floor_id is not None
    assert candle_count == 4


def _setup_ritual(g, ritual_x=10, ritual_y=10):
    g.grid = [[TileType.FLOOR for _ in range(20)] for _ in range(20)]
    floor = g._get_or_create_floor(g.current_floor_id)
    floor.rebuild_flags()
    quest = g.run_state.wandmaker_quest
    quest.ritual_pos = ritual_x + ritual_y * floor.width
    quest.ritual_floor_id = g.current_floor_id
    return floor, quest


def test_dropping_fourth_candle_completes_ritual_and_spawns_elemental():
    g = GameInstance("wandmaker-ritual-drop")
    p = g.add_player("p1", "Bob")
    floor, quest = _setup_ritual(g)
    rx, ry = 10, 10
    cardinals = [(rx, ry - 1), (rx + 1, ry), (rx, ry + 1), (rx - 1, ry)]
    for i, (cx, cy) in enumerate(cardinals[:3]):
        c = CeremonialCandle(id=f"c{i}", pos=Position(x=cx, y=cy))
        floor.items[c.id] = c

    p.pos = Position(x=cardinals[3][0], y=cardinals[3][1])
    p.floor_id = g.current_floor_id
    last_candle = CeremonialCandle(id="c3")
    p.inventory.append(last_candle)

    action_drop(g, p, last_candle)

    elementals = [m for m in floor.mobs.values() if isinstance(m, NewbornFireElemental)]
    assert len(elementals) == 1
    assert elementals[0].ai_state == "hunting"
    assert not any(isinstance(i, CeremonialCandle) for i in floor.items.values())


def test_dropping_only_three_candles_does_not_complete_ritual():
    g = GameInstance("wandmaker-ritual-incomplete")
    p = g.add_player("p1", "Bob")
    floor, quest = _setup_ritual(g)
    rx, ry = 10, 10
    cardinals = [(rx, ry - 1), (rx + 1, ry), (rx, ry + 1)]
    for i, (cx, cy) in enumerate(cardinals):
        c = CeremonialCandle(id=f"c{i}", pos=Position(x=cx, y=cy))
        floor.items[c.id] = c
    p.pos = Position(x=rx, y=ry)
    p.floor_id = g.current_floor_id

    g._check_ritual_candles(g.current_floor_id)

    assert not any(isinstance(m, NewbornFireElemental) for m in floor.mobs.values())
    assert sum(1 for i in floor.items.values() if isinstance(i, CeremonialCandle)) == 3


def test_newborn_fire_elemental_ranged_attack_burns_target():
    g = GameInstance("wandmaker-elemental-ranged")
    g.grid = [[TileType.FLOOR for _ in range(10)] for _ in range(10)]
    g._get_or_create_floor(g.current_floor_id).rebuild_flags()
    p = g.add_player("p1", "Bob")
    p.pos = Position(x=1, y=1)
    floor = g._get_or_create_floor(p.floor_id)
    elem = NewbornFireElemental(id="e1", pos=Position(x=5, y=1), ai_state="hunting", hp=100, max_hp=100)
    floor.mobs[elem.id] = elem

    fired = _update_newborn_elemental(g, elem, floor, p.floor_id)

    assert fired is True
    assert p.hp == 20
    assert p.has_buff("burning")
    assert elem.ranged_cooldown > 0


def test_newborn_fire_elemental_death_drops_embers():
    g = GameInstance("wandmaker-elemental-death")
    floor = g._get_or_create_floor(1)
    elem = NewbornFireElemental(id="e1", pos=Position(x=5, y=5))
    floor.mobs[elem.id] = elem

    g.handle_mob_death(elem, floor, 1)

    embers = [i for i in floor.items.values() if isinstance(i, Embers)]
    assert len(embers) == 1
    assert embers[0].pos == Position(x=5, y=5)


def test_npc_interact_wandmaker_ember_reminder_and_reward():
    g = GameInstance("wandmaker-ember-dialogue")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.quest_type = 2
    quest.wand1_index = 0
    quest.wand1_level = 2
    quest.wand2_index = 3
    quest.wand2_level = 1

    g.npc_interact("p1", npc.id)
    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert events[-1]["data"]["can_claim"] is False
    assert "embers" in events[-1]["data"]["text"].lower()

    p.inventory.append(Embers(id="embers1"))
    g.npc_interact("p1", npc.id)
    events = [e for e in g.events if e["type"] == "WANDMAKER_DIALOGUE"]
    assert events[-1]["data"]["can_claim"] is True


def test_wandmaker_claim_reward_ember_grants_wand():
    g = GameInstance("wandmaker-ember-claim")
    p = g.add_player("p1", "Bob")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.quest_type = 2
    quest.wand1_index = 1
    quest.wand1_level = 4
    quest.wand2_index = 2
    quest.wand2_level = 1
    p.inventory.append(Embers(id="embers1"))

    g.wandmaker_claim_reward("p1", npc.id, "wand1")

    assert not any(isinstance(i, Embers) for i in p.inventory)
    wands = [i for i in p.inventory if isinstance(i, Wand)]
    assert len(wands) == 1
    assert wands[0].level == 4
    reward_events = [e for e in g.events if e["type"] == "WANDMAKER_REWARD"]
    assert len(reward_events) == 1
