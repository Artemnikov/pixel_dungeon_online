from app.engine.game.constants import BRANCH_FLOOR_OFFSET, MAX_FLOOR_ID
from app.engine.game import floor_ids
from app.engine.game.floor_ids import (
    DungeonBranch,
    MainBranch,
    branch_of,
    floor_branch,
    floor_depth,
    register_branch,
)


def test_floor_branch_and_depth_split_the_id():
    assert (floor_branch(7), floor_depth(7)) == (0, 7)
    assert (floor_branch(BRANCH_FLOOR_OFFSET + 12), floor_depth(BRANCH_FLOOR_OFFSET + 12)) == (1, 12)


def test_main_branch_clamps_to_valid_floors():
    main = branch_of(5)
    assert isinstance(main, MainBranch)
    assert main.clamp(-3) == 1
    assert main.clamp(0) == 1
    assert main.clamp(13) == 13
    assert main.clamp(MAX_FLOOR_ID + 40) == MAX_FLOOR_ID


def test_branch_floor_id_composes_index_and_depth():
    class Other(DungeonBranch):
        index = 3

    assert Other().floor_id(9) == 3 * BRANCH_FLOOR_OFFSET + 9
    assert MainBranch().floor_id(9) == 9


def test_registered_branch_is_resolved_and_does_not_clamp_by_default(monkeypatch):
    monkeypatch.setattr(floor_ids, "_BRANCHES", dict(floor_ids._BRANCHES))
    class Other(DungeonBranch):
        index = 3

    register_branch(Other())
    floor_id = 3 * BRANCH_FLOOR_OFFSET + 40
    assert isinstance(branch_of(floor_id), Other)
    assert branch_of(floor_id).clamp(floor_id) == floor_id
