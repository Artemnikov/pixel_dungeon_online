from typing import Dict

from app.engine.game.constants import BRANCH_FLOOR_OFFSET, MAX_FLOOR_ID


def floor_branch(floor_id: int) -> int:
    return floor_id // BRANCH_FLOOR_OFFSET


def floor_depth(floor_id: int) -> int:
    return floor_id % BRANCH_FLOOR_OFFSET


class DungeonBranch:
    index: int = 0
    mineable: bool = False
    allows_teleport: bool = True
    keeps_pickaxe: bool = False
    counts_toward_exploration: bool = True

    def floor_id(self, depth: int) -> int:
        return self.index * BRANCH_FLOOR_OFFSET + depth

    def clamp(self, floor_id: int) -> int:
        return floor_id


class MainBranch(DungeonBranch):
    index = 0

    def clamp(self, floor_id: int) -> int:
        return max(1, min(MAX_FLOOR_ID, floor_id))


class MiningBranch(DungeonBranch):
    index = 1
    mineable = True
    allows_teleport = False
    keeps_pickaxe = True
    counts_toward_exploration = False


_BRANCHES: Dict[int, DungeonBranch] = {}


def register_branch(branch: DungeonBranch) -> None:
    _BRANCHES[branch.index] = branch


def branch_of(floor_id: int) -> DungeonBranch:
    return _BRANCHES[floor_branch(floor_id)]


register_branch(MainBranch())
register_branch(MiningBranch())
