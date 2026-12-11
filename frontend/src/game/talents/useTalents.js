import useTalentData from './useTalentData';
import useTalentUI from './useTalentUI';

export default function useTalents({ gameState, myStats, send }) {
  const data = useTalentData({ gameState, myStats });
  const ui = useTalentUI();

  const sendUpgradeTalent = (talent) => send({ type: 'UPGRADE_TALENT', talent });
  const sendMetamorphChoose = (talent) => send({ type: 'METAMORPH_CHOOSE', talent });
  const sendMetamorphReplace = (oldTalent, newTalent) =>
    send({ type: 'METAMORPH_REPLACE', old_talent: oldTalent, new_talent: newTalent });
  const sendMetamorphCancel = () => send({ type: 'METAMORPH_CANCEL' });
  const sendDivineInspirationTier = (tier) => send({ type: 'CHOOSE_DIVINE_INSPIRATION_TIER', tier });
  const sendDivineInspirationCancel = () => send({ type: 'CANCEL_DIVINE_INSPIRATION' });

  const handleChooseSubclass = (subclass) => {
    send({ type: 'CHOOSE_SUBCLASS', subclass });
    ui.setShowHeroWindow(false);
  };

  const handleChooseArmorAbility = (ability) => {
    send({ type: 'CHOOSE_ARMOR_ABILITY', ability });
    ui.setShowHeroWindow(false);
  };

  const onLevelUp = (levelUpPayload) => {
    ui.setLevelUpData(levelUpPayload);
    ui.setShowLevelUpBanner(true);
  };

  const onSubclassChoiceAvailable = (choicePayload) => {
    ui.setSubclassOptions(choicePayload.options);
    ui.setShowSubclassChoice(true);
  };

  const onArmorAbilityChoiceAvailable = (choicePayload) => {
    ui.setArmorAbilityOptions(choicePayload.options);
    ui.setShowArmorAbilityChoice(true);
  };

  const onMetamorphOpen = ({ by_id, choices }) => {
    ui.setMetamorph({ byId: by_id, choices, replacing: null, tier: 0, options: [] });
  };

  const onMetamorphOptions = ({ old_talent, tier, options }) => {
    ui.setMetamorph((prev) => ({
      byId: prev?.byId ?? false, choices: prev?.choices ?? [], replacing: old_talent, tier, options,
    }));
  };

  const onDivineInspiration = ({ by_id, enabled }) => {
    ui.setDivineInspiration({ byId: by_id, enabled });
  };

  return {
    ...data,
    ...ui,
    sendUpgradeTalent,
    sendMetamorphChoose,
    sendMetamorphReplace,
    sendMetamorphCancel,
    sendDivineInspirationTier,
    sendDivineInspirationCancel,
    handleChooseSubclass,
    handleChooseArmorAbility,
    onLevelUp,
    onSubclassChoiceAvailable,
    onArmorAbilityChoiceAvailable,
    onMetamorphOpen,
    onMetamorphOptions,
    onDivineInspiration,
  };
}
