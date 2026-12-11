import { getTileDescriptor, isDoorTile, isWallStitcheable, isWallTile, TILE_SIZE } from '../../constants.js';
import { VIS_DISCOVERED, VIS_UNSEEN, VIS_VISIBLE, wallEdgeDarkness } from './wallFog.js';

export const FOG_TEXELS_PER_TILE = 4;
export const FOG_BLUR_SIGMA_TILES = 0.35;
export const FOG_FRONTIER_TILES = 0.25;
export const FOG_FADE_MS = 180;

const ALPHA = {
  [VIS_VISIBLE]: 0,
  [VIS_DISCOVERED]: 153,
  [VIS_UNSEEN]: 255,
};

const HARD_BLACK = 1;
const PINNED = 2;
const SOLID = 4;
const SEED = 8;

export const buildFogField = (grid, vision, openDoors = null) => {
  const rows = grid.length;
  const cols = rows > 0 ? grid[0].length : 0;
  const texW = cols * 2;
  const field = new Uint8Array(texW * rows * 2);
  const solid = new Uint8Array(texW * rows * 2);
  const hardBlack = new Uint8Array(cols * rows);
  const seedCells = new Uint8Array(cols * rows);
  const pinnedCells = new Uint8Array(cols * rows);

  const fill = (target, x, y, left, right) => {
    const i = y * 2 * texW + x * 2;
    target[i] = left;
    target[i + 1] = right;
    target[i + texW] = left;
    target[i + texW + 1] = right;
  };

  for (let y = 0; y < rows; y++) {
    for (let x = 0; x < cols; x++) {
      const tile = grid[y][x];
      const key = `${x},${y}`;
      const c = y * cols + x;
      if (tile === 0 || !vision.discovered.has(key)) {
        fill(field, x, y, 255, 255);
        hardBlack[c] = 1;
        if (tile === 0 || isWallStitcheable(tile)) fill(solid, x, y, 1, 1);
        else seedCells[c] = 1;
        continue;
      }
      if (
        isWallTile(tile) ||
        (isDoorTile(tile) && getTileDescriptor(tile).seethrough === false && !openDoors?.has(key))
      ) {
        pinnedCells[c] = 1;
      }
      if (isWallTile(tile)) {
        const { left, right } = wallEdgeDarkness(grid, vision, x, y);
        fill(field, x, y, ALPHA[left], ALPHA[right]);
        fill(solid, x, y, left === VIS_UNSEEN ? 1 : 0, right === VIS_UNSEEN ? 1 : 0);
      } else {
        const a = vision.visible.has(key) ? 0 : 153;
        fill(field, x, y, a, a);
      }
    }
  }

  return { cols, rows, field, solid, hardBlack, seedCells, pinnedCells };
};

const boxBlurPass = (src, dst, count, stride, lines, lineStride, r) => {
  const win = 2 * r + 1;
  const last = count - 1;
  for (let l = 0; l < lines; l++) {
    const base = l * lineStride;
    let sum = 0;
    for (let j = -r; j <= r; j++) {
      sum += src[base + Math.min(last, Math.max(0, j)) * stride];
    }
    for (let i = 0; i < count; i++) {
      dst[base + i * stride] = sum / win;
      const add = Math.min(last, i + r + 1);
      const sub = Math.max(0, i - r);
      sum += src[base + add * stride] - src[base + sub * stride];
    }
  }
};

const gaussianBlur = (a, texW, texH, sigma) => {
  const r = Math.round((Math.sqrt(4 * sigma * sigma + 1) - 1) / 2);
  if (r < 1) return;
  const tmp = new Float32Array(a.length);
  for (let pass = 0; pass < 3; pass++) {
    boxBlurPass(a, tmp, texW, 1, texH, texW, r);
    boxBlurPass(tmp, a, texH, texW, texW, 1, r);
  }
};

const dilateFrontier = (a, mask, texW, texH, radius) => {
  const r = Math.floor(radius);
  if (r < 1) return;
  const INF = 0xffff;
  const dist = new Uint16Array(texW * texH);
  for (let x = 0; x < texW; x++) {
    let d = INF;
    for (let y = 0; y < texH; y++) {
      const i = y * texW + x;
      d = mask[i] & SEED ? 0 : Math.min(INF, d + 1);
      dist[i] = d;
    }
    d = INF;
    for (let y = texH - 1; y >= 0; y--) {
      const i = y * texW + x;
      d = mask[i] & SEED ? 0 : Math.min(INF, d + 1);
      if (d < dist[i]) dist[i] = d;
    }
  }
  const r2 = radius * radius;
  for (let y = 0; y < texH; y++) {
    const row = y * texW;
    for (let x = 0; x < texW; x++) {
      if (mask[row + x] & (PINNED | SOLID)) continue;
      const lo = Math.max(0, x - r);
      const hi = Math.min(texW - 1, x + r);
      for (let xx = lo; xx <= hi; xx++) {
        const dy = dist[row + xx];
        const dx = xx - x;
        if (dx * dx + dy * dy <= r2) {
          a[row + x] = 255;
          break;
        }
      }
    }
  }
};

export const smoothFogField = (
  built,
  {
    texelsPerTile = FOG_TEXELS_PER_TILE,
    sigmaTiles = FOG_BLUR_SIGMA_TILES,
    frontierTiles = FOG_FRONTIER_TILES,
  } = {}
) => {
  const { cols, rows, field, solid, hardBlack, seedCells, pinnedCells } = built;
  const k = Math.max(1, Math.round(texelsPerTile / 2));
  const N = k * 2;
  const texW = cols * N;
  const texH = rows * N;
  const srcW = cols * 2;
  const n = texW * texH;
  const a = new Float32Array(n);
  const base = new Uint8Array(n);
  const mask = new Uint8Array(n);

  for (let ty = 0; ty < texH; ty++) {
    const sy = Math.floor(ty / k) * srcW;
    const cy = Math.floor(ty / N) * cols;
    const row = ty * texW;
    for (let tx = 0; tx < texW; tx++) {
      const s = sy + Math.floor(tx / k);
      const c = cy + Math.floor(tx / N);
      const i = row + tx;
      a[i] = base[i] = field[s];
      mask[i] =
        (hardBlack[c] ? HARD_BLACK : 0) |
        (pinnedCells[c] ? PINNED : 0) |
        (solid[s] ? SOLID : 0) |
        (seedCells[c] ? SEED : 0);
    }
  }

  if (frontierTiles > 0) dilateFrontier(a, mask, texW, texH, frontierTiles * N);

  const sigma = sigmaTiles * N;
  if (sigma > 0) {
    const w = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      w[i] = mask[i] & SOLID ? 0 : 1;
      a[i] *= w[i];
    }
    gaussianBlur(a, texW, texH, sigma);
    gaussianBlur(w, texW, texH, sigma);
    for (let i = 0; i < n; i++) a[i] = w[i] > 1e-3 ? a[i] / w[i] : 255;
  }

  const alpha = new Uint8ClampedArray(n);
  for (let i = 0; i < n; i++) {
    const m = mask[i];
    if (m & (HARD_BLACK | SOLID)) alpha[i] = 255;
    else if (m & PINNED) alpha[i] = Math.min(a[i], base[i]);
    else alpha[i] = a[i];
  }
  return { texW, texH, alpha };
};

const DRAW_NONE = 0;
const DRAW_FLAT = 1;
const DRAW_SMOOTH = 2;
const DRAW_SOLID = 3;

export const classifyHalves = (alpha, texW, texH, cols, rows) => {
  const N = texW / cols;
  const k = N / 2;
  const halves = cols * 2;
  const out = new Uint8Array(halves * rows);
  for (let y = 0; y < rows; y++) {
    const ty0 = Math.max(0, y * N - 1);
    const ty1 = Math.min(texH - 1, (y + 1) * N);
    for (let h = 0; h < halves; h++) {
      const tx0 = Math.max(0, h * k - 1);
      const tx1 = Math.min(texW - 1, (h + 1) * k);
      let lo = 255;
      let hi = 0;
      for (let ty = ty0; ty <= ty1; ty++) {
        const row = ty * texW;
        for (let tx = tx0; tx <= tx1; tx++) {
          const v = alpha[row + tx];
          if (v < lo) lo = v;
          if (v > hi) hi = v;
        }
      }
      out[y * halves + h] = hi === 0 ? DRAW_NONE : lo === hi ? DRAW_FLAT : DRAW_SMOOTH;
    }
  }
  return out;
};

export const combineClasses = (a, b) => {
  const out = new Uint8Array(a.length);
  for (let i = 0; i < a.length; i++) {
    const none = a[i] === DRAW_NONE && b[i] === DRAW_NONE;
    const flat = a[i] <= DRAW_FLAT && b[i] <= DRAW_FLAT;
    out[i] = none ? DRAW_NONE : flat ? DRAW_FLAT : DRAW_SMOOTH;
  }
  return out;
};

export const mergeDrawRects = (kinds, halves, rows) => {
  const rects = [];
  let above = new Map();
  for (let y = 0; y < rows; y++) {
    const here = new Map();
    let h = 0;
    while (h < halves) {
      const kind = kinds[y * halves + h];
      let end = h;
      while (end + 1 < halves && kinds[y * halves + end + 1] === kind) end++;
      if (kind !== DRAW_NONE) {
        const key = (kind * 4096 + h) * 4096 + end;
        const idx = above.get(key);
        if (idx !== undefined) {
          rects[idx][4] = y;
          here.set(key, idx);
        } else {
          here.set(key, rects.length);
          rects.push([kind, h, end, y, y]);
        }
      }
      h = end + 1;
    }
    above = here;
  }
  return rects;
};

const solidHalvesOf = (built) => {
  const halves = built.cols * 2;
  const out = new Uint8Array(halves * built.rows);
  for (let y = 0; y < built.rows; y++) {
    out.set(built.solid.subarray(y * 2 * halves, y * 2 * halves + halves), y * halves);
  }
  return out;
};

const withSolid = (classes, solidHalves) => {
  const out = new Uint8Array(classes.length);
  for (let i = 0; i < classes.length; i++) out[i] = solidHalves[i] ? DRAW_SOLID : classes[i];
  return out;
};

const state = {
  curr: null,
  prev: null,
  scratch: null,
  cacheVisible: null,
  cacheDiscoveredSize: -1,
  cacheGrid: null,
  cacheDoors: null,
  texW: 0,
  texH: 0,
  cols: 0,
  rows: 0,
  fadeStart: 0,
  fading: false,
  drawn: null,
  classes: null,
  prevClasses: null,
  steadyKinds: null,
  steadyRects: null,
  fadeKinds: null,
  fadeRects: null,
};

const createCpuCanvas = () => {
  const canvas = document.createElement('canvas');
  canvas.getContext('2d', { willReadFrequently: true });
  return canvas;
};

const ensureCanvases = () => {
  if (state.curr) return;
  state.curr = createCpuCanvas();
  state.prev = createCpuCanvas();
  state.scratch = createCpuCanvas();
};

const sizeCanvas = (canvas, w, h) => {
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
};

const uploadAlpha = (canvas, w, h, alpha) => {
  sizeCanvas(canvas, w, h);
  const rgba = new Uint8ClampedArray(w * h * 4);
  for (let i = 0; i < alpha.length; i++) rgba[i * 4 + 3] = alpha[i];
  canvas.getContext('2d').putImageData(new ImageData(rgba, w, h), 0, 0);
};

const copyCanvas = (dst, src) => {
  sizeCanvas(dst, src.width, src.height);
  const ctx = dst.getContext('2d');
  ctx.clearRect(0, 0, dst.width, dst.height);
  ctx.drawImage(src, 0, 0);
};

const blendInto = (target, t) => {
  const ctx = target.getContext('2d');
  ctx.clearRect(0, 0, target.width, target.height);
  ctx.globalCompositeOperation = 'lighter';
  ctx.globalAlpha = 1 - t;
  ctx.drawImage(state.prev, 0, 0);
  ctx.globalAlpha = t;
  ctx.drawImage(state.curr, 0, 0);
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = 'source-over';
};

const fadeProgress = (now) => {
  if (!state.fading) return 1;
  const t = Math.min(1, Math.max(0, (now - state.fadeStart) / FOG_FADE_MS));
  return t * t * (3 - 2 * t);
};

const rebuild = (grid, vision, doors, now) => {
  const built = buildFogField(grid, vision, doors);
  const tex = smoothFogField(built);
  const classes = classifyHalves(tex.alpha, tex.texW, tex.texH, built.cols, built.rows);
  const sameLayout =
    state.cacheGrid !== null &&
    state.cols === built.cols &&
    state.rows === built.rows &&
    state.texW === tex.texW &&
    state.texH === tex.texH;

  if (sameLayout) {
    const t = fadeProgress(now);
    if (state.fading && t < 1) {
      blendInto(state.scratch, t);
      copyCanvas(state.prev, state.scratch);
      state.prevClasses = combineClasses(state.prevClasses, state.classes);
    } else {
      copyCanvas(state.prev, state.curr);
      state.prevClasses = state.classes;
    }
    state.fading = true;
    state.fadeStart = now;
  } else {
    state.fading = false;
    state.prevClasses = null;
  }

  uploadAlpha(state.curr, tex.texW, tex.texH, tex.alpha);
  sizeCanvas(state.scratch, tex.texW, tex.texH);
  state.texW = tex.texW;
  state.texH = tex.texH;
  state.cols = built.cols;
  state.rows = built.rows;
  state.classes = classes;
  const halves = built.cols * 2;
  const solidHalves = solidHalvesOf(built);
  state.steadyKinds = withSolid(classes, solidHalves);
  state.steadyRects = mergeDrawRects(state.steadyKinds, halves, built.rows);
  if (state.fading) {
    state.fadeKinds = withSolid(combineClasses(state.prevClasses, classes), solidHalves);
    state.fadeRects = mergeDrawRects(state.fadeKinds, halves, built.rows);
  } else {
    state.fadeKinds = null;
    state.fadeRects = null;
  }
};

const drawRects = (ctx, rects) => {
  const N = state.texW / state.cols;
  const k = N / 2;
  const half = TILE_SIZE / 2;
  const m = ctx.getTransform();
  const snap = m.b === 0 && m.c === 0 && m.a > 0 && m.d > 0;
  const W = ctx.canvas.width;
  const H = ctx.canvas.height;
  ctx.save();
  ctx.fillStyle = '#000';
  if (snap) ctx.setTransform(1, 0, 0, 1, 0, 0);
  for (const [kind, h0, h1, y0, y1] of rects) {
    let x0 = h0 * half;
    let x1 = (h1 + 1) * half;
    let top = y0 * TILE_SIZE;
    let bottom = (y1 + 1) * TILE_SIZE;
    if (snap) {
      x0 = Math.round(m.a * x0 + m.e);
      x1 = Math.round(m.a * x1 + m.e);
      top = Math.round(m.d * top + m.f);
      bottom = Math.round(m.d * bottom + m.f);
      if (x1 <= Math.max(0, x0) || x0 >= W || bottom <= Math.max(0, top) || top >= H) continue;
    }
    if (kind === DRAW_SOLID) {
      ctx.fillRect(x0, top, x1 - x0, bottom - top);
      continue;
    }
    ctx.imageSmoothingEnabled = kind === DRAW_SMOOTH;
    ctx.drawImage(
      state.drawn,
      h0 * k, y0 * N, (h1 - h0 + 1) * k, (y1 - y0 + 1) * N,
      x0, top, x1 - x0, bottom - top
    );
  }
  ctx.restore();
};

export const drawFog = (ctx, { grid, visionRef, openDoorsRef }) => {
  state.drawn = null;
  if (!grid.length || !grid[0].length) return;
  ensureCanvases();
  const vision = visionRef.current;
  const doors = openDoorsRef?.current ?? null;
  const now = performance.now();

  if (
    state.cacheVisible !== vision.visible ||
    state.cacheDiscoveredSize !== vision.discovered.size ||
    state.cacheGrid !== grid ||
    state.cacheDoors !== doors
  ) {
    rebuild(grid, vision, doors, now);
    state.cacheVisible = vision.visible;
    state.cacheDiscoveredSize = vision.discovered.size;
    state.cacheGrid = grid;
    state.cacheDoors = doors;
  }

  const t = fadeProgress(now);
  if (state.fading && t < 1) {
    blendInto(state.scratch, t);
    state.drawn = state.scratch;
  } else {
    state.fading = false;
    state.drawn = state.curr;
  }
  drawRects(ctx, state.fading ? state.fadeRects : state.steadyRects);
};

export const drawFogCaps = (ctx, cells) => {
  if (!state.drawn || cells.length === 0) return;
  const kinds = state.fading ? state.fadeKinds : state.steadyKinds;
  const halves = state.cols * 2;
  const runs = [];
  let run = null;
  for (const [x, y] of cells) {
    for (let h = x * 2; h <= x * 2 + 1; h++) {
      const kind = kinds[y * halves + h];
      if (run && run[0] === kind && run[3] === y && run[2] === h - 1) {
        run[2] = h;
      } else if (kind !== DRAW_NONE) {
        run = [kind, h, h, y, y];
        runs.push(run);
      } else {
        run = null;
      }
    }
  }
  drawRects(ctx, runs);
};
