## Summary

This release (v1.5.0) ports SPD's talents, subclasses and armor abilities for all six heroes, strictly: SPD's tier 1–4 trees, every subclass mechanic and all 18 armor abilities, with the King's Crown as the only source of an armor ability. Turn-based rooms now charge each hero their own SPD time per action. It also aligns wands, weapons, thrown weapons, rings, kill credit and many items with SPD, and adds SPD darts and tipped darts.

## Key Changes

### Backend
- **Talent Architecture** — Every talent is a `TalentType` hook class (`entities/talent_type.py`, `game/talent_types/*`) and each hero has a `TalentList`. Game code calls only `talents.fold/fire`; only the class that owns a mechanic reads talent points, as SPD's `pointsInTalent` does, and `test_talent_dispatch_ratchet.py` fails on any new point-reading accessor. The legacy `TALENT_DEFS` / `TALENT_CLASS_REQ` layer is removed.
- **Strict SPD Trees** — The invented talents are gone, including the 12 tier-3 ability-selector talents; the King's Crown is the only source of armor abilities. Metamorphosis and Divine Inspiration follow SPD, and a metamorphosed talent uses its foreign variant.
- **Subclass Mechanics** — Berserk, Combo, Preparation, Momentum, the Cloak of Shadows, the weapon Charger, Monk energy, the Holy Tome and the trackers are SPD `BuffType`s.
- **All Six Classes** — Warrior, Mage, Rogue, Huntress, Duelist and Cleric with their subclasses, T1–T4 talents and the 18 armor abilities. Newly added: Elemental Blast, Wild Magic, Warp Beacon, Spectral Blades, Spirit Hawk, Trinity and Power of Many.
- **Per-Hero Time in Turn Rooms** — Each action costs the hero their own SPD time (`spend_hero`, `refund_hero_turn`, `_advance_world`); the payload carries `my_time`, `busy_turns` and `due`. Refused abilities cost no time.
- **SPD Rates** — Armor charge rises 0.2 per turn, the crown sets it to 50 and Ring of Energy scales it. The hourglass freezes mobs only. Heals and recharges tick once per SPD turn in both modes (1 SPD turn = 1 second in real-time rooms).
- **Multiplayer Mapping** — Where SPD has a single hero, effects go to the owning, killing or marking hero; level-gen talent drops are tracked per hero; beneficial effects can target other players and damaging abilities hit enemies only.
- **SPD Mechanics Alignment**
  - Combat: armor applies after `defenseProc`, mob bolts go through `defense_proc`, shields are spent in SPD order and Vulnerable works.
  - Wands: zaps always hit, ignore armor and are not attacks; staff zaps use the wand's damage; wands identify by use; procs hit every target; Blast Wave, Frost, Transfusion and Wondrous Resin follow SPD; empty wands hide ZAP and under-charged zaps fizzle; Degrade lowers wand level.
  - Weapons: thrown weapons wear out, break and identify after hits; adjacent / ranged accuracy, melee accuracy factors, Wayward, augments, bow and thrown damage and enchantments, and every enchantment and curse follow SPD; Rogue knives are Throwing Knives; bare hands deal 1 to STR−8; Degrade affects every item.
  - Mobs: Warlock and Shaman bolts ignore armor, DM-200 and Newborn deal no direct damage, flying flags match SPD, flying characters skip traps, plants and chasms, allies path like `Mob.getCloser`, and knockback follows the Ballistica.
  - Kill credit: Wealth and Bounty Hunter loot comes from the killing hero (ally owner, bomb thrower, DoT applier); ally kills drop loot; blob and DoT kills go through the normal death path and give exp.
  - Items: SPD Dart and the 12 tipped darts (shops sell a tipped-dart stack instead of 2 runestones); Ring of Might, Force and Wealth; Cracked Spyglass, Shard of Oblivion, Rock Armor, Earthroot, Chalice, Geyser trap, Aqua Brew, Storm Clouds and the Well of Awareness follow SPD; the Mage starts in Cloth Armor.
  - Movement: a levitating hero crosses chasms; visited cells are tracked per hero, and Flash and Warp Beacon require a visited or mapped cell.
- **Fixes** — Crashes in cursed wands, Wand of Corrosion and Wand of Disintegration; the `artifact_recharge` buff now works.

### Frontend
- **Talent UI** — Strict SPD talent trees, crown ability choice, the metamorphosis window (`WndMetamorph`), `WndDivineInspiration` and `WndTrinity`.
- **Subclass Controls** — Momentum, Sniper's Mark and Assassin prepared-strike buttons, the Cleric cast bar, the Champion weapon-slot prompt and the Warp Beacon window.
- **Darts** — `DartOptionsWindow` for tipping and cleaning darts.
- **Turn Indicator** — Shows how many turns the hero is busy.
- **Fixes** — Item-comparison text.

## Release Version: 1.5.0
