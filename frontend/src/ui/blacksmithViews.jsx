import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import ItemIcon from './ItemIcon';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';
import { entityDisplayName } from './useEntityName';
import {
  collectPlayerItems,
  itemsFromIds,
  reforgeCandidates,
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

export function BlacksmithDialog({ id, level = WindowLevel.BASE, onClose, children }) {
  return (
    <WndOverlay id={id} level={level} onClose={onClose}>
      <div className="wnd-item wnd-blacksmith spd-window" onClick={(e) => e.stopPropagation()}>
        {children}
      </div>
    </WndOverlay>
  );
}

export function ClickButton({ className = 'spd-btn', onClick, ...rest }) {
  return (
    <button
      className={className}
      onClick={() => { AudioManager.play('CLICK'); onClick(); }}
      {...rest}
    />
  );
}

export function ConfirmDialog({
  id,
  title,
  description = null,
  descriptionClassName = 'wnd-item-desc',
  cancelLabel,
  onConfirm,
  onCancel,
}) {
  const { t } = useTranslation();
  return (
    <BlacksmithDialog id={id} level={WindowLevel.SECONDARY} onClose={onCancel}>
      <div className="wnd-item-title">{title}</div>
      {description && <div className={descriptionClassName}>{description}</div>}
      <div className="wnd-item-actions">
        <ClickButton className="default spd-btn" onClick={onConfirm}>
          {t('blacksmith.confirm')}
        </ClickButton>
        <ClickButton onClick={onCancel}>{cancelLabel}</ClickButton>
      </div>
    </BlacksmithDialog>
  );
}

function ItemTitle({ item }) {
  const { t } = useTranslation();
  return (
    <>
      <ItemIcon item={item} size={16} />
      <span>{formatItemLabel(item, t)}</span>
    </>
  );
}

function ItemRow({ item, onPick }) {
  const { t } = useTranslation();
  return (
    <ClickButton className="wnd-blacksmith-item-row spd-btn spd-btn--grey" onClick={onPick}>
      <ItemIcon item={item} size={24} />
      <span className="wnd-blacksmith-item-name">{formatItemLabel(item, t)}</span>
    </ClickButton>
  );
}

function EligibleItemList({ items, onPick }) {
  const { t } = useTranslation();
  return (
    <div className="wnd-blacksmith-list">
      {items.length === 0 ? (
        <div className="wnd-blacksmith-empty">{t('blacksmith.noEligibleItems')}</div>
      ) : (
        items.map((item) => (
          <ItemRow key={item.id} item={item} onPick={() => onPick(item)} />
        ))
      )}
    </div>
  );
}

export function IntroView({ dialogue, onEnterMine, onClose }) {
  const { t } = useTranslation();
  return (
    <BlacksmithDialog id="wnd-blacksmith" onClose={onClose}>
      <div className="wnd-item-title">{t('blacksmith.title')}</div>
      <div className="wnd-item-desc wnd-blacksmith-scroll">{dialogue.text}</div>
      <div className="wnd-item-actions">
        {dialogue.can_enter_mine !== false && (
          <ClickButton className="default spd-btn" onClick={() => onEnterMine(dialogue.npc)}>
            {t('blacksmith.enterMine')}
          </ClickButton>
        )}
        <ClickButton onClick={onClose}>{t('blacksmith.close')}</ClickButton>
      </div>
    </BlacksmithDialog>
  );
}

export function DoneView({ dialogue, onClose }) {
  const { t } = useTranslation();
  return (
    <BlacksmithDialog id="wnd-blacksmith" onClose={onClose}>
      <div className="wnd-item-title">{t('blacksmith.title')}</div>
      <div className="wnd-item-desc">{dialogue.text || t('blacksmith.doneText')}</div>
      <div className="wnd-item-actions">
        <ClickButton onClick={onClose}>{t('blacksmith.close')}</ClickButton>
      </div>
    </BlacksmithDialog>
  );
}

export function SmithView({ dialogue, onAction, onClose }) {
  const { t } = useTranslation();
  const [pendingSmith, setPendingSmith] = useState(null);
  const rewards = Array.isArray(dialogue.smith_rewards) ? dialogue.smith_rewards : [];

  if (pendingSmith) {
    const { item: rewardItem, index: choiceIdx } = pendingSmith;
    return (
      <ConfirmDialog
        id="wnd-blacksmith-smith-confirm"
        title={<ItemTitle item={rewardItem} />}
        description={rewardItem.description}
        descriptionClassName="wnd-item-desc wnd-blacksmith-scroll"
        cancelLabel={t('blacksmith.cancel')}
        onConfirm={() => onAction({ npc_id: dialogue.npc, action: 'smith_choose', choice_index: choiceIdx })}
        onCancel={() => setPendingSmith(null)}
      />
    );
  }

  return (
    <BlacksmithDialog id="wnd-blacksmith" onClose={onClose}>
      <div className="wnd-item-title">{t('blacksmith.smithTitle')}</div>
      <div className="wnd-item-desc">{dialogue.text || t('blacksmith.smithPrompt')}</div>
      <div className="wnd-blacksmith-list">
        {rewards.map((reward, idx) => {
          const choiceIndex = reward.choice_index ?? idx;
          return (
            <ItemRow
              key={reward.id || choiceIndex}
              item={reward}
              onPick={() => setPendingSmith({ item: reward, index: choiceIndex })}
            />
          );
        })}
      </div>
      <div className="wnd-item-actions">
        <ClickButton onClick={onClose}>{t('blacksmith.close')}</ClickButton>
      </div>
    </BlacksmithDialog>
  );
}

export function ServicesHub({ services, onSelect, onClose }) {
  const { t } = useTranslation();
  const {
    favor, pickaxeAvailable, freePickaxe, canSmith,
    pickaxeCost, reforgeCost, hardenCost, upgradeCost, smithCost,
  } = services;

  const pickaxeCostLabel = !pickaxeAvailable
    ? t('blacksmith.claimed')
    : freePickaxe
      ? t('blacksmith.free')
      : t('blacksmith.costFavor', { cost: pickaxeCost });

  const entries = [
    { view: 'confirm_pickaxe', label: 'blacksmith.pickaxe', cost: pickaxeCostLabel, enabled: pickaxeAvailable && favor >= pickaxeCost },
    { view: 'reforge', label: 'blacksmith.reforge', cost: t('blacksmith.costFavor', { cost: reforgeCost }), enabled: favor >= reforgeCost },
    { view: 'harden', label: 'blacksmith.harden', cost: t('blacksmith.costFavor', { cost: hardenCost }), enabled: favor >= hardenCost },
    { view: 'upgrade', label: 'blacksmith.upgrade', cost: t('blacksmith.costFavor', { cost: upgradeCost }), enabled: favor >= upgradeCost },
    { view: 'confirm_smith', label: 'blacksmith.smith', cost: t('blacksmith.costFavor', { cost: smithCost }), enabled: canSmith && favor >= smithCost },
    { view: 'confirm_cashout', label: 'blacksmith.cashout', cost: t('blacksmith.cashoutAmount', { gold: favor }), enabled: favor > 0 },
  ];

  return (
    <BlacksmithDialog id="wnd-blacksmith" onClose={onClose}>
      <div className="wnd-item-title">{t('blacksmith.title')}</div>
      <div className="wnd-item-desc">{t('blacksmith.servicesPrompt')}</div>
      <div className="wnd-blacksmith-favor">{t('blacksmith.currentFavor', { favor })}</div>
      <div className="wnd-item-actions">
        {entries.map((entry) => (
          <ClickButton
            key={entry.view}
            className="wnd-blacksmith-service-btn spd-btn"
            disabled={!entry.enabled}
            onClick={() => onSelect(entry.view)}
          >
            <span>{t(entry.label)}</span>
            <span className="wnd-blacksmith-cost">{entry.cost}</span>
          </ClickButton>
        ))}
        <ClickButton onClick={onClose}>{t('blacksmith.close')}</ClickButton>
      </div>
    </BlacksmithDialog>
  );
}

const PICKER_MODES = {
  harden: {
    titleKey: 'blacksmith.hardenTitle',
    descKey: 'blacksmith.hardenDesc',
    confirmKey: 'blacksmith.hardenConfirm',
    action: 'harden',
  },
  upgrade: {
    titleKey: 'blacksmith.upgradeTitle',
    descKey: 'blacksmith.upgradeDesc',
    confirmKey: 'blacksmith.upgradeConfirm',
    action: 'upgrade',
  },
};

export function ItemPicker({ mode, cost, npcId, belongings, itemIds, onAction, onBack }) {
  const { t } = useTranslation();
  const [confirmItem, setConfirmItem] = useState(null);
  const allItems = useMemo(() => collectPlayerItems(belongings), [belongings]);
  const config = PICKER_MODES[mode];

  if (confirmItem) {
    return (
      <ConfirmDialog
        id="wnd-blacksmith-item-confirm"
        title={<ItemTitle item={confirmItem} />}
        description={t(config.confirmKey, { item: formatItemLabel(confirmItem, t), cost })}
        cancelLabel={t('blacksmith.back')}
        onConfirm={() => onAction({ npc_id: npcId, action: config.action, item_id: confirmItem.id })}
        onCancel={() => setConfirmItem(null)}
      />
    );
  }

  return (
    <BlacksmithDialog id="wnd-blacksmith-picker" level={WindowLevel.SECONDARY} onClose={onBack}>
      <div className="wnd-item-title">{t(config.titleKey)}</div>
      <div className="wnd-item-desc">{t(config.descKey, { cost })}</div>
      <EligibleItemList items={itemsFromIds(allItems, itemIds)} onPick={setConfirmItem} />
      <div className="wnd-item-actions">
        <ClickButton onClick={onBack}>{t('blacksmith.back')}</ClickButton>
      </div>
    </BlacksmithDialog>
  );
}

function ReforgeSlot({ slot, item, active, onClick }) {
  const { t } = useTranslation();
  return (
    <ClickButton
      className={`wnd-blacksmith-slot spd-slot${active ? ' wnd-blacksmith-slot--active' : ''}`}
      title={t(`blacksmith.reforgeSlot${slot}`)}
      onClick={onClick}
    >
      {item ? (
        <ItemIcon item={item} size={28} />
      ) : (
        <span className="wnd-blacksmith-slot-placeholder">{slot}</span>
      )}
    </ClickButton>
  );
}

export function ReforgeView({ cost, npcId, belongings, itemIds, onAction, onBack }) {
  const { t } = useTranslation();
  const [slot1, setSlot1] = useState(null);
  const [slot2, setSlot2] = useState(null);
  const [activeSlot, setActiveSlot] = useState(1);
  const allItems = useMemo(() => collectPlayerItems(belongings), [belongings]);

  const otherItem = activeSlot === 1 ? slot2 : slot1;
  const eligible = reforgeCandidates(allItems, itemIds, otherItem);
  const reforgeOrder = resolveReforgeOrder(slot1, slot2);

  const handleSlotClick = (slotNum) => {
    if (slotNum === 1) {
      if (slot1) setSlot1(null);
      setActiveSlot(1);
    } else {
      if (slot2) setSlot2(null);
      setActiveSlot(2);
    }
  };

  const handlePickItem = (item) => {
    if (activeSlot === 1) {
      setSlot1(item);
      if (!slot2) setActiveSlot(2);
    } else {
      setSlot2(item);
      if (!slot1) setActiveSlot(1);
    }
  };

  return (
    <BlacksmithDialog id="wnd-blacksmith-reforge" level={WindowLevel.SECONDARY} onClose={onBack}>
      <div className="wnd-item-title">{t('blacksmith.reforgeTitle')}</div>
      <div className="wnd-item-desc">{t('blacksmith.reforgeDesc', { cost })}</div>

      <div className="wnd-blacksmith-reforge-slots">
        <ReforgeSlot slot={1} item={slot1} active={activeSlot === 1} onClick={() => handleSlotClick(1)} />
        <span className="wnd-blacksmith-slot-plus">+</span>
        <ReforgeSlot slot={2} item={slot2} active={activeSlot === 2} onClick={() => handleSlotClick(2)} />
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
            : t('blacksmith.reforgeSelectSlot', { slot: activeSlot })}
        </div>
      )}

      {!reforgeOrder && <EligibleItemList items={eligible} onPick={handlePickItem} />}

      <div className="wnd-item-actions">
        <button
          className="default spd-btn"
          disabled={!reforgeOrder}
          onClick={() => {
            if (!slot1 || !slot2) return;
            AudioManager.play('CLICK');
            onAction({
              npc_id: npcId,
              action: 'reforge',
              item_id: slot1.id,
              item_id_2: slot2.id,
            });
          }}
        >
          {t('blacksmith.reforgeAction')}
        </button>
        <ClickButton onClick={onBack}>{t('blacksmith.back')}</ClickButton>
      </div>
    </BlacksmithDialog>
  );
}
