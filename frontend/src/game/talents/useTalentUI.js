import { useState, useCallback } from 'react';

export default function useTalentUI() {
  const [showHeroWindow, setShowHeroWindow] = useState(false);
  const [heroTab, setHeroTab] = useState(0);
  const [showSubclassChoice, setShowSubclassChoice] = useState(false);
  const [subclassOptions, setSubclassOptions] = useState([]);
  const [showArmorAbilityChoice, setShowArmorAbilityChoice] = useState(false);
  const [armorAbilityOptions, setArmorAbilityOptions] = useState([]);
  const [showLevelUpBanner, setShowLevelUpBanner] = useState(false);
  const [levelUpData, setLevelUpData] = useState({});
  const [metamorph, setMetamorph] = useState(null);
  const [divineInspiration, setDivineInspiration] = useState(null);

  const openHero = useCallback((tab) => {
    setHeroTab(tab);
    setShowHeroWindow(true);
  }, []);

  const closeHero = useCallback(() => {
    setShowHeroWindow(false);
  }, []);

  return {
    showHeroWindow,
    setShowHeroWindow,
    heroTab,
    setHeroTab,
    showSubclassChoice,
    setShowSubclassChoice,
    subclassOptions,
    setSubclassOptions,
    showArmorAbilityChoice,
    setShowArmorAbilityChoice,
    armorAbilityOptions,
    setArmorAbilityOptions,
    showLevelUpBanner,
    setShowLevelUpBanner,
    levelUpData,
    setLevelUpData,
    metamorph,
    setMetamorph,
    divineInspiration,
    setDivineInspiration,
    openHero,
    closeHero,
  };
}
