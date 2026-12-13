import test from 'node:test';
import assert from 'node:assert/strict';
import { createDefaultEventDispatcher } from './defaultDispatcher';
import { WorldManager } from '../services/WorldManager';
import { EntityManager } from '../services/EntityManager';
import { VisualEffectsManager } from '../services/VisualEffectsManager';
import { GameCallbacks } from '../services/GameCallbacks';

function makeCtx({ myPlayerId = 'hero', ui = {} } = {}) {
  const world = new WorldManager({
    gridRef: { current: [[1]] },
    setGrid: () => {},
    visionRef: { current: { visible: new Set(), discovered: new Set() } },
  });
  const entities = new EntityManager({
    entitiesRef: { current: { players: {}, mobs: {}, items: [], traps: [], plants: [] } },
    dyingMobsRef: { current: {} },
    myPlayerIdRef: { current: myPlayerId },
  });
  const effects = new VisualEffectsManager({
    particlesRef: { current: [] },
    floatingTextRef: { current: [] },
    mobAnimRef: { current: {} },
  });
  return {
    myPlayerId,
    world,
    entities,
    effects,
    ui: new GameCallbacks(ui),
    audio: { play: () => {} },
  };
}

const dispatcher = createDefaultEventDispatcher();

test('BLACKSMITH_DIALOGUE dispatches to selfId only and forwards all fields', () => {
  const seen = [];
  const ctx = makeCtx({
    myPlayerId: 'hero',
    ui: { onBlacksmithDialogue: (d) => seen.push(d) },
  });

  const payload = {
    player: 'hero',
    npc: 'npc-bs',
    phase: 'services',
    quest_type: 1,
    text: 'Here is what I can do.',
    favor: 2500,
    pickaxe_cost: 0,
    pickaxe_available: true,
    free_pickaxe: true,
    reforge_cost: 500,
    harden_cost: 500,
    upgrade_cost: 1000,
    smith_cost: 2000,
    can_smith: true,
    dark_gold_max: 40,
    reforge_item_ids: ['a', 'b'],
    harden_item_ids: ['a'],
    upgrade_item_ids: ['a', 'b'],
  };

  dispatcher.dispatch({ type: 'BLACKSMITH_DIALOGUE', data: payload }, ctx);
  dispatcher.dispatch({ type: 'BLACKSMITH_DIALOGUE', data: { ...payload, player: 'other-hero' } }, ctx);

  assert.equal(seen.length, 1);
  assert.deepEqual(seen[0], payload);
});

test('BLACKSMITH_MINE_PROMPT and BLACKSMITH_EXIT_PROMPT filter by selfId', () => {
  const minePrompts = [];
  const exitPrompts = [];
  const ctx = makeCtx({
    myPlayerId: 'hero',
    ui: {
      onBlacksmithMinePrompt: (d) => minePrompts.push(d),
      onBlacksmithExitPrompt: (d) => exitPrompts.push(d),
    },
  });

  const mineData = { player: 'hero', npc: 'npc-bs', quest_type: 1, text: 'Ready to go down?' };
  const exitData = { player: 'hero', dark_gold: 35, boss_beaten: true, quest_type: 1, text: 'Leaving?' };

  dispatcher.dispatch({ type: 'BLACKSMITH_MINE_PROMPT', data: mineData }, ctx);
  dispatcher.dispatch({ type: 'BLACKSMITH_MINE_PROMPT', data: { ...mineData, player: 'other' } }, ctx);

  dispatcher.dispatch({ type: 'BLACKSMITH_EXIT_PROMPT', data: exitData }, ctx);
  dispatcher.dispatch({ type: 'BLACKSMITH_EXIT_PROMPT', data: { ...exitData, player: 'other' } }, ctx);

  assert.deepEqual(minePrompts, [mineData]);
  assert.deepEqual(exitPrompts, [exitData]);
});

test('BLACKSMITH_RESULT logs completion for all teammates and services only for selfId', () => {
  const logs = [];
  const prevWindow = globalThis.window;
  const prevCustomEvent = globalThis.CustomEvent;

  globalThis.CustomEvent = class MockCustomEvent {
    constructor(type, init) {
      this.type = type;
      this.detail = init?.detail;
    }
  };
  globalThis.window = {
    dispatchEvent(ev) {
      if (ev.type === 'game-log') logs.push(ev.detail);
    },
  };

  try {
    const ctx = makeCtx({ myPlayerId: 'hero' });

    dispatcher.dispatch({
      type: 'BLACKSMITH_RESULT',
      data: { player: 'hero', action: 'complete', favor: 3000, dark_gold: 40, boss_beaten: true },
    }, ctx);

    dispatcher.dispatch({
      type: 'BLACKSMITH_RESULT',
      data: { player: 'other-player', action: 'complete', favor: 1500, dark_gold: 30, boss_beaten: false },
    }, ctx);

    dispatcher.dispatch({
      type: 'BLACKSMITH_RESULT',
      data: { player: 'other-player', action: 'cashout', favor: 0, gold: 900 },
    }, ctx);

    dispatcher.dispatch({
      type: 'BLACKSMITH_RESULT',
      data: { player: 'hero', action: 'cashout', favor: 0, gold: 500 },
    }, ctx);

    assert.equal(logs.length, 3);
    assert.equal(logs[0].color, 'positive');
    assert.match(logs[0].text, /3000/);
    assert.equal(logs[1].color, 'positive');
    assert.match(logs[1].text, /1500/);
    assert.equal(logs[2].color, 'positive');
    assert.match(logs[2].text, /500/);
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevCustomEvent === undefined) delete globalThis.CustomEvent;
    else globalThis.CustomEvent = prevCustomEvent;
  }
});
