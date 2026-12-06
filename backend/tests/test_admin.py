import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.engine.entities.base import Position
from app.engine.entities.items.equip import Armor
from app.engine.entities.player import Player
from app.engine.manager import GameInstance
import uuid


def test_admin_player_takes_no_damage():
    player = Player(
        id="p1", name="Admin", pos=Position(x=0, y=0),
        hp=20, max_hp=20, attack=5, defense=0, faction="player",
        is_admin=True,
    )
    dmg = player.take_damage(5)
    assert dmg == 0
    assert player.hp == 20
    assert player.is_downed == False


def test_normal_player_takes_damage():
    player = Player(
        id="p2", name="Normal", pos=Position(x=0, y=0),
        hp=20, max_hp=20, attack=5, defense=0, faction="player",
        is_admin=False,
    )
    dmg = player.take_damage(5)
    assert dmg == 5
    assert player.hp == 15


def test_add_player_sets_is_admin():
    game = GameInstance("test-admin")
    player_id = str(uuid.uuid4())
    player = game.add_player(player_id, "Admin", is_admin=True)
    assert player.is_admin == True


def test_admin_get_state_shows_all_mobs():
    from app.engine.entities.player import Mob as MobEntity
    game = GameInstance("test-admin-vision")
    player_id = str(uuid.uuid4())
    player = game.add_player(player_id, "Admin", is_admin=True)

    floor = game._get_or_create_floor(player.floor_id)
    mob = MobEntity(
        id=str(uuid.uuid4()), name="FarRat",
        pos=Position(x=0, y=0),
        hp=5, max_hp=5, attack=1, defense=0, faction="dungeon",
    )
    floor.mobs[mob.id] = mob
    player.pos = Position(x=59, y=39)

    state = game.get_state(player_id)
    mob_ids = [m["id"] for m in state["mobs"]]
    assert mob.id in mob_ids, "Admin should see mobs outside normal LOS"


def test_admin_get_state_visible_tiles_is_full_grid():
    game = GameInstance("test-admin-tiles")
    player_id = str(uuid.uuid4())
    player = game.add_player(player_id, "Admin", is_admin=True)
    state = game.get_state(player_id)
    expected_count = game.width * game.height
    assert len(state["visible_tiles"]) == expected_count


def test_admin_level_up_grants_one_level():
    game = GameInstance("test-admin-lvl")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    old_level = p.level
    old_max_hp = p.max_hp
    game.admin_level_up(pid)
    assert p.level == old_level + 1
    assert p.max_hp == old_max_hp + 5
    assert p.hp == old_max_hp + 5  # healed by the level-up
    assert p.experience == 0


def test_admin_level_up_non_admin_noop():
    game = GameInstance("test-admin-lvl-na")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Normal", is_admin=False)
    old = p.level
    game.admin_level_up(pid)
    assert p.level == old


def test_admin_level_up_max_level_noop():
    game = GameInstance("test-admin-lvl-max")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    p.level = 30
    p.experience = 0
    game.admin_level_up(pid)
    assert p.level == 30


def test_admin_give_item_non_admin_noop():
    game = GameInstance("test-admin-give-na")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Normal", is_admin=False)
    before = len(p.belongings.backpack.items)
    game.admin_give_item(pid, "health_potion")
    assert len(p.belongings.backpack.items) == before


def test_admin_give_item_unknown_kind_noop():
    game = GameInstance("test-admin-give-unknown")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    before = len(p.belongings.backpack.items)
    game.admin_give_item(pid, "not_a_real_item")
    assert len(p.belongings.backpack.items) == before


def test_admin_give_item_adds_to_backpack():
    game = GameInstance("test-admin-give")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    game.admin_give_item(pid, "health_potion")
    kinds = [item.kind for item in p.belongings.backpack.items]
    assert "health_potion" in kinds


def test_admin_give_item_gold_adds_to_counter():
    game = GameInstance("test-admin-give-gold")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    starting = p.gold
    game.admin_give_item(pid, "gold")
    assert p.gold == starting + 100
    assert all(item.kind != "gold" for item in p.belongings.backpack.items)


def test_admin_give_item_drops_on_floor_when_backpack_full():
    game = GameInstance("test-admin-give-full")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    p.pos = Position(x=5, y=5)
    p.belongings.backpack.items = [
        Armor(id=str(uuid.uuid4()), name=f"Armor {i}", tier=1) for i in range(p.belongings.backpack.capacity)
    ]
    before = len(p.belongings.backpack.items)
    floor = game._get_or_create_floor(p.floor_id)
    before_dropped = {item.id for item in floor.items.values() if item.kind == "health_potion"}

    game.admin_give_item(pid, "health_potion")

    assert len(p.belongings.backpack.items) == before
    dropped = [item for item in floor.items.values() if item.kind == "health_potion" and item.id not in before_dropped]
    assert len(dropped) == 1
    assert dropped[0].pos == Position(x=5, y=5)


def test_admin_give_item_identifies_potions_and_scrolls():
    # Item browser is a testing tool: spawned potions/scrolls/rings must arrive
    # identified so the client renders their real name and type glyph.
    game = GameInstance("test-admin-give-id")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    game.admin_give_item(pid, "scroll_of_upgrade")
    state = game.get_state(pid)
    player_state = state["self_player"]
    items = {i["kind"]: i for i in player_state["inventory"]}
    assert items["scroll_of_upgrade"]["name"] == "Scroll of Upgrade"
    assert items["scroll_of_upgrade"]["level_known"] is True


def test_admin_give_item_elixir_stays_unmasked():
    # Elixirs/brews are always known (never scrambled), identify is skipped.
    game = GameInstance("test-admin-give-elixir")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    game.admin_give_item(pid, "elixir_aqua_rejuv")
    state = game.get_state(pid)
    player_state = state["self_player"]
    items = {i["kind"]: i for i in player_state["inventory"]}
    assert items["elixir_aqua_rejuv"]["name"] == "Elixir of Aquatic Rejuvenation"


def test_admin_catalog_seeds():
    from app.engine.entities.items.catalog import get_item_catalog, make_catalog_item, TRANSMUTE_GROUPS
    from app.engine.entities.items.consumables import Seed

    catalog = get_item_catalog()
    catalog_kinds = {entry["kind"] for entry in catalog}

    assert "seed" not in catalog_kinds
    assert "sungrass_seed" in catalog_kinds

    seed_item = make_catalog_item("sungrass_seed")
    assert isinstance(seed_item, Seed)
    assert seed_item.plant_type == "sungrass"
    assert seed_item.name == "Sungrass Seed"

    for seed_kind in TRANSMUTE_GROUPS["seed"]:
        assert seed_kind in catalog_kinds
        item = make_catalog_item(seed_kind)
        assert isinstance(item, Seed)
        assert item.plant_type is not None


def test_admin_set_hp_pct():
    game = GameInstance("test-admin-set-hp-pct")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    p.hp = 20
    p.max_hp = 20

    # 50% as 0.5
    game.admin_set_hp(pid, hp_pct=0.5)
    assert p.hp == 10

    # 25% as 25 (percentage 1-100)
    game.admin_set_hp(pid, hp_pct=25)
    assert p.hp == 5

    # 1% -> at least 1 HP
    game.admin_set_hp(pid, hp_pct=0.01)
    assert p.hp == 1

    # 100% -> 20 HP
    game.admin_set_hp(pid, hp_pct=1.0)
    assert p.hp == 20


def test_admin_set_hp_direct_value():
    game = GameInstance("test-admin-set-hp-val")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    p.hp = 20
    p.max_hp = 20

    game.admin_set_hp(pid, hp=7)
    assert p.hp == 7

    # Clamped to max_hp
    game.admin_set_hp(pid, hp=50)
    assert p.hp == 20

    # Clamped to minimum 1
    game.admin_set_hp(pid, hp=0)
    assert p.hp == 1


def test_admin_set_hp_non_admin_noop():
    game = GameInstance("test-admin-set-hp-na")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Normal", is_admin=False)
    p.hp = 20
    p.max_hp = 20

    game.admin_set_hp(pid, hp_pct=0.5)
    assert p.hp == 20

    game.admin_set_hp(pid, hp=5)
    assert p.hp == 20


def test_admin_set_hp_with_ring_of_might():
    from app.engine.entities.rings import RingOfMight
    game = GameInstance("test-admin-set-hp-might")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    p.hp = 20
    p.max_hp = 20

    ring = RingOfMight(level=3)
    p.belongings.ring = ring
    # get_total_max_hp() should now be higher than 20
    total_max = p.get_total_max_hp()
    assert total_max > 20

    game.admin_set_hp(pid, hp_pct=0.5)
    assert p.hp == round(total_max * 0.5)


def test_admin_set_hp_resets_is_downed():
    game = GameInstance("test-admin-set-hp-downed")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    p.is_downed = True
    p.is_alive = False
    p.death_processed = True

    game.admin_set_hp(pid, hp_pct=0.5)
    assert p.is_downed is False
    assert p.is_alive is True
    assert p.death_processed is False




def test_admin_give_potion_of_divine_inspiration():
    game = GameInstance("test-admin-give-divine-inspiration")
    pid = str(uuid.uuid4())
    p = game.add_player(pid, "Admin", is_admin=True)
    game.admin_give_item(pid, "potion_of_divine_inspiration")
    kinds = [item.kind for item in p.belongings.backpack.items]
    assert "potion_of_divine_inspiration" in kinds
