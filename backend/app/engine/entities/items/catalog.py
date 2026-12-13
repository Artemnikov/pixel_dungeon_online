# Copyright (C) 2026 ArtemNikov
#
"""Admin item catalog: one representative instance of every `AnyItem` kind.

Backs the admin "give item" debug tool (`GET /api/items/catalog` and the
`ADMIN_GIVE_ITEM` message). Not used by normal gameplay systems.
"""

from typing import Callable, List, Optional, TypedDict

from app.engine.entities.base import ItemBase
from app.engine.entities.rings import RingOfAccuracy, RingOfEvasion, RingOfHaste, RingOfFuror, RingOfMight, RingOfTenacity, RingOfEnergy, RingOfArcana, RingOfSharpshooting
from app.engine.entities.items.union import Bag, MagicalHolster, PotionBandolier, ScrollHolder, VelvetPouch
from app.engine.entities.items.broken_seal import BrokenSeal
from app.engine.entities.items.artifacts import CloakOfShadows, DriedRose, Petal, SkeletonKey
from app.engine.entities.items.consumables import Amulet, Ankh, Berry, Blandfruit, Boomerang, ChargrilledMeat, CorpseDust, DarkGold, Dewdrop, DwarfToken, EnergyCrystal, Food, FrozenCarpaccio, GooBlob, Gold, Key, KingsCrown, LostBackpack, MeatPie, MysteryMeat, Pasty, PhantomMeat, Ration, Seed, SmallRation, Stone, StewedMeat, SupplyRation, Throwable, TenguMask, Waterskin, ArcaneStylus, MagicalInfusion
from app.engine.entities.wands.wandmaker_quest_items import CeremonialCandle, Embers, RotberrySeed
from app.engine.entities.items.equip import Armor, ClothArmor, LeatherArmor, MailArmor, ScaleArmor, PlateArmor, Artifact, Bow, SpiritBow, Dagger, MeleeWeapon, Ring, Shuriken, ThrowingKnife, Staff, WornShortsword
from app.engine.entities.items.potions import ElixirOfAquaticRejuvenation, FuryPotion, HealthPotion, Potion, PotionOfDivineInspiration, PotionOfExperience, PotionOfFrost, PotionOfHaste, PotionOfInvisibility, PotionOfLevitation, PotionOfLiquidFlame, PotionOfMindVision, PotionOfParalyticGas, PotionOfPurity, PotionOfStrength, PotionOfToxicGas, RevivingPotion
from app.engine.entities.items.scrolls import Scroll, ScrollOfIdentify, ScrollOfLullaby, ScrollOfMagicMapping, ScrollOfMetamorphosis, ScrollOfMirrorImage, ScrollOfRage, ScrollOfRecharging, ScrollOfRemoveCurse, ScrollOfRetribution, ScrollOfTeleportation, ScrollOfTerror, ScrollOfTransmutation, ScrollOfUpgrade, ScrollOfEnchantment, ExoticScrollOfEnchantment
from app.engine.entities.wands import Wand, WandOfMagicMissile, WandOfFireblast, WandOfFrost, WandOfLightning, WandOfDisintegration, WandOfPrismaticLight, WandOfBlastWave, WandOfTransfusion, WandOfCorrosion, WandOfCorruption, WandOfRegrowth, WandOfWarding, WandOfLivingEarth
from app.engine.entities.items.darts import (
    AdrenalineDart, BlindingDart, ChillingDart, CleansingDart, Dart, DisplacingDart, HealingDart, HolyDart,
    IncendiaryDart, ParalyticDart, PoisonDart, RotDart, ShockingDart, TIPPED_DARTS,
)
from app.engine.entities.weapons.weapon_defs import WEP_TIER_ORDER
from app.engine.entities.items.equip import make_named_melee_weapon
from app.engine.entities.rings.ring_mechanics import RingOfForce, RingOfElements, RingOfWealth  # noqa: E402
from app.engine.entities.runestones import (  # noqa: E402
    StoneOfBlast, StoneOfBlink, StoneOfDeepSleep, StoneOfClairvoyance,
    StoneOfAggression, StoneOfFlock, StoneOfShock, StoneOfFear,
    StoneOfDetectMagic, StoneOfIntuition, StoneOfEnchantment, StoneOfAugmentation,
)
from app.engine.entities.items.bombs import (  # noqa: E402
    Bomb, Firebomb, FrostBomb, SmokeBomb, FlashBangBomb, HolyBomb,
    RegrowthBomb, WoollyBomb, Noisemaker, ArcaneBomb, ShrapnelBomb, MetalShard,
)
from app.engine.entities.trinkets import (  # noqa: E402
    CrackedSpyglass, ChaoticCenser, DimensionalSundial, ExoticCrystals,
    EyeOfNewt, FerretTuft, MimicTooth, MossyClump, ParchmentScrap,
    PetrifiedSeed, RatSkull, SaltCube, ShardOfOblivion, ThirteenLeafClover,
    TrapMechanism, TrinketCatalyst, VialOfBlood, WondrousResin,
)


_CURSABLE_CATEGORIES = frozenset({"weapon", "armor", "ring"})


class ItemCatalogEntry(TypedDict):
    kind: str
    name: str
    category: str
    can_be_cursed: bool


# (kind, name, category, factory). `name` is the catalog display name and is
# also used as the item's `name` field for kinds that require one.
_CATALOG: List[tuple] = [
    # Weapons
    ("melee_weapon", "Short Sword", "weapon", lambda: MeleeWeapon(name="Short Sword", tier=1)),
    ("dagger", "Dagger", "weapon", lambda: Dagger()),
    ("worn_shortsword", "Worn Shortsword", "weapon", lambda: WornShortsword()),
    ("gloves", "Gloves", "weapon", lambda: make_named_melee_weapon("Gloves")),
    ("rapier", "Rapier", "weapon", lambda: make_named_melee_weapon("Rapier")),
    ("cudgel", "Cudgel", "weapon", lambda: make_named_melee_weapon("Cudgel")),
    ("shortsword", "Shortsword", "weapon", lambda: make_named_melee_weapon("Shortsword")),
    ("hand_axe", "Hand Axe", "weapon", lambda: make_named_melee_weapon("Hand Axe")),
    ("spear", "Spear", "weapon", lambda: make_named_melee_weapon("Spear")),
    ("quarterstaff", "Quarterstaff", "weapon", lambda: make_named_melee_weapon("Quarterstaff")),
    ("dirk", "Dirk", "weapon", lambda: make_named_melee_weapon("Dirk")),
    ("sickle", "Sickle", "weapon", lambda: make_named_melee_weapon("Sickle")),
    ("sword", "Sword", "weapon", lambda: make_named_melee_weapon("Sword")),
    ("mace", "Mace", "weapon", lambda: make_named_melee_weapon("Mace")),
    ("scimitar", "Scimitar", "weapon", lambda: make_named_melee_weapon("Scimitar")),
    ("round_shield", "Round Shield", "weapon", lambda: make_named_melee_weapon("Round Shield")),
    ("sai", "Sai", "weapon", lambda: make_named_melee_weapon("Sai")),
    ("whip", "Whip", "weapon", lambda: make_named_melee_weapon("Whip")),
    ("longsword", "Longsword", "weapon", lambda: make_named_melee_weapon("Longsword")),
    ("battle_axe", "Battle Axe", "weapon", lambda: make_named_melee_weapon("Battle Axe")),
    ("flail", "Flail", "weapon", lambda: make_named_melee_weapon("Flail")),
    ("runic_blade", "Runic Blade", "weapon", lambda: make_named_melee_weapon("Runic Blade")),
    ("assassins_blade", "Assassin's Blade", "weapon", lambda: make_named_melee_weapon("Assassin's Blade")),
    ("crossbow", "Crossbow", "weapon", lambda: make_named_melee_weapon("Crossbow")),
    ("katana", "Katana", "weapon", lambda: make_named_melee_weapon("Katana")),
    ("greatsword", "Greatsword", "weapon", lambda: make_named_melee_weapon("Greatsword")),
    ("war_hammer", "War Hammer", "weapon", lambda: make_named_melee_weapon("War Hammer")),
    ("glaive", "Glaive", "weapon", lambda: make_named_melee_weapon("Glaive")),
    ("greataxe", "Greataxe", "weapon", lambda: make_named_melee_weapon("Greataxe")),
    ("greatshield", "Greatshield", "weapon", lambda: make_named_melee_weapon("Greatshield")),
    ("gauntlet", "Gauntlet", "weapon", lambda: make_named_melee_weapon("Gauntlet")),
    ("war_scythe", "War Scythe", "weapon", lambda: make_named_melee_weapon("War Scythe")),
    ("bow", "Bow", "weapon", lambda: Bow()),
    ("spirit_bow", "Spirit Bow", "weapon", lambda: SpiritBow()),
    ("staff", "Staff", "weapon", lambda: Staff()),
    ("missile_weapon", "Throwing Knife", "weapon", lambda: ThrowingKnife()),
    ("shuriken", "Shuriken", "weapon", lambda: Shuriken(quantity=3)),
    ("dart", "Dart", "weapon", lambda: Dart()),
    ("rot_dart", "Rot Dart", "weapon", lambda: RotDart()),
    ("incendiary_dart", "Incendiary Dart", "weapon", lambda: IncendiaryDart()),
    ("adrenaline_dart", "Adrenaline Dart", "weapon", lambda: AdrenalineDart()),
    ("healing_dart", "Healing Dart", "weapon", lambda: HealingDart()),
    ("chilling_dart", "Chilling Dart", "weapon", lambda: ChillingDart()),
    ("shocking_dart", "Shocking Dart", "weapon", lambda: ShockingDart()),
    ("poison_dart", "Poison Dart", "weapon", lambda: PoisonDart()),
    ("cleansing_dart", "Cleansing Dart", "weapon", lambda: CleansingDart()),
    ("paralytic_dart", "Paralytic Dart", "weapon", lambda: ParalyticDart()),
    ("holy_dart", "Holy Dart", "weapon", lambda: HolyDart()),
    ("displacing_dart", "Displacing Dart", "weapon", lambda: DisplacingDart()),
    ("blinding_dart", "Blinding Dart", "weapon", lambda: BlindingDart()),

    # Armor / accessories
    ("armor", "Armor", "armor", lambda: Armor(name="Armor", tier=1)),
    ("cloth_armor", "Cloth Armor", "armor", lambda: ClothArmor()),
    ("leather_armor", "Leather Armor", "armor", lambda: LeatherArmor()),
    ("mail_armor", "Mail Armor", "armor", lambda: MailArmor()),
    ("scale_armor", "Scale Armor", "armor", lambda: ScaleArmor()),
    ("plate_armor", "Plate Armor", "armor", lambda: PlateArmor()),
    ("ring", "Ring", "ring", lambda: Ring(name="Ring")),
    ("ring_accuracy", "Ring of Accuracy", "ring", lambda: RingOfAccuracy()),
    ("ring_evasion", "Ring of Evasion", "ring", lambda: RingOfEvasion()),
    ("ring_haste", "Ring of Haste", "ring", lambda: RingOfHaste()),
    ("ring_furor", "Ring of Furor", "ring", lambda: RingOfFuror()),
    ("ring_might", "Ring of Might", "ring", lambda: RingOfMight()),
    ("ring_tenacity", "Ring of Tenacity", "ring", lambda: RingOfTenacity()),
    ("ring_energy", "Ring of Energy", "ring", lambda: RingOfEnergy()),
    ("ring_arcana", "Ring of Arcana", "ring", lambda: RingOfArcana()),
    ("ring_sharpshooting", "Ring of Sharpshooting", "ring", lambda: RingOfSharpshooting()),
    ("ring_force", "Ring of Force", "ring", lambda: RingOfForce()),
    ("ring_elements", "Ring of Elements", "ring", lambda: RingOfElements()),
    ("ring_wealth", "Ring of Wealth", "ring", lambda: RingOfWealth()),
    ("artifact", "Artifact", "artifact", lambda: Artifact(name="Artifact")),
    ("broken_seal", "Broken Seal", "misc", lambda: BrokenSeal()),
    ("cloak_of_shadows", "Cloak of Shadows", "artifact", lambda: CloakOfShadows()),
    ("dried_rose", "Dried Rose", "artifact", lambda: DriedRose()),
    ("skeleton_key", "Skeleton Key", "artifact", lambda: SkeletonKey()),
    ("wand", "Wand", "wand", lambda: Wand(name="Wand")),
    ("wand_magic_missile", "Wand of Magic Missile", "wand", lambda: WandOfMagicMissile()),
    ("wand_fireblast", "Wand of Fireblast", "wand", lambda: WandOfFireblast()),
    ("wand_frost", "Wand of Frost", "wand", lambda: WandOfFrost()),
    ("wand_lightning", "Wand of Lightning", "wand", lambda: WandOfLightning()),
    ("wand_disintegration", "Wand of Disintegration", "wand", lambda: WandOfDisintegration()),
    ("wand_prismatic_light", "Wand of Prismatic Light", "wand", lambda: WandOfPrismaticLight()),
    ("wand_blast_wave", "Wand of Blast Wave", "wand", lambda: WandOfBlastWave()),
    ("wand_transfusion", "Wand of Transfusion", "wand", lambda: WandOfTransfusion()),
    ("wand_corrosion", "Wand of Corrosion", "wand", lambda: WandOfCorrosion()),
    ("wand_corruption", "Wand of Corruption", "wand", lambda: WandOfCorruption()),
    ("wand_regrowth", "Wand of Regrowth", "wand", lambda: WandOfRegrowth()),
    ("wand_warding", "Wand of Warding", "wand", lambda: WandOfWarding()),
    ("wand_living_earth", "Wand of Living Earth", "wand", lambda: WandOfLivingEarth()),

    # Potions
    ("health_potion", "Health Potion", "potion", lambda: HealthPotion()),
    ("reviving_potion", "Reviving Potion", "potion", lambda: RevivingPotion()),
    ("fury_potion", "Potion of Fury", "potion", lambda: FuryPotion()),
    ("potion_of_strength", "Potion of Strength", "potion", lambda: PotionOfStrength()),
    ("potion_of_haste", "Potion of Haste", "potion", lambda: PotionOfHaste()),
    ("potion_of_invisibility", "Potion of Invisibility", "potion", lambda: PotionOfInvisibility()),
    ("potion_of_levitation", "Potion of Levitation", "potion", lambda: PotionOfLevitation()),
    ("potion_of_mind_vision", "Potion of Mind Vision", "potion", lambda: PotionOfMindVision()),
    ("potion_of_frost", "Potion of Frost", "potion", lambda: PotionOfFrost()),
    ("potion_of_liquid_flame", "Potion of Liquid Flame", "potion", lambda: PotionOfLiquidFlame()),
    ("potion_of_toxic_gas", "Potion of Toxic Gas", "potion", lambda: PotionOfToxicGas()),
    ("potion_of_paralytic_gas", "Potion of Paralytic Gas", "potion", lambda: PotionOfParalyticGas()),
    ("potion_of_purity", "Potion of Purity", "potion", lambda: PotionOfPurity()),
    ("potion_of_experience", "Potion of Experience", "potion", lambda: PotionOfExperience()),
    ("potion_of_divine_inspiration", "Potion of Divine Inspiration", "potion", lambda: PotionOfDivineInspiration()),
    ("elixir_aqua_rejuv", "Elixir of Aquatic Rejuvenation", "potion", lambda: ElixirOfAquaticRejuvenation()),
    ("potion", "Potion", "potion", lambda: Potion(name="Potion")),

    # Scrolls
    ("scroll_of_rage", "Scroll of Rage", "scroll", lambda: ScrollOfRage()),
    ("scroll_of_metamorphosis", "Scroll of Metamorphosis", "scroll", lambda: ScrollOfMetamorphosis()),
    ("scroll_of_upgrade", "Scroll of Upgrade", "scroll", lambda: ScrollOfUpgrade()),
    ("scroll_of_identify", "Scroll of Identify", "scroll", lambda: ScrollOfIdentify()),
    ("scroll_of_magic_mapping", "Scroll of Magic Mapping", "scroll", lambda: ScrollOfMagicMapping()),
    ("scroll_of_teleportation", "Scroll of Teleportation", "scroll", lambda: ScrollOfTeleportation()),
    ("scroll_of_remove_curse", "Scroll of Remove Curse", "scroll", lambda: ScrollOfRemoveCurse()),
    ("scroll_of_recharging", "Scroll of Recharging", "scroll", lambda: ScrollOfRecharging()),
    ("scroll_of_lullaby", "Scroll of Lullaby", "scroll", lambda: ScrollOfLullaby()),
    ("scroll_of_terror", "Scroll of Terror", "scroll", lambda: ScrollOfTerror()),
    ("scroll_of_mirror_image", "Scroll of Mirror Image", "scroll", lambda: ScrollOfMirrorImage()),
    ("scroll_of_retribution", "Scroll of Retribution", "scroll", lambda: ScrollOfRetribution()),
    ("scroll_of_transmutation", "Scroll of Transmutation", "scroll", lambda: ScrollOfTransmutation()),
    ("scroll_of_enchantment", "Scroll of Enchantment", "scroll", lambda: ScrollOfEnchantment()),
    ("scroll_of_exotic_enchantment", "Exotic Scroll of Enchantment", "scroll", lambda: ExoticScrollOfEnchantment()),

    # Currency
    ("gold", "Gold", "currency", lambda: Gold(name="Gold", quantity=100)),

    # Food
    ("mystery_meat", "Mystery Meat", "food", lambda: MysteryMeat()),
    ("berry", "Berry", "food", lambda: Berry()),
    ("small_ration", "Small Ration", "food", lambda: SmallRation()),
    ("ration", "Ration", "food", lambda: Ration()),
    ("pasty", "Pasty", "food", lambda: Pasty()),
    ("chargrilled_meat", "Chargrilled Meat", "food", lambda: ChargrilledMeat()),
    ("frozen_carpaccio", "Frozen Carpaccio", "food", lambda: FrozenCarpaccio()),
    ("stewed_meat", "Stewed Meat", "food", lambda: StewedMeat()),
    ("meat_pie", "Meat Pie", "food", lambda: MeatPie()),
    ("phantom_meat", "Phantom Meat", "food", lambda: PhantomMeat()),
    ("supply_ration", "Supply Ration", "food", lambda: SupplyRation()),
    ("blandfruit", "Blandfruit", "food", lambda: Blandfruit()),
    ("food", "Food", "food", lambda: Food(name="Food")),

    # Misc
    ("key", "Key", "misc", lambda: Key(name="Key")),
    ("sungrass_seed", "Sungrass Seed", "misc", lambda: Seed(plant_type="sungrass")),
    ("earthroot_seed", "Earthroot Seed", "misc", lambda: Seed(plant_type="earthroot")),
    ("firebloom_seed", "Firebloom Seed", "misc", lambda: Seed(plant_type="firebloom")),
    ("icecap_seed", "Icecap Seed", "misc", lambda: Seed(plant_type="icecap")),
    ("sorrowmoss_seed", "Sorrowmoss Seed", "misc", lambda: Seed(plant_type="sorrowmoss")),
    ("swiftthistle_seed", "Swiftthistle Seed", "misc", lambda: Seed(plant_type="swiftthistle")),
    ("blindweed_seed", "Blindweed Seed", "misc", lambda: Seed(plant_type="blindweed")),
    ("stormvine_seed", "Stormvine Seed", "misc", lambda: Seed(plant_type="stormvine")),
    ("fadeleaf_seed", "Fadeleaf Seed", "misc", lambda: Seed(plant_type="fadeleaf")),
    ("mageroyal_seed", "Mageroyal Seed", "misc", lambda: Seed(plant_type="mageroyal")),
    ("starflower_seed", "Starflower Seed", "misc", lambda: Seed(plant_type="starflower")),
    ("dewdrop", "Dewdrop", "misc", lambda: Dewdrop()),
    ("waterskin", "Waterskin", "misc", lambda: Waterskin()),
    ("ankh", "Ankh", "misc", lambda: Ankh()),
    ("lost_backpack", "Lost Backpack", "misc", lambda: LostBackpack()),
    ("stone", "Stone", "misc", lambda: Stone()),
    ("boomerang", "Boomerang", "misc", lambda: Boomerang()),
    ("throwable", "Throwable", "misc", lambda: Throwable(name="Throwable")),
    ("goo_blob", "Goo Blob", "misc", lambda: GooBlob()),
    ("petal", "Petal", "misc", lambda: Petal()),
    ("dwarf_token", "Dwarf Token", "misc", lambda: DwarfToken()),
    ("dark_gold", "Dark Gold Ore", "misc", lambda: DarkGold()),
    ("corpse_dust", "Dust of the Corpse", "misc", lambda: CorpseDust()),
    ("rotberry_seed", "Seed of the Rotberry", "misc", lambda: RotberrySeed()),
    ("ceremonial_candle", "Ceremonial Candle", "misc", lambda: CeremonialCandle()),
    ("embers", "Smoldering Embers", "misc", lambda: Embers()),
    ("tengu_mask", "Tengu's Mask", "misc", lambda: TenguMask()),
    ("kings_crown", "King's Crown", "misc", lambda: KingsCrown()),
    ("amulet", "Amulet of Yendor", "misc", lambda: Amulet()),
    ("energy_crystal", "Energy Crystal", "misc", lambda: EnergyCrystal(quantity=5)),

    # Bombs
    ("bomb", "Bomb", "misc", lambda: Bomb()),
    ("firebomb", "Firebomb", "misc", lambda: Firebomb()),
    ("frost_bomb", "Frost Bomb", "misc", lambda: FrostBomb()),
    ("smoke_bomb", "Smoke Bomb", "misc", lambda: SmokeBomb()),
    ("flashbang_bomb", "Flashbang", "misc", lambda: FlashBangBomb()),
    ("holy_bomb", "Holy Bomb", "misc", lambda: HolyBomb()),
    ("regrowth_bomb", "Regrowth Bomb", "misc", lambda: RegrowthBomb()),
    ("woolly_bomb", "Woolly Bomb", "misc", lambda: WoollyBomb()),
    ("noisemaker", "Noisemaker", "misc", lambda: Noisemaker()),
    ("arcane_bomb", "Arcane Bomb", "misc", lambda: ArcaneBomb()),
    ("shrapnel_bomb", "Shrapnel Bomb", "misc", lambda: ShrapnelBomb()),
    ("metal_shard", "Metal Shard", "misc", lambda: MetalShard()),

    # Containers
    ("velvet_pouch", "Velvet Pouch", "container", lambda: VelvetPouch()),
    ("scroll_holder", "Scroll Holder", "container", lambda: ScrollHolder()),
    ("magical_holster", "Magical Holster", "container", lambda: MagicalHolster()),
    ("potion_bandolier", "Potion Bandolier", "container", lambda: PotionBandolier()),
    ("bag", "Bag", "container", lambda: Bag(name="Bag")),

    # Runestones
    ("stone_blast", "Stone of Blast", "runestone", lambda: StoneOfBlast()),
    ("stone_blink", "Stone of Blink", "runestone", lambda: StoneOfBlink()),
    ("stone_deep_sleep", "Stone of Deep Sleep", "runestone", lambda: StoneOfDeepSleep()),
    ("stone_clairvoyance", "Stone of Clairvoyance", "runestone", lambda: StoneOfClairvoyance()),
    ("stone_aggression", "Stone of Aggression", "runestone", lambda: StoneOfAggression()),
    ("stone_flock", "Stone of Flock", "runestone", lambda: StoneOfFlock()),
    ("stone_shock", "Stone of Shock", "runestone", lambda: StoneOfShock()),
    ("stone_fear", "Stone of Fear", "runestone", lambda: StoneOfFear()),
    ("stone_detect_magic", "Stone of Detect Magic", "runestone", lambda: StoneOfDetectMagic()),
    ("stone_intuition", "Stone of Intuition", "runestone", lambda: StoneOfIntuition()),
    ("stone_enchantment", "Stone of Enchantment", "runestone", lambda: StoneOfEnchantment()),
    ("stone_augmentation", "Stone of Augmentation", "runestone", lambda: StoneOfAugmentation()),

    # Stylus
    ("arcane_stylus", "Arcane Stylus", "stylus", lambda: ArcaneStylus()),
    ("magical_infusion", "Magical Infusion", "misc", lambda: MagicalInfusion()),

    # Trinkets
    ("trinket_catalyst", "Trinket Catalyst", "trinket", lambda: TrinketCatalyst()),
    ("rat_skull", "Rat Skull", "trinket", lambda: RatSkull()),
    ("parchment_scrap", "Parchment Scrap", "trinket", lambda: ParchmentScrap()),
    ("petrified_seed", "Petrified Seed", "trinket", lambda: PetrifiedSeed()),
    ("exotic_crystals", "Exotic Crystals", "trinket", lambda: ExoticCrystals()),
    ("mossy_clump", "Mossy Clump", "trinket", lambda: MossyClump()),
    ("dimensional_sundial", "Dimensional Sundial", "trinket", lambda: DimensionalSundial()),
    ("thirteen_leaf_clover", "Thirteen-Leaf Clover", "trinket", lambda: ThirteenLeafClover()),
    ("trap_mechanism", "Trap Mechanism", "trinket", lambda: TrapMechanism()),
    ("mimic_tooth", "Mimic Tooth", "trinket", lambda: MimicTooth()),
    ("wondrous_resin", "Wondrous Resin", "trinket", lambda: WondrousResin()),
    ("eye_of_newt", "Eye of Newt", "trinket", lambda: EyeOfNewt()),
    ("salt_cube", "Salt Cube", "trinket", lambda: SaltCube()),
    ("vial_of_blood", "Vial of Blood", "trinket", lambda: VialOfBlood()),
    ("shard_of_oblivion", "Shard of Oblivion", "trinket", lambda: ShardOfOblivion()),
    ("chaotic_censer", "Chaotic Censer", "trinket", lambda: ChaoticCenser()),
    ("ferret_tuft", "Ferret Tuft", "trinket", lambda: FerretTuft()),
    ("cracked_spyglass", "Cracked Spyglass", "trinket", lambda: CrackedSpyglass()),
]

_FACTORIES: dict = {kind: factory for kind, _name, _category, factory in _CATALOG}


def get_item_catalog() -> List[ItemCatalogEntry]:
    """Returns the full catalog as plain dicts for the REST endpoint."""
    return [
        {"kind": kind, "name": name, "category": category,
         "can_be_cursed": category in _CURSABLE_CATEGORIES}
        for kind, name, category, _factory in _CATALOG
    ]


def make_catalog_item(item_kind: str) -> Optional[ItemBase]:
    """Constructs a fresh instance of the given catalog kind, or None if unknown."""
    factory: Optional[Callable[[], ItemBase]] = _FACTORIES.get(item_kind)
    return factory() if factory is not None else None


# Scroll of Transmutation: broad item groups and the catalog kinds within
# each. `_apply_transmutation` (scroll_actions.py) picks a different kind from
# the same group as the target item.
# NOTE: TRANSMUTE_GROUPS["scroll"] excludes scroll_of_transmutation to prevent
# self-transmutation. Use FLOOR_SCROLL_KINDS for random floor loot pools.
TRANSMUTE_GROUPS: dict = {
    "weapon_melee": [kind for kind, _name, _category, _factory in _CATALOG if kind in (
        "melee_weapon", "dagger", "staff",
        "gloves", "rapier", "cudgel",
        "shortsword", "hand_axe", "spear", "quarterstaff", "dirk", "sickle",
        "sword", "mace", "scimitar", "round_shield", "sai", "whip",
        "longsword", "battle_axe", "flail", "runic_blade", "assassins_blade",
        "crossbow", "katana",
        "greatsword", "war_hammer", "glaive", "greataxe", "greatshield",
        "gauntlet", "war_scythe",
    )],
    "weapon_missile": ["bow", "missile_weapon"],
    "tipped_dart": [cls.model_fields["kind"].default for cls in TIPPED_DARTS.values()],
    "armor": [kind for kind, _name, _category, _factory in _CATALOG
              if kind in ("armor", "cloth_armor", "leather_armor", "mail_armor", "scale_armor", "plate_armor")],
    "wand": [kind for kind, _name, category, _factory in _CATALOG
             if category == "wand"],
    "ring": ["ring"] + [kind for kind, _name, category, _factory in _CATALOG
                         if category == "ring" and kind != "ring"],
    "artifact": [kind for kind, _name, category, _factory in _CATALOG
                 if category == "artifact" and kind != "artifact"],
    "potion": [kind for kind, _name, category, _factory in _CATALOG
               if category == "potion" and kind != "potion"],
    "scroll": [kind for kind, _name, category, _factory in _CATALOG
               if category == "scroll" and kind != "scroll_of_transmutation"],
    "seed": [kind for kind, _name, category, _factory in _CATALOG
             if category == "misc" and kind.endswith("_seed") and kind != "rotberry_seed"],
    "stone": [kind for kind, _name, category, _factory in _CATALOG
              if category == "misc" and kind == "stone"],
    "runestone": [kind for kind, _name, category, _factory in _CATALOG
                  if category == "runestone"],
}

# All scroll kinds including scroll_of_transmutation — for random floor loot.
FLOOR_SCROLL_KINDS: list = [
    kind for kind, _name, category, _factory in _CATALOG if category == "scroll"
]
