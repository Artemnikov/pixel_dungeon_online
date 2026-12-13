from app.engine.entities.base import Position
from app.engine.entities.mobs.sewers import Rat
from app.engine.entities.wands import WandOfCorruption
from app.engine.entities.wands.base import ZapContext
from tests.conftest import make_open_game


def _zap(depth, hp, level):
    g = make_open_game(12, 12, depth)
    floor = g._get_or_create_floor(depth)
    p = g.add_player("p1", "Hero")
    p.floor_id = depth
    p.pos = Position(x=8, y=5)
    mob = g._spawn_mob_at(Rat, 5, 5, depth)
    mob.hp = hp
    floor.mobs[mob.id] = mob
    before = {b.type for b in mob.buffs}
    wand = WandOfCorruption(id="w", level=level)
    ctx = ZapContext(p, mob.pos.x, mob.pos.y, mob, 0, True, False, False, floor, depth,
                     floor.mobs, {}, g.add_event, g, lambda ch: None)
    wand.handle_zap(ctx)
    return p, mob, before


def test_zap_corrupts_a_weak_mob_without_raising():
    p, mob, _ = _zap(1, 1, 30)
    assert mob.has_buff("corruption")
    assert mob.faction == p.faction


def test_zap_debuffs_a_healthy_mob_on_a_deep_floor_without_raising():
    _, mob, before = _zap(25, 8, 0)
    assert not mob.has_buff("corruption")
    assert {b.type for b in mob.buffs} - before
