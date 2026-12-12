import SubclassChoice from './SubclassChoice';
import ArmorAbilityChoice from './ArmorAbilityChoice';
import LevelUpBanner from './LevelUpBanner';
import WndHero from './WndHero';
import AdminItemBrowser from './AdminItemBrowser';
import WndMetamorph from './WndMetamorph';
import WndDivineInspiration from './WndDivineInspiration';

export default function TalentLayer({
  talent, myStats, gameState, depth, gold,
  showItemBrowser, setShowItemBrowser, itemCatalog,
  effects,
  send,
}) {
  const {
    showHeroWindow, openHero, closeHero,
    heroTab, setHeroTab,
    talentDefs,
    talentDefsLoading,
    talentDefsError,
    talentPoints,
    showSubclassChoice, setShowSubclassChoice,
    subclassOptions,
    showArmorAbilityChoice, setShowArmorAbilityChoice,
    armorAbilityOptions,
    showLevelUpBanner, setShowLevelUpBanner,
    levelUpData,
    metamorph, setMetamorph,
    divineInspiration, setDivineInspiration,
    sendUpgradeTalent,
    sendMetamorphChoose,
    sendMetamorphReplace,
    sendMetamorphCancel,
    sendDivineInspirationTier,
    sendDivineInspirationCancel,
    handleChooseSubclass,
    handleChooseArmorAbility,
  } = talent;

  const talentPaneProps = {
    talentDefs,
    talentTree: myStats.talentTree || [],
    talentLevels: myStats.talentLevels || {},
    talentPoints,
    metamorphedTalents: myStats.metamorphedTalents || {},
    level: myStats.level || 1,
    subclass: myStats.subclass || null,
    armorAbility: myStats.armorAbility || null,
    effects,
    isAdmin: myStats.isAdmin,
    onAdminLevelUp: () => send({ type: 'ADMIN_LEVEL_UP' }),
    onUpgradeTalent: sendUpgradeTalent,
    loading: talentDefsLoading,
    error: talentDefsError,
  };

  return (
    <>
      {showSubclassChoice && (
        <SubclassChoice
          options={subclassOptions}
          onChoose={(sc) => {
            handleChooseSubclass(sc);
            setShowSubclassChoice(false);
          }}
          onSkip={() => setShowSubclassChoice(false)}
        />
      )}

      {showArmorAbilityChoice && (
        <ArmorAbilityChoice
          options={armorAbilityOptions}
          classType={myStats.classType}
          onChoose={(tid) => {
            handleChooseArmorAbility(tid);
            setShowArmorAbilityChoice(false);
          }}
          onSkip={() => setShowArmorAbilityChoice(false)}
        />
      )}

      {showLevelUpBanner && levelUpData && gameState === 'PLAYING' && (
        <LevelUpBanner
          level={levelUpData.level}
          tierUnlocked={levelUpData.tier_unlocked}
          talentPoints={talentPoints}
          canChooseSubclass={levelUpData.can_choose_subclass}
          canChooseArmorAbility={levelUpData.can_choose_armor_ability}
          onOpenTalents={() => openHero(1)}
          onDismiss={() => setShowLevelUpBanner(false)}
        />
      )}

      {showHeroWindow && (
        <WndHero
          myStats={myStats}
          depth={depth}
          gold={gold}
          heroTab={heroTab}
          onTabChange={setHeroTab}
          onClose={closeHero}
          talentPaneProps={talentPaneProps}
        />
      )}

      {showItemBrowser && myStats.isAdmin && (
        <AdminItemBrowser
          catalog={itemCatalog}
          onClose={() => setShowItemBrowser(false)}
          onGiveItem={(msg) => send({ type: 'ADMIN_GIVE_ITEM', ...msg })}
        />
      )}

      {metamorph && (
        <WndMetamorph
          state={metamorph}
          talentDefs={talentDefs}
          talentLevels={myStats.talentLevels || {}}
          armorAbility={myStats.armorAbility || null}
          onChoose={sendMetamorphChoose}
          onReplace={(oldTalent, newTalent) => {
            sendMetamorphReplace(oldTalent, newTalent);
            setMetamorph(null);
          }}
          onCancel={() => {
            sendMetamorphCancel();
            setMetamorph(null);
          }}
        />
      )}

      {divineInspiration && (
        <WndDivineInspiration
          data={divineInspiration}
          onChoose={(tier) => {
            sendDivineInspirationTier(tier);
            setDivineInspiration(null);
          }}
          onCancel={() => {
            sendDivineInspirationCancel();
            setDivineInspiration(null);
          }}
        />
      )}
    </>
  );
}
