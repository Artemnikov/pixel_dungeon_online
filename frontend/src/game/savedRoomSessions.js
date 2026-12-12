export const SAVED_ROOM_SESSIONS_KEY = 'opd_saved_room_sessions';

function defaultStorage() {
  return typeof localStorage !== 'undefined' ? localStorage : null;
}

function writeAll(map, storage) {
  if (!storage) return;
  try {
    storage.setItem(SAVED_ROOM_SESSIONS_KEY, JSON.stringify(map));
  } catch {
    return;
  }
}

export function getAllSavedRoomSessions(storage = defaultStorage()) {
  if (!storage) return {};
  try {
    const raw = storage.getItem(SAVED_ROOM_SESSIONS_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};
    const valid = {};
    for (const [roomId, entry] of Object.entries(parsed)) {
      if (!roomId || roomId === 'public') continue;
      if (!entry || typeof entry !== 'object' || typeof entry.sessionId !== 'string' || !entry.sessionId) continue;
      valid[roomId] = entry;
    }
    return valid;
  } catch {
    return {};
  }
}

export function getSavedRoomSession(roomId, storage = defaultStorage()) {
  if (!roomId || roomId === 'public') return null;
  const all = getAllSavedRoomSessions(storage);
  return all[roomId] || null;
}

export function saveRoomSession(roomId, entry, storage = defaultStorage()) {
  if (!storage || !roomId || roomId === 'public') return;
  if (!entry || typeof entry !== 'object' || typeof entry.sessionId !== 'string' || !entry.sessionId) return;
  const all = getAllSavedRoomSessions(storage);
  const prev = all[roomId] || {};
  all[roomId] = {
    sessionId: entry.sessionId,
    heroName: entry.heroName !== undefined ? entry.heroName : (prev.heroName || ''),
    classType: entry.classType !== undefined ? entry.classType : (prev.classType || ''),
    faction: entry.faction !== undefined ? entry.faction : (prev.faction || 'player'),
    updatedAt: Date.now(),
  };
  writeAll(all, storage);
}

export function removeSavedRoomSession(roomId, storage = defaultStorage()) {
  if (!storage || !roomId) return;
  const all = getAllSavedRoomSessions(storage);
  if (!(roomId in all)) return;
  delete all[roomId];
  writeAll(all, storage);
}

export function pruneSavedRoomSessions(activeRoomIds, storage = defaultStorage()) {
  if (!storage) return {};
  const active = new Set(activeRoomIds || []);
  const all = getAllSavedRoomSessions(storage);
  let changed = false;
  for (const roomId of Object.keys(all)) {
    if (!active.has(roomId)) {
      delete all[roomId];
      changed = true;
    }
  }
  if (changed) writeAll(all, storage);
  return all;
}
