import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import ItemIcon from './ItemIcon';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';

const itemLabel = (item) => {
  if (!item) return '';
  const lvl = item.level_known && item.level > 0 ? ` +${item.level}` : '';
  return `${item.name}${lvl}`;
};

// Port of WndSadGhost + its RewardWindow (WndSadGhost.java:84-159): when the
// quest is processed the window shows two ItemButtons side-by-side (just the
// item sprites, no upgrade level, no close button — matching the original).
// Tapping an item opens a RewardWindow (WndInfoItem) with confirm/cancel.
// The intro/reminder states use a plain WndQuest-style text popup with Close.
export default function WndSadGhost({ npcId, text, canClaim, weapon, armor, onChoose, onClose }) {
  const { t } = useTranslation();
  const [pending, setPending] = useState(null); // 'weapon' | 'armor' | null

  const pendingItem = pending === 'weapon' ? weapon : pending === 'armor' ? armor : null;

  if (pendingItem) {
    return (
      <WndOverlay id="wnd-sad-ghost-pending" level={WindowLevel.SECONDARY} onClose={() => setPending(null)}>
        <div className="wnd-item spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">
            <ItemIcon item={pendingItem} size={16} />
            <span>{itemLabel(pendingItem)}</span>
          </div>
          {pendingItem.description && (
            <div className="wnd-item-desc">{pendingItem.description}</div>
          )}
          <div className="wnd-item-actions">
            <button
              className="default spd-btn"
              onClick={() => { AudioManager.play('CLICK'); onChoose(npcId, pending); }}
            >
              {t('ghost.confirm')}
            </button>
            <button className="spd-btn" onClick={() => { AudioManager.play('CLICK'); setPending(null); }}>
              {t('ghost.cancel')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  return (
    <WndOverlay id="wnd-sad-ghost" level={WindowLevel.BASE} onClose={onClose}>
      <div className="wnd-item spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="wnd-item-title">{t('ghost.title')}</div>
        <div className="wnd-item-desc">{text}</div>
        {canClaim ? (
          <div className="wnd-ghost-items">
            {weapon && (
              <button
                className="ghost-item-btn spd-slot"
                title={t('ghost.takeWeapon')}
                onClick={() => { AudioManager.play('CLICK'); setPending('weapon'); }}
              >
                <ItemIcon item={weapon} size={32} />
              </button>
            )}
            {armor && (
              <button
                className="ghost-item-btn spd-slot"
                title={t('ghost.takeArmor')}
                onClick={() => { AudioManager.play('CLICK'); setPending('armor'); }}
              >
                <ItemIcon item={armor} size={32} />
              </button>
            )}
          </div>
        ) : (
          <div className="wnd-item-actions">
            <button className="spd-btn" onClick={() => { AudioManager.play('CLICK'); onClose(); }}>{t('ghost.close')}</button>
          </div>
        )}
      </div>
    </WndOverlay>
  );
}
