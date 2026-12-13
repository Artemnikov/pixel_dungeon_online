import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import Icon from '../menu/Icon';
import { MAX_DPR } from '../constants';
import { getCharacterDescriptor, getAvatarCropRect } from '../rendering/characterDescriptors';
import { createLayoutCache, createRemovalTracker, drawBuffIcon, titleCase } from './buffIcon';
import { buffName } from './buffText';

const PANE_W_LARGE = 160;
const PANE_H_LARGE = 39;
const PANE_W_SMALL = 82;
const PANE_H_SMALL = 38;

const BG_LARGE = { y: 64, h: 39, left: 33, right: 4, stretchSrcW: 4 };
const BG_SMALL = { y: 0,  h: 38, left: 32, right: 5, stretchSrcW: 45 };

const HP_FILL_LARGE   = { x: 0, y: 103, w: 128, h: 9 };
const HP_SHIELD_LARGE = { x: 0, y: 112, w: 128, h: 9 };
const EXP_FILL_LARGE  = { x: 0, y: 121, w: 128, h: 7 };
const HP_FILL_SMALL   = { x: 0, y: 40, w: 50, h: 4 };
const HP_SHIELD_SMALL = { x: 0, y: 44, w: 50, h: 4 };
const EXP_FILL_SMALL  = { x: 0, y: 48, w: 17, h: 4 };

// SPD StatusPane.layout: BuffIndicator rects (small: x+heroPaneWidth+1, y+8,
// 55x16; large: x+31, y, 142x16 -- the latter runs past the 160px pane).
const BUFF_RECT_SMALL = { x: 31, y: 8, width: 55, height: 16, large: false };
const BUFF_RECT_LARGE = { x: 31, y: 0, width: 142, height: 16, large: true };
const CANVAS_W_LARGE = BUFF_RECT_LARGE.x + BUFF_RECT_LARGE.width + 1;
const CANVAS_W_SMALL = Math.max(PANE_W_SMALL, BUFF_RECT_SMALL.x + BUFF_RECT_SMALL.width + 1);

const FLASH_RATE = Math.PI * 1.5;
const WARNING_COLORS = ['#660000', '#cc0000', '#660000'];

function lerpColor(t, colors) {
  // t in [0,1] across the colors array (matches ColorMath.interpolate).
  if (!Number.isFinite(t)) t = 0;
  t = Math.max(0, Math.min(1, t));
  const seg = Math.min(Math.floor(t * (colors.length - 1)), colors.length - 2);
  const local = t * (colors.length - 1) - seg;
  const a = parseInt(colors[seg].slice(1), 16);
  const b = parseInt(colors[seg + 1].slice(1), 16);
  const ar = (a >> 16) & 0xff, ag = (a >> 8) & 0xff, ab = a & 0xff;
  const br = (b >> 16) & 0xff, bg = (b >> 8) & 0xff, bb = b & 0xff;
  const r = Math.round(ar + (br - ar) * local);
  const g = Math.round(ag + (bg - ag) * local);
  const bl = Math.round(ab + (bb - ab) * local);
  return `rgb(${r},${g},${bl})`;
}

function getHpBarRatio(x, y, { SCALE, isLarge, hpFill }) {
  const hx = (isLarge ? 30 : 33) * SCALE;
  const hy = (isLarge ? 19 : 2) * SCALE;
  const hw = hpFill.w * SCALE;
  const hh = hpFill.h * SCALE;
  const padY = isLarge ? 2 * SCALE : 3 * SCALE;
  if (x >= hx && x <= hx + hw && y >= hy - padY && y <= hy + hh + padY) {
    return Math.max(0.01, Math.min(1.0, (x - hx) / hw));
  }
  return null;
}

export default function StatusPane({ myStats, depth, branch = 0, exitPos, isAdmin, hasTalentPoints, onOpenHeroInfo, onTeleport, onAdminSetHp, isBusy, onBuffClick, interfaceSize, assetImages }) {
  const isLarge = interfaceSize > 0;
  const SCALE = isLarge ? 3 : 2;
  const PANE_W = isLarge ? PANE_W_LARGE : PANE_W_SMALL;
  const PANE_H = isLarge ? PANE_H_LARGE : PANE_H_SMALL;
  const hpFill = isLarge ? HP_FILL_LARGE : HP_FILL_SMALL;
  const hpShield = isLarge ? HP_SHIELD_LARGE : HP_SHIELD_SMALL;
  const expFill = isLarge ? EXP_FILL_LARGE : EXP_FILL_SMALL;
  const BG = isLarge ? BG_LARGE : BG_SMALL;
  const buffArea = isLarge ? BUFF_RECT_LARGE : BUFF_RECT_SMALL;
  const CANVAS_W = isLarge ? CANVAS_W_LARGE : CANVAS_W_SMALL;
  // Zoom-compensation: keep the pane a consistent on-screen size across browser
  // zoom / display scale, mirroring Toolbar's quickslots. baseDpr is captured once
  // at mount; rawDPR tracks the live display scale, re-read every render.
  const [baseDpr] = useState(() => window.devicePixelRatio || 1);
  const rawDPR = window.devicePixelRatio || 1;
  const cappedDPR = Math.min(rawDPR, MAX_DPR);
  const zoomScale = baseDpr / rawDPR;
  const { t, i18n } = useTranslation();
  const [showFloorPicker, setShowFloorPicker] = useState(false);
  const canvasRef = useRef(null);
  const imagesRef = useRef({});
  const statsRef = useRef(myStats);
  const exitPosRef = useRef(exitPos);
  const starsRef = useRef([]);
  const prevLevelRef = useRef(myStats.level || 1);
  const warningRef = useRef(0);
  const talentBlinkRef = useRef(0);
  const hasPtsRef = useRef(false);
  const buffRectsRef = useRef([]);
  useEffect(() => { hasPtsRef.current = !!hasTalentPoints; }, [hasTalentPoints]);

  useEffect(() => { statsRef.current = myStats; }, [myStats]);
  useEffect(() => { exitPosRef.current = exitPos; }, [exitPos]);

  useEffect(() => {
    if (!assetImages) return;
    imagesRef.current = {
      ...assetImages,
      status: assetImages.statusPane || assetImages.status,
    };
  }, [assetImages]);

  useEffect(() => {
    let raf;
    let last = performance.now();
    const avatarCanvas = document.createElement('canvas');
    const removals = createRemovalTracker();
    const buffLayout = createLayoutCache();

    const draw = (now) => {
      let ctx;
      try {
        const dt = (now - last) / 1000;
        last = now;
        const canvas = canvasRef.current;
        ctx = canvas?.getContext('2d');
        const imgs = imagesRef.current;
        if (!ctx) { raf = requestAnimationFrame(draw); return; }

        const s = statsRef.current || {};
        const hp = Math.max(0, Math.ceil(s.hp ?? 0));
        const shield = Math.max(0, Math.floor(s.shield ?? 0));
        const maxHp = Math.max(1, s.maxHp ?? 1);
        const rawHpPct = Math.min(1, hp / maxHp);
        const rawShieldPct = Math.min(1, (hp + shield) / maxHp);
        const hpPct = rawHpPct;
        const drawShieldPct = rawShieldPct;
        const exp = s.exp ?? 0;
        const maxExp = Math.max(1, s.maxExp ?? 10);
        const expPct = Math.min(1, exp / maxExp);
        const level = s.level ?? 1;
        const effects = s.effects ?? [];
        const charDesc = getCharacterDescriptor(s.avatarClass || s.classType);
        const sheet = imgs[charDesc.assetKey] || imgs.warrior;

        if (level > prevLevelRef.current) {
          const cx = 15 * SCALE;
          const cy = 15.5 * SCALE;
          for (let i = 0; i < 12; i++) {
            const ang = (Math.PI * 2 * i) / 12 + Math.random() * 0.4;
            const spd = (20 + Math.random() * 30) * SCALE;
            starsRef.current.push({ x: cx, y: cy, vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd, life: 1 });
          }
          AudioManager.play('LEVELUP');
        }
        prevLevelRef.current = level;

        if (hasPtsRef.current) {
          talentBlinkRef.current = (talentBlinkRef.current + dt * FLASH_RATE) % 2;
        } else {
          talentBlinkRef.current = 0;
        }

        ctx.imageSmoothingEnabled = false;
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.save();
        ctx.scale(cappedDPR, cappedDPR);

        const statusImg = imgs.status;
        if (statusImg?.complete && statusImg?.naturalWidth > 0) {
          const leftW = BG.left * SCALE;
          const rightW = BG.right * SCALE;
          const stretchW = (PANE_W - BG.left - BG.right) * SCALE;
          const srcStretchX = BG.left;
          const srcRightX = BG.left + BG.stretchSrcW;
          ctx.drawImage(statusImg, 0, BG.y, BG.left, BG.h, 0, 0, leftW, PANE_H * SCALE);
          ctx.drawImage(statusImg, srcStretchX, BG.y, BG.stretchSrcW, BG.h, leftW, 0, stretchW, PANE_H * SCALE);
          ctx.drawImage(statusImg, srcRightX, BG.y, BG.right, BG.h, leftW + stretchW, 0, rightW, PANE_H * SCALE);
        }

        ctx.fillStyle = '#161616';
        ctx.fillRect(8 * SCALE, 7 * SCALE, 16 * SCALE, 17 * SCALE);

        if (sheet?.complete && sheet?.naturalWidth > 0) {
          const crop = getAvatarCropRect(s.avatarClass || s.classType, s.armorTier);
          if (avatarCanvas.width !== crop.sw || avatarCanvas.height !== crop.sh) {
            avatarCanvas.width = crop.sw;
            avatarCanvas.height = crop.sh;
          }
          const ac = avatarCanvas.getContext('2d');
          ac.imageSmoothingEnabled = false;
          ac.clearRect(0, 0, crop.sw, crop.sh);
          ac.drawImage(sheet, crop.sx, crop.sy, crop.sw, crop.sh, 0, 0, crop.sw, crop.sh);

          if (s.isDowned) {
            ac.globalCompositeOperation = 'source-atop';
            ac.fillStyle = 'rgba(0,0,0,0.5)';
            ac.fillRect(0, 0, crop.sw, crop.sh);
            ac.globalCompositeOperation = 'source-over';
          } else if (rawHpPct < 0.334) {
            warningRef.current = (warningRef.current + dt * 5 * (0.4 - hpPct)) % 1;
            ac.globalCompositeOperation = 'source-atop';
            ac.fillStyle = lerpColor(warningRef.current, WARNING_COLORS);
            ac.globalAlpha = 0.5;
            ac.fillRect(0, 0, crop.sw, crop.sh);
            ac.globalAlpha = 1;
            ac.globalCompositeOperation = 'source-over';
          } else if (hasPtsRef.current && talentBlinkRef.current > 0) {
            ac.globalCompositeOperation = 'source-atop';
            ac.fillStyle = '#ffff00';
            ac.globalAlpha = Math.abs(Math.cos(talentBlinkRef.current * FLASH_RATE)) * 0.5;
            ac.fillRect(0, 0, crop.sw, crop.sh);
            ac.globalAlpha = 1;
            ac.globalCompositeOperation = 'source-over';
          }

          const destX = (9 - Math.round((crop.sw - 12) / 2)) * SCALE;
          const destY = (8 - Math.round((crop.sh - 15) / 2)) * SCALE;
          const destW = crop.sw * SCALE;
          const destH = crop.sh * SCALE;
          ctx.drawImage(avatarCanvas, destX, destY, destW, destH);
        }

        // --- Compass needle pointing toward floor exit ---
        const ep = exitPosRef.current;
        const heroPos = statsRef.current?.pos;
        if (ep && heroPos) {
          const angle = Math.atan2(ep[1] - heroPos.y, ep[0] - heroPos.x);
          const cx = 15 * SCALE;
          const cy = 15.5 * SCALE;
          ctx.save();
          ctx.translate(cx, cy);
          ctx.rotate(angle);
          ctx.strokeStyle = '#ffff00';
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.lineTo(6 * SCALE / 3, 0);
          ctx.stroke();
          ctx.fillStyle = '#ffff00';
          ctx.beginPath();
          ctx.arc(0, 0, 1.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }

        const nowSec = performance.now() / 1000;

        // --- BusyIndicator (rotating dots around center when busy) ---
        if (isBusy) {
          const busyX = isLarge ? 15 * SCALE : 6 * SCALE;
          const busyY = isLarge ? 15.5 * SCALE : 35 * SCALE;
          const angle = nowSec * 3;
          ctx.save();
          ctx.translate(busyX, busyY);
          for (let i = 0; i < 4; i++) {
            const a = angle + (i / 4) * Math.PI * 2;
            const r = isLarge ? 22 * SCALE / 3 : 5 * SCALE;
            const dx = Math.cos(a) * r;
            const dy = Math.sin(a) * r;
            const dotSize = isLarge ? 1.5 * SCALE / 3 : 1.5 * SCALE;
            ctx.fillStyle = '#808080';
            ctx.globalAlpha = 0.3 + 0.7 * (0.5 + 0.5 * Math.sin(a - angle));
            ctx.beginPath();
            ctx.arc(dx, dy, dotSize, 0, Math.PI * 2);
            ctx.fill();
          }
          ctx.restore();
          ctx.globalAlpha = 1;
        }

        const buffsSheet = isLarge ? imgs.largeBuffs : imgs.buffs;
        const rects = buffLayout(effects.length, buffArea);
        buffRectsRef.current = rects;
        effects.forEach((eff, i) => {
          const r = rects[i];
          if (r?.visible) drawBuffIcon(ctx, buffsSheet, eff, r.x, r.y, SCALE, { large: isLarge });
        });
        for (const gone of removals.update(effects, rects, nowSec)) {
          drawBuffIcon(ctx, buffsSheet, gone.eff, gone.x, gone.y, SCALE,
            { large: isLarge, alpha: gone.alpha, grow: gone.grow });
        }

        if (statusImg?.complete && statusImg?.naturalWidth > 0) {
          if (isLarge) {
            if (drawShieldPct > 0) {
              ctx.drawImage(statusImg,
                hpShield.x, hpShield.y, hpShield.w, hpShield.h,
                30 * SCALE, 19 * SCALE, hpShield.w * drawShieldPct * SCALE, hpShield.h * SCALE);
            }
            if (hpPct > 0) {
              ctx.drawImage(statusImg,
                hpFill.x, hpFill.y, hpFill.w, hpFill.h,
                30 * SCALE, 19 * SCALE, hpFill.w * hpPct * SCALE, hpFill.h * SCALE);
            }
          } else {
            if (drawShieldPct > 0) {
              ctx.drawImage(statusImg,
                hpShield.x, hpShield.y, hpShield.w, hpShield.h,
                33 * SCALE, 2 * SCALE, hpShield.w * drawShieldPct * SCALE, hpShield.h * SCALE);
            }
            if (hpPct > 0) {
              ctx.drawImage(statusImg,
                hpFill.x, hpFill.y, hpFill.w, hpFill.h,
                33 * SCALE, 2 * SCALE, hpFill.w * hpPct * SCALE, hpFill.h * SCALE);
            }
          }
        }

        const hpLabel = shield > 0 ? `${hp}+${shield}/${maxHp}` : `${hp}/${maxHp}`;
        ctx.font = `${(isLarge ? 4 : 2.5) * SCALE}px monospace`;
        ctx.textBaseline = 'middle';
        ctx.globalAlpha = 0.6;
        ctx.fillStyle = '#ffffff';
        if (isLarge) {
          ctx.textAlign = 'center';
          ctx.fillText(hpLabel, (30 + 64) * SCALE, (19 + 4.5) * SCALE);
        } else {
          ctx.textAlign = 'left';
          ctx.fillText(hpLabel, (30 + 1) * SCALE, (2 + 2) * SCALE);
        }
        ctx.globalAlpha = 1;

        if (statusImg?.complete && statusImg?.naturalWidth > 0 && expPct > 0) {
          ctx.drawImage(statusImg,
            expFill.x, expFill.y, expFill.w, expFill.h,
            isLarge ? 30 * SCALE : 2 * SCALE,
            isLarge ? 30 * SCALE : 30 * SCALE,
            expFill.w * expPct * SCALE, expFill.h * SCALE);
        }

        ctx.globalAlpha = 0.6;
        ctx.fillStyle = '#ffffaa';
        ctx.font = `${(isLarge ? 4 : 2.5) * SCALE}px monospace`;
        ctx.textAlign = isLarge ? 'center' : 'left';
        ctx.fillText(`${exp}/${maxExp}`, isLarge ? (30 + 64) * SCALE : (2 + 1) * SCALE, (30 + 3.5) * SCALE);
        ctx.globalAlpha = 1;

        ctx.fillStyle = '#ffffaa';
        if (isLarge) {
          ctx.fillText(t('ui.lv', { level }), 15 * SCALE, 34 * SCALE);
        } else {
          ctx.font = `${(isLarge ? 4 : 3) * SCALE}px monospace`;
          ctx.textAlign = 'center';
          ctx.fillText(level.toString(), 25.5 * SCALE, 31.5 * SCALE);
        }

        const stars = starsRef.current;
        for (let i = stars.length - 1; i >= 0; i--) {
          const st = stars[i];
          st.x += st.vx * dt;
          st.y += st.vy * dt;
          st.vy += 40 * SCALE * dt;
          st.life -= dt * 1.4;
          if (st.life <= 0) { stars.splice(i, 1); continue; }
          ctx.globalAlpha = Math.max(0, st.life);
          ctx.fillStyle = '#ffff88';
          ctx.fillRect(st.x, st.y, 2 * SCALE, 2 * SCALE);
          ctx.globalAlpha = 1;
        }
        ctx.restore();
      } catch {
        ctx?.restore();
      }
      raf = requestAnimationFrame(draw);
    };

    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [t, isBusy, SCALE, isLarge, PANE_W, PANE_H, hpFill, hpShield, expFill, BG, cappedDPR, buffArea]);

  const buffAt = (x, y) => {
    const effects = statsRef.current?.effects || [];
    const rects = buffRectsRef.current;
    for (let i = effects.length - 1; i >= 0; i--) {
      const r = rects[i];
      if (!r?.visible) continue;
      const bx = r.bx * SCALE, by = r.by * SCALE;
      if (x >= bx && x < bx + r.bw * SCALE && y >= by && y < by + r.bh * SCALE) return effects[i];
    }
    return null;
  };

  const floorNumbers = [];
  for (let i = 1; i <= 26; i++) floorNumbers.push(i);

  return (
  <>
    <div className="top-left-hud">
      <div className="status-pane-footer">
        <span
          className={`status-floor-label${isAdmin ? ' status-floor-label--admin' : ''}`}
          onClick={(e) => {
            if (!isAdmin) return;
            e.stopPropagation();
            AudioManager.play('CLICK');
            setShowFloorPicker(v => !v);
          }}
        >
          {branch > 0 ? t('ui.floorMine', { depth }) : t('ui.floor', { depth })}{isAdmin && <Icon name="CHEVRON" className="status-floor-chevron" style={{ transform: 'rotate(180deg)' }} />}
        </span>
        {showFloorPicker && (
          <div className="floor-picker spd-toast spd-toast--opaque spd-scroll" onClick={(e) => e.stopPropagation()}>
            {floorNumbers.map(f => (
              <div
                key={f}
                className={`floor-picker__item${f === depth ? ' floor-picker__item--current' : ''}`}
                onClick={() => {
                  AudioManager.play('CLICK');
                  onTeleport?.(f);
                  setShowFloorPicker(false);
                }}
              >
                {f}
              </div>
            ))}
          </div>
        )}
      </div>
      <canvas
        ref={canvasRef}
        width={CANVAS_W * SCALE * cappedDPR}
        height={PANE_H * SCALE * cappedDPR}
        style={{ width: CANVAS_W * SCALE * zoomScale, height: PANE_H * SCALE * zoomScale }}
        className="status-pane-canvas"
        onMouseMove={(e) => {
          const x = e.nativeEvent.offsetX / zoomScale;
          const y = e.nativeEvent.offsetY / zoomScale;
          const ax = 7 * SCALE, ay = 7 * SCALE;
          const aw = 18 * SCALE, ah = 18 * SCALE;
          if (x >= ax && x < ax + aw && y >= ay && y < ay + ah) {
            e.currentTarget.style.cursor = 'pointer';
            e.currentTarget.title = '';
            return;
          }
          const hovered = buffAt(x, y);
          if (hovered) {
            e.currentTarget.style.cursor = 'pointer';
            e.currentTarget.title = titleCase(buffName(hovered, t), i18n.language);
            return;
          }
          if (isAdmin) {
            const ratio = getHpBarRatio(x, y, { SCALE, isLarge, hpFill });
            if (ratio !== null) {
              const pct = Math.round(ratio * 100);
              const maxHp = statsRef.current?.maxHp || 20;
              const targetHp = Math.max(1, Math.round(maxHp * ratio));
              e.currentTarget.style.cursor = 'pointer';
              e.currentTarget.title = `Set HP: ${pct}% (${targetHp}/${maxHp})`;
              return;
            }
          }
          e.currentTarget.style.cursor = 'default';
          e.currentTarget.title = '';
        }}
        onMouseLeave={(e) => {
          e.currentTarget.style.cursor = 'default';
          e.currentTarget.title = '';
        }}
        onClick={(e) => {
          // offsets are in zoom-scaled CSS px; divide back to unscaled pane units.
          const x = e.nativeEvent.offsetX / zoomScale;
          const y = e.nativeEvent.offsetY / zoomScale;
          const ax = 7 * SCALE, ay = 7 * SCALE;
          const aw = 18 * SCALE, ah = 18 * SCALE;
          if (x >= ax && x < ax + aw && y >= ay && y < ay + ah) {
            AudioManager.play('CLICK');
            onOpenHeroInfo?.();
            return;
          }
          // Buff icon hit test -- the BuffButton rects from the last layout.
          const clicked = buffAt(x, y);
          if (clicked) {
            AudioManager.play('CLICK');
            onBuffClick?.(clicked);
            return;
          }
          if (isAdmin) {
            const ratio = getHpBarRatio(x, y, { SCALE, isLarge, hpFill });
            if (ratio !== null) {
              AudioManager.play('CLICK');
              onAdminSetHp?.(ratio);
              return;
            }
          }
        }}
      />
    </div>
  </>
  );
}
