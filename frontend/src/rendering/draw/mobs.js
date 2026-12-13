import { TILE_SIZE, TILE_SCALE, ENTITY_LIFT, MOB_DEATH_FADE_MS } from '../../constants';
import { pourFistEmitter, forgetFistEmitter } from '../yogEffects';
import { spawnBlood } from './particles';
import { drawMobSprite, fistAttackLift } from '../mobs';
import {
  getMobEntry,
  selectMobAnimation,
  getMobDeathFrame,
  getMobDeathDuration,
  getEntryDest,
  frameSourceRect,
  getMobSpriteRect,
} from '../mobAnimations';
import { drawShieldFx } from './shieldHalo';
import { drawAura } from './flare';
import { spawnSparkStatic } from './sparkParticle';
import { spawnBombBlast } from './particles';
import { tickBlacksmithForge, forgetBlacksmithForge } from '../blacksmithEffects';
import AudioManager from '../../audio/AudioManager';

// Track previous ai_state per mob to detect sleeping→hunting transitions.
const prevAiState = {};

const ALERT_DURATION = 1500; // ms
const LOST_DURATION = 1500; // ms — how long the confused icon shows after losing target

// EmoIcon.java: icon rect in icons.png (Icons.java), pulse range/speed, and the
// offset subtracted from the sprite's top-right corner (centerPoint()).
const EMO_SLEEP = {
  sx: 7, sy: 88, w: 9, h: 8, maxSize: 1.2, timeScale: 0.5,
  offX: (w) => w / 2, offY: (h) => 4 + h / 2,
};
const EMO_ALERT = {
  sx: 16, sy: 80, w: 8, h: 8, maxSize: 1.3, timeScale: 2,
  offX: (w) => 2.5 + 0.25 * w, offY: (h) => 2.5 + 0.75 * h,
};
const EMO_LOST = {
  sx: 24, sy: 80, w: 8, h: 8, maxSize: 1.25, timeScale: 1,
  offX: (w) => 2.5 + 0.25 * w, offY: (h) => 2.5 + 0.75 * h,
};

export function emoIconScale(emo, nowMs) {
  const range = emo.maxSize - 1;
  const period = (2 * range) / emo.timeScale;
  const phase = (((nowMs / 1000) % period) / period) * 2;
  return 1 + range * (phase < 1 ? phase : 2 - phase);
}

export function emoIconRect(emo, spriteRect, nowMs) {
  const scale = emoIconScale(emo, nowMs);
  return {
    x: spriteRect.x + spriteRect.w - emo.offX(emo.w) * TILE_SCALE,
    y: spriteRect.y - emo.offY(emo.h) * TILE_SCALE,
    w: emo.w * TILE_SCALE * scale,
    h: emo.h * TILE_SCALE * scale,
  };
}

function drawEmoIcon(ctx, icons, emo, spriteRect, nowMs) {
  const r = emoIconRect(emo, spriteRect, nowMs);
  ctx.drawImage(icons, emo.sx, emo.sy, emo.w, emo.h, r.x, r.y, r.w, r.h);
}

// Track alert expiry timestamps per mob.
const mobAlertUntil = {};
// Track lost (confused) expiry timestamps per mob.
const mobLostUntil = {};

// SPD's beckon()→notice()→showAlert() is unconditional, even for already-hunting mobs.
// Call this from the socket handler after a Scroll of Rage to force the ! icon.
export function forceAlertMob(mobId, durationMs = ALERT_DURATION) {
  mobAlertUntil[mobId] = performance.now() + durationMs;
}


const NO_SLEEP_ICON = new Set(['Shopkeeper', 'Imp', 'Wandmaker', 'Sheep', 'Troll Blacksmith', 'Blacksmith']);

function drawEntrySprite(ctx, mob, entry, sprite, frame, flash, alpha) {
  const { sx, sy } = sprite ? frameSourceRect(entry, frame, sprite.width) : { sx: 0, sy: 0 };
  drawMobSprite(ctx, mob, sprite, sx, entry.fw, entry.fh, flash, getEntryDest(entry), alpha, sy, entry.brightness ?? 1, !entry.noFlip);
}

// SPD RatKingSprite: crowned frames + yellow aura while the hero has Ratmogrify.
const RAT_KING_AURA_COLOR = '#ffff00';
const RAT_KING_AURA_RAYS = 5;

export function drawMobs(ctx, { entitiesRef, visionRef, assetImages, mobAnimRef, dyingMobsRef, shieldFxRef, particlesRef, myPlayerId }) {
  const now = performance.now();
  const heroHasRatmogrify = entitiesRef.current.players?.[myPlayerId]?.armor_ability === 'ratmogrify';

  Object.values(entitiesRef.current.mobs).forEach(mob => {
    if (!visionRef.current.visible.has(`${Math.round(mob.renderPos.x)},${Math.round(mob.renderPos.y)}`)) return;

    // Rogue's Shadow Clone: a translucent dark copy of the rogue hero sprite.
    if (mob.type === 'shadow_clone' && assetImages.rogue) {
      const cx = mob.renderPos.x * TILE_SIZE;
      const cy = mob.renderPos.y * TILE_SIZE - ENTITY_LIFT;
      const fw = 12;
      const dw = fw * (TILE_SIZE / 16);
      const off = (TILE_SIZE - dw) / 2;
      ctx.save();
      ctx.globalAlpha = 0.7;
      ctx.drawImage(assetImages.rogue, 0, 0, fw, 16, cx + off, cy, dw, TILE_SIZE);
      // Darken toward shadow.
      ctx.globalCompositeOperation = 'source-atop';
      ctx.globalAlpha = 0.5;
      ctx.fillStyle = '#000';
      ctx.fillRect(cx + off, cy, dw, TILE_SIZE);
      ctx.restore();
      return;
    }

    // Scroll of Mirror Image: a translucent copy of the owner's hero sprite.
    if (mob.type === 'light_ally') {
      const classSprite = assetImages[mob.hero_class] || assetImages.cleric || assetImages.warrior;
      if (classSprite) {
        const cx = mob.renderPos.x * TILE_SIZE;
        const cy = mob.renderPos.y * TILE_SIZE - ENTITY_LIFT;
        const fw = 12;
        const dw = fw * (TILE_SIZE / 16);
        const off = (TILE_SIZE - dw) / 2;
        ctx.save();
        ctx.globalAlpha = 0.75;
        ctx.drawImage(classSprite, 0, 0, fw, 16, cx + off, cy, dw, TILE_SIZE);
        ctx.globalCompositeOperation = 'lighter';
        ctx.globalAlpha = 0.3;
        ctx.drawImage(classSprite, 0, 0, fw, 16, cx + off, cy, dw, TILE_SIZE);
        ctx.restore();
      }
      return;
    }

    if (mob.type === 'mirror_image') {
      const ownerPlayer = entitiesRef.current.players?.[mob.owner_id];
      let cloneSprite = assetImages.warrior;
      if (ownerPlayer?.class_type === 'mage' && assetImages.mage) cloneSprite = assetImages.mage;
      else if (ownerPlayer?.class_type === 'rogue' && assetImages.rogue) cloneSprite = assetImages.rogue;
      else if (ownerPlayer?.class_type === 'huntress' && assetImages.huntress) cloneSprite = assetImages.huntress;
      else if (ownerPlayer?.class_type === 'duelist' && assetImages.duelist) cloneSprite = assetImages.duelist;
      else if (ownerPlayer?.class_type === 'cleric' && assetImages.cleric) cloneSprite = assetImages.cleric;

      if (cloneSprite) {
        const cx = mob.renderPos.x * TILE_SIZE;
        const cy = mob.renderPos.y * TILE_SIZE - ENTITY_LIFT;
        const fw = 12;
        const dw = fw * (TILE_SIZE / 16);
        const off = (TILE_SIZE - dw) / 2;
        ctx.save();
        ctx.globalAlpha = 0.5;
        ctx.drawImage(cloneSprite, 0, 0, fw, 16, cx + off, cy, dw, TILE_SIZE);
        ctx.restore();
      }
      return;
    }

    const entry = getMobEntry(mob);
    const sel = entry ? selectMobAnimation(mob, mobAnimRef.current, now, { ratmogrify: heroHasRatmogrify }) : null;
    const mobSprite = entry ? assetImages[entry.sheet] : null;
    const flash = !!(mobAnimRef.current[mob.id]?.flashUntil && now < mobAnimRef.current[mob.id].flashUntil);
    ctx.save();
    if (mob.fadeAlpha != null && mob.fadeAlpha < 1) ctx.globalAlpha = mob.fadeAlpha;
    if (!entry) {
      drawMobSprite(ctx, mob, null, 0, 16, 16, flash);
    } else {
      if (entry.id === 'Rat King' && heroHasRatmogrify) {
        const auraCx = mob.renderPos.x * TILE_SIZE + TILE_SIZE / 2;
        const auraCy = mob.renderPos.y * TILE_SIZE - ENTITY_LIFT + TILE_SIZE / 2;
        drawAura(ctx, auraCx, auraCy, RAT_KING_AURA_RAYS, (entry.fh + 4) * (TILE_SIZE / 16), RAT_KING_AURA_COLOR, now);
      }
      if (entry.blend) {
        ctx.globalCompositeOperation = entry.blend;
        ctx.globalAlpha = entry.blendAlpha;
      }
      const baseLift = mob.jumpLift || 0;
      if (entry.fist) mob.jumpLift = baseLift + fistAttackLift(mob, mobAnimRef.current, now);
      drawEntrySprite(ctx, mob, entry, mobSprite, sel.frame, flash, sel.alpha);
      if (entry.fist) {
        mob.jumpLift = baseLift;
        pourFistEmitter(mob, particlesRef, now);
      }
      if (entry.id === 'Troll Blacksmith' && particlesRef) {
        tickBlacksmithForge({
          mob,
          sel,
          now,
          particlesRef,
          heroPos: entitiesRef.current.players?.[myPlayerId]?.renderPos,
          entry,
        });
      }
      if (entry.id === 'DM-300' && mob.supercharged && particlesRef && Math.random() < 0.35) {
        const sparkX = (mob.renderPos.x + (Math.random() - 0.5) * 1.1) * TILE_SIZE + TILE_SIZE / 2;
        const sparkY = (mob.renderPos.y + (Math.random() - 0.5) * 1.1) * TILE_SIZE + TILE_SIZE / 2 - ENTITY_LIFT;
        spawnSparkStatic(particlesRef, sparkX, sparkY, 1);
      }
    }
    ctx.restore();

    const x = mob.renderPos.x * TILE_SIZE;
    const y = mob.renderPos.y * TILE_SIZE - ENTITY_LIFT;

    const spriteRect = getMobSpriteRect(mob);

    // Sleeping indicator: SPD's EmoIcon.Sleep. 'idle' is the default spawn
    // state and maps to SPD's default SLEEPING state. Shopkeeper/Imp are
    // friendly NPCs that default to "sleeping" but are awake - skip them.
    if ((mob.ai_state === 'sleeping' || mob.ai_state === 'idle') && !mob.recovering && !NO_SLEEP_ICON.has(mob.name) && assetImages.icons) {
      drawEmoIcon(ctx, assetImages.icons, EMO_SLEEP, spriteRect, now);
    }

    // Alert indicator: SPD's EmoIcon.Alert.
    // Record expiry timestamp on non-hunting → hunting transition; draw each frame until expired.
    const prev = prevAiState[mob.id];
    if (prev && prev !== 'hunting' && mob.ai_state === 'hunting') {
      mobAlertUntil[mob.id] = now + ALERT_DURATION;
    }
    if (mobAlertUntil[mob.id] && now < mobAlertUntil[mob.id] && assetImages.icons) {
      drawEmoIcon(ctx, assetImages.icons, EMO_ALERT, spriteRect, now);
    }

    // Lost indicator: SPD's EmoIcon.Lost.
    // Shown when a hunting mob loses its target (hunting → wandering transition).
    if (prev && prev === 'hunting' && mob.ai_state === 'wandering') {
      mobLostUntil[mob.id] = now + LOST_DURATION;
    }
    if (mobLostUntil[mob.id] && now < mobLostUntil[mob.id] && assetImages.icons) {
      drawEmoIcon(ctx, assetImages.icons, EMO_LOST, spriteRect, now);
    }

    const totalMobShield = (mob.shields || []).reduce((sum, s) => sum + (s.amount || 0), 0);
    if (shieldFxRef) {
      drawShieldFx(ctx, shieldFxRef, mob.id, x + TILE_SIZE / 2, y, totalMobShield, mob.fadeAlpha ?? 1);
    }

    prevAiState[mob.id] = mob.ai_state;
  });

  Object.entries(dyingMobsRef.current).forEach(([id, mob]) => {
    const elapsed = now - mob.deathStart;
    const entry = getMobEntry(mob);
    if (!entry) { delete dyingMobsRef.current[id]; return; }
    if (!mob._deathSplashDone && particlesRef && entry.deathSplash) {
      // YogSprite.die / LarvaSprite.die: Splash.at(center, blood, 12 / 10);
      // fists bleed their FistSprite.blood() colour.
      mob._deathSplashDone = true;
      const cx = mob.renderPos.x * TILE_SIZE + TILE_SIZE / 2;
      const cy = mob.renderPos.y * TILE_SIZE + TILE_SIZE / 2;
      spawnBlood(particlesRef, cx, cy, Math.random() * Math.PI * 2, entry.deathSplash.count, entry.deathSplash.color);
    }
    if (entry.fist) forgetFistEmitter(id);
    forgetBlacksmithForge(id);
    // MobSprite: the die animation plays, its last frame holds, then alpha fades to 0
    // over FADE_TIME (AlphaTweener). Sprites that killAndErase on completion skip the fade.
    const dieMs = getMobDeathDuration(mob);
    const totalMs = entry.noFade ? dieMs : dieMs + MOB_DEATH_FADE_MS;
    if (elapsed > totalMs) { delete dyingMobsRef.current[id]; return; }
    if (!visionRef.current.visible.has(`${Math.round(mob.renderPos.x)},${Math.round(mob.renderPos.y)}`)) return;
    ctx.save();
    ctx.globalAlpha = elapsed <= dieMs ? 1 : Math.max(0, 1 - (elapsed - dieMs) / MOB_DEATH_FADE_MS);
    if (entry.id === 'Pylon') {
      // PylonSprite.die: always facing right (turnTo(pos, pos+1)) to merge with custom tiles.
      mob.facing = 'RIGHT';
      mob.flipX = false;
    }
    drawEntrySprite(ctx, mob, entry, assetImages[entry.sheet], getMobDeathFrame(mob, elapsed), false, 1);
    if (entry.id === 'DM-300' && elapsed >= dieMs - 50 && !mob._deathBlastTriggered) {
      // DM300Sprite.onComplete(die): Sample.play(BLAST) + emitter().burst(BlastParticle.FACTORY, 100).
      mob._deathBlastTriggered = true;
      AudioManager.play('BLAST');
      if (particlesRef) {
        const cx = mob.renderPos.x * TILE_SIZE + TILE_SIZE / 2;
        const cy = mob.renderPos.y * TILE_SIZE + TILE_SIZE / 2;
        spawnBombBlast(particlesRef, cx, cy, 100);
      }
    }
    ctx.restore();
  });
}
