from typing import Dict, Optional

from app.engine.entities.talent_enum import Subclass, Talent


# Maps talent name → (max_points, tier, subclass_required_or_None)
CLERIC_TALENT_DEFS: Dict[str, tuple[int, int, Optional[str]]] = {
    # Tier 1
    Talent.SATIATED_SPELLS: (2, 1, None),
    Talent.HOLY_INTUITION: (2, 1, None),
    Talent.SEARING_LIGHT: (2, 1, None),
    Talent.SHIELD_OF_LIGHT: (2, 1, None),
    # Tier 2
    Talent.ENLIGHTENING_MEAL: (2, 2, None),
    Talent.RECALL_INSCRIPTION: (2, 2, None),
    Talent.SUNRAY: (2, 2, None),
    Talent.DIVINE_SENSE: (2, 2, None),
    Talent.BLESS: (2, 2, None),
    # Tier 3 — class
    Talent.CLEANSE: (3, 3, None),
    Talent.LIGHT_READING: (3, 3, None),
    # Tier 3 — Priest
    Talent.HOLY_LANCE: (3, 3, Subclass.PRIEST),
    Talent.HALLOWED_GROUND: (3, 3, Subclass.PRIEST),
    Talent.MNEMONIC_PRAYER: (3, 3, Subclass.PRIEST),
    # Tier 3 — Paladin
    Talent.LAY_ON_HANDS: (3, 3, Subclass.PALADIN),
    Talent.AURA_OF_PROTECTION: (3, 3, Subclass.PALADIN),
    Talent.WALL_OF_LIGHT: (3, 3, Subclass.PALADIN),
    # Armor ability unlocking talents
    # Tier 4 — Ascended Form
    Talent.DIVINE_INTERVENTION: (4, 4, None),
    Talent.JUDGEMENT: (4, 4, None),
    Talent.FLASH: (4, 4, None),
    # Tier 4 — Trinity
    Talent.BODY_FORM: (4, 4, None),
    Talent.MIND_FORM: (4, 4, None),
    Talent.SPIRIT_FORM: (4, 4, None),
    # Tier 4 — Power of Many
    Talent.BEAMING_RAY: (4, 4, None),
    Talent.LIFE_LINK: (4, 4, None),
    Talent.STASIS: (4, 4, None),
}

CLERIC_TALENT_CLASS_REQ: Dict[str, str] = {
    Talent.SATIATED_SPELLS: "cleric",
    Talent.HOLY_INTUITION: "cleric",
    Talent.SEARING_LIGHT: "cleric",
    Talent.SHIELD_OF_LIGHT: "cleric",
    Talent.ENLIGHTENING_MEAL: "cleric",
    Talent.RECALL_INSCRIPTION: "cleric",
    Talent.SUNRAY: "cleric",
    Talent.DIVINE_SENSE: "cleric",
    Talent.BLESS: "cleric",
    Talent.CLEANSE: "cleric",
    Talent.LIGHT_READING: "cleric",
    Talent.HOLY_LANCE: "cleric",
    Talent.HALLOWED_GROUND: "cleric",
    Talent.MNEMONIC_PRAYER: "cleric",
    Talent.LAY_ON_HANDS: "cleric",
    Talent.AURA_OF_PROTECTION: "cleric",
    Talent.WALL_OF_LIGHT: "cleric",
    Talent.DIVINE_INTERVENTION: "cleric",
    Talent.JUDGEMENT: "cleric",
    Talent.FLASH: "cleric",
    Talent.BODY_FORM: "cleric",
    Talent.MIND_FORM: "cleric",
    Talent.SPIRIT_FORM: "cleric",
    Talent.BEAMING_RAY: "cleric",
    Talent.LIFE_LINK: "cleric",
    Talent.STASIS: "cleric",
}

CLERIC_TALENT_TITLES: Dict[str, str] = {
    Talent.SATIATED_SPELLS: "Satiated Spells",
    Talent.HOLY_INTUITION: "Holy Intuition",
    Talent.SEARING_LIGHT: "Searing Light",
    Talent.SHIELD_OF_LIGHT: "Shield of Light",
    Talent.ENLIGHTENING_MEAL: "Enlightening Meal",
    Talent.RECALL_INSCRIPTION: "Recall Inscription",
    Talent.SUNRAY: "Sunray",
    Talent.DIVINE_SENSE: "Divine Sense",
    Talent.BLESS: "Bless",
    Talent.CLEANSE: "Cleanse",
    Talent.LIGHT_READING: "Light Reading",
    Talent.HOLY_LANCE: "Holy Lance",
    Talent.HALLOWED_GROUND: "Hallowed Ground",
    Talent.MNEMONIC_PRAYER: "Mnemonic Prayer",
    Talent.LAY_ON_HANDS: "Lay on Hands",
    Talent.AURA_OF_PROTECTION: "Aura of Protection",
    Talent.WALL_OF_LIGHT: "Wall of Light",
    Talent.DIVINE_INTERVENTION: "Divine Intervention",
    Talent.JUDGEMENT: "Judgement",
    Talent.FLASH: "Flash",
    Talent.BODY_FORM: "Body Form",
    Talent.MIND_FORM: "Mind Form",
    Talent.SPIRIT_FORM: "Spirit Form",
    Talent.BEAMING_RAY: "Beaming Ray",
    Talent.LIFE_LINK: "Life Link",
    Talent.STASIS: "Stasis",
}

CLERIC_TALENT_DESCRIPTIONS: Dict[str, str] = {
    Talent.SATIATED_SPELLS: '+1: Eating food causes the Cleric to gain 3 shielding the next time they cast a spell. +2: Eating food causes the Cleric to gain 5 shielding the next time they cast a spell.',
    Talent.HOLY_INTUITION: '+1: The Cleric can cast Holy Intuition, a spell that reveals whether an item is cursed at the cost of 3 charges. +2: The Cleric can cast Holy Intuition, a spell that reveals whether an item is cursed at the cost of 2 charges.',
    Talent.SEARING_LIGHT: "+1: The Cleric's physical attacks on enemies illuminated by Guiding Light deal +3 damage. +2: The Cleric's physical attacks on enemies illuminated by Guiding Light deal +5 damage.",
    Talent.SHIELD_OF_LIGHT: '+1: The Cleric can cast Shield of Light, a spell that is cast instantly and grants them 2-4 armor against a target for 5 turns at the cost of 1 charge. +2: The Cleric can cast Shield of Light, a spell that is cast instantly and grants them 3-6 armor against a target for 5 turns at the cost of 1 charge.',
    Talent.ENLIGHTENING_MEAL: '+1: Eating food takes the Cleric 1 turn and grants them 0.67 charges on their holy tome. +2: Eating food takes the Cleric 1 turn and grants them 1 charge on their holy tome.',
    Talent.RECALL_INSCRIPTION: "+1: The Cleric can cast Recall Inscription, a spell that lets them repeat the effect of the last runestone or scroll they used within 10 turns. +2: The Cleric can cast Recall Inscription, a spell that lets them repeat the effect of the last runestone or scroll they used within 300 turns. Recall Inscription cannot be used with scrolls of upgrade. This spell's charge cost varies based on which item was used recently: 2 for a runestone, 3 for a scroll, 4 for an exotic scroll. This charge cost is also doubled when used with a scroll of transmutation, or alchemy items that must be crafted using transmutation or upgrade.",
    Talent.SUNRAY: '+1: The Cleric can cast Sunray, a spell that deals 4-8 damage and blinds the target for 4 turns, at the cost of 1 charge. +2: The Cleric can cast Sunray, a spell that deals 6-12 damage and blinds the target for 6 turns, at the cost of 1 charge. Sunray can only blind each target once, but if the target is already blinded by Sunray then it paralyses instead. Sunray always deals maximum damage to demonic and undead foes.',
    Talent.DIVINE_SENSE: '+1: The Cleric can cast Divine Sense, a spell that grants them 8 tiles of Mind Vision for 50 turns and takes no time to cast, at the cost of 2 charges. +2: The Cleric can cast Divine Sense, a spell that grants them 12 tiles of Mind Vision for 50 turns and takes no time to cast, at the cost of 2 charges.',
    Talent.BLESS: '+1: The Cleric can cast Bless, a spell that grants 6 turns of bless and 10 shielding when cast on themselves or 10 turns of bless and 10 healing when cast on another character, at the cost of 1 charge. +2: The Cleric can cast Bless, a spell that grants 10 turns of bless and 15 shielding when cast on themselves or 15 turns of bless and 15 healing when cast on another character, at the cost of 1 charge. Excess healing from this spell is converted into shielding.',
    Talent.CLEANSE: '+1: The Cleric can cast Cleanse, a spell which removes negative status effects from the Cleric and any nearby allies, and grants them 10 shielding, at the cost of 2 charges. +2: The Cleric can cast Cleanse, a spell which grants 3 turns of negative status immunity to the Cleric and any nearby allies, and grants them 20 shielding, at the cost of 2 charges. +3: The Cleric can cast Cleanse, a spell which grants 5 turns of negative status immunity to the Cleric and any nearby allies, and grants them 30 shielding, at the cost of 2 charges.',
    Talent.LIGHT_READING: '+1: The Cleric can use their holy tome when it is not equipped, but it recharges at 25% speed when unequipped. +2: The Cleric can use their holy tome when it is not equipped, but it recharges at 50% speed when unequipped. +3: The Cleric can use their holy tome when it is not equipped, but it recharges at 75% speed when unequipped.',
    Talent.HOLY_LANCE: '+1: The Priest can cast Holy Lance, a devastating spell that deals 30-55 damage at the cost of 4 charges. +2: The Priest can cast Holy Lance, a devastating spell that deals 45-83 damage at the cost of 4 charges. +3: The Priest can cast Holy Lance, a devastating spell that deals 60-110 damage at the cost of 4 charges. Holy Lance always deals maximum damage to demonic and undead foes. Holy Lance has a 30 turn cooldown before it can be cast again.',
    Talent.HALLOWED_GROUND: '+1: The Priest can cast Hallowed Ground, a spell that hallows terrain in a 3x3 area for 20 turns, at the cost of 2 charges. +2: The Priest can cast Hallowed Ground, a spell that hallows terrain in a 5x5 area for 20 turns, at the cost of 2 charges. +3: The Priest can cast Hallowed Ground, a spell that hallows terrain in a 7x7 area for 20 turns, at the cost of 2 charges. When it is cast, Hallowed Ground heals allies for 15 HP, briefly roots enemies, and spreads short grass. Afterward, it slowly heals allies, cripples enemies, and causes tall grass to randomly grow. Hallowed ground grants shielding to the Priest instead of healing and is destroyed by fire.',
    Talent.MNEMONIC_PRAYER: '+1: The Priest can cast Mnemonic Prayer, a spell that extends buffs/debuffs on an ally/enemy for 3 turns at 1 charge cost. +2: The Priest can cast Mnemonic Prayer, a spell that extends buffs/debuffs on an ally/enemy for 4 turns at 1 charge cost. +3: The Priest can cast Mnemonic Prayer, a spell that extends buffs/debuffs on an ally/enemy for 5 turns at 1 charge cost. Mnemonic prayer takes no time to cast. Mnemonic Prayer can only extend a particular instance of a buff/debuff once, and cannot extend buffs from armor abilities.',
    Talent.LAY_ON_HANDS: '+1: The Paladin can cast Lay on Hands, a spell that instantly heals a nearby character for 15 HP, or grants the Paladin 15 shielding, at the cost of 1 charge. +2: The Paladin can cast Lay on Hands, a spell that instantly heals a nearby character for 20 HP, or grants the Paladin 20 shielding, at the cost of 1 charge. +3: The Paladin can cast Lay on Hands, a spell that instantly heals a nearby character for 25 HP, or grants the Paladin 25 shielding, at the cost of 1 charge. Excess healing from this spell is converted into shielding. Lay on Hands can be cast repeatedly, but cannot apply more than three casts worth of shielding at once.',
    Talent.AURA_OF_PROTECTION: "+1: The Paladin can cast Aura of Protection, a spell that grants the Paladin and all allies within 2 tiles 20% damage resistance and the effect of the Paladin's armor glyph at +50% power for 20 turns, at the cost of 2 charges. +2: The Paladin can cast Aura of Protection, a spell that grants the Paladin and all allies within 2 tiles 30% damage resistance and the effect of the Paladin's armor glyph at +75% power for 20 turns, at the cost of 2 charges. +3: The Paladin can cast Aura of Protection, a spell that grants the Paladin and all allies within 2 tiles 40% damage resistance and the effect of the Paladin's armor glyph at +100% power for 20 turns, at the cost of 2 charges.",
    Talent.WALL_OF_LIGHT: '+1: The Paladin can cast Wall of Light, a spell that creates a 3 tile wide solid wall in front of the Paladin that pushes away enemies and lasts for 20 turns, at the cost of 3 charges. +2: The Paladin can cast Wall of Light, a spell that creates a 5 tile wide solid wall in front of the Paladin that pushes away enemies and lasts for 20 turns, at the cost of 3 charges. +3: The Paladin can cast Wall of Light, a spell that creates a 7 tile wide solid wall in front of the Paladin that pushes away enemies and lasts for 20 turns, at the cost of 3 charges. The wall can be placed cardinally or diagonally, only one wall can exist at a time.',
    Talent.DIVINE_INTERVENTION: '+1: While in Ascended Form, the Cleric can cast Divine Intervention, which boosts the Cleric and all allies up to 150 shielding and extends Ascended Form by 3 turns. +2: While in Ascended Form, the Cleric can cast Divine Intervention, which boosts the Cleric and all allies up to 200 shielding and extends Ascended Form by 4 turns. +3: While in Ascended Form, the Cleric can cast Divine Intervention, which boosts the Cleric and all allies up to 250 shielding and extends Ascended Form by 5 turns. +4: While in Ascended Form, the Cleric can cast Divine Intervention, which boosts the Cleric and all allies up to 300 shielding and extends Ascended Form by 6 turns. Divine Intervention costs a whopping 5 tome charges, and can only be cast once in the same ascended form.',
    Talent.JUDGEMENT: '+1: While in Ascended Form, the Cleric can cast Judgement, which deals 10-20 damage to all visible enemies. +2: While in Ascended Form, the Cleric can cast Judgement, which deals 15-30 damage to all visible enemies. +3: While in Ascended Form, the Cleric can cast Judgement, which deals 20-40 damage to all visible enemies. +4: While in Ascended Form, the Cleric can cast Judgement, which deals 25-50 damage to all visible enemies. Judgement costs 3 tome charges. Judgement deals +33% damage for every spell the Cleric has cast since entering ascended form or since the last cast of Judgement.',
    Talent.FLASH: '+1: While in Ascended Form, the Cleric can cast Flash to teleport up to 3 tiles away. +2: While in Ascended Form, the Cleric can cast Flash to teleport up to 4 tiles away. +3: While in Ascended Form, the Cleric can cast Flash to teleport up to 5 tiles away. +4: While in Ascended Form, the Cleric can cast Flash to teleport up to 6 tiles away. Flash costs 2 tome charges initially, and 1 more charge for each use in the same ascended form.',
    Talent.BODY_FORM: "The Cleric can cast Body Form, which imbues Trinity with the power of an enchantment or glyph that the Cleric has identified this run, at the cost of 2 charges. +1: When Trinity is used, the Cleric gains the chosen effect for 20 turns. +2: When Trinity is used, the Cleric gains the chosen effect for 27 turns. +3: When Trinity is used, the Cleric gains the chosen effect for 33 turns. +4: When Trinity is used, the Cleric gains the chosen effect for 40 turns. Trinity can only be imbued with one body effect at a time. Trinity's armor charge cost is higher if the chosen glyph is rare and powerful.",
    Talent.MIND_FORM: 'The Cleric can cast Mind Form, which imbues Trinity with the power of a wand or thrown weapon that the Cleric has used this run, at the cost of 3 charges. +1: When Trinity is used, the Cleric uses the zap or throw effect of the chosen item, as if it were +3. +2: When Trinity is used, the Cleric uses the zap or throw effect of the chosen item, as if it were +4. +3: When Trinity is used, the Cleric uses the zap or throw effect of the chosen item, as if it were +5. +4: When Trinity is used, the Cleric uses the zap or throw effect of the chosen item, as if it were +6. Trinity can only be imbued with one mind effect at a time.',
    Talent.SPIRIT_FORM: "The Cleric can cast Spirit Form, which imbues Trinity with the power of a ring or artifact that the Cleric has identified this run (except the holy tome), at the cost of 4 charges. +1: When Trinity is used, the Cleric will gain a ring's effect at +1 for 20 turns, or will trigger an artifact's effect at +4. +2: When Trinity is used, the Cleric will gain a ring's effect at +2 for 20 turns, or will trigger an artifact's effect at +6. +3: When Trinity is used, the Cleric will gain a ring's effect at +3 for 20 turns, or will trigger an artifact's effect at +8. +4: When Trinity is used, the Cleric will gain a ring's effect at +4 for 20 turns, or will trigger an artifact's effect at +10. Trinity can only be imbued with one spirit effect at a time. Artifacts have varied effects and armor charge costs when triggered by Trinity.",
    Talent.BEAMING_RAY: "The Cleric can cast Beaming Ray from an empowered ally at the cost of 1 charge. This ray can go through walls and teleports the ally to a targeted location. If an enemy is at that location, the ally appears next to the enemy and will target them. Beaming Ray can even teleport normally immobile allies, but has half range when doing so. +1: Beaming Ray has a max range of 4 tiles, and increases Power of Many's bonus to +35% damage against the closest enemy for 10 turns. +2: Beaming Ray has a max range of 8 tiles, and increases Power of Many's bonus to +40% damage against the closest enemy for 10 turns. +3: Beaming Ray has a max range of 12 tiles, and increases Power of Many's bonus to +45% damage against the closest enemy for 10 turns. +4: Beaming Ray has a max range of 16 tiles, and increases Power of Many's bonus to +50% damage against the closest enemy for 10 turns.",
    Talent.LIFE_LINK: "The Cleric can cast Life Link between themselves and an empowered ally at the cost of 2 charges. This spell causes damage to be shared between the Cleric and their ally, and causes beneficial cleric spells of tier 3 or lower to apply to both if either is being affected. +1: Life Link lasts for 10 turns and increases Power of Many's bonus to -35% damage taken. +2: Life Link lasts for 13 turns and increases Power of Many's bonus to -40% damage taken. +3: Life Link lasts for 17 turns and increases Power of Many's bonus to -45% damage taken. +4: Life Link lasts for 20 turns and increases Power of Many's bonus to -50% damage taken.",
    Talent.STASIS: 'The Cleric can cast Stasis on an empowered ally at the cost of 2 charges. Stasis temporarily removes the ally from the dungeon and preserves the remaining time on all buffs, including Power of Many. The ally will reappear next to you when the effect ends. Stasis can be re-cast instantly and at no cost to end the effect early. Stasis works on immobile allies, but cannot move them between dungeon floors. +1: Stasis lasts for a max of 60 turns. +2: Stasis lasts for a max of 90 turns. +3: Stasis lasts for a max of 120 turns. +4: Stasis lasts for a max of 150 turns. The Cleric can also cast Beaming Ray when an ally is in stasis to resummon them, or cast Life Link to pre-emptively apply its effect. Allies do not benefit from Life Link while in stasis however.',
}
