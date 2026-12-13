import test from 'node:test';
import assert from 'node:assert/strict';
import { tilesForDepth } from './regions';

const assetImages = { tilesByRegion: { sewers: 'S', caves: 'C', halls: 'H' } };

test('tilesForDepth: falls back to the depth region when no region is sent', () => {
  assert.equal(tilesForDepth(assetImages, 3), 'S');
  assert.equal(tilesForDepth(assetImages, 12), 'C');
  assert.equal(tilesForDepth(assetImages, 12, null), 'C');
});

test('tilesForDepth: an explicit region overrides the depth region', () => {
  assert.equal(tilesForDepth(assetImages, 3, 'halls'), 'H');
});

test('tilesForDepth: unloaded region falls back to the depth region, then sewers', () => {
  assert.equal(tilesForDepth(assetImages, 3, 'city'), 'S');
  assert.equal(tilesForDepth(assetImages, 18, 'city'), 'S');
});
