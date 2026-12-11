import { TILE_SIZE } from '../../constants';

// SPD WarpBeacon.WarpBeaconTracker.fx: a ward-coloured emitter pouring from the beacon cell.
export function drawWarpBeacon(ctx, { entitiesRef, myPlayerId, depth, now = performance.now() }) {
  const beacon = entitiesRef.current.players?.[myPlayerId]?.warp_beacon;
  if (!beacon || beacon.floor_id !== depth) return;

  const cx = beacon.x * TILE_SIZE + TILE_SIZE / 2;
  const cy = beacon.y * TILE_SIZE + TILE_SIZE / 2;
  const pulse = (now % 1200) / 1200;

  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  for (let i = 0; i < 3; i++) {
    const t = (pulse + i / 3) % 1;
    ctx.globalAlpha = 0.7 * (1 - t);
    ctx.fillStyle = '#88ccff';
    const size = 3 * (1 - t) + 1;
    ctx.fillRect(cx - size / 2 + Math.sin(t * 6 + i) * 3, cy + TILE_SIZE / 3 - t * TILE_SIZE * 0.8, size, size);
  }
  ctx.globalAlpha = 0.35 + 0.15 * Math.sin(pulse * Math.PI * 2);
  ctx.strokeStyle = '#aaddff';
  ctx.lineWidth = 1;
  ctx.strokeRect(cx - TILE_SIZE / 3, cy - TILE_SIZE / 3, TILE_SIZE * 2 / 3, TILE_SIZE * 2 / 3);
  ctx.restore();
}
