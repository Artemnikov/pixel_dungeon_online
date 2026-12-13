import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import ItemIcon from './ItemIcon';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';
import { entityDisplayName } from './useEntityName';
import {
  collectPlayerItems,
  isHardenEligible,
  isReforgeEligible,
  isUpgradeEligible,
  resolveReforgeOrder,
} from './blacksmithHelpers';

function formatItemLabel(item, t) {
  if (!item) return '';
  const name = entityDisplayName(item, t);
  const lvl = item.level ?? 0;
  if (item.level_known && lvl !== 0) {
    return `${name} ${lvl > 0 ? `+${lvl}` : lvl}`;
  }
  return name;
}

function WndBlacksmithContent({ dialogue, belongings, onEnterMine, onAction, onClose }) {
  const { t } = useTranslation();
  const [subView, setSubView] = useState(null);
  const [confirmItem, setConfirmItem] = useState(null);
  const [reforgeSlot1, setReforgeSlot1] = useState(null);
  const [reforgeSlot2, setReforgeSlot2] = useState(null);
  const [activeReforgeSlot, setActiveReforgeSlot] = useState(1);
  const [pendingSmith, setPendingSmith] = useState(null);

  const allItems = useMemo(() => collectPlayerItems(belongings), [belongings]);

  const npcId = dialogue.npc;
  const phase = dialogue.phase;
  const favor = dialogue.favor ?? 0;
  const pickaxeAvailable = Boolean(dialogue.pickaxe_available);
  const freePickaxe = Boolean(dialogue.free_pickaxe);
  const pickaxeCost = freePickaxe ? 0 : (dialogue.pickaxe_cost ?? 250);
  const reforgeCost = dialogue.reforge_cost ?? 500;
  const hardenCost = dialogue.harden_cost ?? 500;
  const upgradeCost = dialogue.upgrade_cost ?? 1000;
  const smithCost = dialogue.smith_cost ?? 2000;
  const canSmith = dialogue.can_smith !== undefined && dialogue.can_smith !== null
    ? Boolean(dialogue.can_smith)
    : favor >= smithCost;

  if (phase === 'intro' || phase === 'active') {
    return (
      <WndOverlay id="wnd-blacksmith" level={WindowLevel.BASE} onClose={onClose}>
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.title')}</div>
          <div className="wnd-item-desc wnd-blacksmith-scroll">{dialogue.text}</div>
          <div className="wnd-item-actions">
            {dialogue.can_enter_mine !== false && (
              <button
                className="default spd-btn"
                onClick={() => { AudioManager.play('CLICK'); onEnterMine(npcId); }}
              >
                {t('blacksmith.enterMine')}
              </button>
            )}
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); onClose(); }}
            >
              {t('blacksmith.close')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  if (phase === 'done') {
    return (
      <WndOverlay id="wnd-blacksmith" level={WindowLevel.BASE} onClose={onClose}>
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.title')}</div>
          <div className="wnd-item-desc">{dialogue.text || t('blacksmith.doneText')}</div>
          <div className="wnd-item-actions">
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); onClose(); }}
            >
              {t('blacksmith.close')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  if (phase === 'smith') {
    const rewards = Array.isArray(dialogue.smith_rewards) ? dialogue.smith_rewards : [];

    if (pendingSmith) {
      const { item: rewardItem, index: choiceIdx } = pendingSmith;
      return (
        <WndOverlay
          id="wnd-blacksmith-smith-confirm"
          level={WindowLevel.SECONDARY}
          onClose={() => setPendingSmith(null)}
        >
          <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
            <div className="wnd-item-title">
              <ItemIcon item={rewardItem} size={16} />
              <span>{formatItemLabel(rewardItem, t)}</span>
            </div>
            {rewardItem.description && (
              <div className="wnd-item-desc wnd-blacksmith-scroll">{rewardItem.description}</div>
            )}
            <div className="wnd-item-actions">
              <button
                className="default spd-btn"
                onClick={() => {
                  AudioManager.play('CLICK');
                  onAction({ npc_id: npcId, action: 'smith_choose', choice_index: choiceIdx });
                }}
              >
                {t('blacksmith.confirm')}
              </button>
              <button
                className="spd-btn"
                onClick={() => { AudioManager.play('CLICK'); setPendingSmith(null); }}
              >
                {t('blacksmith.cancel')}
              </button>
            </div>
          </div>
        </WndOverlay>
      );
    }

    return (
      <WndOverlay id="wnd-blacksmith" level={WindowLevel.BASE} onClose={onClose}>
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.smithTitle')}</div>
          <div className="wnd-item-desc">{dialogue.text || t('blacksmith.smithPrompt')}</div>
          <div className="wnd-blacksmith-list">
            {rewards.map((reward, idx) => {
              const choiceIndex = reward.choice_index ?? idx;
              return (
                <button
                  key={reward.id || choiceIndex}
                  className="wnd-blacksmith-item-row spd-btn spd-btn--grey"
                  onClick={() => {
                    AudioManager.play('CLICK');
                    setPendingSmith({ item: reward, index: choiceIndex });
                  }}
                >
                  <ItemIcon item={reward} size={24} />
                  <span className="wnd-blacksmith-item-name">{formatItemLabel(reward, t)}</span>
                </button>
              );
            })}
          </div>
          <div className="wnd-item-actions">
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); onClose(); }}
            >
              {t('blacksmith.close')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  // phase === 'services'
  if (subView === 'confirm_pickaxe') {
    return (
      <WndOverlay id="wnd-blacksmith-confirm" level={WindowLevel.SECONDARY} onClose={() => setSubView(null)}>
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.pickaxe')}</div>
          <div className="wnd-item-desc">
            {freePickaxe
              ? t('blacksmith.pickaxeConfirmFree')
              : t('blacksmith.pickaxeConfirm', { cost: pickaxeCost })}
          </div>
          <div className="wnd-item-actions">
            <button
              className="default spd-btn"
              onClick={() => {
                AudioManager.play('CLICK');
                onAction({ npc_id: npcId, action: 'pickaxe' });
              }}
            >
              {t('blacksmith.confirm')}
            </button>
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); setSubView(null); }}
            >
              {t('blacksmith.back')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  if (subView === 'confirm_smith') {
    return (
      <WndOverlay id="wnd-blacksmith-confirm" level={WindowLevel.SECONDARY} onClose={() => setSubView(null)}>
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.smith')}</div>
          <div className="wnd-item-desc">{t('blacksmith.smithConfirm', { cost: smithCost })}</div>
          <div className="wnd-item-actions">
            <button
              className="default spd-btn"
              onClick={() => {
                AudioManager.play('CLICK');
                onAction({ npc_id: npcId, action: 'smith' });
              }}
            >
              {t('blacksmith.confirm')}
            </button>
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); setSubView(null); }}
            >
              {t('blacksmith.back')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  if (subView === 'confirm_cashout') {
    return (
      <WndOverlay id="wnd-blacksmith-confirm" level={WindowLevel.SECONDARY} onClose={() => setSubView(null)}>
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.cashout')}</div>
          <div className="wnd-item-desc">{t('blacksmith.cashoutConfirm', { gold: favor })}</div>
          <div className="wnd-item-actions">
            <button
              className="default spd-btn"
              onClick={() => {
                AudioManager.play('CLICK');
                onAction({ npc_id: npcId, action: 'cashout' });
              }}
            >
              {t('blacksmith.confirm')}
            </button>
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); setSubView(null); }}
            >
              {t('blacksmith.back')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  if (subView === 'harden' || subView === 'upgrade') {
    const isHarden = subView === 'harden';
    const eligible = allItems.filter(isHarden ? isHardenEligible : isUpgradeEligible);
    const cost = isHarden ? hardenCost : upgradeCost;

    if (confirmItem) {
      return (
        <WndOverlay
          id="wnd-blacksmith-item-confirm"
          level={WindowLevel.SECONDARY}
          onClose={() => setConfirmItem(null)}
        >
          <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
            <div className="wnd-item-title">
              <ItemIcon item={confirmItem} size={16} />
              <span>{formatItemLabel(confirmItem, t)}</span>
            </div>
            <div className="wnd-item-desc">
              {t(isHarden ? 'blacksmith.hardenConfirm' : 'blacksmith.upgradeConfirm', {
                item: formatItemLabel(confirmItem, t),
                cost,
              })}
            </div>
            <div className="wnd-item-actions">
              <button
                className="default spd-btn"
                onClick={() => {
                  AudioManager.play('CLICK');
                  onAction({
                    npc_id: npcId,
                    action: isHarden ? 'harden' : 'upgrade',
                    item_id: confirmItem.id,
                  });
                }}
              >
                {t('blacksmith.confirm')}
              </button>
              <button
                className="spd-btn"
                onClick={() => { AudioManager.play('CLICK'); setConfirmItem(null); }}
              >
                {t('blacksmith.back')}
              </button>
            </div>
          </div>
        </WndOverlay>
      );
    }

    return (
      <WndOverlay
        id="wnd-blacksmith-picker"
        level={WindowLevel.SECONDARY}
        onClose={() => setSubView(null)}
      >
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">
            {t(isHarden ? 'blacksmith.hardenTitle' : 'blacksmith.upgradeTitle')}
          </div>
          <div className="wnd-item-desc">
            {t(isHarden ? 'blacksmith.hardenDesc' : 'blacksmith.upgradeDesc', { cost })}
          </div>
          <div className="wnd-blacksmith-list">
            {eligible.length === 0 ? (
              <div className="wnd-blacksmith-empty">{t('blacksmith.noEligibleItems')}</div>
            ) : (
              eligible.map((item) => (
                <button
                  key={item.id}
                  className="wnd-blacksmith-item-row spd-btn spd-btn--grey"
                  onClick={() => { AudioManager.play('CLICK'); setConfirmItem(item); }}
                >
                  <ItemIcon item={item} size={24} />
                  <span className="wnd-blacksmith-item-name">{formatItemLabel(item, t)}</span>
                </button>
              ))
            )}
          </div>
          <div className="wnd-item-actions">
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); setSubView(null); }}
            >
              {t('blacksmith.back')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  if (subView === 'reforge') {
    const otherItem = activeReforgeSlot === 1 ? reforgeSlot2 : reforgeSlot1;
    const eligible = allItems.filter((item) => isReforgeEligible(item, otherItem));
    const reforgeOrder = resolveReforgeOrder(reforgeSlot1, reforgeSlot2);

    const handleSlotClick = (slotNum) => {
      AudioManager.play('CLICK');
      if (slotNum === 1) {
        if (reforgeSlot1) setReforgeSlot1(null);
        setActiveReforgeSlot(1);
      } else {
        if (reforgeSlot2) setReforgeSlot2(null);
        setActiveReforgeSlot(2);
      }
    };

    const handlePickReforgeItem = (item) => {
      AudioManager.play('CLICK');
      if (activeReforgeSlot === 1) {
        setReforgeSlot1(item);
        if (!reforgeSlot2) setActiveReforgeSlot(2);
      } else {
        setReforgeSlot2(item);
        if (!reforgeSlot1) setActiveReforgeSlot(1);
      }
    };

    return (
      <WndOverlay
        id="wnd-blacksmith-reforge"
        level={WindowLevel.SECONDARY}
        onClose={() => setSubView(null)}
      >
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.reforgeTitle')}</div>
          <div className="wnd-item-desc">{t('blacksmith.reforgeDesc', { cost: reforgeCost })}</div>

          <div className="wnd-blacksmith-reforge-slots">
            <button
              className={`wnd-blacksmith-slot spd-slot${activeReforgeSlot === 1 ? ' wnd-blacksmith-slot--active' : ''}`}
              title={t('blacksmith.reforgeSlot1')}
              onClick={() => handleSlotClick(1)}
            >
              {reforgeSlot1 ? (
                <ItemIcon item={reforgeSlot1} size={28} />
              ) : (
                <span className="wnd-blacksmith-slot-placeholder">1</span>
              )}
            </button>
            <span className="wnd-blacksmith-slot-plus">+</span>
            <button
              className={`wnd-blacksmith-slot spd-slot${activeReforgeSlot === 2 ? ' wnd-blacksmith-slot--active' : ''}`}
              title={t('blacksmith.reforgeSlot2')}
              onClick={() => handleSlotClick(2)}
            >
              {reforgeSlot2 ? (
                <ItemIcon item={reforgeSlot2} size={28} />
              ) : (
                <span className="wnd-blacksmith-slot-placeholder">2</span>
              )}
            </button>
          </div>

          {reforgeOrder ? (
            <div className="wnd-blacksmith-reforge-preview">
              <div className="wnd-blacksmith-preview-keep">
                {t('blacksmith.reforgePreviewUpgrade', {
                  item: formatItemLabel(reforgeOrder.upgraded, t),
                  nextLevel: (reforgeOrder.upgraded.level ?? 0) + 1,
                })}
              </div>
              <div className="wnd-blacksmith-preview-consume">
                {t('blacksmith.reforgePreviewConsume', {
                  item: formatItemLabel(reforgeOrder.consumed, t),
                })}
              </div>
            </div>
          ) : (
            <div className="wnd-blacksmith-slot-hint">
              {otherItem
                ? t('blacksmith.reforgeSelectMatch', { name: entityDisplayName(otherItem, t) })
                : t('blacksmith.reforgeSelectSlot', { slot: activeReforgeSlot })}
            </div>
          )}

          {!reforgeOrder && (
            <div className="wnd-blacksmith-list">
              {eligible.length === 0 ? (
                <div className="wnd-blacksmith-empty">{t('blacksmith.noEligibleItems')}</div>
              ) : (
                eligible.map((item) => (
                  <button
                    key={item.id}
                    className="wnd-blacksmith-item-row spd-btn spd-btn--grey"
                    onClick={() => handlePickReforgeItem(item)}
                  >
                    <ItemIcon item={item} size={24} />
                    <span className="wnd-blacksmith-item-name">{formatItemLabel(item, t)}</span>
                  </button>
                ))
              )}
            </div>
          )}

          <div className="wnd-item-actions">
            <button
              className="default spd-btn"
              disabled={!reforgeOrder}
              onClick={() => {
                if (!reforgeSlot1 || !reforgeSlot2) return;
                AudioManager.play('CLICK');
                onAction({
                  npc_id: npcId,
                  action: 'reforge',
                  item_id: reforgeSlot1.id,
                  item_id_2: reforgeSlot2.id,
                });
              }}
            >
              {t('blacksmith.reforgeAction')}
            </button>
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); setSubView(null); }}
            >
              {t('blacksmith.back')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  // Services Hub
  const pickaxeEnabled = pickaxeAvailable && favor >= pickaxeCost;
  const reforgeEnabled = favor >= reforgeCost;
  const hardenEnabled = favor >= hardenCost;
  const upgradeEnabled = favor >= upgradeCost;
  const smithEnabled = canSmith && favor >= smithCost;
  const cashoutEnabled = favor > 0;

  return (
    <WndOverlay id="wnd-blacksmith" level={WindowLevel.BASE} onClose={onClose}>
      <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="wnd-item-title">{t('blacksmith.title')}</div>
        <div className="wnd-item-desc">{t('blacksmith.servicesPrompt')}</div>
        <div className="wnd-blacksmith-favor">{t('blacksmith.currentFavor', { favor })}</div>
        <div className="wnd-item-actions">
          <button
            className="wnd-blacksmith-service-btn spd-btn"
            disabled={!pickaxeEnabled}
            onClick={() => { AudioManager.play('CLICK'); setSubView('confirm_pickaxe'); }}
          >
            <span>{t('blacksmith.pickaxe')}</span>
            <span className="wnd-blacksmith-cost">
              {!pickaxeAvailable
                ? t('blacksmith.claimed')
                : freePickaxe
                  ? t('blacksmith.free')
                  : t('blacksmith.costFavor', { cost: pickaxeCost })}
            </span>
          </button>

          <button
            className="wnd-blacksmith-service-btn spd-btn"
            disabled={!reforgeEnabled}
            onClick={() => {
              AudioManager.play('CLICK');
              setReforgeSlot1(null);
              setReforgeSlot2(null);
              setActiveReforgeSlot(1);
              setSubView('reforge');
            }}
          >
            <span>{t('blacksmith.reforge')}</span>
            <span className="wnd-blacksmith-cost">{t('blacksmith.costFavor', { cost: reforgeCost })}</span>
          </button>

          <button
            className="wnd-blacksmith-service-btn spd-btn"
            disabled={!hardenEnabled}
            onClick={() => {
              AudioManager.play('CLICK');
              setConfirmItem(null);
              setSubView('harden');
            }}
          >
            <span>{t('blacksmith.harden')}</span>
            <span className="wnd-blacksmith-cost">{t('blacksmith.costFavor', { cost: hardenCost })}</span>
          </button>

          <button
            className="wnd-blacksmith-service-btn spd-btn"
            disabled={!upgradeEnabled}
            onClick={() => {
              AudioManager.play('CLICK');
              setConfirmItem(null);
              setSubView('upgrade');
            }}
          >
            <span>{t('blacksmith.upgrade')}</span>
            <span className="wnd-blacksmith-cost">{t('blacksmith.costFavor', { cost: upgradeCost })}</span>
          </button>

          <button
            className="wnd-blacksmith-service-btn spd-btn"
            disabled={!smithEnabled}
            onClick={() => { AudioManager.play('CLICK'); setSubView('confirm_smith'); }}
          >
            <span>{t('blacksmith.smith')}</span>
            <span className="wnd-blacksmith-cost">{t('blacksmith.costFavor', { cost: smithCost })}</span>
          </button>

          <button
            className="wnd-blacksmith-service-btn spd-btn"
            disabled={!cashoutEnabled}
            onClick={() => { AudioManager.play('CLICK'); setSubView('confirm_cashout'); }}
          >
            <span>{t('blacksmith.cashout')}</span>
            <span className="wnd-blacksmith-cost">{t('blacksmith.cashoutAmount', { gold: favor })}</span>
          </button>

          <button
            className="spd-btn"
            onClick={() => { AudioManager.play('CLICK'); onClose(); }}
          >
            {t('blacksmith.close')}
          </button>
        </div>
      </div>
    </WndOverlay>
  );
}

export default function WndBlacksmith({ dialogue, belongings, onEnterMine, onAction, onClose }) {
  const resetKey = dialogue._rev
    ?? `${dialogue.phase}-${dialogue.favor ?? 0}-${dialogue.pickaxe_available ?? ''}-${dialogue.reforge_cost ?? ''}-${dialogue.harden_cost ?? ''}-${dialogue.upgrade_cost ?? ''}-${dialogue.smith_rewards?.length ?? 0}`;

  return (
    <WndBlacksmithContent
      key={resetKey}
      dialogue={dialogue}
      belongings={belongings}
      onEnterMine={onEnterMine}
      onAction={onAction}
      onClose={onClose}
    />
  );
}

export function WndBlacksmithPrompt({ prompt, onEnterMine, onExitMine, onClose }) {
  const { t } = useTranslation();

  if (!prompt) return null;

  if (prompt.mode === 'exit') {
    return (
      <WndOverlay id="wnd-blacksmith-prompt" level={WindowLevel.DIALOG} onClose={onClose}>
        <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="wnd-item-title">{t('blacksmith.exitPromptTitle')}</div>
          <div className="wnd-blacksmith-summary">
            <div>{t('blacksmith.darkGoldSummary', { count: prompt.dark_gold ?? 0 })}</div>
            <div>
              {prompt.boss_beaten
                ? t('blacksmith.bossDefeated')
                : t('blacksmith.bossRemaining')}
            </div>
          </div>
          <div className="wnd-item-desc">{prompt.text}</div>
          <div className="wnd-item-actions">
            <button
              className="default spd-btn"
              onClick={() => { AudioManager.play('CLICK'); onExitMine(); }}
            >
              {t('blacksmith.imDone')}
            </button>
            <button
              className="spd-btn"
              onClick={() => { AudioManager.play('CLICK'); onClose(); }}
            >
              {t('blacksmith.notYet')}
            </button>
          </div>
        </div>
      </WndOverlay>
    );
  }

  return (
    <WndOverlay id="wnd-blacksmith-prompt" level={WindowLevel.DIALOG} onClose={onClose}>
      <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="wnd-item-title">{t('blacksmith.enterPromptTitle')}</div>
        <div className="wnd-item-desc">{prompt.text}</div>
        <div className="wnd-item-actions">
          <button
            className="default spd-btn"
            onClick={() => { AudioManager.play('CLICK'); onEnterMine(prompt.npc ?? null); }}
          >
            {t('blacksmith.imReady')}
          </button>
          <button
            className="spd-btn"
            onClick={() => { AudioManager.play('CLICK'); onClose(); }}
          >
            {t('blacksmith.notYet')}
          </button>
        </div>
      </div>
    </WndOverlay>
  );
}
