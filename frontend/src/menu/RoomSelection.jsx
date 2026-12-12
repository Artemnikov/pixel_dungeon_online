import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import './menu.css';
import './roomSelection.css';
import AudioManager from '../audio/AudioManager';
import Icon from './Icon';
import MenuButton from './MenuButton';
import { getApiBaseUrl } from '../config/urls';
import { getAllSavedRoomSessions, pruneSavedRoomSessions } from '../game/savedRoomSessions';
import sewersSplash from '../assets/pixel-dungeon/splashes/sewers.jpg';

const POLL_MS = 5000;

const REASON_KEYS = {
  'wrong password': 'rooms.reasonWrongPassword',
  'room full': 'rooms.reasonRoomFull',
  'dungeon faction disabled': 'rooms.reasonDungeonDisabled',
  'room not found': 'rooms.reasonRoomNotFound',
};

export default function RoomSelection({ onJoin, onResume, onBack, joinError, onDismissError }) {
  const { t } = useTranslation();
  const [rooms, setRooms] = useState({ public: { room_id: 'public', player_count: 0 }, groups: [] });
  const [savedSessions, setSavedSessions] = useState(() => getAllSavedRoomSessions());
  const [loading, setLoading] = useState(true);
  const [joining, setJoining] = useState(false);
  const [localError, setLocalError] = useState('');
  const [passwordPrompt, setPasswordPrompt] = useState(null);
  const [passwordInput, setPasswordInput] = useState('');
  const [createName, setCreateName] = useState('');
  const [createPassword, setCreatePassword] = useState('');
  const [createAllowDungeon, setCreateAllowDungeon] = useState(true);
  const [createGameMode, setCreateGameMode] = useState('realtime');
  const [createTurnTimer, setCreateTurnTimer] = useState('60');
  const [createDifficulty, setCreateDifficulty] = useState('normal');
  const [createStrongerBosses, setCreateStrongerBosses] = useState(false);
  const [creating, setCreating] = useState(false);

  const fetchRooms = useCallback(async () => {
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/rooms`);
      if (!res.ok) return;
      const data = await res.json();
      setRooms(data);
      if (Array.isArray(data.groups)) {
        setSavedSessions(pruneSavedRoomSessions(data.groups.map(r => r.room_id)));
      }
    } catch {
      // network hiccup -- keep showing the last known list
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchRooms();
    const id = setInterval(fetchRooms, POLL_MS);
    return () => clearInterval(id);
  }, [fetchRooms]);

  const fetchSavedHeroesAndJoin = async (roomId, password, allowDungeon, includeSessionId = true) => {
    if (joining) return;
    setJoining(true);
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/rooms/${encodeURIComponent(roomId)}/saved-heroes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          password: password || null,
          session_id: includeSessionId ? (savedSessions[roomId]?.sessionId || null) : null,
        }),
      });
      if (res.status === 403) {
        setLocalError('wrong password');
        return;
      }
      if (res.status === 404) {
        setLocalError('room not found');
        setPasswordPrompt(null);
        fetchRooms();
        return;
      }
      if (res.ok) {
        const data = await res.json();
        const heroes = Array.isArray(data.heroes) ? data.heroes : [];
        const offlineHeroes = heroes.filter(h => !h.online);
        onJoin(roomId, password, allowDungeon, offlineHeroes);
        return;
      }
      onJoin(roomId, password, allowDungeon, []);
    } catch {
      onJoin(roomId, password, allowDungeon, []);
    } finally {
      setJoining(false);
    }
  };

  const joinPublic = () => {
    setLocalError('');
    onDismissError?.();
    onJoin('public', '', true, []);
  };

  const joinGroup = (room) => {
    setLocalError('');
    onDismissError?.();
    if (room.has_password) {
      setPasswordPrompt(room.room_id);
      setPasswordInput('');
      return;
    }
    if (room.is_saved) {
      fetchSavedHeroesAndJoin(room.room_id, '', room.allow_dungeon !== false);
      return;
    }
    onJoin(room.room_id, '', room.allow_dungeon !== false, []);
  };

  const confirmPassword = () => {
    if (!passwordPrompt || !passwordInput || joining) return;
    const room = rooms.groups.find(r => r.room_id === passwordPrompt);
    setLocalError('');
    onDismissError?.();
    fetchSavedHeroesAndJoin(passwordPrompt, passwordInput, room?.allow_dungeon !== false, false);
  };

  const resumeGroup = (room) => {
    const saved = savedSessions[room.room_id];
    if (!room.is_saved || !saved || !onResume) return;
    setLocalError('');
    onDismissError?.();
    onResume(room, saved);
  };

  const createGroup = async () => {
    const name = createName.trim();
    if (!name || creating) return;
    const effectivePassword = createPassword.trim() ? createPassword : '';
    setCreating(true);
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/rooms`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name,
          password: effectivePassword || null,
          allow_dungeon: createAllowDungeon,
          game_mode: createGameMode,
          difficulty: createDifficulty,
          stronger_bosses: createStrongerBosses,
          // Only meaningful for a turn room; the server defaults it otherwise.
          turn_timer_seconds: createGameMode === 'turnbased'
            ? Math.max(5, Number(createTurnTimer) || 60)
            : null,
        }),
      });
      const data = await res.json();
      if (data.room_id) {
        setLocalError('');
        onDismissError?.();
        onJoin(data.room_id, effectivePassword, createAllowDungeon, []);
      }
    } catch {
      // swallow -- user can retry
    } finally {
      setCreating(false);
    }
  };

  const activeError = localError || joinError;
  const reasonText = activeError ? t(REASON_KEYS[activeError] || activeError) : '';

  return (
    <div className="opd-rooms">
      <img className="opd-rooms-splash" src={sewersSplash} alt="" />
      <div className="opd-rooms-scrim" />

      <div className="opd-rooms-ui">
        <h1 className="opd-rooms-title">{t('rooms.title')}</h1>

        {activeError && (
          <div className="opd-rooms-error">{t('rooms.rejected', { reason: reasonText })}</div>
        )}

        <MenuButton
          icon="ENTER"
          accent
          className="opd-rooms-public-btn"
          onClick={joinPublic}
          label={(
            <>
              <span>{t('rooms.joinPublic')}</span>
              <span className="opd-rooms-count">{rooms.public?.player_count ?? 0} {t('rooms.online')}</span>
            </>
          )}
        />

        <div className="opd-rooms-card spd-window">
          <h2 className="opd-section-title">{t('rooms.groupsTitle')}</h2>
          {loading && <p className="opd-empty-sub">{t('rooms.loading')}</p>}
          {!loading && rooms.groups.length === 0 && (
            <p className="opd-empty-sub">{t('rooms.noGroups')}</p>
          )}
          {rooms.groups.map((room) => (
            <div key={room.room_id} className="opd-room-entry">
              <div className="opd-room-row">
                <span className="opd-room-name">
                  {room.has_password && (
                    <span className="opd-room-lock" role="img" aria-label={t('rooms.locked')}><Icon name="WARNING" /></span>
                  )}
                  {room.name}
                  {room.game_mode === 'turnbased' && (
                    <span className="opd-room-mode" title={t('rooms.turnBased')}><Icon name="BUSY" /></span>
                  )}
                </span>
                {room.is_saved && room.max_depth >= 2 && (
                  <span className="opd-room-depth">{t('rooms.depthBadge', { depth: room.max_depth })}</span>
                )}
                <span className="opd-room-count">{room.player_count}/{room.max_players}</span>
                {room.is_saved && savedSessions[room.room_id] && onResume && (
                  <MenuButton
                    accent
                    className="opd-room-resume-btn"
                    onClick={() => resumeGroup(room)}
                    label={t('rooms.resume')}
                    disabled={joining}
                  />
                )}
                <MenuButton
                  className="opd-room-join-btn"
                  onClick={() => joinGroup(room)}
                  label={t('rooms.join')}
                  disabled={joining}
                />
              </div>

              {passwordPrompt === room.room_id && (
                <div className="opd-rooms-password-prompt">
                  <input
                    autoFocus
                    type="password"
                    maxLength={30}
                    placeholder={t('rooms.passwordPlaceholder')}
                    value={passwordInput}
                    onChange={(e) => setPasswordInput(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') confirmPassword(); }}
                  />
                  <MenuButton
                    className="opd-rooms-compact-btn"
                    onClick={confirmPassword}
                    label={t('rooms.join')}
                    disabled={!passwordInput || joining}
                  />
                  <MenuButton
                    className="opd-rooms-compact-btn"
                    onClick={() => setPasswordPrompt(null)}
                    label={t('rooms.cancel')}
                  />
                </div>
              )}
            </div>
          ))}
          <p className="opd-rooms-notice">{t('rooms.savedNotice')}</p>
        </div>

        <div className="opd-rooms-card spd-window">
          <h2 className="opd-section-title">{t('rooms.createTitle')}</h2>
          <input
            className="opd-rooms-create-name"
            type="text"
            maxLength={30}
            placeholder={t('rooms.namePlaceholder')}
            value={createName}
            onChange={(e) => setCreateName(e.target.value)}
          />
          <input
            className="opd-rooms-create-password"
            type="password"
            maxLength={30}
            placeholder={t('rooms.passwordOptionalPlaceholder')}
            value={createPassword}
            onChange={(e) => setCreatePassword(e.target.value)}
          />
          <label className="hero-challenge-toggle opd-rooms-check">
            <input
              type="checkbox"
              checked={createAllowDungeon}
              onChange={(e) => { AudioManager.play('CLICK'); setCreateAllowDungeon(e.target.checked); }}
            />
            {t('rooms.allowDungeon')}
          </label>
          <label className="hero-challenge-toggle opd-rooms-check">
            <input
              type="checkbox"
              checked={createGameMode === 'turnbased'}
              onChange={(e) => {
                AudioManager.play('CLICK');
                setCreateGameMode(e.target.checked ? 'turnbased' : 'realtime');
              }}
            />
            {t('rooms.turnBased')}
          </label>
          <div className="hero-difficulty">
            <span className="hero-opt-label">{t('hero.difficulty')}</span>
            <div className="hero-diff-btns">
              {['easy', 'normal', 'hard'].map(d => (
                <button
                  key={d}
                  className={`hero-diff-btn ${createDifficulty === d ? 'active' : ''}`}
                  onClick={() => { AudioManager.play('CLICK'); setCreateDifficulty(d); }}
                >
                  {t(`hero.${d}`)}
                </button>
              ))}
            </div>
          </div>
          <label className="hero-challenge-toggle opd-rooms-check">
            <input
              type="checkbox"
              checked={createStrongerBosses}
              onChange={(e) => { AudioManager.play('CLICK'); setCreateStrongerBosses(e.target.checked); }}
            />
            {t('hero.strongerBosses')}
          </label>
          {createGameMode === 'turnbased' && (
            <label className="opd-rooms-create-turn-timer opd-rooms-check">
              {t('rooms.turnTimer')}
              <input
                type="number"
                min={5}
                max={300}
                step={5}
                value={createTurnTimer}
                onChange={(e) => setCreateTurnTimer(e.target.value)}
              />
            </label>
          )}
          <MenuButton
            accent
            className="opd-rooms-create-btn"
            onClick={createGroup}
            label={t('rooms.create')}
            disabled={!createName.trim() || creating}
          />
        </div>

        <button className="opd-rooms-back-btn" onClick={() => { AudioManager.play('CLICK'); onBack(); }}>
          <Icon name="CHEVRON" />
          <span>{t('rooms.back')}</span>
        </button>
      </div>
    </div>
  );
}
