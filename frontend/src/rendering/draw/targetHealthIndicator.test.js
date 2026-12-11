import test from 'node:test';
import assert from 'node:assert/strict';
import { drawTargetHealthIndicator } from './targetHealthIndicator';
import { getMobSpriteRect } from '../mobAnimations';
import { TILE_SCALE } from '../../constants';

function fakeCtx() {
  const calls = [];
  return {
    calls,
    fillStyle: '',
    fillRect(x, y, w, h) {
      calls.push({ x, y, w, h, color: this.fillStyle });
    },
  };
}

for (const name of ['Rat', 'Golem']) {
  test(`${name} target indicator follows TargetHealthIndicator geometry`, () => {
    const mob = { id: 'm', name, is_alive: true, hp: 5, max_hp: 10, renderPos: { x: 3, y: 4 } };
    const rect = getMobSpriteRect(mob);
    const ctx = fakeCtx();
    drawTargetHealthIndicator(ctx, {
      entitiesRef: { current: { mobs: { m: mob } } },
      visionRef: null,
      selectedEnemyIdRef: { current: 'm' },
    });
    const [bg, shield, hp] = ctx.calls;
    assert.deepEqual(bg, {
      x: rect.x, y: rect.y - 3 * TILE_SCALE, w: rect.w, h: 2 * TILE_SCALE, color: '#cc0000',
    });
    assert.equal(shield.color, '#ffffff');
    assert.equal(hp.color, '#00ee00');
    assert.equal(hp.x, rect.x);
    assert.equal(hp.y, bg.y);
    assert.equal(hp.h, 2 * TILE_SCALE);
    assert.ok(Math.abs(hp.w - rect.w / 2) < 1);
  });
}
