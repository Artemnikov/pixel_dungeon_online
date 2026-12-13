import { getTileDescriptor, isInteriorMineableTile } from '../constants.js';

function findNearestAdjacentPassable(grid, tileX, tileY, px, py, discovered) {
  let best = null;
  let bestScore = Infinity;
  for (let dy = -1; dy <= 1; dy++) {
    for (let dx = -1; dx <= 1; dx++) {
      if (dx === 0 && dy === 0) continue;
      const nx = tileX + dx;
      const ny = tileY + dy;
      const tile = grid?.[ny]?.[nx];
      if (!getTileDescriptor(tile).passable) continue;
      const isDiscovered = !discovered || discovered.has(`${nx},${ny}`);
      const score = (isDiscovered ? 0 : 1000) + Math.hypot(nx - px, ny - py);
      if (score < bestScore) {
        bestScore = score;
        best = { x: nx, y: ny };
      }
    }
  }
  return best;
}

const plain = (action) => ({ action, mineTarget: null });

export function resolveTapAction({ tileX, tileY, playerTile, mobs, grid, playerFaction, talentLevels, branch = 0, discovered = null }) {
  if (!playerTile) {
    return plain({ type: 'TAP_CELL', x: tileX, y: tileY });
  }

  const px = Math.round(playerTile.x);
  const py = Math.round(playerTile.y);
  const dx = tileX - px;
  const dy = tileY - py;
  const chebyshev = Math.max(Math.abs(dx), Math.abs(dy));

  if (chebyshev === 0) {
    return plain({ type: 'WAIT' });
  }

  if (chebyshev <= 1) {
    const npc = mobs && Object.values(mobs).find(
      m => m.type === 'npc' && Math.round(m.pos.x) === tileX && Math.round(m.pos.y) === tileY
    );
    if (npc) {
      return plain({ type: 'NPC_INTERACT', npc_id: npc.id });
    }
    const tile = grid?.[tileY]?.[tileX];
    const tileBlocker = getTileDescriptor(tile).onInteract(tile);
    if (tileBlocker?.action === 'open-alchemy') {
      return plain({ type: 'OPEN_ALCHEMY' });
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
      return plain({ type: 'ALLY_INTERACT', ally_id: ally.id });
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
    return plain({ type: 'MOVE', direction });
  }

  if (branch > 0 && isInteriorMineableTile(grid, tileX, tileY)) {
    const livingMobAtCell = mobs && Object.values(mobs).some(
      m => m.is_alive !== false && Math.round((m.targetPos ?? m.pos).x) === tileX && Math.round((m.targetPos ?? m.pos).y) === tileY
    );
    if (!livingMobAtCell) {
      const adj = findNearestAdjacentPassable(grid, tileX, tileY, px, py, discovered);
      if (adj) {
        return { action: { type: 'TAP_CELL', x: adj.x, y: adj.y }, mineTarget: { x: tileX, y: tileY } };
      }
    }
  }

  return plain({ type: 'TAP_CELL', x: tileX, y: tileY });
}
