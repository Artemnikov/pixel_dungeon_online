import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import './menu.css';
import AudioManager from '../audio/AudioManager';
import useTitleAnimation from './useTitleAnimation';
import useActivePlayerCount from './useActivePlayerCount';
import MenuButton from './MenuButton';
import Icon from './Icon';
import BitmapText from '../ui/BitmapText';
import { APP_VERSION } from './content/changelog';

import SettingsPanel from './SettingsPanel';
import ChangesPanel from './ChangesPanel';
import GuidePanel from './GuidePanel';
import AboutPanel from './AboutPanel';
import RankingsPanel from './RankingsPanel';
import FeedbackModal from '../ui/FeedbackModal';

const SUPPORT_URL = 'https://github.com/Artemnikov/shattered_pixel_dungeon_online';

export default function MainMenu({ onStart }) {
  const { t } = useTranslation();
  const canvasRef = useRef(null);
  const activePlayerCount = useActivePlayerCount();
  const [panel, setPanel] = useState(null);
  const [uiHidden, setUiHidden] = useState(false);
  const [landscape, setLandscape] = useState(
    typeof window !== 'undefined' ? window.innerWidth > window.innerHeight : true
  );

  useTitleAnimation(canvasRef);

  useEffect(() => {
    const onResize = () => setLandscape(window.innerWidth > window.innerHeight);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const open = (p) => () => setPanel(p);

  const buttons = {
    play:     <MenuButton key="play" icon="ENTER" label={t('menu.enter')} accent onClick={() => { AudioManager.play('CLICK'); onStart(); }} />,
    rankings: <MenuButton key="rankings" icon="RANKINGS" label={t('menu.rankings')} onClick={open('rankings')} />,
    support:  <MenuButton key="support" icon="GOLD" label={t('menu.support')} onClick={() => window.open(SUPPORT_URL, '_blank', 'noopener')} />,
    feedback: <MenuButton key="feedback" icon="JOURNAL" label={t('menu.feedback')} onClick={open('feedback')} />,
    journal:  <MenuButton key="journal" icon="JOURNAL" label={t('menu.guide')} onClick={open('guide')} />,

    settings: <MenuButton key="settings" icon="PREFS" label={t('menu.settings')} onClick={open('settings')} />,
    changes:  <MenuButton key="changes" icon="CHANGES" label={t('menu.changes')} onClick={open('changes')} />,
    about:    <MenuButton key="about" icon="SHPX" label={t('menu.about')} onClick={open('about')} />,
  };

  const rows = landscape
    ? [
        [buttons.play, buttons.rankings],
        [buttons.journal, buttons.feedback, buttons.support],
        [buttons.settings, buttons.changes, buttons.about],
      ]
    : [
        [buttons.play],
        [buttons.rankings, buttons.support],
        [buttons.journal, buttons.feedback],
        [buttons.changes],
        [buttons.settings, buttons.about],
      ];

  return (
    <div className="opd-mainmenu">
      <canvas ref={canvasRef} className="opd-title-canvas" />

      {uiHidden && (
        <div className="opd-fade-catcher" onClick={() => setUiHidden(false)} />
      )}

      <div className={`opd-menu-overlay ${uiHidden ? 'hidden' : ''} ${landscape ? 'landscape' : 'portrait'}`}>
        {activePlayerCount !== null && (
          <div className="opd-active-players">
            {t('menu.activePlayers', { count: activePlayerCount })}
          </div>
        )}

        <div className="opd-menu-buttons">
          {rows.map((row, i) => (
            <div className="opd-menu-row" key={i}>{row}</div>
          ))}
        </div>

        <button
          className="opd-fade-btn"
          aria-label={t('menu.hideMenu')}
          onClick={() => setUiHidden(true)}
        >
          <Icon name="CHEVRON" style={{ transform: 'rotate(180deg)' }} />
        </button>

        <BitmapText className="opd-version" text={`v${APP_VERSION}`} />
      </div>

      {panel === 'settings' && <SettingsPanel onClose={() => setPanel(null)} />}
      {panel === 'changes' && <ChangesPanel onClose={() => setPanel(null)} />}
      {panel === 'guide' && <GuidePanel onClose={() => setPanel(null)} />}
      {panel === 'about' && <AboutPanel onClose={() => setPanel(null)} />}
      {panel === 'rankings' && <RankingsPanel onClose={() => setPanel(null)} />}

      {panel === 'feedback' && <FeedbackModal onClose={() => setPanel(null)} defaultContext="MainMenu" />}
    </div>
  );
}
