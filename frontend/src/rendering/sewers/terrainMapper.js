import {
  CHASM_INDEX,
  QUADRANT,
  QUADRANT_NEIGHBORS,
  TERRAIN_INDEX,
  WALL_INDEX,
} from './constants.js';
import {
  BACKEND_TILE,
  hashCell,
  isGrassTile,
  isSidewaysDoor,
  isWallTile,
  isWaterStitcheable,
} from '../../constants.js';

const getTile = (grid, x, y) => {
  if (y < 0 || y >= grid.length) return BACKEND_TILE.VOID.id;
  if (x < 0 || x >= grid[y].length) return BACKEND_TILE.VOID.id;
  return grid[y][x];
};

const pickVariant = (variants, x, y, salt = 0) => {
  const idx = (hashCell(x + salt, y - salt) + salt) % variants.length;
  return variants[idx];
};

const pickMineVariantOffset = (x, y) => {
  const v = hashCell(x, y) % 100;
  if (v >= 95) return 2;
  if (v >= 50) return 1;
  return 0;
};

const shouldUseCornerType = (grid, x, y, matcher, quadrant) => {
  const cells = QUADRANT_NEIGHBORS[quadrant];
  let matches = 0;
  for (const [dx, dy] of cells) {
    if (matcher(getTile(grid, x + dx, y + dy))) matches += 1;
  }
  return matches >= 3;
};

const getFloorBase = (x, y) => pickVariant(TERRAIN_INDEX.FLOOR_VARIANTS, x, y);

const getTerrainQuadrants = (grid, x, y, matcher, centerVariants, edgeByQuadrant, salt, depth = 1) => {
  const center = pickVariant(centerVariants, x, y, salt);
  const out = [];
  const useSafeEdges = depth > 15;
  for (const quadrant of [QUADRANT.TL, QUADRANT.TR, QUADRANT.BL, QUADRANT.BR]) {
    const isCorner = shouldUseCornerType(grid, x, y, matcher, quadrant);
    out.push({
      srcIndex: isCorner || useSafeEdges ? center : edgeByQuadrant[quadrant],
      quadrant,
    });
  }
  return out;
};

const _isTrapTile = (tile) =>
  tile === BACKEND_TILE.SECRET_TRAP.id ||
  tile === BACKEND_TILE.TRAP.id ||
  tile === BACKEND_TILE.INACTIVE_TRAP.id;

export const getSewerTerrainInstructions = (grid, x, y, tile, openDoors = new Set(), depth = 1) => {
  if (tile === BACKEND_TILE.VOID.id) return [];

  if (tile === BACKEND_TILE.FLOOR.id || _isTrapTile(tile)) {
    return [{ srcIndex: getFloorBase(x, y), quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.FLOOR_WOOD.id) {
    return [{ srcIndex: BACKEND_TILE.FLOOR_WOOD.atlasIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.FLOOR_COBBLE.id) {
    return [{ srcIndex: BACKEND_TILE.FLOOR_COBBLE.atlasIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.STAIRS_UP.id || tile === BACKEND_TILE.STAIRS_DOWN.id) {
    return [
      { srcIndex: pickVariant(TERRAIN_INDEX.FLOOR_ALT_VARIANTS, x, y), quadrant: QUADRANT.FULL },
      {
        srcIndex: tile === BACKEND_TILE.STAIRS_UP.id ? BACKEND_TILE.STAIRS_UP.atlasIndex : BACKEND_TILE.STAIRS_DOWN.atlasIndex,
        quadrant: QUADRANT.FULL,
      },
    ];
  }

  if (tile === BACKEND_TILE.DOOR.id || tile === BACKEND_TILE.OPEN_DOOR.id || tile === BACKEND_TILE.LOCKED_DOOR.id || tile === BACKEND_TILE.LOCKED_EXIT.id || tile === BACKEND_TILE.CRYSTAL_DOOR.id || tile === BACKEND_TILE.HERO_LKD_DR.id) {
    // Side door: when the cell above is a wall, the door is set into a
    // vertical wall and always uses the side-door body sprite, regardless of
    // open/closed/locked state — SPD's getRaisedDoorTile has no open-state
    // branch here. The open/closed visual instead comes entirely from the
    // wall cap above (DOOR_SIDEWAYS vs nothing) and the overhang cap on this
    // same cell (DOOR_SIDEWAYS_OVERHANG vs _CLOSED), both in wallMapper.js.
    if (isSidewaysDoor(grid, x, y, getTile)) {
      return [{ srcIndex: WALL_INDEX.RAISED_DOOR_SIDEWAYS, quadrant: QUADRANT.FULL }];
    }
    // Top-facing door: raised 3D door sprite (SPD's RAISED_DOOR family).
    // Adjacent-wall stitching is handled by wallMapper.getSewerCap
    // (DOOR_OVERHANG family).
    const srcIndex = tile === BACKEND_TILE.CRYSTAL_DOOR.id
      ? WALL_INDEX.RAISED_DOOR_CRYSTAL
      : (tile === BACKEND_TILE.LOCKED_DOOR.id || tile === BACKEND_TILE.LOCKED_EXIT.id || tile === BACKEND_TILE.HERO_LKD_DR.id
        ? WALL_INDEX.RAISED_DOOR_LOCKED
        : (tile === BACKEND_TILE.OPEN_DOOR.id ? WALL_INDEX.RAISED_DOOR_OPEN
          : (openDoors.has(`${x},${y}`) ? WALL_INDEX.RAISED_DOOR_OPEN : WALL_INDEX.RAISED_DOOR)));
    return [{ srcIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.FLOOR_WATER.id) {
    let mask = 0;
    if (isWaterStitcheable(getTile(grid, x, y - 1))) mask |= 1;  // top
    if (isWaterStitcheable(getTile(grid, x + 1, y))) mask |= 2;  // right
    if (isWaterStitcheable(getTile(grid, x, y + 1))) mask |= 4;  // bottom
    if (isWaterStitcheable(getTile(grid, x - 1, y))) mask |= 8;  // left
    // No stitcheable neighbour (interior water, or water whose only non-water
    // neighbour is a CHASM/VOID pit, which SPD never stitches) -> draw the
    // plain water tile (SPD's WATER+0). In these atlases that base sprite is
    // transparent, so the animated water background shows through underneath,
    // keeping the surface uniform like SPD's inland water.
    if (mask === 0) return [{ srcIndex: TERRAIN_INDEX.WATER_STITCH_BASE, quadrant: QUADRANT.FULL }];
    return [{ srcIndex: TERRAIN_INDEX.WATER_STITCH_BASE + mask, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.CHASM.id) {
    const above = getTile(grid, x, y - 1);
    let srcIndex = CHASM_INDEX.BASE;
    if (isWallTile(above)) {
      srcIndex = CHASM_INDEX.WALL;
    } else if (above === BACKEND_TILE.FLOOR_WATER.id) {
      srcIndex = CHASM_INDEX.WATER;
    } else if (above !== BACKEND_TILE.VOID.id && above !== BACKEND_TILE.CHASM.id) {
      srcIndex = CHASM_INDEX.FLOOR;
    }
    return [{ srcIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.FLOOR_GRASS.id) {
    const instructions = [{ srcIndex: getFloorBase(x, y), quadrant: QUADRANT.FULL }];
    instructions.push(
      ...getTerrainQuadrants(
        grid,
        x,
        y,
        isGrassTile,
        TERRAIN_INDEX.GRASS_CENTER,
        TERRAIN_INDEX.GRASS_EDGE,
        31,
        depth
      )
    );
    return instructions;
  }

  if (tile === BACKEND_TILE.EMBERS.id) {
    const embersTile = (hashCell(x, y) & 1) ? TERRAIN_INDEX.EMBERS_BASE[1] : TERRAIN_INDEX.EMBERS_BASE[0];
    return [{ srcIndex: embersTile, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.ALCHEMY.id) {
    return [{ srcIndex: BACKEND_TILE.ALCHEMY.atlasIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.BARRICADE.id) {
    return [{ srcIndex: WALL_INDEX.RAISED_BARRICADE, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.WELL.id) {
    return [{ srcIndex: getFloorBase(x, y), quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.STATUE.id) {
    return [{ srcIndex: BACKEND_TILE.STATUE.atlasIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.PEDESTAL.id) {
    return [{ srcIndex: BACKEND_TILE.PEDESTAL.atlasIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.REGION_DECO.id) {
    // Barrel prop -- solid but not a wall (see Gap 1), single fixed sprite,
    // no per-cell variant hashing needed (REGION_DECO/REGION_DECO_ALT are
    // already two distinct tile identities).
    return [{ srcIndex: BACKEND_TILE.REGION_DECO.atlasIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.REGION_DECO_ALT.id) {
    return [{ srcIndex: BACKEND_TILE.REGION_DECO_ALT.atlasIndex, quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.MINE_CRYSTAL.id) {
    return [{ srcIndex: WALL_INDEX.RAISED_MINE_CRYSTAL + pickMineVariantOffset(x, y), quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.MINE_BOULDER.id) {
    return [{ srcIndex: WALL_INDEX.RAISED_MINE_BOULDER + pickMineVariantOffset(x, y), quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.EMPTY_DECO.id) {
    // SPD picks one of two full-tile FLOOR_DECO variants, not an overlay on
    // a plain floor. hashCell gives stable per-cell variation.
    return [{ srcIndex: pickVariant(TERRAIN_INDEX.EMPTY_DECO_VARIANTS, x, y), quadrant: QUADRANT.FULL }];
  }

  if (tile === BACKEND_TILE.HIGH_GRASS.id) {
    const instructions = [{ srcIndex: getFloorBase(x, y), quadrant: QUADRANT.FULL }];
    instructions.push(
      ...getTerrainQuadrants(
        grid,
        x,
        y,
        isGrassTile,
        TERRAIN_INDEX.HIGH_GRASS_CENTER,
        TERRAIN_INDEX.GRASS_EDGE,
        31,
        depth
      )
    );
    const underhang = (hashCell(x, y) & 1)
      ? WALL_INDEX.HIGH_GRASS_UNDERHANG_ALT
      : WALL_INDEX.HIGH_GRASS_UNDERHANG;
    instructions.push({ srcIndex: underhang, quadrant: QUADRANT.FULL });
    return instructions;
  }

  if (tile === BACKEND_TILE.FURROWED_GRASS.id) {
    const instructions = [{ srcIndex: getFloorBase(x, y), quadrant: QUADRANT.FULL }];
    instructions.push(
      ...getTerrainQuadrants(
        grid,
        x,
        y,
        isGrassTile,
        TERRAIN_INDEX.FURROWED_GRASS_CENTER,
        TERRAIN_INDEX.GRASS_EDGE,
        31,
        depth
      )
    );
    const underhang = (hashCell(x, y) & 1)
      ? WALL_INDEX.FURROWED_UNDERHANG_ALT
      : WALL_INDEX.FURROWED_UNDERHANG;
    instructions.push({ srcIndex: underhang, quadrant: QUADRANT.FULL });
    return instructions;
  }

  return [];
};
