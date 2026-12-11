"""ShadowAlly.defenseProc: Cloned Armor's Armor.proc stacks with the Aura of Protection's own Armor.proc, so the
Holy Ward blocks twice."""

import pytest

from app.engine.entities.items.equip import ClothArmor
from app.engine.entities.talent_enum import Talent
from app.engine.systems import combat
from tests.test_shadow_clone import _pts, _rat, _room, _rogue, _summon
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance
from app.engine.game.constants import TICK_DURATION


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def setup(request):
    g, floor = _room(request.param)
    p = _rogue(g)
    if isinstance(g, TurnBasedGameInstance):
        g.update_tick(TICK_DURATION)
    clone = _summon(g, floor, p)
    p.belongings.armor = ClothArmor()
    p.talent_info.talents[Talent.AURA_OF_PROTECTION] = 1
    p.add_buff("aura_of_protection", duration=50.0)
    p.add_buff("holy_ward", duration=50.0)
    foe = _rat(g, floor, 6, 5)
    return g, floor, p, clone, foe


def _hit(g, floor, clone, foe):
    return combat.defense_proc_stage(clone, foe, 20, floor.mobs, clone.pos.x, clone.pos.y, floor=floor, game=g)


def test_without_cloned_armor_the_ward_blocks_once(setup):
    g, floor, p, clone, foe = setup
    from app.engine.game.cleric_spells_t3 import aura_holy_ward_block
    block = aura_holy_ward_block(g, clone)
    assert block > 0
    assert _hit(g, floor, clone, foe) == 20 - block


def test_with_cloned_armor_the_ward_blocks_twice(setup):
    g, floor, p, clone, foe = setup
    from app.engine.game.cleric_spells_t3 import aura_holy_ward_block
    block = aura_holy_ward_block(g, clone)
    _pts(p, **{Talent.CLONED_ARMOR: 4})
    assert _hit(g, floor, clone, foe) == 20 - 2 * block
