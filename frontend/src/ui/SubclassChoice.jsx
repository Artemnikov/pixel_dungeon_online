import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { getHeroIconIndex } from '../data/heroIcons';
import HeroIcon from './HeroIcon';
import ItemIcon from './ItemIcon';
import { MASTERY_COORDS } from '../data/classItems';
import WndOverlay from './WndOverlay';
import { WindowLevel, WindowBackdrop } from '../game/window/WindowTypes';

const SUBCLASS_IDS = [
  'berserker', 'gladiator',
  'assassin', 'freerunner',
  'battlemage', 'warlock',
  'sniper', 'warden',
  'champion', 'monk',
  'priest', 'paladin',
];

function displayName(id) {
  return id.charAt(0).toUpperCase() + id.slice(1);
}

export default function SubclassChoice({ options, onChoose, onSkip }) {
  const { t } = useTranslation();
  const [confirm, setConfirm] = useState(null);
  const [info, setInfo] = useState(null);

  if (!options || options.length === 0) return null;

  if (confirm) {
    return (
      <WndOverlay
        id="wnd-subclass-confirm"
        level={WindowLevel.DIALOG}
        backdrop={WindowBackdrop.DARK}
        onClose={() => setConfirm(null)}
        className="choice-overlay"
      >
        <div className="wnd-options spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-options-icon">
            <HeroIcon index={getHeroIconIndex('subclass', confirm)} size={32} />
          </div>
          <div className="wnd-options-title">
            {displayName(confirm)}
          </div>
          <div className="wnd-options-msg">{t('subclass.confirm')}</div>
          <div className="wnd-options-buttons">
            <button className="wnd-opt-btn spd-btn yes" onClick={() => { onChoose(confirm); setConfirm(null); }}>
              {t('subclass.yes')}
            </button>
            <button className="wnd-opt-btn spd-btn no" onClick={() => setConfirm(null)}>
              {t('subclass.no')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  if (info) {
    return (
      <WndOverlay
        id="wnd-subclass-info"
        level={WindowLevel.SECONDARY}
        backdrop={WindowBackdrop.DARK}
        onClose={() => setInfo(null)}
        className="choice-overlay"
      >
        <div className="wnd-info-subclass spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-info-title">
            <HeroIcon index={getHeroIconIndex('subclass', info)} size={32} />
            <span className="wnd-info-name">{displayName(info)}</span>
          </div>
          <div className="wnd-info-desc">{t(`subclass.${info}.full`)}</div>
          <button className="wnd-close-btn spd-btn" onClick={() => setInfo(null)}>{t('subclass.close')}</button>
        </div>
      </WndOverlay>
    );
  }

  return (
    <WndOverlay
      id="wnd-subclass-choice"
      level={WindowLevel.BASE}
      backdrop={WindowBackdrop.DARK}
      onClose={onSkip}
      className="choice-overlay"
    >
      <div className="choice-modal spd-window wnd-choose-subclass" onClick={(e) => e.stopPropagation()}>
        <div className="choice-header">
          <span className="choice-header-icon"><ItemIcon coords={MASTERY_COORDS} spd /></span>
          <span className="choice-header-title">{t('subclass.title')}</span>
        </div>
        <p className="choice-subtitle">{t('subclass.subtitle')}</p>
        <div className="choice-list">
          {options.map(sc => (
            <div key={sc} className="choice-list-item">
              <button
                className="choice-list-btn spd-btn"
                onClick={() => setConfirm(sc)}
              >
                <span className="choice-list-name">{displayName(sc)}</span>
                <span className="choice-list-desc">{t(`subclass.${sc}.short`)}</span>
              </button>
              <button
                className="choice-info-btn spd-btn spd-btn--grey"
                title={t('subclass.info')}
                onClick={() => setInfo(sc)}
              >
                ?
              </button>
            </div>
          ))}
        </div>
        <button className="choice-skip spd-btn spd-btn--grey" onClick={onSkip}>
          {t('subclass.skip')}
        </button>
      </div>
    </WndOverlay>
  );
}
