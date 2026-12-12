import test from 'node:test';
import assert from 'node:assert/strict';
import { getVisibleHostiles, nextCycleTarget } from './visibleEnemies.js';

const visible = new Set(['1,1', '2,2', '3,3']);
const at = (x, y) => ({ x, y });

function ids(list) {
  return list.map(e => e.id);
}

test('getVisibleHostiles keeps living hostile mobs on visible tiles', () => {
  const mobs = {
    a: { id: 'a', renderPos: at(1, 1) },
    b: { id: 'b', renderPos: at(2.4, 2.4) },
  };
  const res = getVisibleHostiles({ mobs, players: {}, visible, myId: 'me', myFaction: 'player' });
  assert.deepEqual(ids(res), ['a', 'b']);
});

test('getVisibleHostiles drops same-faction, dead and off-vision mobs', () => {
  const mobs = {
    ally: { id: 'ally', faction: 'player', renderPos: at(1, 1) },
    dead: { id: 'dead', is_alive: false, renderPos: at(2, 2) },
    far: { id: 'far', renderPos: at(9, 9) },
    norender: { id: 'norender' },
    ok: { id: 'ok', renderPos: at(3, 3) },
  };
  const res = getVisibleHostiles({ mobs, players: {}, visible, myId: 'me', myFaction: 'player' });
  assert.deepEqual(ids(res), ['ok']);
});

test('getVisibleHostiles returns nothing without vision', () => {
  const mobs = { a: { id: 'a', renderPos: at(1, 1) } };
  assert.deepEqual(getVisibleHostiles({ mobs, players: {}, visible: null, myId: 'me', myFaction: 'player' }), []);
});

test('getVisibleHostiles players: excludes me, downed, dead and default-faction players', () => {
  const players = {
    me: { id: 'me', faction: 'rival', renderPos: at(1, 1) },
    downed: { id: 'downed', faction: 'rival', is_downed: true, renderPos: at(1, 1) },
    dead: { id: 'dead', faction: 'rival', is_alive: false, renderPos: at(1, 1) },
    friend: { id: 'friend', renderPos: at(1, 1) },
    foe: { id: 'foe', faction: 'rival', renderPos: at(2, 2) },
  };
  const res = getVisibleHostiles({ mobs: {}, players, visible, myId: 'me', myFaction: 'player' });
  assert.deepEqual(ids(res), ['foe']);
});

test('getVisibleHostiles defaults: mobs are dungeon faction, players are player faction', () => {
  const mobs = { m: { id: 'm', renderPos: at(1, 1) } };
  const players = { p: { id: 'p', renderPos: at(2, 2) } };
  assert.deepEqual(ids(getVisibleHostiles({ mobs, players, visible, myId: 'me', myFaction: 'dungeon' })), ['p']);
  assert.deepEqual(ids(getVisibleHostiles({ mobs, players, visible, myId: 'me', myFaction: 'player' })), ['m']);
});

test('getVisibleHostiles orders mobs then players, each by id, regardless of insertion order', () => {
  const mobs = {
    z: { id: 'z', renderPos: at(1, 1) },
    a: { id: 'a', renderPos: at(2, 2) },
  };
  const players = {
    q: { id: 'q', faction: 'rival', renderPos: at(3, 3) },
    b: { id: 'b', faction: 'rival', renderPos: at(1, 1) },
  };
  const res = getVisibleHostiles({ mobs, players, visible, myId: 'me', myFaction: 'player' });
  assert.deepEqual(ids(res), ['a', 'z', 'b', 'q']);
});

test('nextCycleTarget advances and wraps', () => {
  const list = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
  assert.equal(nextCycleTarget(list, 'a').id, 'b');
  assert.equal(nextCycleTarget(list, 'b').id, 'c');
  assert.equal(nextCycleTarget(list, 'c').id, 'a');
});

test('nextCycleTarget falls back to the first entry when lastId is missing', () => {
  const list = [{ id: 'a' }, { id: 'b' }];
  assert.equal(nextCycleTarget(list, 'gone').id, 'a');
  assert.equal(nextCycleTarget(list, null).id, 'a');
});

test('nextCycleTarget returns null for an empty list', () => {
  assert.equal(nextCycleTarget([], 'a'), null);
});
