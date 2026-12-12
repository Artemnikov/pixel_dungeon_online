
import { useTranslation } from 'react-i18next';
import MainMenu from './menu/MainMenu';
import RoomSelection from './menu/RoomSelection';
import CharacterSelection from './CharacterSelection';
import { RESUME_SESSION_KEY, RESUME_RUN_KEY } from './game/useResumeBundle';

export default function Screens({
  gameState, isDesktop, mouseCursorVal,
  roomJoinError, setRoomJoinError, setGameId, roomPassword, setRoomPassword,
  setGameState, gameId, setSelectedClass,
  setPlayerName, setSessionId,
  faction, setFaction, allowDungeon, setAllowDungeon,
  savedHeroes, setSavedHeroes, setClaimPlayerId,
  setResumingSavedRoom,
}) {
  const { t } = useTranslation();

  if (gameState === 'WELCOME') {
    return (
      <>
        <title>{t('app.titleWelcome')}</title>
        <meta name="description" content={t('app.descWelcome')} />
        <div className={isDesktop ? 'desktop-mode' : ''}
             style={isDesktop ? { '--cursor-mouse': mouseCursorVal } : {}}>
          <MainMenu onStart={() => setGameState('ROOMS')} />
        </div>
      </>
    );
  }

  if (gameState === 'ROOMS') {
    return (
      <>
        <title>{t('app.titleSelect')}</title>
        <meta name="description" content={t('app.descSelect')} />
        <div className={isDesktop ? 'desktop-mode' : ''}
             style={isDesktop ? { '--cursor-mouse': mouseCursorVal } : {}}>
          <RoomSelection
            onJoin={(roomId, password, allowDung, heroes = []) => {
              setResumingSavedRoom(false);
              setRoomJoinError('');
              setClaimPlayerId('');
              setSavedHeroes(Array.isArray(heroes) ? heroes : []);
              setGameId(roomId);
              setRoomPassword(password || '');
              if (setAllowDungeon) setAllowDungeon(allowDung !== false);
              setGameState('SELECT');
            }}
            onResume={(room, savedSession) => {
              if (!room?.room_id || !savedSession?.sessionId) return;
              const resumeClass = savedSession.classType || 'warrior';
              const resumeName = savedSession.heroName || '';
              const resumeFaction = savedSession.faction || 'player';
              setResumingSavedRoom(true);
              setRoomJoinError('');
              setClaimPlayerId('');
              setSavedHeroes([]);
              setGameId(room.room_id);
              setRoomPassword('');
              if (setAllowDungeon) setAllowDungeon(room.allow_dungeon !== false);
              setSelectedClass(resumeClass);
              setPlayerName(resumeName);
              if (setFaction) setFaction(resumeFaction);
              sessionStorage.setItem(RESUME_SESSION_KEY, savedSession.sessionId);
              sessionStorage.setItem(RESUME_RUN_KEY, JSON.stringify({
                class: resumeClass,
                name: resumeName,
                gameId: room.room_id,
                faction: resumeFaction,
                roomPassword: '',
              }));
              setSessionId(savedSession.sessionId);
              setGameState('PLAYING');
            }}
            onBack={() => {
              setResumingSavedRoom(false);
              setClaimPlayerId('');
              setSavedHeroes([]);
              setGameState('WELCOME');
            }}
            joinError={roomJoinError}
            onDismissError={() => setRoomJoinError('')}
          />
        </div>
      </>
    );
  }

  if (gameState === 'SELECT') {
    return (
      <>
        <title>{t('app.titleSelect')}</title>
        <meta name="description" content={t('app.descSelect')} />
        <div className={isDesktop ? 'desktop-mode' : ''}
             style={isDesktop ? { '--cursor-mouse': mouseCursorVal } : {}}>
          <CharacterSelection
            allowDungeon={allowDungeon !== false}
            initialFaction={faction || 'player'}
            savedHeroes={savedHeroes}
            onResumeSavedHero={(hero) => {
              if (!hero?.player_id) return;
              const heroClass = hero.class_type || 'warrior';
              const heroName = hero.name || '';
              const heroFaction = hero.faction || 'player';
              const newSession = crypto.randomUUID();
              setResumingSavedRoom(false);
              setSelectedClass(heroClass);
              setPlayerName(heroName);
              if (setFaction) setFaction(heroFaction);
              setClaimPlayerId(hero.player_id);
              setSavedHeroes([]);
              sessionStorage.setItem(RESUME_SESSION_KEY, newSession);
              sessionStorage.setItem(RESUME_RUN_KEY, JSON.stringify({
                class: heroClass,
                name: heroName,
                gameId,
                faction: heroFaction,
                roomPassword: roomPassword || '',
              }));
              setSessionId(newSession);
              setGameState('PLAYING');
            }}
            onSelect={(c, n, f) => {
              const chosenFaction = f || 'player';
              setResumingSavedRoom(false);
              setClaimPlayerId('');
              setSavedHeroes([]);
              setSelectedClass(c);
              setPlayerName(n);
              if (setFaction) setFaction(chosenFaction);
              const newSession = crypto.randomUUID();
              sessionStorage.setItem(RESUME_SESSION_KEY, newSession);
              sessionStorage.setItem(RESUME_RUN_KEY, JSON.stringify({ class: c, name: n, gameId, faction: chosenFaction, roomPassword: roomPassword || '' }));
              if (n) localStorage.setItem('opd_last_name', n);
              setSessionId(newSession);
              setGameState('PLAYING');
          }} />
        </div>
      </>
    );
  }

  return null;
}
