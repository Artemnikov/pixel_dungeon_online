import test from 'node:test';
import assert from 'node:assert/strict';
import {
  SAVED_ROOM_SESSIONS_KEY,
  getAllSavedRoomSessions,
  getSavedRoomSession,
  saveRoomSession,
  removeSavedRoomSession,
  pruneSavedRoomSessions,
} from './savedRoomSessions.js';

function createMockStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    setItem(key, value) {
      map.set(key, String(value));
    },
    removeItem(key) {
      map.delete(key);
    },
  };
}

test('saveRoomSession and getSavedRoomSession store, read, and update entries per room', () => {
  const storage = createMockStorage();

  saveRoomSession('room-a', {
    sessionId: 'sess-1',
    heroName: 'Alice',
    classType: 'mage',
    faction: 'player',
  }, storage);

  const saved = getSavedRoomSession('room-a', storage);
  assert.equal(saved.sessionId, 'sess-1');
  assert.equal(saved.heroName, 'Alice');
  assert.equal(saved.classType, 'mage');
  assert.equal(saved.faction, 'player');
  assert.equal(typeof saved.updatedAt, 'number');

  saveRoomSession('room-a', {
    sessionId: 'sess-2',
    heroName: 'Alicia',
  }, storage);

  const updated = getSavedRoomSession('room-a', storage);
  assert.equal(updated.sessionId, 'sess-2');
  assert.equal(updated.heroName, 'Alicia');
  assert.equal(updated.classType, 'mage');
  assert.equal(updated.faction, 'player');

  saveRoomSession('room-b', {
    sessionId: 'sess-3',
    heroName: 'Bob',
    classType: 'warrior',
  }, storage);

  const all = getAllSavedRoomSessions(storage);
  assert.deepEqual(Object.keys(all).sort(), ['room-a', 'room-b']);
});

test('saveRoomSession ignores public room and missing roomId or sessionId', () => {
  const storage = createMockStorage();

  saveRoomSession('public', { sessionId: 'sess-pub', classType: 'warrior' }, storage);
  saveRoomSession('', { sessionId: 'sess-empty', classType: 'warrior' }, storage);
  saveRoomSession(null, { sessionId: 'sess-null', classType: 'warrior' }, storage);
  saveRoomSession('room-x', { sessionId: '', classType: 'warrior' }, storage);
  saveRoomSession('room-x', { classType: 'warrior' }, storage);
  saveRoomSession('room-x', null, storage);

  assert.deepEqual(getAllSavedRoomSessions(storage), {});
  assert.equal(getSavedRoomSession('public', storage), null);
  assert.equal(storage.getItem(SAVED_ROOM_SESSIONS_KEY), null);
});

test('removeSavedRoomSession deletes only the requested room and handles missing rooms', () => {
  const storage = createMockStorage();
  saveRoomSession('room-1', { sessionId: 's1', classType: 'rogue' }, storage);
  saveRoomSession('room-2', { sessionId: 's2', classType: 'huntress' }, storage);

  removeSavedRoomSession('room-1', storage);
  assert.equal(getSavedRoomSession('room-1', storage), null);
  assert.equal(getSavedRoomSession('room-2', storage)?.sessionId, 's2');

  assert.doesNotThrow(() => removeSavedRoomSession('nonexistent', storage));
  assert.doesNotThrow(() => removeSavedRoomSession('room-2', null));
});

test('pruneSavedRoomSessions drops inactive rooms and returns remaining sessions', () => {
  const storage = createMockStorage();
  saveRoomSession('room-1', { sessionId: 's1', classType: 'warrior' }, storage);
  saveRoomSession('room-2', { sessionId: 's2', classType: 'mage' }, storage);
  saveRoomSession('room-3', { sessionId: 's3', classType: 'cleric' }, storage);

  const remaining = pruneSavedRoomSessions(['room-2', 'room-99'], storage);
  assert.deepEqual(Object.keys(remaining), ['room-2']);
  assert.equal(remaining['room-2'].sessionId, 's2');

  assert.deepEqual(Object.keys(getAllSavedRoomSessions(storage)), ['room-2']);
  assert.deepEqual(pruneSavedRoomSessions([], storage), {});
  assert.deepEqual(getAllSavedRoomSessions(storage), {});
  assert.deepEqual(pruneSavedRoomSessions(['room-2'], null), {});
});

test('malformed JSON and invalid stored shapes are handled safely', () => {
  assert.deepEqual(getAllSavedRoomSessions(null), {});
  assert.deepEqual(getAllSavedRoomSessions(createMockStorage({ [SAVED_ROOM_SESSIONS_KEY]: '{broken-json' })), {});
  assert.deepEqual(getAllSavedRoomSessions(createMockStorage({ [SAVED_ROOM_SESSIONS_KEY]: '[]' })), {});
  assert.deepEqual(getAllSavedRoomSessions(createMockStorage({ [SAVED_ROOM_SESSIONS_KEY]: 'null' })), {});
  assert.deepEqual(getAllSavedRoomSessions(createMockStorage({ [SAVED_ROOM_SESSIONS_KEY]: '123' })), {});

  const mixed = createMockStorage({
    [SAVED_ROOM_SESSIONS_KEY]: JSON.stringify({
      public: { sessionId: 'should-ignore' },
      bad1: null,
      bad2: { heroName: 'NoSession' },
      bad3: { sessionId: '' },
      good: { sessionId: 'valid-1', heroName: 'Hero', classType: 'duelist' },
    }),
  });

  const all = getAllSavedRoomSessions(mixed);
  assert.deepEqual(Object.keys(all), ['good']);
  assert.equal(all.good.sessionId, 'valid-1');
});
