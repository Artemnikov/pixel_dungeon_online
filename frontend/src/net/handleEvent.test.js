import { test } from 'node:test';
import assert from 'node:assert/strict';
import { handleEvent } from './handleEvent.ts';

function ctxWith(callbacks) {
  return {
    myPlayerIdRef: { current: 'me' },
    gridRef: { current: [] },
    visionRef: { current: { visible: new Set(), discovered: new Set() } },
    entitiesRef: { current: { players: {}, mobs: {}, items: [] } },
    ...callbacks,
  };
}

const CASES = [
  ['AMULET_SCENE', { show_text: true }, 'onAmuletScene'],
  ['ASCEND_PROMPT', {}, 'onAscendPrompt'],
  ['BADGE_UNLOCKED', { badge: 'victory', image: 82 }, 'onBadgeUnlocked'],
  ['VICTORY', { target: 'me', kind: 'won', holder_id: 'me', holder_name: 'Me', score_breakdown: {} }, 'onRunVictory'],
  ['RUN_ENDED', { target: 'me', kind: 'won', holder_id: 'x', holder_name: 'X', score_breakdown: {} }, 'onRunEnded'],
];

for (const [type, data, callback] of CASES) {
  test(`${type} reaches ${callback}`, () => {
    let calls = 0;
    handleEvent({ type, data }, ctxWith({ [callback]: () => { calls += 1; } }));
    assert.equal(calls, 1);
  });
}
