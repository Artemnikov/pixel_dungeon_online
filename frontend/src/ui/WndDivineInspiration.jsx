import { useTranslation } from 'react-i18next';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';

const TIERS = [1, 2, 3, 4];

export default function WndDivineInspiration({ data, onChoose, onCancel }) {
  const { t } = useTranslation();
  const dismissible = !data.byId;

  return (
    <WndOverlay
      id="wnd-divine-inspiration"
      level={WindowLevel.DIALOG}
      onClose={onCancel}
      closeOnEscape={dismissible}
      closeOnBackdrop={dismissible}
    >
      <div className="wnd-options spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="wnd-options-title">
          {t('item.potion_of_divine_inspiration', { defaultValue: 'Potion of Divine Inspiration' })}
        </div>
        <div className="wnd-options-msg">{t('talent.divine.selectTier')}</div>
        <div className="wnd-options-buttons">
          {TIERS.map((tier) => (
            <button
              key={tier}
              className="wnd-opt-btn spd-btn"
              disabled={!data.enabled.includes(tier)}
              onClick={() => onChoose(tier)}
            >
              {t('talent.tier', { tier })}
            </button>
          ))}
        </div>
      </div>
    </WndOverlay>
  );
}
