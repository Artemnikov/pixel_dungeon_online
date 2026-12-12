import test from 'node:test';
import assert from 'node:assert/strict';
import {
  RESUME_SESSION_KEY,
  RESUME_RUN_KEY,
  readResumeBundle,
  clearResumeBundle,
} from './useResumeBundle.js';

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

test('readResumeBundle restores roomPassword, faction, and run fields', () => {
  const storage = createMockStorage({
    [RESUME_SESSION_KEY]: 'sess-123',
    [RESUME_RUN_KEY]: JSON.stringify({
      class: 'mage',
      difficulty: 'hard',
      name: 'Alice',
      challenges: 'stronger_bosses',
      gameId: 'room-42',
      faction: 'dungeon',
      roomPassword: 'secret',
    }),
  });

  assert.deepEqual(readResumeBundle(storage), {
    session: 'sess-123',
    class: 'mage',
    difficulty: 'hard',
    name: 'Alice',
    challenges: 'stronger_bosses',
    gameId: 'room-42',
    faction: 'dungeon',
    roomPassword: 'secret',
  });
});

test('readResumeBundle defaults roomPassword to empty string and faction to player when omitted or non-string', () => {
  const storage = createMockStorage({
    [RESUME_SESSION_KEY]: 'sess-456',
    [RESUME_RUN_KEY]: JSON.stringify({
      class: 'warrior',
    }),
  });

  assert.deepEqual(readResumeBundle(storage), {
    session: 'sess-456',
    class: 'warrior',
    difficulty: 'normal',
    name: '',
    challenges: '',
    gameId: 'public',
    faction: 'player',
    roomPassword: '',
  });

  const nonStringPwStorage = createMockStorage({
    [RESUME_SESSION_KEY]: 'sess-789',
    [RESUME_RUN_KEY]: JSON.stringify({
      class: 'rogue',
      roomPassword: 12345,
    }),
  });

  assert.equal(readResumeBundle(nonStringPwStorage).roomPassword, '');
});

test('readResumeBundle returns null when storage, session, run, or class is missing or JSON is invalid', () => {
  assert.equal(readResumeBundle(null), null);
  assert.equal(readResumeBundle(), null);

  assert.equal(
    readResumeBundle(createMockStorage({
      [RESUME_RUN_KEY]: JSON.stringify({ class: 'warrior' }),
    })),
    null
  );

  assert.equal(
    readResumeBundle(createMockStorage({
      [RESUME_SESSION_KEY]: 'sess-1',
    })),
    null
  );

  assert.equal(
    readResumeBundle(createMockStorage({
      [RESUME_SESSION_KEY]: 'sess-1',
      [RESUME_RUN_KEY]: 'not-valid-json',
    })),
    null
  );

  assert.equal(
    readResumeBundle(createMockStorage({
      [RESUME_SESSION_KEY]: 'sess-1',
      [RESUME_RUN_KEY]: JSON.stringify({ difficulty: 'normal' }),
    })),
    null
  );
});

test('clearResumeBundle removes both resume keys and ignores null storage', () => {
  const storage = createMockStorage({
    [RESUME_SESSION_KEY]: 'sess-1',
    [RESUME_RUN_KEY]: JSON.stringify({ class: 'huntress', roomPassword: 'pw' }),
    other_key: 'keep',
  });

  clearResumeBundle(storage);
  assert.equal(storage.getItem(RESUME_SESSION_KEY), null);
  assert.equal(storage.getItem(RESUME_RUN_KEY), null);
  assert.equal(storage.getItem('other_key'), 'keep');

  assert.doesNotThrow(() => clearResumeBundle(null));
  assert.doesNotThrow(() => clearResumeBundle());
});
