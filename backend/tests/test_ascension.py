import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.consumables import Amulet
from app.engine.entities.mobs import Ghoul, Rat, Shopkeeper, Statue
from app.engine.game.ascension import base_stat_modifier
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg
from tests.conftest import make_open_game


GAME_CLASSES = [GameInstance, TurnBasedGameInstance]


def _open(cls, floor_id, width=30, height=30, game_id="asc"):
    game = make_open_game(width, height, depth=floor_id, game_id=game_id)
    if cls is not GameInstance:
        turn = cls(game_id)
        turn.players = {}
        turn.floors[floor_id] = game.floors[floor_id]
        game = turn
    return game


def _holder_on_d25_entrance(cls):
    game = _open(cls, 25)
    floor = game.floors[25]
    floor.grid[5][5] = TileType.STAIRS_UP
    floor.rebuild_flags()
    player = game.add_player("p-holder", "Holder")
    player.floor_id = 25
    player.pos = Position(x=5, y=5)
    player.add_to_inventory(Amulet(id="amulet-a"))
    game.amulet_obtained = True
    return game, floor, player


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_d25_entrance_prompts_then_confirm_starts_party_curse(cls):
    game, floor, player = _holder_on_d25_entrance(cls)
    mate = game.add_player("p-mate", "Mate")
    game.flush_events()

    game.move_entity(player.id, 0, 0)
    events = game.flush_events()
    assert [e for e in events if e["type"] == "ASCEND_PROMPT"]
    assert player.floor_id == 25 and player.pending_amulet_ascent

    game.confirm_ascend(player.id, accept=True)
    assert game.ascending and player.floor_id == 24
    assert player.has_buff("ascension") and mate.has_buff("ascension")
    assert game.highest_ascent == 24
    assert game.asc_stacks == 2.0


def test_declining_the_prompt_keeps_holder_on_d25():
    game, floor, player = _holder_on_d25_entrance(GameInstance)
    game.move_entity(player.id, 0, 0)
    game.confirm_ascend(player.id, accept=False)
    assert not game.ascending and player.floor_id == 25
    assert not player.pending_amulet_ascent


def test_non_holder_goes_up_without_prompt():
    game, floor, player = _holder_on_d25_entrance(GameInstance)
    player.belongings.backpack.items = [i for i in player.belongings.backpack.items if not isinstance(i, Amulet)]
    game.flush_events()
    game.move_entity(player.id, 0, 0)
    assert not [e for e in game.flush_events() if e["type"] == "ASCEND_PROMPT"]
    assert player.floor_id == 24 and not game.ascending


def test_turn_mode_confirm_ascend_is_free():
    game, floor, player = _holder_on_d25_entrance(TurnBasedGameInstance)
    game.move_entity(player.id, 0, 0)
    game.submit_turn_action(player.id, msg.ConfirmAscend(type="CONFIRM_ASCEND", accept=True))
    assert game.ascending and player.floor_id == 24


def _ascending_game(cls=GameInstance, floor_id=11):
    game = _open(cls, floor_id, game_id="asc-run")
    game.ascending = True
    game.highest_ascent = floor_id + 1
    player = game.add_player("p-asc", "Ascender", "mage")
    player.floor_id = floor_id
    player.pos = Position(x=1, y=1)
    game._sync_ascension_buffs()
    return game, game.floors[floor_id], player


def _mob(floor, cls, x, y, faction=Faction.DUNGEON):
    mob = cls(id=f"{cls.__name__}-{x}-{y}", pos=Position(x=x, y=y), faction=faction)
    floor.mobs[mob.id] = mob
    return mob


def test_new_floor_wipes_resettable_mobs_keeps_others_and_spawns_one_far_mob():
    game, floor, player = _ascending_game(floor_id=12)
    game.highest_ascent = 13
    rat = _mob(floor, Rat, 3, 3)
    statue = _mob(floor, Statue, 4, 4)
    keeper = _mob(floor, Shopkeeper, 6, 6, faction=Faction.PLAYER)
    keeper.type = "npc"

    game._on_player_floor_switch(player)

    assert rat.id not in floor.mobs
    assert statue.id in floor.mobs
    assert keeper.id not in floor.mobs  # highestAscent < 20 -> shopkeepers flee
    spawned = [m for m in floor.mobs.values() if m.id != statue.id]
    assert len(spawned) == 1 and spawned[0].ai_state == "wandering"
    dist = game._distance_map(floor, (player.pos.x, player.pos.y))
    assert dist[(spawned[0].pos.x, spawned[0].pos.y)] >= 12
    assert game.asc_stacks == 2.0 and game.highest_ascent == 12
    assert player.get_buff("ascension").level == 4


def test_boss_floor_heals_instead_of_adding_stacks():
    game, floor, player = _ascending_game(floor_id=20)
    game.highest_ascent = 21
    player.hp = 1
    game._on_player_floor_switch(player)
    assert game.asc_stacks == 0.0
    assert player.heal_left == player.get_total_max_hp()
    assert player.heal_flat_per_tick == 20.0


def test_revisiting_a_floor_does_not_stack_again():
    game, floor, player = _ascending_game(floor_id=12)
    game.highest_ascent = 12
    game._on_player_floor_switch(player)
    assert game.asc_stacks == 0.0


def test_stat_modifier_table_and_first_add_hp_scaling():
    game, floor, player = _ascending_game()
    rat = _mob(floor, Rat, 5, 5)
    base_hp = rat.max_hp
    assert base_stat_modifier(rat) == 10.0
    game._ascension_mob_tick(rat, floor, 11)
    assert rat.asc_mod == 10.0 and rat.max_hp == base_hp * 10

    old = _mob(floor, Ghoul, 6, 6)
    old.asc_seen = True
    hp = old.max_hp
    game._ascension_mob_tick(old, floor, 11)
    assert old.asc_mod == 1.67 and old.max_hp == hp


def test_stat_modifier_ignored_without_curse():
    game, floor, player = _ascending_game()
    game.ascending = False
    rat = _mob(floor, Rat, 5, 5)
    game._ascension_mob_tick(rat, floor, 11)
    assert rat.asc_mod == 1.0 and rat.asc_seen


def test_blocker_buff_cancels_modifier():
    game, floor, player = _ascending_game()
    rat = _mob(floor, Rat, 5, 5, faction=Faction.PLAYER)
    rat.add_buff("ascension_blocker", duration=10.0)
    assert base_stat_modifier(rat) == 1.0


def test_beckon_haste_slow_thresholds():
    game, floor, player = _ascending_game()
    far = _mob(floor, Rat, 20, 20)
    far.ai_state = "sleeping"
    game.asc_stacks = 2.0
    game._ascension_player_turn(player)
    assert far.ai_state == "wandering"
    assert game._mob_wander_targets[far.id] == (1, 1)

    from app.engine.game.ai_spd_common import mob_speed
    game.asc_stacks = 4.0
    game._ascension_mob_tick(far, floor, 11)
    assert mob_speed(far) == far.speed * 2
    far.ai_state = "hunting"
    assert mob_speed(far) == far.speed

    base = player.get_movement_speed()
    game._set_stacks(6.0)
    assert player.get_movement_speed() == min(base / 2, 1.0)


def test_damage_over_time_formula():
    game, floor, player = _ascending_game()
    game._set_stacks(10.0)
    hp = player.hp
    game._ascension_player_turn(player)
    assert player.hp == hp - 1
    assert game.asc_damage_inc[player.id] == pytest.approx(0.5)
    game._ascension_player_turn(player)
    assert player.hp == hp - 3


def test_no_damage_on_boss_floor():
    game, floor, player = _ascending_game(floor_id=15)
    game._set_stacks(12.0)
    hp = player.hp
    game._ascension_player_turn(player)
    assert player.hp == hp


def test_kills_lower_stacks():
    game, floor, player = _ascending_game()
    game._set_stacks(6.0)
    game.process_ascension_enemy_kill(_mob(floor, Rat, 5, 5), 11)
    assert game.asc_stacks == 5.0 and game.asc_stacks_lowered
    game.process_ascension_enemy_kill(_mob(floor, Ghoul, 6, 6), 11)
    assert game.asc_stacks == 4.5
    game.process_ascension_enemy_kill(_mob(floor, Statue, 7, 7), 11)
    assert game.asc_stacks == 4.5
    assert player.get_buff("ascension").level == 9


def test_quest_npcs_leave_once_ascending():
    from app.engine.entities.mobs import Imp

    game, floor, player = _ascending_game()
    imp = _mob(floor, Imp, 5, 5, faction=Faction.PLAYER)
    assert game._ascension_mob_tick(imp, floor, 11)
    assert imp.id not in floor.mobs


def test_amulet_actions_cleared_while_ascending():
    game, floor, player = _ascending_game()
    amulet = Amulet(id="am")
    player.add_to_inventory(amulet)
    assert amulet.actions(player) == []


def test_scaling_depth():
    game, floor, player = _ascending_game()
    assert game.scaling_depth(11) == 26
    game.ascending = False
    assert game.scaling_depth(11) == 11
