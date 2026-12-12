import { useTranslation } from 'react-i18next';
import { getHeroIconIndex } from '../data/heroIcons';
import HeroIcon from './HeroIcon';
import WndOverlay from './WndOverlay';
import { WindowLevel, WindowBackdrop } from '../game/window/WindowTypes';

export default function WndWarpBeacon({ depth, onTeleport, onClear, onCancel }) {
  const { t } = useTranslation();
  return (
    <WndOverlay
      id="wnd-warp-beacon"
      level={WindowLevel.DIALOG}
      backdrop={WindowBackdrop.DARK}
      onClose={onCancel}
      className="choice-overlay"
    >
      <div className="wnd-options spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="wnd-options-icon">
          <HeroIcon index={getHeroIconIndex('ability', 'warp_beacon')} size={32} />
        </div>
        <div className="wnd-options-title">{t('ability.warp_beacon.name')}</div>
        <div className="wnd-options-msg">{t('ability.warp_beacon.window_desc', { depth })}</div>
        <div className="wnd-options-buttons">
          <button className="wnd-opt-btn spd-btn yes" onClick={onTeleport}>{t('ability.warp_beacon.window_tele')}</button>
          <button className="wnd-opt-btn spd-btn no" onClick={onClear}>{t('ability.warp_beacon.window_clear')}</button>
          <button className="wnd-opt-btn spd-btn no" onClick={onCancel}>{t('ability.warp_beacon.window_cancel')}</button>
        </div>
      </div>
    </WndOverlay>
  );
}
