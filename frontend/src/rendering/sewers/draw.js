import {
  ATLAS_COLUMNS,
  DEST_TILE_SIZE,
  QUADRANT,
  SOURCE_TILE_SIZE,
  WATER_SCROLL_PX_PER_SEC,
} from './constants.js';
import { BACKEND_TILE, isWallTile } from '../../constants.js';
import { getSewerTerrainInstructions } from './terrainMapper.js';
import { getSewerCap, getSewerWallInstructions } from './wallMapper.js';

const HALF_SOURCE = SOURCE_TILE_SIZE / 2;
const HALF_DEST = DEST_TILE_SIZE / 2;

const QUADRANT_RECTS = {
  [QUADRANT.TL]: {
    sxOffset: 0,
    syOffset: 0,
    sw: HALF_SOURCE,
    sh: HALF_SOURCE,
    dxOffset: 0,
    dyOffset: 0,
    dw: HALF_DEST,
    dh: HALF_DEST,
  },
  [QUADRANT.TR]: {
    sxOffset: HALF_SOURCE,
    syOffset: 0,
    sw: HALF_SOURCE,
    sh: HALF_SOURCE,
    dxOffset: HALF_DEST,
    dyOffset: 0,
    dw: HALF_DEST,
    dh: HALF_DEST,
  },
  [QUADRANT.BL]: {
    sxOffset: 0,
    syOffset: HALF_SOURCE,
    sw: HALF_SOURCE,
    sh: HALF_SOURCE,
    dxOffset: 0,
    dyOffset: HALF_DEST,
    dw: HALF_DEST,
    dh: HALF_DEST,
  },
  [QUADRANT.BR]: {
    sxOffset: HALF_SOURCE,
    syOffset: HALF_SOURCE,
    sw: HALF_SOURCE,
    sh: HALF_SOURCE,
    dxOffset: HALF_DEST,
    dyOffset: HALF_DEST,
    dw: HALF_DEST,
    dh: HALF_DEST,
  },
};

const getSourceXY = (srcIndex) => ({
  sx: (srcIndex % ATLAS_COLUMNS) * SOURCE_TILE_SIZE,
  sy: Math.floor(srcIndex / ATLAS_COLUMNS) * SOURCE_TILE_SIZE,
});

const applyCrop = (crop, sx, sy, sw, sh, dx, dy, dw, dh) => {
  if (!crop) return [sx, sy, sw, sh, dx, dy, dw, dh];
  let [nsx, nsy, nsw, nsh, ndx, ndy, ndw, ndh] = [sx, sy, sw, sh, dx, dy, dw, dh];
  if (crop.top    != null) { nsh = sh * crop.top; ndh = dh * crop.top; }
  if (crop.bottom != null) { nsy += sh * (1 - crop.bottom); nsh = sh * crop.bottom; ndy += dh * (1 - crop.bottom); ndh = dh * crop.bottom; }
  if (crop.left   != null) { nsw = sw * crop.left; ndw = dw * crop.left; }
  if (crop.right  != null) { nsx += sw * (1 - crop.right); nsw = sw * crop.right; ndx += dw * (1 - crop.right); ndw = dw * crop.right; }
  return [nsx, nsy, nsw, nsh, ndx, ndy, ndw, ndh];
};

export const drawInstructions = (ctx, atlasImage, instructions, x, y) => {
  if (!atlasImage || !instructions || instructions.length === 0) return;

  const dx = x * DEST_TILE_SIZE;
  const dy = y * DEST_TILE_SIZE;

  for (const instruction of instructions) {
    const { srcIndex, quadrant = QUADRANT.FULL, alpha, rotate, srcOffset, crop, flipX } = instruction;
    if (typeof srcIndex !== 'number') continue;

    const raw = getSourceXY(srcIndex);
    const sx = raw.sx + (srcOffset?.x ?? 0);
    const sy = raw.sy + (srcOffset?.y ?? 0);
    const needsRotation = rotate != null && rotate !== 0;
    const needsTransform = needsRotation || flipX;
    const prevAlpha = ctx.globalAlpha;

    if (typeof alpha === 'number') ctx.globalAlpha = alpha;

    if (needsTransform) ctx.save();

    if (quadrant === QUADRANT.FULL) {
      if (needsTransform) {
        ctx.translate(dx + HALF_DEST, dy + HALF_DEST);
        if (flipX) ctx.scale(-1, 1);
        if (needsRotation) ctx.rotate(rotate * Math.PI / 180);
        ctx.drawImage(atlasImage, sx, sy, SOURCE_TILE_SIZE, SOURCE_TILE_SIZE, -HALF_DEST, -HALF_DEST, DEST_TILE_SIZE, DEST_TILE_SIZE);
      } else {
        const [csx, csy, csw, csh, cdx, cdy, cdw, cdh] =
          applyCrop(crop, sx, sy, SOURCE_TILE_SIZE, SOURCE_TILE_SIZE, dx, dy, DEST_TILE_SIZE, DEST_TILE_SIZE);
        ctx.drawImage(atlasImage, csx, csy, csw, csh, cdx, cdy, cdw, cdh);
      }
    } else {
      const rect = QUADRANT_RECTS[quadrant];
      if (rect) {
        if (needsTransform) {
          const cx = dx + rect.dxOffset + rect.dw / 2;
          const cy = dy + rect.dyOffset + rect.dh / 2;
          ctx.translate(cx, cy);
          if (flipX) ctx.scale(-1, 1);
          if (needsRotation) ctx.rotate(rotate * Math.PI / 180);
          ctx.drawImage(atlasImage, sx + rect.sxOffset, sy + rect.syOffset, rect.sw, rect.sh, -rect.dw / 2, -rect.dh / 2, rect.dw, rect.dh);
        } else {
          ctx.drawImage(atlasImage, sx + rect.sxOffset, sy + rect.syOffset, rect.sw, rect.sh, dx + rect.dxOffset, dy + rect.dyOffset, rect.dw, rect.dh);
        }
      }
    }

    if (needsTransform) ctx.restore();
    if (typeof alpha === 'number') ctx.globalAlpha = prevAlpha;
  }
};

export const getWaterTextureForDepth = (depth, waterFrames) => {
  if (!waterFrames || waterFrames.length === 0) return null;
  const region = Math.min(
    waterFrames.length - 1,
    Math.max(0, Math.floor(((depth ?? 1) - 1) / 5))
  );
  return waterFrames[region] ?? waterFrames[0];
};

export const buildWaterClipPath = (grid, visibleSet) => {
  if (!grid || grid.length === 0) return null;
  const path = new Path2D();
  let hasAny = false;
  for (let y = 0; y < grid.length; y++) {
    const row = grid[y];
    if (!row) continue;
    for (let x = 0; x < row.length; x++) {
      if (row[x] !== BACKEND_TILE.FLOOR_WATER.id) continue;
      if (visibleSet && !visibleSet.has(`${x},${y}`)) continue;
      path.rect(x * DEST_TILE_SIZE, y * DEST_TILE_SIZE, DEST_TILE_SIZE, DEST_TILE_SIZE);
      hasAny = true;
    }
  }
  return hasAny ? path : null;
};

// Splits every water cell into one of two clip paths:
//   visible — water the player currently sees (animated scroll drawn here),
//   hidden  — discovered water beyond LOS (drawn flat & dark so no flowing
//             texture is ever visible there). Unexplored cells are skipped:
//             drawGrid already blacks them out.
export const buildWaterClipPaths = (grid, vision) => {
  if (!grid || grid.length === 0) return { visible: null, hidden: null };
  const visitedPath = new Path2D();
  const hiddenPath = new Path2D();
  let hasVisible = false;
  let hasHidden = false;
  const discovered = vision?.discovered;
  const visibleSet = vision?.visible;
  for (let y = 0; y < grid.length; y++) {
    const row = grid[y];
    if (!row) continue;
    for (let x = 0; x < row.length; x++) {
      if (row[x] !== BACKEND_TILE.FLOOR_WATER.id) continue;
      const key = `${x},${y}`;
      if (discovered && !discovered.has(key)) continue;
      const inView = visibleSet ? visibleSet.has(key) : false;
      const path = inView ? visitedPath : hiddenPath;
      path.rect(x * DEST_TILE_SIZE, y * DEST_TILE_SIZE, DEST_TILE_SIZE, DEST_TILE_SIZE);
      if (inView) hasVisible = true;
      else hasHidden = true;
    }
  }
  return {
    visible: hasVisible ? visitedPath : null,
    hidden: hasHidden ? hiddenPath : null,
  };
};

// Fill colour for water beyond LOS: the same flat base blue as grid.js's
// tile-7 fallback, pre-darkened look comes from the fog overlay afterwards so
// explored-out-of-FOV water reads as calm, dark water (SPD parity) with no
// flowing surface texture.
const CALM_WATER_COLOR = '#2f5f7a';

export const drawWaterBackground = (ctx, waterTex, visibleClipPath, hiddenClipPath, bounds, nowMs) => {
  if (!waterTex || !bounds) return;

  // 1) Calm pass: flat, dark water over discovered-but-out-of-FOV cells. No
  //    texture, no scroll — nothing that reads as flowing beyond sight.
  if (hiddenClipPath) {
    ctx.save();
    ctx.clip(hiddenClipPath);
    ctx.fillStyle = CALM_WATER_COLOR;
    ctx.fillRect(bounds.x, bounds.y, bounds.w, bounds.h);
    ctx.restore();
  }

  // 2) Animated scroll pass drawn only over currently-visible water cells, so
  //    the flowing animation is never visible beyond line of sight.
  if (!visibleClipPath) return;
  const scale = DEST_TILE_SIZE / SOURCE_TILE_SIZE;
  const scrollPx = -(nowMs / 1000) * WATER_SCROLL_PX_PER_SEC;
  const pattern = ctx.createPattern(waterTex, 'repeat');
  if (!pattern) return;
  pattern.setTransform(
    new DOMMatrix().scaleSelf(scale).translateSelf(0, scrollPx / scale)
  );
  ctx.save();
  ctx.clip(visibleClipPath);
  ctx.fillStyle = pattern;
  ctx.fillRect(bounds.x, bounds.y, bounds.w, bounds.h);
  ctx.restore();
};

// Two-pass render adapted from SPD's terrain + walls tilemaps:
//   base = RAISED_WALL face (wall above floor) or WALL_INTERNAL (wall surrounded
//          by walls), OR the normal terrain (floor/grass/water/door) for
//          non-wall cells. Drawn before entities.
//   cap  = WALL_OVERHANG / WALL_INTERNAL / door caps drawn AFTER entities so
//          chars are partially obscured by wall tops and door overhangs, same
//          z-order as SPD's DungeonWallsTilemap which is added after the mobs
//          group in GameScene.

export const drawSewerTileBase = (ctx, atlasImage, grid, x, y, tile, openDoors = new Set(), depth = 1) => {
  const instructions = isWallTile(tile)
    ? getSewerWallInstructions(grid, x, y)
    : getSewerTerrainInstructions(grid, x, y, tile, openDoors, depth);

  const isWater = tile === BACKEND_TILE.FLOOR_WATER.id;
  if (instructions.length === 0 && !isWater) return false;

  drawInstructions(ctx, atlasImage, instructions, x, y);

  if (typeof window !== 'undefined' && window.__debugTileIds) {
    const dx = x * DEST_TILE_SIZE;
    const dy = y * DEST_TILE_SIZE;
    ctx.save();
    ctx.font = 'bold 8px monospace';
    ctx.fillStyle = 'black';
    ctx.fillText(String(tile), dx + 2, dy + 8);
    ctx.fillStyle = 'white';
    ctx.fillText(String(tile), dx + 1, dy + 7);
    ctx.restore();
  }

  return true;
};

export const drawSewerTileCap = (ctx, atlasImage, grid, x, y, tile, openDoors) => {
  const cap = getSewerCap(grid, x, y, tile, openDoors);
  if (cap == null) return false;
  drawInstructions(ctx, atlasImage, [{ srcIndex: cap, quadrant: QUADRANT.FULL }], x, y);
  return true;
};
