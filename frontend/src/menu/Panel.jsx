import { useTranslation } from 'react-i18next';
import AudioManager from './../audio/AudioManager';
import Icon from './Icon';
import useRegisterWindow from '../game/window/useRegisterWindow';
import { WindowLevel } from '../game/window/WindowTypes';

export default function Panel({ title, icon, onClose, children, wide = false, level = WindowLevel.SECONDARY }) {
  const { t } = useTranslation();
  useRegisterWindow({
    id: `panel-${title || 'modal'}`,
    level,
    onClose,
    enabled: !!onClose,
  });

  return (
    <div className="opd-panel-overlay" onClick={onClose}>
      <div
        className={`opd-panel spd-window ${wide ? 'wide' : ''}`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="opd-panel-header">
          {icon && <Icon name={icon} />}
          <h2 className="spd-title">{title}</h2>
          <button
            className="opd-panel-close"
            aria-label={t('menu.close')}
            onClick={() => { AudioManager.play('CLICK'); onClose(); }}
          >
            <Icon name="CLOSE" />
          </button>
        </div>
        <div className="opd-panel-body spd-scroll">{children}</div>
      </div>
    </div>
  );
}
