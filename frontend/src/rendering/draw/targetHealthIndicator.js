import { TILE_SCALE } from '../../constants';
import { pixelRound, spriteRectFor } from './charHealth';

const INDICATOR_HEIGHT = 2; // SPD TargetHealthIndicator: 2 SPD px tall
const BAR_GAP = 3; // SPD px above the sprite top

export function drawTargetHealthIndicator(ctx, { entitiesRef, visionRef, selectedEnemyIdRef }) {
  if (!selectedEnemyIdRef?.current) return;

  const id = selectedEnemyIdRef.current;
  const mob = entitiesRef.current.mobs[id];
  if (!mob || !mob.is_alive) return;

  const mx = Math.round(mob.renderPos.x);
  const my = Math.round(mob.renderPos.y);
  const visible = visionRef?.current?.visible;
  if (visible && !visible.has(`${mx},${my}`)) return;

  const hp = mob.hp || 0;
  const maxHp = mob.max_hp || 1;
  const shield = (mob.shields || []).reduce((sum, s) => sum + (s.amount || 0), 0);
  const max = Math.max(hp + shield, maxHp);
  let healthPct = hp / max;
  let shieldPct = (hp + shield) / max;

  const rect = spriteRectFor(mob);
  const barW = rect.w;
  const barX = rect.x;
  const barY = rect.y - BAR_GAP * TILE_SCALE;
  const barH = INDICATOR_HEIGHT * TILE_SCALE;

  const pxW = barW;

  ctx.fillStyle = '#cc0000';
  ctx.fillRect(barX, barY, barW, barH);

  const shldW = barW * pixelRound(shieldPct, pxW);
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(barX, barY, shldW, barH);

  const hpW = barW * pixelRound(healthPct, pxW);
  ctx.fillStyle = '#00ee00';
  ctx.fillRect(barX, barY, hpW, barH);
}
