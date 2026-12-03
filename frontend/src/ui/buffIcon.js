// Port of SPD ui/BuffIcon + ui/BuffIndicator rendering. All game data (icon,
// tint, fade, text, kind) comes from the server Effect; this only draws it.

export const SIZE_SMALL = 7;
export const SIZE_LARGE = 16;
export const MAX_BUFFS = 14;
const GREY = 'rgba(102,102,102,0.8)'; // TextureCache.createSolid(0xCC666666)
const TEXT_DEFAULT = '#ffffff';
const TEXT_COLORS = {
  positive: '#00ff00', // CharSprite.POSITIVE
  negative: '#ff0000', // CharSprite.NEGATIVE
};
export const REMOVE_DURATION = 0.6;

const tintCache = new WeakMap();
const tintKeys = new WeakMap();

function tintKey(icon, t) {
  let byIcon = tintKeys.get(t);
  if (!byIcon) {
    byIcon = new Map();
    tintKeys.set(t, byIcon);
  }
  let key = byIcon.get(icon);
  if (key === undefined) {
    key = `${icon}|${t.rm},${t.gm},${t.bm},${t.ra},${t.ga},${t.ba}`;
    byIcon.set(icon, key);
  }
  return key;
}

function frame(sheet, size, icon) {
  const cols = Math.max(1, Math.floor(sheet.naturalWidth / size));
  return { sx: (icon % cols) * size, sy: Math.floor(icon / cols) * size };
}

// noosa Visual colour transform: out = tex * m + a (a in 0..1 units).
export function applyTint(data, t) {
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] === 0) continue;
    data[i] = clamp255(data[i] * t.rm + t.ra * 255);
    data[i + 1] = clamp255(data[i + 1] * t.gm + t.ga * 255);
    data[i + 2] = clamp255(data[i + 2] * t.bm + t.ba * 255);
  }
  return data;
}

function clamp255(v) {
  return v < 0 ? 0 : v > 255 ? 255 : Math.round(v);
}

function isIdentity(t) {
  return !t || (t.rm === 1 && t.gm === 1 && t.bm === 1 && !t.ra && !t.ga && !t.ba);
}

// Returns [source, sx, sy] for drawImage: the sheet itself or a cached tinted cell.
export function iconSource(sheet, size, icon, tint) {
  const { sx, sy } = frame(sheet, size, icon);
  if (isIdentity(tint)) return [sheet, sx, sy];
  let bySheet = tintCache.get(sheet);
  if (!bySheet) {
    bySheet = new Map();
    tintCache.set(sheet, bySheet);
  }
  const key = tintKey(icon, tint);
  let canvas = bySheet.get(key);
  if (!canvas) {
    canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const c = canvas.getContext('2d');
    c.drawImage(sheet, sx, sy, size, size, 0, 0, size, size);
    const img = c.getImageData(0, 0, size, size);
    applyTint(img.data, tint);
    c.putImageData(img, 0, 0);
    bySheet.set(key, canvas);
  }
  return [canvas, 0, 0];
}

// BuffButton.updateIcon: grey covers the top `fade` of the icon, rounded up to
// the nearest device pixel below 50% and down above it.
export function fadeHeight(fade, size, zoom) {
  const h = Math.max(0, Math.min(1, fade || 0)) * size;
  return (h < size / 2 ? Math.ceil(zoom * h) : Math.floor(zoom * h)) / zoom;
}

export function showsText(eff, large) {
  return !!large && !!eff.text;
}

export function textColor(kind) {
  return TEXT_COLORS[kind] ?? TEXT_DEFAULT;
}

// Draws one buff icon at (x, y) in unscaled pane units; `scale` is the pixel
// zoom of the target context.
export function drawBuffIcon(ctx, sheet, eff, x, y, scale, { large = false, alpha = 1, grow = 1 } = {}) {
  if (!sheet?.complete || !sheet.naturalWidth) return;
  const size = large ? SIZE_LARGE : SIZE_SMALL;
  const [src, sx, sy] = iconSource(sheet, size, eff.icon ?? 0, eff.tint);
  const w = size * grow;
  const ox = x - (w - size) / 2;
  const oy = y - (w - size) / 2;
  ctx.save();
  ctx.imageSmoothingEnabled = false;
  ctx.globalAlpha = alpha;
  ctx.drawImage(src, sx, sy, size, size, ox * scale, oy * scale, w * scale, w * scale);
  if (grow === 1) {
    if (showsText(eff, large)) {
      drawIconText(ctx, eff, x, y, size, scale);
    } else {
      const fh = fadeHeight(eff.fade, size, scale);
      if (fh > 0) {
        ctx.fillStyle = GREY;
        ctx.fillRect(x * scale, y * scale, size * scale, fh * scale);
      }
    }
  }
  ctx.restore();
}

function drawIconText(ctx, eff, x, y, size, scale) {
  const fontPx = 6;
  ctx.font = `${fontPx * scale}px monospace`;
  let tw = ctx.measureText(eff.text).width / scale;
  let s = 1;
  if (tw > size) {
    s = 0.5;
    ctx.font = `${fontPx * s * scale}px monospace`;
    tw *= s;
  }
  ctx.globalAlpha = 0.7;
  ctx.fillStyle = textColor(eff.kind);
  ctx.textAlign = 'left';
  ctx.textBaseline = 'alphabetic';
  ctx.fillText(eff.text, (x + size - tw - 1) * scale, (y + size - 2) * scale);
}

// BuffIndicator.layout: icon positions inside the indicator rect.
// Returns [{ x, y, visible }] (icon top-left, unscaled) for each effect index.
export function layoutBuffs(count, { x, y, width, height, large, maxBuffs = MAX_BUFFS }) {
  const size = large ? SIZE_LARGE : SIZE_SMALL;
  const right = x + width;
  const out = [];
  let row = 1;
  let rowTop = 0;
  let pos = 0;
  let lastIconRight = 0;
  for (let i = 0; i < count; i++) {
    if (i >= maxBuffs) {
      out.push({ x: 0, y: 0, visible: false, row });
      continue;
    }
    const topOffset = row > 1 && !large ? -1 : 0;
    const bx = x + pos * (size + 1);
    const by = y + rowTop - topOffset;
    out.push({
      x: bx + (large ? 0 : 1),
      y: by + (large ? 0 : 2) + topOffset,
      bx, by, bw: size + 1, bh: size + (large ? 0 : 5),
      visible: true,
      row,
    });
    pos++;
    lastIconRight = bx + size + 1 - 1;
    if (rowTop + 2 * size + 2 <= height && pos * (size + 1) + size > width) {
      row++;
      rowTop += size + 1;
      pos = 0;
    }
  }
  const excess = lastIconRight - right;
  if (excess > 0) {
    const lastRow = out.filter((r) => r.visible && r.row === row);
    if (lastRow.length > 1) {
      let adjust = excess / (lastRow.length - 1);
      if (adjust >= size * 0.48) adjust = size * 0.5;
      let cumulative = adjust * (lastRow.length - 1);
      for (let i = lastRow.length - 1; i >= 0; i--) {
        const r = lastRow[i];
        r.x -= cumulative;
        r.bx -= cumulative;
        r.visible = r.bx + r.bw <= right + 1;
        cumulative -= adjust;
      }
    }
  }
  return out;
}

// layoutBuffs depends only on the count and the rect: reuse the last result.
export function createLayoutCache() {
  let count = -1;
  let area = null;
  let rects = [];
  return (n, rect) => {
    if (n !== count || rect !== area) {
      count = n;
      area = rect;
      rects = layoutBuffs(n, rect);
    }
    return rects;
  };
}

// Tracks icons that disappeared, for BuffIndicator's grow-and-fade removal.
const NOTHING_REMOVING = Object.freeze([]);

export function createRemovalTracker() {
  let prev = new Map();
  let next = new Map();
  const removing = [];
  const drawn = [];
  return {
    update(effects, rects, now) {
      next.clear();
      effects.forEach((eff, i) => {
        const r = rects[i];
        if (r?.visible) next.set(eff.key, { eff, x: r.x, y: r.y });
      });
      if (prev.size > 0) {
        const present = new Set();
        for (const e of effects) present.add(e.key);
        for (const [key, entry] of prev) {
          if (!present.has(key)) removing.push({ ...entry, start: now });
        }
      }
      [prev, next] = [next, prev];
      for (let i = removing.length - 1; i >= 0; i--) {
        if (now - removing[i].start >= REMOVE_DURATION) removing.splice(i, 1);
      }
      if (removing.length === 0) return NOTHING_REMOVING;
      drawn.length = removing.length;
      removing.forEach((r, i) => {
        const p = Math.min(1, (now - r.start) / REMOVE_DURATION);
        drawn[i] = { ...r, alpha: 0.6 * (1 - p), grow: 1 + 5 * p };
      });
      return drawn;
    },
  };
}

const NO_CAPS = new Set(['a', 'an', 'and', 'of', 'by', 'to', 'the', 'x', 'for']);
const capitalize = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

// Messages.titleCase: English capitalises every word but a few; other
// languages use sentence case.
export function titleCase(str, lang = 'en') {
  const text = String(str || '');
  if (!String(lang).startsWith('en')) return capitalize(text);
  const words = text.split(/(?<=\s)/);
  const out = words.map((w) => (NO_CAPS.has(w.trim().toLowerCase().replace(/:|[0-9]/g, '')) ? w : capitalize(w)));
  return capitalize(out.join(''));
}
