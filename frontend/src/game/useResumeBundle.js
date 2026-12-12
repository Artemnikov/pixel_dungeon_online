export const RESUME_SESSION_KEY = 'opd_session';
export const RESUME_RUN_KEY = 'opd_run';

// Read once at module load (not per-render): if a prior tab session left a
// resumable run behind, skip WELCOME/SELECT entirely and reconnect straight
// into PLAYING with the same session id -- the backend's WS connect() rebinds
// to the still-alive-or-ghosted hero automatically (see main.py ConnectionManager).
// If that hero already died or the session is gone, the same class/difficulty/
// name/challenges are reused as connect params, so a lost cause still yields a
// sane state instead of a special "resume failed" screen.
export function readResumeBundle(storage = typeof sessionStorage !== 'undefined' ? sessionStorage : null) {
  if (!storage) return null;
  try {
    const session = storage.getItem(RESUME_SESSION_KEY);
    const raw = storage.getItem(RESUME_RUN_KEY);
    if (!session || !raw) return null;
    const run = JSON.parse(raw);
    if (!run || typeof run !== 'object' || !run.class) return null;
    return {
      session,
      class: run.class,
      difficulty: run.difficulty || 'normal',
      name: run.name || '',
      challenges: run.challenges || '',
      gameId: run.gameId || 'public',
      faction: run.faction || 'player',
      roomPassword: typeof run.roomPassword === 'string' ? run.roomPassword : '',
    };
  } catch {
    return null;
  }
}

export function clearResumeBundle(storage = typeof sessionStorage !== 'undefined' ? sessionStorage : null) {
  if (!storage) return;
  storage.removeItem(RESUME_SESSION_KEY);
  storage.removeItem(RESUME_RUN_KEY);
}

export const RESUME = readResumeBundle();
