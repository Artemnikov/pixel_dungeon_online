import test from 'node:test';
import assert from 'node:assert/strict';

import { BACKEND_TILE } from '../../constants.js';
import {
  FOG_BLUR_SIGMA_TILES,
  FOG_FADE_MS,
  FOG_FRONTIER_TILES,
  FOG_TEXELS_PER_TILE,
  buildFogField,
  classifyHalves,
  combineClasses,
  mergeDrawRects,
  smoothFogField,
} from './fog.js';
import { VIS_DISCOVERED, VIS_UNSEEN, VIS_VISIBLE, wallEdgeDarkness } from './wallFog.js';

const W = BACKEND_TILE.WALL.id;
const F = BACKEND_TILE.FLOOR.id;
const D = BACKEND_TILE.DOOR.id;
const G = BACKEND_TILE.HIGH_GRASS.id;

const vision = (visible, discovered) => ({
  visible: new Set(visible),
  discovered: new Set(discovered ?? visible),
});

const allKeys = (cols, rows, pred = () => true) => {
  const keys = [];
  for (let y = 0; y < rows; y++) {
    for (let x = 0; x < cols; x++) if (pred(x, y)) keys.push(`${x},${y}`);
  }
  return keys;
};

const makeGrid = (cols, rows, tile = F) => Array.from({ length: rows }, () => Array(cols).fill(tile));

const ALPHA = { [VIS_VISIBLE]: 0, [VIS_DISCOVERED]: 153, [VIS_UNSEEN]: 255 };
const N = FOG_TEXELS_PER_TILE;
const at = (tex, x, y) => tex.alpha[y * tex.texW + x];
const cellTexels = (tex, cx, cy) => {
  const out = [];
  for (let dy = 0; dy < N; dy++) {
    for (let dx = 0; dx < N; dx++) out.push(at(tex, cx * N + dx, cy * N + dy));
  }
  return out;
};
const halves = (built, x, y) => {
  const texW = built.cols * 2;
  const i = y * 2 * texW + x * 2;
  return {
    field: [built.field[i], built.field[i + 1], built.field[i + texW], built.field[i + texW + 1]],
    solid: [built.solid[i], built.solid[i + 1], built.solid[i + texW], built.solid[i + texW + 1]],
  };
};

test('exported constants', () => {
  assert.equal(FOG_TEXELS_PER_TILE, 4);
  assert.equal(FOG_BLUR_SIGMA_TILES, 0.35);
  assert.equal(FOG_FRONTIER_TILES, 0.25);
  assert.equal(FOG_FADE_MS, 180);
});

test('buildFogField - internal wall halves equal ALPHA of wallEdgeDarkness, solid marks only UNSEEN halves', () => {
  const grid = [
    [F, W, F],
    [F, W, F],
    [F, F, F],
  ];
  const v = vision(['0,0', '1,0', '0,1', '1,1', '0,2', '1,2', '2,2'], ['0,0', '1,0', '0,1', '1,1', '0,2', '1,2', '2,2', '2,0']);
  const built = buildFogField(grid, v);
  const { left, right } = wallEdgeDarkness(grid, v, 1, 0);
  assert.equal(left, VIS_VISIBLE);
  assert.equal(right, VIS_DISCOVERED);
  const h = halves(built, 1, 0);
  assert.deepEqual(h.field, [ALPHA[left], ALPHA[right], ALPHA[left], ALPHA[right]]);
  assert.deepEqual(h.solid, [0, 0, 0, 0]);

  const v2 = vision(['0,0', '1,0', '0,1', '1,1', '0,2', '1,2', '2,2'], ['0,0', '1,0', '0,1', '1,1', '0,2', '1,2', '2,2']);
  const built2 = buildFogField(grid, v2);
  const e = wallEdgeDarkness(grid, v2, 1, 0);
  assert.equal(e.left, VIS_VISIBLE);
  assert.equal(e.right, VIS_UNSEEN);
  const h2 = halves(built2, 1, 0);
  assert.deepEqual(h2.field, [ALPHA[e.left], ALPHA[e.right], ALPHA[e.left], ALPHA[e.right]]);
  assert.deepEqual(h2.solid, [0, 1, 0, 1]);
});

test('buildFogField - camera-facing wall takes the darker of itself and the cell below', () => {
  const grid = [
    [F, W, F],
    [F, F, F],
  ];
  const v = vision(['1,0', '0,0', '2,0'], allKeys(3, 2));
  const built = buildFogField(grid, v);
  const { left, right } = wallEdgeDarkness(grid, v, 1, 0);
  assert.equal(left, VIS_DISCOVERED);
  assert.equal(right, VIS_DISCOVERED);
  const h = halves(built, 1, 0);
  assert.deepEqual(h.field, [153, 153, 153, 153]);
  assert.deepEqual(h.solid, [0, 0, 0, 0]);
});

test('buildFogField - undiscovered floor is hardBlack seed, not solid', () => {
  const grid = [[F, F]];
  const built = buildFogField(grid, vision(['0,0']));
  assert.equal(built.hardBlack[1], 1);
  assert.equal(built.seedCells[1], 1);
  assert.deepEqual(halves(built, 1, 0).solid, [0, 0, 0, 0]);
  assert.deepEqual(halves(built, 1, 0).field, [255, 255, 255, 255]);
  assert.equal(built.hardBlack[0], 0);
  assert.equal(built.seedCells[0], 0);
});

test('buildFogField - undiscovered wall and tile 0 are hardBlack solid, not seed', () => {
  const grid = [[F, W, 0]];
  const built = buildFogField(grid, vision(['0,0'], ['0,0', '2,0']));
  for (const x of [1, 2]) {
    assert.equal(built.hardBlack[x], 1);
    assert.equal(built.seedCells[x], 0);
    assert.deepEqual(halves(built, x, 0).solid, [1, 1, 1, 1]);
    assert.deepEqual(halves(built, x, 0).field, [255, 255, 255, 255]);
  }
});

test('buildFogField - discovered non-wall cells: visible 0, remembered 153', () => {
  const grid = [[F, F]];
  const built = buildFogField(grid, vision(['0,0'], ['0,0', '1,0']));
  assert.deepEqual([...built.field.slice(0, 4)], [0, 0, 153, 153]);
  assert.equal(built.hardBlack[0], 0);
  assert.equal(built.hardBlack[1], 0);
});

test('buildFogField - pinned cells: walls and closed doors, not open doors or high grass', () => {
  const grid = [[W, D, D, G]];
  const v = vision(allKeys(4, 1));
  const closed = buildFogField(grid, v);
  assert.deepEqual([...closed.pinnedCells], [1, 1, 1, 0]);

  const opened = buildFogField(grid, v, new Set(['1,0']));
  assert.deepEqual([...opened.pinnedCells], [1, 0, 1, 0]);
});

const regionGrid = () => {
  const cols = 24;
  const rows = 12;
  const grid = makeGrid(cols, rows);
  const visible = allKeys(cols, rows, (x) => x < 8);
  const discovered = allKeys(cols, rows, (x) => x < 16);
  return { grid, cols, rows, v: vision(visible, discovered) };
};

test('smoothFogField - interiors keep their plateaus with defaults', () => {
  const { grid, v } = regionGrid();
  const tex = smoothFogField(buildFogField(grid, v));
  assert.equal(tex.texW, 24 * N);
  assert.equal(tex.texH, 12 * N);
  assert.ok(cellTexels(tex, 2, 6).every((a) => a === 0));
  assert.ok(cellTexels(tex, 12, 6).every((a) => a === 153));
});

test('smoothFogField - hardBlack and solid texels are 255', () => {
  const grid = [
    [F, 0, F],
    [F, W, F],
    [F, F, F],
  ];
  const v = vision(['0,0', '0,1', '0,2', '2,0', '2,1', '2,2', '1,2'], ['0,0', '0,1', '0,2', '2,0', '2,1', '2,2', '1,2', '1,1']);
  const tex = smoothFogField(buildFogField(grid, v));
  assert.ok(cellTexels(tex, 1, 0).every((a) => a === 255));
  const built = buildFogField(grid, v);
  const texW = built.cols * 2;
  for (let ty = 0; ty < tex.texH; ty++) {
    for (let tx = 0; tx < tex.texW; tx++) {
      const s = Math.floor(ty / 2) * texW + Math.floor(tx / 2);
      if (built.solid[s]) assert.equal(at(tex, tx, ty), 255);
    }
  }
});

test('smoothFogField - monotonic ramp across a visible to remembered edge', () => {
  const { grid, v } = regionGrid();
  const tex = smoothFogField(buildFogField(grid, v));
  const y = 6 * N + 1;
  let prev = at(tex, 4 * N, y);
  assert.equal(prev, 0);
  let sawRamp = false;
  for (let x = 4 * N; x < 12 * N; x++) {
    const a = at(tex, x, y);
    assert.ok(a >= prev, `non-monotonic at ${x}`);
    if (a > 0 && a < 153) sawRamp = true;
    prev = a;
  }
  assert.ok(sawRamp);
  assert.equal(prev, 153);
});

test('smoothFogField - blur does not pull darkness from solid walls', () => {
  const cols = 12;
  const rows = 12;
  const grid = makeGrid(cols, rows);
  for (let y = 0; y < rows; y++) for (let x = 8; x < cols; x++) grid[y][x] = W;
  const v = vision(allKeys(cols, rows, (x) => x <= 8));
  const built = buildFogField(grid, v);
  const h = halves(built, 8, 5);
  assert.deepEqual(h.solid, [0, 1, 0, 1]);
  const tex = smoothFogField(built);
  const y = 5 * N;
  for (let dy = 0; dy < N; dy++) {
    for (let x = 2 * N; x < 8 * N + N / 2; x++) assert.equal(at(tex, x, y + dy), 0, `texel ${x},${y + dy}`);
    assert.equal(at(tex, 8 * N + N / 2, y + dy), 255);
  }
});

const seedAbove = (mid) => {
  const grid = makeGrid(3, 5);
  grid[0][1] = F;
  grid[1][1] = mid;
  const v = vision(allKeys(3, 5, (x, y) => !(x === 1 && y === 0)), allKeys(3, 5, (x, y) => !(x === 1 && y === 0)));
  return smoothFogField(buildFogField(grid, v));
};

test('smoothFogField - closed door under a seed stays 0, open floor in its place darkens', () => {
  const door = seedAbove(D);
  assert.ok(cellTexels(door, 1, 1).every((a) => a === 0));
  const floor = seedAbove(F);
  assert.ok(cellTexels(floor, 1, 1).some((a) => a > 0));
  assert.ok(at(floor, 1 * N + 1, 1 * N) > 0);
});

test('smoothFogField - frontier darkens visible floor next to seeds but keeps cell centre readable', () => {
  const cols = 11;
  const rows = 11;
  const grid = makeGrid(cols, rows);
  const keys = allKeys(cols, rows, (x, y) => !(x === 5 && y === 5));
  const tex = smoothFogField(buildFogField(grid, vision(keys)));
  const adjacent = at(tex, 5 * N + 1, 5 * N - 1);
  const twoAway = at(tex, 5 * N + 1, 3 * N + 2);
  assert.ok(adjacent > twoAway, `${adjacent} vs ${twoAway}`);
  assert.ok(adjacent > 0);
  const [cx, cy] = [5 * N + N / 2, 4 * N + N / 2];
  assert.ok(at(tex, cx, cy) < 128, `centre ${at(tex, cx, cy)}`);
});

const NONE = 0;
const FLAT = 1;
const SMOOTH = 2;
const SOLID = 3;

const classify = (tex, cols, rows) => classifyHalves(tex.alpha, tex.texW, tex.texH, cols, rows);

test('classifyHalves - empty, plateau and gradient halves of a real field', () => {
  const { grid, v, cols, rows } = regionGrid();
  const kinds = classify(smoothFogField(buildFogField(grid, v)), cols, rows);
  const half = (h, y) => kinds[y * cols * 2 + h];
  assert.equal(half(4, 6), NONE);
  assert.equal(half(5, 6), NONE);
  assert.equal(half(24, 6), FLAT);
  assert.equal(half(25, 6), FLAT);
  assert.equal(half(40, 6), FLAT);
  assert.equal(half(15, 6), SMOOTH);
  assert.equal(half(16, 6), SMOOTH);
});

test('classifyHalves - a half reads one texel past each of its edges', () => {
  const cols = 3;
  const rows = 2;
  const texW = cols * N;
  const texH = rows * N;
  const alpha = new Uint8ClampedArray(texW * texH).fill(153);
  alpha[1 * texW + N / 2] = 200;
  const kinds = classifyHalves(alpha, texW, texH, cols, rows);
  const half = (h, y) => kinds[y * cols * 2 + h];
  assert.equal(half(0, 0), SMOOTH);
  assert.equal(half(1, 0), SMOOTH);
  assert.equal(half(2, 0), FLAT);
  assert.equal(half(1, 1), FLAT);
});

test('combineClasses - blend of two textures', () => {
  const a = Uint8Array.from([NONE, NONE, FLAT, FLAT, NONE]);
  const b = Uint8Array.from([NONE, FLAT, FLAT, SMOOTH, SMOOTH]);
  assert.deepEqual([...combineClasses(a, b)], [NONE, FLAT, FLAT, SMOOTH, SMOOTH]);
});

test('mergeDrawRects - merges equal runs down rows and skips empty halves', () => {
  const kinds = Uint8Array.from([
    FLAT, FLAT, NONE, SOLID,
    FLAT, FLAT, NONE, SOLID,
    FLAT, SMOOTH, SMOOTH, SOLID,
  ]);
  assert.deepEqual(mergeDrawRects(kinds, 4, 3), [
    [FLAT, 0, 1, 0, 1],
    [SOLID, 3, 3, 0, 2],
    [FLAT, 0, 0, 2, 2],
    [SMOOTH, 1, 2, 2, 2],
  ]);
});

test('mergeDrawRects - an empty row breaks a vertical merge', () => {
  const kinds = Uint8Array.from([FLAT, NONE, FLAT]);
  assert.deepEqual(mergeDrawRects(kinds, 1, 3), [
    [FLAT, 0, 0, 0, 0],
    [FLAT, 0, 0, 2, 2],
  ]);
});
