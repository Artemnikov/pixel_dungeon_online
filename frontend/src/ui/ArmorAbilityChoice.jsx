import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { getHeroIconIndex } from '../data/heroIcons';
import HeroIcon from './HeroIcon';
import ItemIcon from './ItemIcon';
import { getClassArmorCoords } from '../data/classItems';
import WndOverlay from './WndOverlay';
import WndInfoArmorAbility from './WndInfoArmorAbility';
import { WindowLevel, WindowBackdrop } from '../game/window/WindowTypes';

export default function ArmorAbilityChoice({ options, onChoose, onSkip, classType }) {
  const { t } = useTranslation();
  const [confirm, setConfirm] = useState(null);
  const [info, setInfo] = useState(null);

  if (!options || options.length === 0) return null;

  if (confirm) {
    return (
      <WndOverlay
        id="wnd-armor-ability-confirm"
        level={WindowLevel.DIALOG}
        backdrop={WindowBackdrop.DARK}
        onClose={() => setConfirm(null)}
        className="choice-overlay"
      >
        <div className="wnd-options spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-options-icon">
            <HeroIcon index={getHeroIconIndex('ability', confirm)} size={32} />
          </div>
          <div className="wnd-options-title">
            {t(`ability.${confirm}.name`, { defaultValue: confirm.replace(/_/g, ' ') })}
          </div>
          <div className="wnd-options-msg">{t('ability.confirm')}</div>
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
    return <WndInfoArmorAbility ability={info} onClose={() => setInfo(null)} />;
  }

  return (
    <WndOverlay
      id="wnd-armor-ability-choice"
      level={WindowLevel.BASE}
      backdrop={WindowBackdrop.DARK}
      onClose={onSkip}
      className="choice-overlay"
    >
      <div className="choice-modal spd-window wnd-choose-armor-ability" onClick={(e) => e.stopPropagation()}>
        <div className="choice-header">
          <span className="choice-header-icon">{getClassArmorCoords(classType) && <ItemIcon coords={getClassArmorCoords(classType)} spd />}</span>
          <span className="choice-header-title">{t('ability.title')}</span>
        </div>
        <p className="choice-subtitle">{t('ability.subtitle')}</p>
        <div className="choice-list">
          {options.map(ability => {
            return (
              <div key={ability} className="choice-list-item">
                <button
                  className="choice-list-btn spd-btn"
                  onClick={() => setConfirm(ability)}
                >
                  <span className="choice-list-name">{t(`ability.${ability}.name`, { defaultValue: ability.replace(/_/g, ' ') })}</span>
                  <span className="choice-list-desc">{t(`ability.${ability}.desc`)}</span>
                </button>
                <button
                  className="choice-info-btn spd-btn spd-btn--grey"
                  title={t('subclass.info')}
                  onClick={() => setInfo(ability)}
                >
                  ?
                </button>
              </div>
            );
          })}
        </div>
        <button className="choice-skip spd-btn spd-btn--grey" onClick={onSkip}>
          {t('ability.skip')}
        </button>
      </div>
    </WndOverlay>
  );
}
