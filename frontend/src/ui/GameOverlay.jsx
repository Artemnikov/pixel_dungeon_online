import { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import Icon from '../menu/Icon';
import GameMenu from './GameMenu';
import GameOverScreen from './GameOverScreen';
import VictoryScreen from './VictoryScreen';
import WndResurrect from './WndResurrect';

export default function GameOverlay({
  gameMenuOpen, onCloseMenu, onLeaveGame,
  isDowned, playerName, classType, level, depth, guidePages, gold,
  subclass, armorAbility, talentLevels, talentDefs, inventory,
  selectedClass, scoreBreakdown, canResurrect, hasAnkh, keptItems, onToggleItem,
  victory, respawnsUsed, maxRespawns, lootDropped, deathCause,
  onResurrect, onAnkhChoice,
  onNewGame, onMenu, onReplayTutorial,
}) {
  const { t } = useTranslation();
  const [isFullscreen, setIsFullscreen] = useState(false);

  useEffect(() => {
    const handler = () => setIsFullscreen(!!document.fullscreenElement);
    document.addEventListener('fullscreenchange', handler);
    return () => document.removeEventListener('fullscreenchange', handler);
  }, []);

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else {
      document.exitFullscreen().catch(() => {});
    }
  };

  return (
    <>
      <span className="esc-hint">ESC</span>
      <button className="fullscreen-btn spd-btn spd-btn--grey" onClick={toggleFullscreen} title={isFullscreen ? t('app.exitFullscreen') : t('app.fullscreen')}>
        <Icon name="DISPLAY" />
      </button>

      {gameMenuOpen && (
        <GameMenu
          depth={depth}
          guidePages={guidePages}
          onClose={onCloseMenu}
          onLeaveGame={onLeaveGame}
          onReplayTutorial={onReplayTutorial}
        />
      )}
      {!!isDowned && canResurrect && !victory && (
        <WndResurrect
          onConfirm={onResurrect}
          onDecline={onMenu}
          onAnkhChoice={onAnkhChoice}
          hasAnkh={hasAnkh}
          inventory={inventory}
          keptItems={keptItems}
          onToggleItem={onToggleItem}
          respawnsUsed={respawnsUsed}
          maxRespawns={maxRespawns}
          lootDropped={lootDropped}
        />
      )}
      {victory && (
        <VictoryScreen
          kind={victory.kind}
          holderName={victory.holderName}
          scoreBreakdown={scoreBreakdown}
          onNewGame={onNewGame}
          onMenu={onMenu}
        />
      )}
      {!!isDowned && !canResurrect && !victory && (
        <GameOverScreen
          playerName={playerName}
          classType={classType || selectedClass}
          level={level || 1}
          depth={depth}
          gold={gold ?? 0}
          subclass={subclass}
          armorAbility={armorAbility}
          talentLevels={talentLevels}
          talentDefs={talentDefs}
          inventory={inventory}
          scoreBreakdown={scoreBreakdown}
          deathCause={deathCause}
          onNewGame={onNewGame}
          onMenu={onMenu}
        />
      )}
    </>
  );
}
