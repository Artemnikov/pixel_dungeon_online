import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';
import {
  ConfirmDialog,
  DoneView,
  IntroView,
  ItemPicker,
  ReforgeView,
  ServicesHub,
  SmithView,
} from './blacksmithViews';

function readServices(dialogue) {
  return {
    favor: dialogue.favor ?? 0,
    pickaxeAvailable: Boolean(dialogue.pickaxe_available),
    freePickaxe: Boolean(dialogue.free_pickaxe),
    canSmith: Boolean(dialogue.can_smith),
    pickaxeCost: dialogue.pickaxe_cost,
    reforgeCost: dialogue.reforge_cost,
    hardenCost: dialogue.harden_cost,
    upgradeCost: dialogue.upgrade_cost,
    smithCost: dialogue.smith_cost,
    reforgeItemIds: dialogue.reforge_item_ids,
    hardenItemIds: dialogue.harden_item_ids,
    upgradeItemIds: dialogue.upgrade_item_ids,
  };
}

function ServicesFlow({ dialogue, belongings, onAction, onClose }) {
  const { t } = useTranslation();
  const [view, setView] = useState('hub');
  const services = readServices(dialogue);
  const npcId = dialogue.npc;
  const backToHub = () => setView('hub');

  switch (view) {
    case 'confirm_pickaxe':
      return (
        <ConfirmDialog
          id="wnd-blacksmith-confirm"
          title={t('blacksmith.pickaxe')}
          description={services.freePickaxe
            ? t('blacksmith.pickaxeConfirmFree')
            : t('blacksmith.pickaxeConfirm', { cost: services.pickaxeCost })}
          cancelLabel={t('blacksmith.back')}
          onConfirm={() => onAction({ npc_id: npcId, action: 'pickaxe' })}
          onCancel={backToHub}
        />
      );
    case 'confirm_smith':
      return (
        <ConfirmDialog
          id="wnd-blacksmith-confirm"
          title={t('blacksmith.smith')}
          description={t('blacksmith.smithConfirm', { cost: services.smithCost })}
          cancelLabel={t('blacksmith.back')}
          onConfirm={() => onAction({ npc_id: npcId, action: 'smith' })}
          onCancel={backToHub}
        />
      );
    case 'confirm_cashout':
      return (
        <ConfirmDialog
          id="wnd-blacksmith-confirm"
          title={t('blacksmith.cashout')}
          description={t('blacksmith.cashoutConfirm', { gold: services.favor })}
          cancelLabel={t('blacksmith.back')}
          onConfirm={() => onAction({ npc_id: npcId, action: 'cashout' })}
          onCancel={backToHub}
        />
      );
    case 'harden':
    case 'upgrade':
      return (
        <ItemPicker
          mode={view}
          cost={view === 'harden' ? services.hardenCost : services.upgradeCost}
          npcId={npcId}
          belongings={belongings}
          itemIds={view === 'harden' ? services.hardenItemIds : services.upgradeItemIds}
          onAction={onAction}
          onBack={backToHub}
        />
      );
    case 'reforge':
      return (
        <ReforgeView
          cost={services.reforgeCost}
          npcId={npcId}
          belongings={belongings}
          itemIds={services.reforgeItemIds}
          onAction={onAction}
          onBack={backToHub}
        />
      );
    default:
      return <ServicesHub services={services} onSelect={setView} onClose={onClose} />;
  }
}

function WndBlacksmithContent({ dialogue, belongings, onEnterMine, onAction, onClose }) {
  switch (dialogue.phase) {
    case 'intro':
    case 'active':
      return <IntroView dialogue={dialogue} onEnterMine={onEnterMine} onClose={onClose} />;
    case 'done':
      return <DoneView dialogue={dialogue} onClose={onClose} />;
    case 'smith':
      return <SmithView dialogue={dialogue} onAction={onAction} onClose={onClose} />;
    default:
      return (
        <ServicesFlow
          dialogue={dialogue}
          belongings={belongings}
          onAction={onAction}
          onClose={onClose}
        />
      );
  }
}

export default function WndBlacksmith({ dialogue, belongings, onEnterMine, onAction, onClose }) {
  return (
    <WndBlacksmithContent
      key={dialogue._rev}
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
            <div>{t('blacksmith.darkGoldSummary', { count: prompt.dark_gold ?? 0, max: prompt.dark_gold_max ?? 0 })}</div>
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
