import { useState, memo } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import WndBag from './WndBag';
import WndOptions from './WndOptions';
import DartOptionsWindow from './DartOptionsWindow';
import WndUseItem from './WndUseItem';
import WndInfoItem from './WndInfoItem';
import WndJournal from './WndJournal';
import RightClickMenu from './RightClickMenu';
import WndShop from './WndShop';
import WndImp from './WndImp';
import WndRatKing from './WndRatKing';
import WndSadGhost from './WndSadGhost';
import WndGhostGear from './WndGhostGear';
import WndWandmaker from './WndWandmaker';
import WndBlacksmith, { WndBlacksmithPrompt } from './WndBlacksmith';
import WndChasmJump from './WndChasmJump';
import WndAmulet from './WndAmulet';
import WndAscend from './WndAscend';
import { WndTenguJoinPrompt, WndTenguPartyStatus } from './WndTenguPrompt';
import { WndDwarfKingJoinPrompt, WndDwarfKingPartyStatus } from './WndDwarfKingPrompt';
import { YOG_TEXT } from './bossPromptText';
import WndQuickBag from './WndQuickBag';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';

import WndStoneIntuition from './WndStoneIntuition';
import WndStoneAugment from './WndStoneAugment';
import WndChooseEnchant from './WndChooseEnchant';
import WndTrinity from './WndTrinity';
import AlchemyOverlay from './AlchemyOverlay';
import WndTrinketChoice from './WndTrinketChoice';
import WndClericCastBar from './WndClericCastBar';

const SCROLL_PICKER_KEYS = {
  scroll_of_upgrade: 'modal.upgrade',
  scroll_of_identify: 'modal.identify',
  scroll_of_remove_curse: 'modal.uncurse',
  scroll_of_transmutation: 'modal.transmute',
};

const glyphName = (key) => (key && key !== 'none' ? key.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()) : '');

function GameModals({
  modals, itemsById, toolbarItems,
  belongings, gold, energy, strength,
  depth, guidePages, myStats,
  executeItemAction, assignQuickslot, sendSelectScrollTarget, sendStoneTarget,
  sendBlacksmithEnterMine, sendBlacksmithExitMine, sendBlacksmithAction,
  send, onCastSpell, setTargetingMode, onSetQuickSpell,
}) {
  const { t } = useTranslation();
  const [ghostEquipSlot, setGhostEquipSlot] = useState(null);
  const [inspectItem, setInspectItem] = useState(null);
  const [journalOpen, setJournalOpen] = useState(false);
  const {
    useItemTarget, setUseItemTarget,
    ctxMenu, setCtxMenu,
    shopWindow, setShopWindow,
    impWindow, setImpWindow,
    ratKingWindow, setRatKingWindow,
    ghostWindow, setGhostWindow,
    wandmakerWindow, setWandmakerWindow,
    blacksmithWindow, setBlacksmithWindow,
    blacksmithPrompt, setBlacksmithPrompt,
    ghostGearData, setGhostGearData,
    chasmPrompt, setChasmPrompt,
    dismissChasmPrompt,
    amuletScene, setAmuletScene,
    ascendPrompt, setAscendPrompt,
    tenguPrompt, setTenguPrompt,
    tenguPartyStatus, setTenguPartyStatus,
    dwarfKingPrompt, setDwarfKingPrompt,
    yogPrompt, setYogPrompt,
    yogPartyStatus, setYogPartyStatus,
    dwarfKingPartyStatus, setDwarfKingPartyStatus,
    showQuickBag, setShowQuickBag,
    quickslotPicker, setQuickslotPicker,
    scrollPickerData, setScrollPickerData,
    stonePickerData, setStonePickerData,
    dartOptionsData, setDartOptionsData,
    intuitionData, setIntuitionData,
    intuitionGuessData, setIntuitionGuessData,
    augmentSelectData, setAugmentSelectData,
    enchantChoiceData, setEnchantChoiceData,
    trinityData, setTrinityData,
    imbueWandData, setImbueWandData,
    sealAffixData, setSealAffixData,
    sealPromptData, setSealPromptData,
    equipSlotPrompt, setEquipSlotPrompt,
    alchemyOpen, setAlchemyOpen,
    alchemyPreview, setAlchemyPreview,
    alchemyBrewed, setAlchemyBrewed,
    trinketChoice, setTrinketChoice,
    toolkitEnergize, setToolkitEnergize,
    clericCastBarOpen, setClericCastBarOpen,
    clericCastBarAnchor,
  } = modals;

  return (
    <>
      {useItemTarget && (
        <WndUseItem
          item={itemsById[useItemTarget.id] || useItemTarget}
          belongings={belongings}
          onAction={executeItemAction}
          onAssignQuickslot={assignQuickslot}
          onClose={() => setUseItemTarget(null)}
          onOpenJournal={() => { setUseItemTarget(null); setJournalOpen(true); }}
        />
      )}

      {ctxMenu && (
        <RightClickMenu
          item={itemsById[ctxMenu.item.id] || ctxMenu.item}
          x={ctxMenu.x}
          y={ctxMenu.y}
          onAction={executeItemAction}
          onAssignQuickslot={assignQuickslot}
          onClose={() => setCtxMenu(null)}
        />
      )}

      {shopWindow && (
        <WndShop
          npcId={shopWindow.npc}
          stock={shopWindow.stock}
          gold={gold}
          backpackItems={Object.values(itemsById)}
          onBuy={(npcId, itemId) => {
            send({ type: 'SHOP_BUY', npc_id: npcId, item_id: itemId });
            setShopWindow(w => w && { ...w, stock: w.stock.filter(i => i.id !== itemId) });
          }}
          onSell={(itemId) => send({ type: 'SHOP_SELL', item_id: itemId })}
          onClose={() => setShopWindow(null)}
        />
      )}

      {impWindow && (
        <WndImp
          npcId={impWindow.npc}
          text={impWindow.text}
          canClaim={impWindow.canClaim}
          onClaim={(npcId) => {
            send({ type: 'IMP_CLAIM_REWARD', npc_id: npcId });
            setImpWindow(null);
          }}
          onClose={() => setImpWindow(null)}
        />
      )}

      {ratKingWindow && (
        <WndRatKing
          npcId={ratKingWindow.npc}
          onChoose={(npcId, accept) => {
            send({ type: 'RAT_KING_CROWN_CHOICE', npc_id: npcId, accept });
            setRatKingWindow(null);
          }}
          onClose={() => setRatKingWindow(null)}
        />
      )}

      {ghostWindow && (
        <WndSadGhost
          npcId={ghostWindow.npc}
          text={ghostWindow.text}
          canClaim={ghostWindow.canClaim}
          weapon={ghostWindow.weapon}
          armor={ghostWindow.armor}
          onChoose={(npcId, choice) => {
            send({ type: 'GHOST_CLAIM_REWARD', npc_id: npcId, choice });
            setGhostWindow(null);
          }}
          onClose={() => setGhostWindow(null)}
        />
      )}

      {wandmakerWindow && (
        <WndWandmaker
          npcId={wandmakerWindow.npc}
          text={wandmakerWindow.text}
          canClaim={wandmakerWindow.canClaim}
          wand1={wandmakerWindow.wand1}
          wand2={wandmakerWindow.wand2}
          onChoose={(npcId, choice) => {
            send({ type: 'WANDMAKER_CLAIM_REWARD', npc_id: npcId, choice });
            setWandmakerWindow(null);
          }}
          onClose={() => setWandmakerWindow(null)}
        />
      )}

      {blacksmithWindow && (
        <WndBlacksmith
          dialogue={blacksmithWindow}
          belongings={belongings}
          onEnterMine={(npcId) => {
            if (sendBlacksmithEnterMine) sendBlacksmithEnterMine(npcId);
            else send({ type: 'BLACKSMITH_ENTER_MINE', npc_id: npcId ?? null });
            setBlacksmithWindow(null);
          }}
          onAction={(payload) => {
            if (sendBlacksmithAction) sendBlacksmithAction(payload);
            else send({ type: 'BLACKSMITH_ACTION', ...payload });
          }}
          onClose={() => setBlacksmithWindow(null)}
        />
      )}

      {blacksmithPrompt && (
        <WndBlacksmithPrompt
          prompt={blacksmithPrompt}
          onEnterMine={(npcId) => {
            if (sendBlacksmithEnterMine) sendBlacksmithEnterMine(npcId);
            else send({ type: 'BLACKSMITH_ENTER_MINE', npc_id: npcId ?? null });
            setBlacksmithPrompt(null);
          }}
          onExitMine={() => {
            if (sendBlacksmithExitMine) sendBlacksmithExitMine();
            else send({ type: 'BLACKSMITH_EXIT_MINE' });
            setBlacksmithPrompt(null);
          }}
          onClose={() => setBlacksmithPrompt(null)}
        />
      )}

      {ghostGearData && !ghostEquipSlot && (
        <WndGhostGear
          ghostHp={ghostGearData.ghost_hp}
          ghostMaxHp={ghostGearData.ghost_max_hp}
          weapon={ghostGearData.weapon}
          armor={ghostGearData.armor}
          onEquip={(slot) => setGhostEquipSlot(slot)}
          onUnequip={(slot) => {
            send({ type: 'EQUIP_GHOST_ITEM', rose_id: ghostGearData.rose_id, slot });
          }}
          onClose={() => setGhostGearData(null)}
        />
      )}

      {chasmPrompt && (
        <WndChasmJump
          onConfirm={() => {
            send({ type: 'CONFIRM_CHASM_FALL', x: chasmPrompt.x, y: chasmPrompt.y });
            setChasmPrompt(null);
          }}
          onDecline={dismissChasmPrompt}
        />
      )}

      {amuletScene && (
        <WndAmulet
          showText={amuletScene.show_text}
          onChoose={(exit) => send({ type: 'AMULET_SCENE_CHOICE', exit })}
          onClose={() => setAmuletScene(null)}
        />
      )}

      {ascendPrompt && (
        <WndAscend
          onChoose={(accept) => send({ type: 'CONFIRM_ASCEND', accept })}
          onClose={() => setAscendPrompt(false)}
        />
      )}

      {tenguPrompt && (
        <WndTenguJoinPrompt
          initiatorName={tenguPrompt.initiator_name}
          onApprove={() => {
            send({ type: 'TENGU_JOIN_RESPONSE', approve: true });
            setTenguPrompt(null);
          }}
          onDecline={() => {
            send({ type: 'TENGU_JOIN_RESPONSE', approve: false });
            setTenguPrompt(null);
          }}
        />
      )}

      {tenguPartyStatus && (
        <WndTenguPartyStatus
          status={tenguPartyStatus}
          onStartWithout={() => {
            send({ type: 'TENGU_START_DECISION', action: 'start_without' });
            setTenguPartyStatus(null);
          }}
          onWait={() => {
            send({ type: 'TENGU_START_DECISION', action: 'wait' });
            setTenguPartyStatus(null);
          }}
        />
      )}

      {dwarfKingPrompt && (
        <WndDwarfKingJoinPrompt
          initiatorName={dwarfKingPrompt.initiator_name}
          onApprove={() => {
            send({ type: 'DWARF_KING_JOIN_RESPONSE', approve: true });
            setDwarfKingPrompt(null);
          }}
          onDecline={() => {
            send({ type: 'DWARF_KING_JOIN_RESPONSE', approve: false });
            setDwarfKingPrompt(null);
          }}
        />
      )}

      {dwarfKingPartyStatus && (
        <WndDwarfKingPartyStatus
          status={dwarfKingPartyStatus}
          onStartWithout={() => {
            send({ type: 'DWARF_KING_START_DECISION', action: 'start_without' });
            setDwarfKingPartyStatus(null);
          }}
          onWait={() => {
            send({ type: 'DWARF_KING_START_DECISION', action: 'wait' });
            setDwarfKingPartyStatus(null);
          }}
        />
      )}

      {yogPrompt && (
        <WndDwarfKingJoinPrompt
          text={YOG_TEXT}
          initiatorName={yogPrompt.initiator_name}
          onApprove={() => {
            send({ type: 'YOG_JOIN_RESPONSE', approve: true });
            setYogPrompt(null);
          }}
          onDecline={() => {
            send({ type: 'YOG_JOIN_RESPONSE', approve: false });
            setYogPrompt(null);
          }}
        />
      )}

      {yogPartyStatus && (
        <WndDwarfKingPartyStatus
          text={YOG_TEXT}
          status={yogPartyStatus}
          onStartWithout={() => {
            send({ type: 'YOG_START_DECISION', action: 'start_without' });
            setYogPartyStatus(null);
          }}
          onWait={() => {
            send({ type: 'YOG_START_DECISION', action: 'wait' });
            setYogPartyStatus(null);
          }}
        />
      )}

      {ghostGearData && ghostEquipSlot && (
        <WndBag
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          selectMode
          onInspectItem={setInspectItem}
          itemFilter={(item) => item.type === ghostEquipSlot}
          title={t(ghostEquipSlot === 'weapon' ? 'ghostGear.selectWeapon' : 'ghostGear.selectArmor')}
          onSelectItem={(item) => {
            send({
              type: 'EQUIP_GHOST_ITEM',
              rose_id: ghostGearData.rose_id,
              slot: ghostEquipSlot,
              item_id: item.id,
            });
            setGhostEquipSlot(null);
            setGhostGearData(null);
          }}
          onClose={() => setGhostEquipSlot(null)}
        />
      )}

      {showQuickBag && (
        <WndQuickBag
          belongings={belongings}
          onUse={(itemId, action) => executeItemAction(itemId, action)}
          onClose={() => setShowQuickBag(false)}
        />
      )}


      {quickslotPicker !== null && (
        <WndBag
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          selectMode
          onInspectItem={setInspectItem}
          title={t('modal.quickslot')}
          onSelectItem={(item) => {
            send({ type: 'SET_QUICKSLOT', index: quickslotPicker, item_id: item.id });
            setQuickslotPicker(null);
          }}
          onClose={() => setQuickslotPicker(null)}
          extraFooter={toolbarItems[quickslotPicker] ? (
            <button
              className="wnd-bag-clear-btn spd-btn"
              onClick={() => {
                AudioManager.play('CLICK');
                send({ type: 'SET_QUICKSLOT', index: quickslotPicker });
                setQuickslotPicker(null);
              }}
            >
              {t('ui.clearQuickslot')}
            </button>
          ) : null}
        />
      )}

      {scrollPickerData && (
        <WndBag
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          selectMode
          onInspectItem={setInspectItem}
          itemFilter={(item) => scrollPickerData.candidates.includes(item.id)}
          title={t(SCROLL_PICKER_KEYS[scrollPickerData.scroll_kind] ?? 'ui.chooseItem')}
          onSelectItem={(item) => {
            sendSelectScrollTarget(scrollPickerData.scroll_id, item.id);
            setScrollPickerData(null);
          }}
          onClose={() => setScrollPickerData(null)}
        />
      )}

      {imbueWandData && (
        <WndBag
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          selectMode
          onInspectItem={setInspectItem}
          itemFilter={(item) => imbueWandData.candidates.includes(item.id)}
          title={t('ui.chooseWandToImbue')}
          onSelectItem={(item) => {
            send({ type: 'CHOOSE_IMBUE_WAND', staff_id: imbueWandData.staff_id, wand_id: item.id });
            setImbueWandData(null);
          }}
          onClose={() => setImbueWandData(null)}
        />
      )}

      {sealAffixData && (
        <WndBag
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          selectMode
          onInspectItem={setInspectItem}
          itemFilter={(item) => sealAffixData.candidates.includes(item.id)}
          title={t('ui.chooseArmorForSeal')}
          onSelectItem={(item) => {
            send({ type: 'CHOOSE_SEAL_ARMOR', seal_id: sealAffixData.seal_id, armor_id: item.id });
            setSealAffixData(null);
          }}
          onClose={() => setSealAffixData(null)}
        />
      )}

      {equipSlotPrompt && (
        <WndOptions
          title={equipSlotPrompt.itemName}
          message={t('ui.equipSlotMsg')}
          options={[
            t('ui.equipSlotPrimary', { name: equipSlotPrompt.primaryName || t('ui.equipSlotEmpty') }),
            t('ui.equipSlotSecondary', { name: equipSlotPrompt.secondaryName || t('ui.equipSlotEmpty') }),
          ]}
          onSelect={(index) => send({ type: 'EQUIP_ITEM', item_id: equipSlotPrompt.itemId, slot: index === 0 ? 'primary' : 'secondary' })}
          onClose={() => setEquipSlotPrompt(null)}
        />
      )}

      {sealPromptData && (
        <WndOptions
          title={sealPromptData.prompt === 'glyph' ? t('ui.sealGlyphTitle') : t('ui.sealTransferTitle')}
          message={sealPromptData.prompt === 'glyph'
            ? t('ui.sealGlyphDesc', { armor: glyphName(sealPromptData.armor_glyph), seal: glyphName(sealPromptData.seal_glyph) })
            : t('ui.sealTransferDesc')}
          options={sealPromptData.prompt === 'glyph'
            ? [glyphName(sealPromptData.armor_glyph), glyphName(sealPromptData.seal_glyph)]
            : [t('ui.yes'), t('ui.no')]}
          onSelect={(index) => send({ type: 'ANSWER_SEAL_PROMPT', index })}
          onClose={() => setSealPromptData(null)}
        />
      )}

      {stonePickerData && (
        <WndBag
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          selectMode
          onInspectItem={setInspectItem}
          itemFilter={(item) => stonePickerData.candidates.includes(item.id)}
          title={t('ui.chooseItem')}
          onSelectItem={(item) => {
            if (stonePickerData.stone_kind === 'dart') {
              send({ type: 'SELECT_DART_SEED', dart_id: stonePickerData.stone_id, seed_id: item.id });
            } else {
              sendStoneTarget(stonePickerData.stone_id, item.id);
            }
            setStonePickerData(null);
          }}
          onClose={() => setStonePickerData(null)}
        />
      )}

      {dartOptionsData && (
        <DartOptionsWindow
          data={dartOptionsData}
          send={send}
          onClose={() => setDartOptionsData(null)}
        />
      )}

      {intuitionData && (
        <WndStoneIntuition
          belongings={belongings}
          candidates={intuitionData.candidates}
          gold={gold}
          energy={energy}
          strength={strength}
          onPickItem={(itemId) => {
            send({ type: 'STONE_INTUITION_CHOOSE_ITEM', stone_id: intuitionData.stone_id, item_id: itemId });
            setIntuitionData(null);
          }}
          onClose={() => setIntuitionData(null)}
        />
      )}

      {intuitionGuessData && (
        <WndStoneIntuition
          belongings={belongings}
          pickMode="guess"
          possibleKinds={intuitionGuessData.possible_kinds}
          gold={gold}
          energy={energy}
          strength={strength}
          onGuess={(guessedKind) => {
            send({
              type: 'STONE_INTUITION_GUESS',
              stone_id: intuitionGuessData.stone_id,
              item_id: intuitionGuessData.item_id,
              guessed_kind: guessedKind,
            });
            setIntuitionGuessData(null);
          }}
          onClose={() => setIntuitionGuessData(null)}
        />
      )}

      {augmentSelectData && augmentSelectData.candidates && (
        <WndStoneAugment
          belongings={belongings}
          candidates={augmentSelectData.candidates}
          gold={gold}
          energy={energy}
          strength={strength}
          onChoose={(itemId, augmentType) => {
            send({ type: 'STONE_AUGMENT_CHOOSE', stone_id: augmentSelectData.stone_id, item_id: itemId, augment_type: augmentType });
            setAugmentSelectData(null);
          }}
          onClose={() => setAugmentSelectData(null)}
        />
      )}

      {enchantChoiceData && (
        <WndChooseEnchant
          options={enchantChoiceData.options}
          isWeapon={enchantChoiceData.is_weapon}
          onChoose={(choiceIndex) => {
            send({ type: 'CHOOSE_ENCHANT', target_id: enchantChoiceData.target_id, choice_index: choiceIndex });
            setEnchantChoiceData(null);
          }}
          onClose={() => setEnchantChoiceData(null)}
        />
      )}

      {trinityData && (
        <WndTrinity
          data={trinityData}
          onUseForm={(form, info) => {
            if (info.targeted) setTargetingMode?.({ ability: 'trinity', option: form });
            else send({ type: 'USE_ARMOR_ABILITY', ability: 'trinity', option: form });
          }}
          onSelectEffect={(spell, effect) => send({ type: 'CAST_CLERIC_SPELL', spell, item_id: effect })}
          onClose={() => setTrinityData(null)}
        />
      )}

      {alchemyOpen && (
        <AlchemyOverlay
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          depth={depth}
          itemsById={itemsById}
          preview={alchemyPreview}
          brewed={alchemyBrewed}
          send={send}
          onClose={() => {
            setAlchemyOpen(false);
            setAlchemyPreview(null);
            setAlchemyBrewed(null);
          }}
        />
      )}

      {trinketChoice && (
        <WndTrinketChoice
          kinds={trinketChoice.kinds}
          onChoose={(kind) => {
            send({ type: 'ALCHEMY_TRINKET_CHOOSE', catalyst_id: trinketChoice.catalyst_id, kind });
            setTrinketChoice(null);
          }}
          onClose={() => setTrinketChoice(null)}
        />
      )}

      {toolkitEnergize && (
        <WndOverlay
          id="wnd-toolkit-energize"
          level={WindowLevel.DIALOG}
          onClose={() => setToolkitEnergize(null)}
          className="choice-modal-backdrop"
        >
          <div className="choice-modal spd-window" onClick={e => e.stopPropagation()}>
            <h3>{t('alchemy.toolkitEnergize')}</h3>
            <button className="spd-btn" onClick={() => {
              send({ type: 'TOOLKIT_ENERGIZE', toolkit_id: toolkitEnergize.toolkit_id, levels: 1 });
              setToolkitEnergize(null);
            }}>
              {t('alchemy.toolkitEnergizeOne')}
            </button>
            {toolkitEnergize.max_levels > 1 && (
              <button className="spd-btn" onClick={() => {
                send({ type: 'TOOLKIT_ENERGIZE', toolkit_id: toolkitEnergize.toolkit_id, levels: toolkitEnergize.max_levels });
                setToolkitEnergize(null);
              }}>
                {t('alchemy.toolkitEnergizeAll', { cost: 6 * toolkitEnergize.max_levels, levels: toolkitEnergize.max_levels })}
              </button>
            )}
            <button className="spd-btn spd-btn--grey" onClick={() => setToolkitEnergize(null)}>{t('alchemy.cancel')}</button>
          </div>
        </WndOverlay>
      )}

      {inspectItem && (
        <WndOverlay
          id="wnd-inspect-item"
          level={WindowLevel.SECONDARY}
          onClose={() => setInspectItem(null)}
        >
          <div className="wnd-item spd-window" onClick={(e) => e.stopPropagation()}>
            <WndInfoItem item={itemsById[inspectItem.id] || inspectItem} belongings={belongings} />
          </div>
        </WndOverlay>
      )}

      {clericCastBarOpen && (
        <WndClericCastBar
          anchor={clericCastBarAnchor}
          onCastSpell={onCastSpell}
          onClose={() => setClericCastBarOpen(false)}
          myStats={myStats}
          belongings={belongings}
          setTargetingMode={setTargetingMode}
          onSetQuickSpell={onSetQuickSpell}
        />
      )}

      {journalOpen && (
        <WndJournal depth={depth} guidePages={guidePages} onClose={() => setJournalOpen(false)} />
      )}
    </>
  );
}

export default memo(GameModals);
