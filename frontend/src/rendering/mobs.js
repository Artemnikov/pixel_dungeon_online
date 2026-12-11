import { TILE_SIZE, ENTITY_LIFT } from '../constants';
import { drawWhiteSilhouette } from './draw/flash';
import { getMobAttackDuration } from './mobAnimations';

/** FistSprite.attack: jump(pos, pos, 9, 0.33f) -- an in-place hop of 9px (x2 here). */
export const fistAttackLift = (mob, mobAnim, now) => {
  const anim = mobAnim[mob.id] || {};
  if (!anim.attackUntil || now >= anim.attackUntil) return 0;
  const t = 1 - (anim.attackUntil - now) / getMobAttackDuration(mob);
  return 4 * 18 * Math.max(0, t) * (1 - Math.max(0, t));
};

// dest (optional): in-tile placement {dx,dy,dw,dh}; omitted = full-tile draw.
// alpha (optional): 0..1 used for the death fade-out.
export const drawMobSprite = (ctx, mob, sprite, sx, fw, fh, flash = false, dest = null, alpha = 1, sy = 0, brightness = 1, flip = true) => {
  const x = mob.renderPos.x * TILE_SIZE;
  const y = mob.renderPos.y * TILE_SIZE - ENTITY_LIFT - (mob.jumpLift || 0);
  const dx = dest ? dest.dx : 0;
  const dy = dest ? dest.dy : 0;
  const dw = dest ? dest.dw : TILE_SIZE;
  const dh = dest ? dest.dh : TILE_SIZE;
  if (sprite) {
    ctx.save();
    ctx.globalAlpha *= alpha;
    // NecroSkeleton: 0.75 brightness tint (mirrors NecroSkeletonSprite.resetColor()).
    if (brightness < 1) ctx.filter = `brightness(${brightness * 100}%)`;
    if (flip && mob.facing === 'LEFT') {
      // Mirror around the tile: a sub-rect at left offset dx maps to local TILE_SIZE-dx-dw.
      const lx = TILE_SIZE - dx - dw;
      ctx.translate(x + TILE_SIZE, y);
      ctx.scale(-1, 1);
      ctx.drawImage(sprite, sx, sy, fw, fh, lx, dy, dw, dh);
      if (flash) drawWhiteSilhouette(ctx, sprite, sx, sy, fw, fh, lx, dy, dw, dh);
    } else {
      ctx.drawImage(sprite, sx, sy, fw, fh, x + dx, y + dy, dw, dh);
      if (flash) drawWhiteSilhouette(ctx, sprite, sx, sy, fw, fh, x + dx, y + dy, dw, dh);
    }
    ctx.restore();
  } else {
    ctx.fillStyle = '#e74c3c';
    ctx.fillRect(x + 4, y + 4, TILE_SIZE - 8, TILE_SIZE - 8);
  }
};
