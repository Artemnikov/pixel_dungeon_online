import { memo } from 'react';
import Toolbar from './Toolbar';
import InventoryPane from './InventoryPane';
import WndBag from './WndBag';
import AbilityButton from './AbilityButton';
import BerserkButton from './BerserkButton';
import MomentumButton from './MomentumButton';
import SnipersMarkButton from './SnipersMarkButton';
import PrepStrikeButton from './PrepStrikeButton';
import ComboDisplay from './ComboDisplay';
import DuelistFinisherButton from './DuelistFinisherButton';

function GameHud({
  interfaceSize, isDesktop, canvasWidth,
  toolbarItems, equippedItems, targetingMode,
  swappedQuickslots, showInventory,
  belongings, gold, energy, strength, myStats,
  assetImages,
  onSearch, onInventory, onQuickBag, onSwap,
  onSlotClick, onSlotDoubleClick, onSlotLongPress, onSlotContextMenu,
  onUseAbility, onTriggerBerserk, onTriggerMomentum, onTriggerSnipersMark, onPrepStrike, onUseComboMove,
  onDuelistFinisher,
  onOpenItem, onContextMenu, onDefaultAction,
  onCloseInventory,
  onLayout,
}) {
  return (
    <div className="hud-bottom">
      <Toolbar
        mode={interfaceSize > 0 ? 'group' : 'split'}
        interfaceSize={interfaceSize}
        flipToolbar={false}
        quickSwapper={!isDesktop}
        canvasWidth={canvasWidth}
        items={toolbarItems}
        equippedItems={equippedItems}
        targetingMode={targetingMode}
        swappedQuickslots={swappedQuickslots}
        assetImages={assetImages}
        myStats={myStats}
        onSearch={onSearch}
        onInventory={onInventory}
        onQuickBag={onQuickBag}
        onSlotClick={onSlotClick}
        onSlotDoubleClick={onSlotDoubleClick}
        onSlotLongPress={onSlotLongPress}
        onSlotContextMenu={onSlotContextMenu}
        onSwap={onSwap}
        onLayout={onLayout}
      />
      <AbilityButton
        armorAbility={myStats.armorAbility || null}
        armorCharge={myStats.armorCharge || 0}
        armorCost={myStats.armorAbilityCost}
        onUseAbility={onUseAbility}
      />
      <BerserkButton
        berserkPower={myStats.berserkPower || 0}
        onTriggerBerserk={onTriggerBerserk}
      />
      <PrepStrikeButton
        subclass={myStats.subclass}
        invisible={myStats.invisible || 0}
        prepTurns={myStats.prepTurns || 0}
        onPrepStrike={onPrepStrike}
      />
      <MomentumButton
        subclass={myStats.subclass}
        momentumStacks={myStats.momentumStacks || 0}
        onTriggerMomentum={onTriggerMomentum}
      />
      <SnipersMarkButton
        action={myStats.snipersMarkAction}
        onTriggerSnipersMark={onTriggerSnipersMark}
      />
      <ComboDisplay
        subclass={myStats.subclass}
        comboCount={myStats.comboCount || 0}
        onUseComboMove={onUseComboMove}
      />
      <DuelistFinisherButton
        classType={myStats.classType}
        weaponCharge={myStats.weaponCharge || 0}
        maxWeaponCharges={myStats.maxWeaponCharges}
        finisherReady={!!myStats.finisherReady}
        equippedWeapon={belongings?.weapon || equippedItems?.weapon}
        effects={myStats.effects}
        subclass={myStats.subclass}
        onDuelistFinisher={onDuelistFinisher}
      />
      {showInventory && (isDesktop ? (
        <InventoryPane
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          myStats={myStats}
          onOpenItem={onOpenItem}
          onContextMenu={onContextMenu}
          onDefaultAction={onDefaultAction}
        />
      ) : (
        <WndBag
          belongings={belongings}
          gold={gold}
          energy={energy}
          strength={strength}
          myStats={myStats}
          onOpenItem={onOpenItem}
          onContextMenu={onContextMenu}
          onDefaultAction={onDefaultAction}
          onClose={onCloseInventory}
        />
      ))}
    </div>
  );
}

export default memo(GameHud);
