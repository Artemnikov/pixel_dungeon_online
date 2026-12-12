import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import WndScoreBreakdown from './WndScoreBreakdown';

export default function VictoryScreen({ kind, holderName, scoreBreakdown, onNewGame, onMenu }) {
  const { t } = useTranslation();
  const [shown, setShown] = useState(false);
  const [showScoreBreakdown, setShowScoreBreakdown] = useState(false);

  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(true));
    return () => cancelAnimationFrame(id);
  }, []);

  return (
    <div className={`victory-screen${shown ? ' victory-screen--shown' : ''}`}>
      <div className="victory-screen__title">
        {kind === 'ascended' ? t('game.victoryAscended') : t('game.victoryWon')}
      </div>
      {holderName && (
        <div className="victory-screen__subtitle">{t('game.victoryHolder', { name: holderName })}</div>
      )}
      {scoreBreakdown && (
        <div className="game-over-score spd-window">
          <div className="game-over-score__row">
            <span>{t('game.score.kills', 'Enemies slain')}</span>
            <span>{scoreBreakdown.kills}</span>
          </div>
          <div className="game-over-score__row">
            <span>{t('game.score.floors', 'Floors explored')}</span>
            <span>{scoreBreakdown.floors}</span>
          </div>
          <div className="game-over-score__row">
            <span>{t('game.score.gold', 'Gold collected')}</span>
            <span>{scoreBreakdown.gold}</span>
          </div>
          {scoreBreakdown.total_score != null && (
            <button
              className="spd-btn spd-btn--grey"
              style={{ marginTop: '8px', width: '100%' }}
              onClick={() => setShowScoreBreakdown(true)}
            >
              {t('score.title')}
            </button>
          )}
        </div>
      )}
      <div className="game-over-actions">
        <button className="game-over-btn spd-btn" onClick={onNewGame}>{t('game.newGame', 'New Game')}</button>
        <button className="game-over-btn spd-btn" onClick={onMenu}>{t('game.menu', 'Main Menu')}</button>
      </div>
      {showScoreBreakdown && (
        <WndScoreBreakdown
          scoreBreakdown={scoreBreakdown}
          onClose={() => setShowScoreBreakdown(false)}
        />
      )}
    </div>
  );
}
