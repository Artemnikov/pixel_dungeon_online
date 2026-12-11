import { getTileDescriptor } from '../constants.js';

export function resolveTapAction({ tileX, tileY, playerTile, mobs, grid, playerFaction, talentLevels }) {
  if (!playerTile) {
    return { type: 'TAP_CELL', x: tileX, y: tileY };
  }

  const px = Math.round(playerTile.x);
  const py = Math.round(playerTile.y);
  const dx = tileX - px;
  const dy = tileY - py;
  const chebyshev = Math.max(Math.abs(dx), Math.abs(dy));

  if (chebyshev === 0) {
    return { type: 'WAIT' };
  }

  if (chebyshev <= 1) {
    const npc = mobs && Object.values(mobs).find(
      m => m.type === 'npc' && Math.round(m.pos.x) === tileX && Math.round(m.pos.y) === tileY
    );
    if (npc) {
      return { type: 'NPC_INTERACT', npc_id: npc.id };
    }
    const tile = grid?.[tileY]?.[tileX];
    const tileBlocker = getTileDescriptor(tile).onInteract(tile);
    if (tileBlocker?.action === 'open-alchemy') {
      return { type: 'OPEN_ALCHEMY' };
    }
  }

  const allyWarpRange = 2 * (talentLevels?.ally_warp || 0);
  const perfectCopyRange = talentLevels?.perfect_copy || 0;
  if (chebyshev > 1 && chebyshev <= Math.max(allyWarpRange, perfectCopyRange) && mobs) {
    const ally = Object.values(mobs).find(
      m => m.is_alive !== false && m.type !== 'npc' && m.faction === playerFaction
        && Math.round(m.pos.x) === tileX && Math.round(m.pos.y) === tileY
    );
    const reach = ally && ally.type === 'shadow_clone' ? Math.max(allyWarpRange, perfectCopyRange) : allyWarpRange;
    if (ally && chebyshev <= reach) {
      return { type: 'ALLY_INTERACT', ally_id: ally.id };
    }
  }

  if (chebyshev === 1) {
    let direction = null;
    if (dx === 0 && dy === -1) direction = 'UP';
    else if (dx === 0 && dy === 1) direction = 'DOWN';
    else if (dx === -1 && dy === 0) direction = 'LEFT';
    else if (dx === 1 && dy === 0) direction = 'RIGHT';
    else if (dx === -1 && dy === -1) direction = 'UP_LEFT';
    else if (dx === 1 && dy === -1) direction = 'UP_RIGHT';
    else if (dx === -1 && dy === 1) direction = 'DOWN_LEFT';
    else if (dx === 1 && dy === 1) direction = 'DOWN_RIGHT';
    return { type: 'MOVE', direction };
  }

  return { type: 'TAP_CELL', x: tileX, y: tileY };
}
