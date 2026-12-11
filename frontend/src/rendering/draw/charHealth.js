import { TILE_SIZE, TILE_SCALE } from '../../constants';
import { getMobSpriteRect } from '../mobAnimations';

const INDICATOR_HEIGHT = 1; // SPD CharHealthIndicator: 1 SPD px tall
const BAR_WIDTH_FRAC = 4 / 6;
const BAR_X_FRAC = 1 / 6;
const BAR_GAP = 2; // SPD px above the sprite top

const HERO_SPRITE_WIDTH = 12 * TILE_SCALE;
const HERO_LIKE_TYPES = new Set(['shadow_clone', 'light_ally', 'mirror_image']);

export function spriteRectFor(mob) {
  const rect = getMobSpriteRect(mob);
  if (!HERO_LIKE_TYPES.has(mob.type)) return rect;
  return { ...rect, x: rect.x + (TILE_SIZE - HERO_SPRITE_WIDTH) / 2, w: HERO_SPRITE_WIDTH, h: TILE_SIZE };
}

export function pixelRound(value, pixelWidth) {
  return Math.ceil(value * pixelWidth) / pixelWidth;
}

export function drawCharHealth(ctx, { entitiesRef, visionRef }) {
  const mobs = entitiesRef.current.mobs;
  const visible = visionRef?.current?.visible;

  Object.values(mobs).forEach(mob => {
    if (!mob.is_alive) return;

    const hp = mob.hp || 0;
    const maxHp = mob.max_hp || 1;
    const shield = (mob.shields || []).reduce((sum, s) => sum + (s.amount || 0), 0);

    if (hp >= maxHp && shield === 0) return;

    const mx = Math.round(mob.renderPos.x);
    const my = Math.round(mob.renderPos.y);
    if (visible && !visible.has(`${mx},${my}`)) return;

    const rect = spriteRectFor(mob);
    const barW = rect.w * BAR_WIDTH_FRAC;
    const barX = rect.x + rect.w * BAR_X_FRAC;
    const barY = rect.y - BAR_GAP * TILE_SCALE;
    const barH = INDICATOR_HEIGHT * TILE_SCALE;

    const max = Math.max(hp + shield, maxHp);
    const healthPct = hp / max;
    const shieldPct = (hp + shield) / max;

    ctx.fillStyle = '#cc0000';
    ctx.fillRect(barX, barY, barW, barH);

    ctx.fillStyle = '#ffffff';
    ctx.fillRect(barX, barY, barW * pixelRound(shieldPct, barW), barH);

    ctx.fillStyle = '#00ee00';
    ctx.fillRect(barX, barY, barW * pixelRound(healthPct, barW), barH);
  });
}
