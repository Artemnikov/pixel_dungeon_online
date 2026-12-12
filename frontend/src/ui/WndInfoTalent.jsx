import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import TalentIcon from './TalentIcon';
import Icon from '../menu/Icon';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';

export default function WndInfoTalent({
  talentId,
  name,
  armorAbility,
  desc: descProp,
  currentLevel,
  maxPoints,
  canUpgrade,
  onUpgrade,
  metamorphed,
  action,
  onClose,
}) {
  const { t } = useTranslation();
  const desc = useMemo(() => {
    if (descProp) return descProp;
    const key = `talent.descriptions.${talentId}`;
    return t(key, { defaultValue: '' });
  }, [descProp, talentId, t]);
  const metaDesc = metamorphed || action ? t(`talent.metaDescriptions.${talentId}`, { defaultValue: '' }) : '';
  const atMax = currentLevel >= maxPoints;

  return (
    <WndOverlay id="wnd-info-talent" level={WindowLevel.SECONDARY} onClose={onClose}>
      <div className="wnd-info-talent spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="wnd-info-title">
          <TalentIcon talentId={talentId} armorAbility={armorAbility} />
          <span className="wnd-info-name">{name || talentId}</span>
          {currentLevel > 0 && <span className="wnd-info-level">+{currentLevel}</span>}
        </div>
        <div className="wnd-info-desc">{metaDesc ? `${desc}\n\n${metaDesc}` : desc}</div>
        <div className="wnd-info-points">
          {t('ui.points', { current: currentLevel, max: maxPoints })}
        </div>
        <div className="wnd-info-actions">
          {action ? (
            <button className="wnd-upgrade-btn spd-btn" onClick={() => { action.onSelect(); onClose?.(); }}>
              <Icon name="TALENT" scale={0.5} className="wnd-upgrade-icon" />
              {action.label}
            </button>
          ) : canUpgrade ? (
            <button className="wnd-upgrade-btn spd-btn" onClick={() => { onUpgrade?.(talentId); onClose?.(); }}>
              <Icon name="TALENT" scale={0.5} className="wnd-upgrade-icon" />
              {t('ui.upgrade')}
            </button>
          ) : (
            <button className="wnd-upgrade-btn disabled spd-btn" disabled>
              {atMax ? t('ui.maxed') : t('ui.locked')}
            </button>
          )}
          <button className="wnd-close-btn spd-btn spd-btn--grey" onClick={onClose}>{t('ui.close')}</button>
        </div>
      </div>
    </WndOverlay>
  );
}
