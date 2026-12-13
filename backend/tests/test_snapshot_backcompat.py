import pickle

from app.api.room_snapshot import deserialize_room_snapshot, serialize_room_snapshot
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState, RunState
from app.engine.entities.items.equip import KindOfWeapon


def test_run_state_missing_new_attributes_get_defaults():
    rs = RunState()
    rs.lab_room_count = 3
    rs.rose_dropped_petals = 5
    for attr in ("blacksmith_quest", "rose_petals_eligible", "rose_dropped_petals"):
        del rs.__dict__[attr]
    rs.__dict__["lab_room_count"] = 3

    loaded = pickle.loads(pickle.dumps(rs))

    assert isinstance(loaded.blacksmith_quest, BlacksmithQuestState)
    assert loaded.rose_petals_eligible is False
    assert loaded.rose_dropped_petals == 0
    assert loaded.lab_room_count == 3


def test_run_state_present_attributes_keep_their_values():
    rs = RunState()
    rs.blacksmith_quest.favor = 750
    rs.rose_dropped_petals = 2

    loaded = pickle.loads(pickle.dumps(rs))

    assert loaded.blacksmith_quest.favor == 750
    assert loaded.rose_dropped_petals == 2


def test_weapon_missing_enchant_hardened_defaults_to_false():
    w = KindOfWeapon(id="w1", level=3, enchantment="blazing")
    del w.__dict__["enchant_hardened"]

    loaded = pickle.loads(pickle.dumps(w))

    assert loaded.enchant_hardened is False
    assert loaded.level == 3
    assert loaded.enchantment == "blazing"
    assert loaded.id == "w1"


def test_weapon_present_enchant_hardened_is_preserved():
    w = KindOfWeapon(id="w1", enchant_hardened=True)

    assert pickle.loads(pickle.dumps(w)).enchant_hardened is True


def test_room_snapshot_without_blacksmith_quest_still_loads(game):
    del game.run_state.__dict__["blacksmith_quest"]
    del game.run_state.__dict__["rose_petals_eligible"]

    payload = serialize_room_snapshot(game, {}, [])
    loaded, _sessions, _corpses = deserialize_room_snapshot(payload)

    quest = loaded.run_state.blacksmith_quest
    assert isinstance(quest, BlacksmithQuestState)
    quest.favor += 100
    assert quest.favor == 100
    assert loaded.run_state.rose_petals_eligible is False
