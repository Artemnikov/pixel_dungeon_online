import { useState, useRef, useEffect } from 'react';
import { getApiBaseUrl } from '../config/urls';

export default function useModalState() {
  const [showInventory, setShowInventory] = useState(false);
  const [useItemTarget, setUseItemTarget] = useState(null);
  const [ctxMenu, setCtxMenu] = useState(null);
  const [shopWindow, setShopWindow] = useState(null);
  const [impWindow, setImpWindow] = useState(null);
  const [ratKingWindow, setRatKingWindow] = useState(null);
  const [ghostWindow, setGhostWindow] = useState(null);
  const [wandmakerWindow, setWandmakerWindow] = useState(null);
  const [blacksmithWindow, setBlacksmithWindow] = useState(null);
  const [blacksmithPrompt, setBlacksmithPrompt] = useState(null);
  const blacksmithRevRef = useRef(0);
  const [scrollPickerData, setScrollPickerData] = useState(null);
  const [stonePickerData, setStonePickerData] = useState(null);
  const [dartOptionsData, setDartOptionsData] = useState(null);
  const [intuitionData, setIntuitionData] = useState(null);
  const [intuitionGuessData, setIntuitionGuessData] = useState(null);
  const [augmentSelectData, setAugmentSelectData] = useState(null);
  const [enchantChoiceData, setEnchantChoiceData] = useState(null);
  const [trinityData, setTrinityData] = useState(null);
  const [imbueWandData, setImbueWandData] = useState(null);
  const [sealAffixData, setSealAffixData] = useState(null);
  const [sealPromptData, setSealPromptData] = useState(null);
  const [equipSlotPrompt, setEquipSlotPrompt] = useState(null);
  const [showItemBrowser, setShowItemBrowser] = useState(false);
  const [itemCatalog, setItemCatalog] = useState([]);
  const [showQuickBag, setShowQuickBag] = useState(false);
  const [swappedQuickslots, setSwappedQuickslots] = useState(false);
  const [quickslotPicker, setQuickslotPicker] = useState(null);
  const [gameMenuOpen, setGameMenuOpen] = useState(false);
  const gameMenuOpenRef = useRef(false);
  const showItemBrowserRef = useRef(false);

  useEffect(() => { gameMenuOpenRef.current = gameMenuOpen; }, [gameMenuOpen]);
  useEffect(() => { showItemBrowserRef.current = showItemBrowser; }, [showItemBrowser]);

  useEffect(() => {
    if (!showItemBrowser || itemCatalog.length > 0) return;
    fetch(`${getApiBaseUrl()}/api/items/catalog`)
      .then(r => r.json())
      .then(setItemCatalog)
      .catch(() => {});
  }, [showItemBrowser, itemCatalog.length]);

  const handleQuickBag = () => setShowQuickBag(true);
  const handleSwap = () => setSwappedQuickslots(v => !v);
  const openQuickslotPicker = (idx) => setQuickslotPicker(idx);

  // Socket callbacks for useGameSocket
  const onShopOpen = ({ npc, stock, gold: shopGold }) => setShopWindow({ npc, stock, gold: shopGold });
  const onImpDialogue = ({ npc, text, can_claim, tokens }) => setImpWindow({ npc, text, canClaim: can_claim, tokens });
  const onRatKingDialogue = ({ npc }) => setRatKingWindow({ npc });
  const [ghostGearData, setGhostGearData] = useState(null);
  const onGhostDialogue = ({ npc, text, can_claim, weapon, armor }) =>
    setGhostWindow({ npc, text, canClaim: can_claim, weapon, armor });
  const onWandmakerDialogue = ({ npc, text, can_claim, wand1, wand2 }) =>
    setWandmakerWindow({ npc, text, canClaim: can_claim, wand1, wand2 });
  const onBlacksmithDialogue = (data) => {
    blacksmithRevRef.current += 1;
    setBlacksmithWindow({ ...data, _rev: blacksmithRevRef.current });
  };
  const onBlacksmithMinePrompt = (data) =>
    setBlacksmithPrompt({ mode: 'enter', ...data });
  const onBlacksmithExitPrompt = (data) =>
    setBlacksmithPrompt({ mode: 'exit', ...data });
  const onImbueWand = (data) => setImbueWandData(data);
  const onSealAffixChoice = (data) => setSealAffixData(data);
  const onSealPrompt = (data) => setSealPromptData(data);
  const onScrollSelectTarget = (data) => setScrollPickerData(data);
  const onStoneSelectTarget = (data) => setStonePickerData(data);
  const onDartOptions = (data) => setDartOptionsData(data);
  const onStoneIntuitionPickItem = (data) => setIntuitionData(data);
  const onStoneIntuitionGuessKind = (data) => setIntuitionGuessData(data);
  const onStoneAugmentSelect = (data) => setAugmentSelectData(data);
  const onStoneAugmentPickItem = (data) => setAugmentSelectData(data);
  const onEnchantChoiceAvailable = (data) => setEnchantChoiceData(data);
  const onTrinityUse = (data) => setTrinityData({ mode: 'use', forms: data.forms });
  const onTrinitySelect = (data) => setTrinityData({ mode: 'select', spell: data.spell, options: data.options });
  const onGhostGearOpen = (data) => setGhostGearData(data);
  const [chasmPrompt, setChasmPrompt] = useState(null);
  const chasmSuppressUntilRef = useRef(0);
  const onChasmPrompt = (data) => {
    if (Date.now() < chasmSuppressUntilRef.current) return;
    setChasmPrompt(data);
  };
  // Dismissing (Escape / No / walking away) suppresses re-opening for a
  // couple seconds, so bumping the chasm edge again right after doesn't
  // immediately reopen the prompt.
  const dismissChasmPrompt = () => {
    chasmSuppressUntilRef.current = Date.now() + 2000;
    setChasmPrompt(null);
  };

  const [amuletScene, setAmuletScene] = useState(null);
  const onAmuletScene = (data) => setAmuletScene(data);
  const [ascendPrompt, setAscendPrompt] = useState(false);
  const onAscendPrompt = () => setAscendPrompt(true);

  const [tenguPrompt, setTenguPrompt] = useState(null);
  const [tenguPartyStatus, setTenguPartyStatus] = useState(null);
  const onTenguJoinPrompt = (data) => setTenguPrompt(data);
  const onTenguPartyStatus = (data) => setTenguPartyStatus(data);
  const onTenguPromptClose = () => {
    setTenguPrompt(null);
    setTenguPartyStatus(null);
  };

  const [dwarfKingPrompt, setDwarfKingPrompt] = useState(null);
  const [dwarfKingPartyStatus, setDwarfKingPartyStatus] = useState(null);
  const onDwarfKingJoinPrompt = (data) => setDwarfKingPrompt(data);
  const onDwarfKingPartyStatus = (data) => setDwarfKingPartyStatus(data);
  const onDwarfKingPromptClose = () => {
    setDwarfKingPrompt(null);
    setDwarfKingPartyStatus(null);
  };

  const [yogPrompt, setYogPrompt] = useState(null);
  const [yogPartyStatus, setYogPartyStatus] = useState(null);
  const onYogJoinPrompt = (data) => setYogPrompt(data);
  const onYogPartyStatus = (data) => setYogPartyStatus(data);
  const onYogPromptClose = () => {
    setYogPrompt(null);
    setYogPartyStatus(null);
  };

  const [alchemyOpen, setAlchemyOpen] = useState(false);
  const [alchemyPreview, setAlchemyPreview] = useState(null);
  const [alchemyBrewed, setAlchemyBrewed] = useState(null);
  const [trinketChoice, setTrinketChoice] = useState(null);
  const [toolkitEnergize, setToolkitEnergize] = useState(null);
  const [clericCastBarOpen, setClericCastBarOpen] = useState(false);
  const [clericCastBarAnchor, setClericCastBarAnchor] = useState(null);

  const onAlchemyPreviewResult = (data) => setAlchemyPreview(data);
  const onAlchemyBrewed = (data) => setAlchemyBrewed(data);
  const onTrinketChoice = (data) => setTrinketChoice(data);
  const onToolkitEnergizePrompt = (data) => setToolkitEnergize(data);
  const onOpenAlchemy = () => setAlchemyOpen(true);
  const openClericCastBar = (anchor = null) => {
    if (clericCastBarOpen && anchor && clericCastBarAnchor &&
        anchor.x === clericCastBarAnchor.x &&
        anchor.y === clericCastBarAnchor.y) {
      setClericCastBarOpen(false);
      return;
    }
    setClericCastBarAnchor(anchor);
    setClericCastBarOpen(true);
  };

  return {
    showInventory, setShowInventory,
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
    showItemBrowser, setShowItemBrowser,
    itemCatalog,
    showQuickBag, setShowQuickBag,
    swappedQuickslots, setSwappedQuickslots,
    quickslotPicker, setQuickslotPicker,
    gameMenuOpen, setGameMenuOpen,
    gameMenuOpenRef,
    showItemBrowserRef,
    handleQuickBag,
    handleSwap,
    openQuickslotPicker,
    onShopOpen,
    onImpDialogue,
    onRatKingDialogue,
    onGhostDialogue,
    onWandmakerDialogue,
    onBlacksmithDialogue,
    onBlacksmithMinePrompt,
    onBlacksmithExitPrompt,
    onImbueWand,
    onSealAffixChoice,
    onSealPrompt,
    onScrollSelectTarget,
    onStoneSelectTarget,
    onDartOptions,
    onStoneIntuitionPickItem,
    onStoneIntuitionGuessKind,
    onStoneAugmentSelect,
    onStoneAugmentPickItem,
    onEnchantChoiceAvailable,
    onTrinityUse,
    onTrinitySelect,
    onGhostGearOpen,
    chasmPrompt, setChasmPrompt,
    onChasmPrompt,
    dismissChasmPrompt,
    amuletScene, setAmuletScene,
    onAmuletScene,
    ascendPrompt, setAscendPrompt,
    onAscendPrompt,
    tenguPrompt, setTenguPrompt,
    tenguPartyStatus, setTenguPartyStatus,
    onTenguJoinPrompt,
    onTenguPartyStatus,
    onTenguPromptClose,
    dwarfKingPrompt, setDwarfKingPrompt,
    dwarfKingPartyStatus, setDwarfKingPartyStatus,
    onDwarfKingJoinPrompt,
    onDwarfKingPartyStatus,
    onDwarfKingPromptClose,
    yogPrompt, setYogPrompt,
    yogPartyStatus, setYogPartyStatus,
    onYogJoinPrompt,
    onYogPartyStatus,
    onYogPromptClose,
    alchemyOpen, setAlchemyOpen,
    alchemyPreview, setAlchemyPreview,
    alchemyBrewed, setAlchemyBrewed,
    trinketChoice, setTrinketChoice,
    toolkitEnergize, setToolkitEnergize,
    clericCastBarOpen, setClericCastBarOpen,
    clericCastBarAnchor, setClericCastBarAnchor,
    openClericCastBar,
    onAlchemyPreviewResult,
    onAlchemyBrewed,
    onTrinketChoice,
    onToolkitEnergizePrompt,
    onOpenAlchemy,
  };
}
