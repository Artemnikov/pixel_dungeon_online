import test from 'node:test';
import assert from 'node:assert/strict';
import { TRAP_VISUAL, trapSpriteIndex } from '../constants';
import { describeCell } from './describeCell';
import en from '../locales/en/translation.json';
import ru from '../locales/ru/translation.json';

function makeRefs({ grid, traps = [], visibleCells = [] }) {
  return {
    gridRef: { current: grid },
    entitiesRef: {
      current: {
        players: {},
        mobs: {},
        items: [],
        traps,
        plants: [],
      },
    },
    visionRef: {
      current: {
        visible: new Set(visibleCells),
        discovered: new Set(visibleCells),
      },
    },
    myPlayerId: 'hero',
  };
}

test('TRAP_VISUAL defines gnoll_rockfall_trap as GREY DIAMOND (7, 4)', () => {
  assert.deepEqual(TRAP_VISUAL.gnoll_rockfall_trap, { color: 7, shape: 4 });
  assert.equal(trapSpriteIndex('gnoll_rockfall_trap'), 7 + 4 * 16);
});

test('EN and RU locales define gnoll_rockfall_trap and mine tile keys', () => {
  for (const [lang, bundle] of [['en', en], ['ru', ru]]) {
    assert.ok(bundle.trap?.gnoll_rockfall_trap, `${lang} missing trap.gnoll_rockfall_trap`);
    assert.ok(bundle.trap?.desc?.gnoll_rockfall_trap, `${lang} missing trap.desc.gnoll_rockfall_trap`);
    assert.ok(bundle.tile?.mineCrystal, `${lang} missing tile.mineCrystal`);
    assert.ok(bundle.tile?.mineBoulder, `${lang} missing tile.mineBoulder`);
    assert.ok(bundle.tile?.desc?.mineCrystal, `${lang} missing tile.desc.mineCrystal`);
    assert.ok(bundle.tile?.desc?.mineBoulder, `${lang} missing tile.desc.mineBoulder`);
  }
});

test('describeCell returns localized names and descriptions for MINE_CRYSTAL (36) and MINE_BOULDER (37)', () => {
  const grid = [
    [2, 36, 37],
  ];
  const refs = makeRefs({ grid, visibleCells: ['0,0', '1,0', '2,0'] });

  const crystal = describeCell({ tileX: 1, tileY: 0, ...refs });
  assert.equal(crystal.kind, 'tile');
  assert.equal(crystal.tileId, 36);
  assert.equal(crystal.name, en.tile.mineCrystal);
  assert.equal(crystal.description, en.tile.desc.mineCrystal);

  const boulder = describeCell({ tileX: 2, tileY: 0, ...refs });
  assert.equal(boulder.kind, 'tile');
  assert.equal(boulder.tileId, 37);
  assert.equal(boulder.name, en.tile.mineBoulder);
  assert.equal(boulder.description, en.tile.desc.mineBoulder);
});

test('describeCell returns localized name for gnoll_rockfall_trap', () => {
  const grid = [[12]];
  const refs = makeRefs({
    grid,
    traps: [{ x: 0, y: 0, trap_type: 'gnoll_rockfall_trap' }],
    visibleCells: ['0,0'],
  });

  const trap = describeCell({ tileX: 0, tileY: 0, ...refs });
  assert.equal(trap.kind, 'trap');
  assert.equal(trap.trapType, 'gnoll_rockfall_trap');
  assert.equal(trap.name, en.trap.gnoll_rockfall_trap);
});
