import test from 'node:test';
import assert from 'node:assert/strict';
import { drawCharHealth } from './charHealth';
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

function run(mob) {
  const ctx = fakeCtx();
  drawCharHealth(ctx, { entitiesRef: { current: { mobs: { m: mob } } }, visionRef: null });
  return ctx.calls;
}

const mobOf = (name, hp, extra = {}) => ({
  id: 'm', name, is_alive: true, hp, max_hp: 10, renderPos: { x: 3, y: 4 }, ...extra,
});

for (const [name, w, h] of [['Rat', 32, 30], ['Golem', 34, 38]]) {
  test(`${name} health bar follows CharHealthIndicator geometry`, () => {
    const mob = mobOf(name, 5);
    const rect = getMobSpriteRect(mob);
    assert.equal(rect.w, w);
    assert.equal(rect.h, h);
    const [bg, shield, hp] = run(mob);
    const barW = rect.w * (4 / 6);
    const barX = rect.x + rect.w * (1 / 6);
    const barY = rect.y - 2 * TILE_SCALE;
    assert.deepEqual(bg, { x: barX, y: barY, w: barW, h: TILE_SCALE, color: '#cc0000' });
    assert.equal(shield.color, '#ffffff');
    assert.equal(hp.color, '#00ee00');
    assert.equal(hp.x, barX);
    assert.equal(hp.y, barY);
    assert.ok(Math.abs(hp.w - barW / 2) < 1);
  });
}

test('a shield extends the white bar over the red background', () => {
  const [, shield, hp] = run(mobOf('Rat', 5, { shields: [{ amount: 3 }] }));
  assert.ok(shield.w > hp.w);
});

test('a full-health unshielded mob draws nothing', () => {
  assert.equal(run(mobOf('Rat', 10)).length, 0);
});
