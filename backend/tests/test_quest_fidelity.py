from app.engine.dungeon.dungeon_seed import seed_for_depth
from app.engine.dungeon.spd_levelgen import terrain as spd_terrain
from app.engine.dungeon.spd_levelgen.regular_level import build_floor
from app.engine.dungeon.spd_levelgen.run_state import RunState, SPAWN_PETAL
from app.engine.dungeon.spd_random import SPDRandom
from app.engine.entities.base import Position
from app.engine.entities.items.artifacts import DriedRose, Petal
from app.engine.entities.items.consumables import CorpseDust
from app.engine.entities.mobs.npcs import GhostHeroMob
from app.engine.entities.wandmaker_quest import Wandmaker
from app.engine.game.spd_adapter import _descriptor_to_item
from app.engine.manager import GameInstance
from app.schemas.events import EVENT_MODELS


def _make_run_state(master_seed: int) -> RunState:
    rs = RunState()
    init_rng = SPDRandom()
    init_rng.push_generator(master_seed + 1)
    rs.init_for_run(init_rng)
    init_rng.pop_generator()
    return rs


def _build_single_floor(master_seed: int, depth: int, rs: RunState):
    rng = SPDRandom()
    rng.push_generator(seed_for_depth(master_seed, depth, 0))
    level, rooms = build_floor(rng, depth, rs)
    rng.pop_generator()
    return level, rooms


def test_wandmaker_claim_despawns_npc_and_emits_death():
    g = GameInstance("wm-despawn")
    p = g.add_player("p1", "Alice")
    floor = g._get_or_create_floor(p.floor_id)
    npc = Wandmaker(id="wm-1", pos=Position(x=p.pos.x + 1, y=p.pos.y))
    floor.mobs[npc.id] = npc
    quest = g.run_state.wandmaker_quest
    quest.given = True
    quest.quest_type = 1
    quest.wand1_index = 0
    quest.wand1_level = 1
    quest.wand2_index = 2
    quest.wand2_level = 2
    p.inventory.append(CorpseDust(id="dust-1"))

    g.wandmaker_claim_reward("p1", npc.id, "wand2")

    assert npc.id not in floor.mobs
    death_events = [e for e in g.events if e["type"] == "DEATH" and e["data"]["target"] == npc.id]
    assert len(death_events) == 1
    reward_events = [e for e in g.events if e["type"] == "WANDMAKER_REWARD"]
    assert len(reward_events) == 1


def test_wandmaker_event_schemas_registered():
    assert "WANDMAKER_DIALOGUE" in EVENT_MODELS
    assert "WANDMAKER_REWARD" in EVENT_MODELS
    d = EVENT_MODELS["WANDMAKER_DIALOGUE"](
        player="p1", npc="wm1", text="Hello", can_claim=True, wand1={"id": "w1"}, wand2={"id": "w2"}
    )
    assert d.can_claim is True
    r = EVENT_MODELS["WANDMAKER_REWARD"](player="p1", npc="wm1", item="w1")
    assert r.item == "w1"


def test_dried_rose_petal_spawning_in_build_floor_and_max_cap():
    seed = 12345
    rs = _make_run_state(seed)
    rs.rose_petals_eligible = True
    rs.rose_dropped_petals = 0

    # depth 8: ceil((8 // 2 - 0) / 3) = ceil(4 / 3) = 2 petals
    level, _ = _build_single_floor(seed, 8, rs)
    petals = [h for h in level.heaps.values() if SPAWN_PETAL in h.items]
    assert len(petals) == 2
    assert rs.rose_dropped_petals == 2
    for h in petals:
        assert level.map[h.pos] not in (spd_terrain.HIGH_GRASS, spd_terrain.FURROWED_GRASS)

    # Cap at 11 total dropped petals even if formula asks for more
    rs2 = _make_run_state(seed)
    rs2.rose_petals_eligible = True
    rs2.rose_dropped_petals = 10
    level2, _ = _build_single_floor(seed, 24, rs2)
    petals2 = [h for h in level2.heaps.values() if SPAWN_PETAL in h.items]
    assert len(petals2) == 1
    assert rs2.rose_dropped_petals == 11

    # Already at 11 -> 0 petals dropped
    rs3 = _make_run_state(seed)
    rs3.rose_petals_eligible = True
    rs3.rose_dropped_petals = 11
    level3, _ = _build_single_floor(seed, 24, rs3)
    petals3 = [h for h in level3.heaps.values() if SPAWN_PETAL in h.items]
    assert len(petals3) == 0


def test_dried_rose_ineligible_preserves_rng_parity():
    seed = 99999
    rs_a = _make_run_state(seed)
    rs_b = _make_run_state(seed)
    rs_b.rose_petals_eligible = False

    lvl_a, _ = _build_single_floor(seed, 6, rs_a)
    lvl_b, _ = _build_single_floor(seed, 6, rs_b)

    assert lvl_a.map == lvl_b.map
    assert list(lvl_a.heaps.keys()) == list(lvl_b.heaps.keys())
    assert [(m.cls_name, m.pos) for m in lvl_a.mobs] == [(m.cls_name, m.pos) for m in lvl_b.mobs]


def test_generation_syncs_rose_petals_only_when_identified_uncursed_and_ghost_completed():
    g = GameInstance("rose-sync", seed="42")
    p = g.add_player("p1", "Alice")
    rose = DriedRose(id="rose1", level_known=True, cursed_known=True, cursed=False)
    p.inventory.append(rose)

    # Ghost quest not completed yet -> no petals on depth 6
    f6 = g._get_or_create_floor(6)
    assert not any(isinstance(i, Petal) for i in f6.items.values())
    assert rose.dropped_petals == 0

    # Complete ghost quest -> petals spawn on depth 8 and dropped_petals syncs back
    gq = g.run_state.ghost_quest
    gq.spawned = True
    gq.processed = True
    gq.weapon_tier_category = None
    gq.armor_tier = None

    f8 = g._get_or_create_floor(8)
    petals = [i for i in f8.items.values() if isinstance(i, Petal)]
    assert len(petals) == 2
    assert rose.dropped_petals == 2

    # Cursed rose -> ineligible on depth 9
    rose.cursed = True
    f9 = g._get_or_create_floor(9)
    assert not any(isinstance(i, Petal) for i in f9.items.values())
    assert rose.dropped_petals == 2


def test_petal_pickup_with_rose_below_max_level():
    g = GameInstance("petal-upgrade")
    p = g.add_player("p1", "Alice")
    floor = g._get_or_create_floor(p.floor_id)
    rose = DriedRose(id="rose1", level=3, level_known=True, cursed_known=True)
    p.inventory.append(rose)
    petal = Petal(id="petal1", pos=Position(x=p.pos.x, y=p.pos.y))
    floor.items[petal.id] = petal

    g.pickup_floor_items(p.id)

    assert rose.level == 4
    assert rose.charge_cap == 100
    assert petal.id not in floor.items
    assert any(e["type"] == "PLAY_SOUND" and e["data"]["sound"] == "DEWDROP" for e in g.events)
    assert any(e["type"] == "MESSAGE" and "add the petal" in e["data"]["text"].lower() for e in g.events)


def test_petal_pickup_heals_summoned_ghost_and_refreshes_max_hp_next_tick():
    g = GameInstance("petal-ghost")
    p = g.add_player("p1", "Alice")
    floor = g._get_or_create_floor(p.floor_id)
    rose = DriedRose(id="rose1", level=3, level_known=True, cursed_known=True)
    p.inventory.append(rose)
    ghost = GhostHeroMob(id="gh", pos=Position(x=p.pos.x + 1, y=p.pos.y), owner_id=p.id, hp=10, max_hp=44)
    floor.mobs[ghost.id] = ghost
    rose.ghost_id = ghost.id
    petal = Petal(id="petal1", pos=Position(x=p.pos.x, y=p.pos.y))
    floor.items[petal.id] = petal

    g.pickup_floor_items(p.id)

    assert rose.level == 4
    assert ghost.hp == 18
    assert ghost.max_hp == 44

    ghost.hp = 40
    floor.items["petal2"] = Petal(id="petal2", pos=Position(x=p.pos.x, y=p.pos.y))
    g.pickup_floor_items(p.id)
    assert ghost.hp == 44

    g._refresh_ghost_hero_stats(ghost, p, floor, p.floor_id)
    assert ghost.max_hp == 20 + 8 * rose.level


def test_petal_pickup_without_summoned_ghost_upgrades_rose():
    g = GameInstance("petal-no-ghost")
    p = g.add_player("p1", "Alice")
    floor = g._get_or_create_floor(p.floor_id)
    rose = DriedRose(id="rose1", level=3, level_known=True, cursed_known=True, ghost_id="gone")
    p.inventory.append(rose)
    petal = Petal(id="petal1", pos=Position(x=p.pos.x, y=p.pos.y))
    floor.items[petal.id] = petal

    g.pickup_floor_items(p.id)

    assert rose.level == 4
    assert petal.id not in floor.items


def test_petal_pickup_with_rose_at_max_level_discards_petal():
    g = GameInstance("petal-max")
    p = g.add_player("p1", "Alice")
    floor = g._get_or_create_floor(p.floor_id)
    rose = DriedRose(id="rose1", level=10, level_known=True, cursed_known=True)
    p.inventory.append(rose)
    petal = Petal(id="petal1", pos=Position(x=p.pos.x, y=p.pos.y))
    floor.items[petal.id] = petal

    g.pickup_floor_items(p.id)

    assert rose.level == 10
    assert petal.id not in floor.items
    assert any(e["type"] == "MESSAGE" and "no room" in e["data"]["text"].lower() for e in g.events)


def test_petal_pickup_without_rose_leaves_petal_on_floor():
    g = GameInstance("petal-no-rose")
    p = g.add_player("p1", "Alice")
    floor = g._get_or_create_floor(p.floor_id)
    petal = Petal(id="petal1", pos=Position(x=p.pos.x, y=p.pos.y))
    floor.items[petal.id] = petal

    g.pickup_floor_items(p.id)

    assert petal.id in floor.items
    assert any(
        e["type"] == "MESSAGE" and e["data"].get("color") == "warning" and "no rose" in e["data"]["text"].lower()
        for e in g.events
    )


def test_petal_descriptor_maps_to_petal_item():
    assert isinstance(_descriptor_to_item(frozenset({"Petal"}), 5, 6), Petal)
