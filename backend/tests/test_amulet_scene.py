import pytest

from app.engine.entities.base import Action, Position
from app.engine.entities.buffs import add_buff
from app.engine.entities.items.consumables import Amulet
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg


GAME_CLASSES = [GameInstance, TurnBasedGameInstance]


def _setup(cls, game_id):
    game = cls(game_id)
    floor = game._get_or_create_floor(1)
    floor.mobs = {}
    player = game.add_player("p-holder", "Holder")
    amulet = Amulet(id="amulet-x", pos=Position(x=player.pos.x, y=player.pos.y))
    floor.items[amulet.id] = amulet
    return game, floor, player, amulet


def _scenes(events):
    return [e for e in events if e["type"] == "AMULET_SCENE"]


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_first_pickup_opens_scene_once(cls):
    game, floor, player, amulet = _setup(cls, "amulet-first")
    game.flush_events()

    game.pickup_floor_items(player.id)
    events = game.flush_events()
    assert game.amulet_obtained
    scenes = _scenes(events)
    assert len(scenes) == 1
    assert scenes[0]["data"] == {"show_text": True}
    assert scenes[0]["_player_id"] == player.id

    item = next(i for i in player.belongings.all_items() if isinstance(i, Amulet))
    player.belongings.backpack.items.remove(item)
    item.pos = Position(x=player.pos.x, y=player.pos.y)
    floor.items[item.id] = item
    game.pickup_floor_items(player.id)
    assert _scenes(game.flush_events()) == []


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_end_action_reopens_scene_without_text(cls):
    game, floor, player, amulet = _setup(cls, "amulet-end")
    game.pickup_floor_items(player.id)
    game.flush_events()

    assert Action.END in amulet.actions(player)
    game.execute_item_action(player.id, amulet.id, Action.END)
    scenes = _scenes(game.flush_events())
    assert [s["data"] for s in scenes] == [{"show_text": False}]


def test_end_action_hidden_while_ascending():
    game, floor, player, amulet = _setup(GameInstance, "amulet-asc")
    add_buff(player.buffs, "ascension", duration=float("inf"))
    assert amulet.actions(player) == []
    assert "Yog-Dzewa's power" in amulet.description(player)


@pytest.mark.parametrize("cls", GAME_CLASSES)
def test_scene_exit_is_party_win_and_stay_is_noop(cls):
    game, floor, player, amulet = _setup(cls, "amulet-exit")
    game.pickup_floor_items(player.id)
    game.flush_events()

    game.amulet_scene_choice(player.id, exit_game=False)
    assert not game.run_over

    game.amulet_scene_choice(player.id, exit_game=True)
    events = game.flush_events()
    victory = [e for e in events if e["type"] == "VICTORY"]
    assert len(victory) == 1 and victory[0]["data"]["kind"] == "won"
    assert game.run_over and game.game_won and not game.ascended


def test_scene_exit_rejected_without_amulet_or_while_ascending():
    game, floor, player, amulet = _setup(GameInstance, "amulet-reject")
    game.amulet_scene_choice(player.id, exit_game=True)
    assert not game.run_over

    game.pickup_floor_items(player.id)
    game.ascending = True
    game.amulet_scene_choice(player.id, exit_game=True)
    assert not game.run_over


def test_turn_mode_first_pickup_refunds_the_turn():
    game, floor, player, amulet = _setup(TurnBasedGameInstance, "amulet-refund")
    game.update_tick()
    game.submit_turn_action(player.id, msg.PickupFloor(type="PICKUP_FLOOR"))
    game.update_tick()
    assert game.amulet_obtained
    assert game.turn_state_for(player.id)["is_my_turn"]


def test_turn_mode_scene_choice_is_free():
    game, floor, player, amulet = _setup(TurnBasedGameInstance, "amulet-free")
    game.pickup_floor_items(player.id)
    game.submit_turn_action(player.id, msg.AmuletSceneChoice(type="AMULET_SCENE_CHOICE", exit=True))
    assert game.run_over


def test_victory_badges_shown_once_per_player():
    game, floor, player, amulet = _setup(GameInstance, "amulet-badges")
    mate = game.add_player("p-mate", "Mate")
    game.challenges = {"stronger_bosses"}
    game.flush_events()
    game.pickup_floor_items(player.id)
    game.execute_item_action(player.id, amulet.id, Action.END)
    badges = [(e["_player_id"], e["data"]["badge"]) for e in game.flush_events() if e["type"] == "BADGE_UNLOCKED"]
    assert sorted(badges) == sorted([(player.id, "victory"), (player.id, "champion_1"),
                                     (mate.id, "victory"), (mate.id, "champion_1")])


def test_happy_end_and_pacifist_on_surface():
    game, floor, player, amulet = _setup(GameInstance, "amulet-happy")
    game.pickup_floor_items(player.id)
    game.ascending = True
    game.flush_events()
    game.end_run_victory(player, "ascended")
    badges = [e["data"]["badge"] for e in game.flush_events() if e["type"] == "BADGE_UNLOCKED"]
    assert badges == ["happy_end", "pacifist_ascent"]
