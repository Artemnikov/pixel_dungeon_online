import { BACKEND_TILE, hashCell, isGrassTile, TILE_SIZE } from '../../constants';
import { drawSpriteTile, fallbackTileMap } from '../sprites';
import { drawSewerTileBase, drawSewerTileCap } from '../sewers/draw';
import { tilesForDepth } from '../regions';
import { drawFog, drawFogCaps } from './fog';

export function drawGrid(ctx, { grid, depth, region, assetImages, visionRef, openDoorsRef }) {
  // SPD tile-sheets share the same atlas layout per region — pick the
  // right PNG for this depth, then run the same autotiler pipeline.
  const regionTiles = tilesForDepth(assetImages, depth, region);

  for (let y = 0; y < grid.length; y++) {
    for (let x = 0; x < grid[y].length; x++) {
      const tile = grid[y][x];
      if (tile === 0) {
        ctx.fillStyle = 'black';
        ctx.fillRect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE);
        continue;
      }

      const key = `${x},${y}`;
      const isDiscovered = visionRef.current.discovered.has(key);

      if (!isDiscovered) {
        ctx.fillStyle = 'black';
        ctx.fillRect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE);
        continue;
      }

      let tileDrawn = false;

      if (regionTiles) {
        tileDrawn = drawSewerTileBase(
          ctx,
          regionTiles,
          grid,
          x,
          y,
          tile,
          openDoorsRef.current,
          depth
        );
      }

      if (!tileDrawn) {
        const tileCoords = fallbackTileMap[tile];
        if (tileCoords && regionTiles) {
          drawSpriteTile(ctx, regionTiles, tileCoords, x, y);
          tileDrawn = true;
        }
      }

      if (!tileDrawn) {
        if (tile === 3) ctx.fillStyle = '#855';
        else if (tile === 4) ctx.fillStyle = '#aa4';
        else if (tile === 5) ctx.fillStyle = '#4aa';
        else if (tile === 6) ctx.fillStyle = '#6f5234';
        else if (tile === 7) ctx.fillStyle = '#2f5f7a';
        else if (tile === 8) ctx.fillStyle = '#666';
        else if (tile === 9) ctx.fillStyle = '#3f7f3f';
        else if (tile === 10) ctx.fillStyle = '#8a5d23';
        else ctx.fillStyle = '#222';
        ctx.fillRect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE);
      }

      if (assetImages?.terrainFeatures && (isGrassTile(tile) || tile === BACKEND_TILE.EMBERS.id)) {
        const stage = Math.min(Math.max(0, Math.floor(((depth || 1) - 1) / 5)), 4);
        const alt = (hashCell(x, y) % 100) >= 50 ? 1 : 0;
        let featureIndex = null;
        if (tile === BACKEND_TILE.HIGH_GRASS.id) {
          featureIndex = 9 + 16 * stage + alt;
        } else if (tile === BACKEND_TILE.FURROWED_GRASS.id) {
          featureIndex = 11 + 16 * stage + alt;
        } else if (tile === BACKEND_TILE.FLOOR_GRASS.id) {
          featureIndex = 13 + 16 * stage + alt;
        } else if (tile === BACKEND_TILE.EMBERS.id) {
          featureIndex = 89 + alt;
        }

        if (featureIndex != null) {
          const fsx = (featureIndex % 16) * 16;
          const fsy = Math.floor(featureIndex / 16) * 16;
          ctx.drawImage(
            assetImages.terrainFeatures,
            fsx, fsy, 16, 16,
            x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE
          );
        }
      }
    }
  }

  drawFog(ctx, { grid, visionRef, openDoorsRef });
}

// Second pass: wall overhangs + door caps drawn AFTER items / mobs / players
// so chars are partially obscured by wall tops and door overhangs, mirroring
// the upper half of SPD's DungeonWallsTilemap.
export function drawGridCaps(ctx, { grid, depth, region, assetImages, visionRef, openDoorsRef }) {
  const regionTiles = tilesForDepth(assetImages, depth, region);
  if (!regionTiles) return;

  const capCells = [];

  for (let y = 0; y < grid.length; y++) {
    for (let x = 0; x < grid[y].length; x++) {
      const tile = grid[y][x];
      if (tile === 0) continue;

      const key = `${x},${y}`;
      if (!visionRef.current.discovered.has(key)) continue;

      if (drawSewerTileCap(ctx, regionTiles, grid, x, y, tile, openDoorsRef?.current)) {
        capCells.push([x, y]);
      }
    }
  }

  drawFogCaps(ctx, capCells);
}
