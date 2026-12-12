import { memo } from 'react';
import { useTranslation } from 'react-i18next';
import IconTitle from './IconTitle';
import WndOverlay from './WndOverlay';
import BuffIconView from './BuffIconView';
import { WindowLevel } from '../game/window/WindowTypes';
import { titleCase } from './buffIcon';
import { buffDesc, buffName, splitHighlights } from './buffText';

// SPD WndInfoBuff.java port: large icon + title-cased name + desc().
function WndInfoBuff({ buff, onClose }) {
  const { t, i18n } = useTranslation();
  if (!buff) return null;
  const description = buffDesc(buff, t);

  return (
    <WndOverlay id="wnd-info-buff" level={WindowLevel.SECONDARY} onClose={onClose}>
      <div className="wnd-info-card spd-window" onClick={(e) => e.stopPropagation()}>
        <IconTitle
          icon={<BuffIconView effect={buff} large scale={2} />}
          title={titleCase(buffName(buff, t), i18n.language)}
        />
        {description && (
          <div className="wnd-info-desc">
            {splitHighlights(description).map((p, i) => (p.highlight
              ? <span key={i} style={{ color: '#ffff44' }}>{p.text}</span>
              : <span key={i}>{p.text}</span>))}
          </div>
        )}
      </div>
    </WndOverlay>
  );
}

export default memo(WndInfoBuff);
