# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.6.3] - 2026-12-11

### Added
- **Your Turn Badge**: In turn-based rooms a "Your turn" badge now appears above the chat on desktop. It is shown only when the server is waiting for your input.

### Fixed
- **Tap Actions**: Tapping a far cell now does the SPD hero action on arrival: walk there and talk to an NPC, attack a hostile once, swap or warp with an ally, or open the alchemy pot window. The hero re-paths every step toward the target.
- **Turn-Based Walk**: In turn-based rooms a visible hostile moving no longer cancels your walk or chase.

### Internal
- The client now sends `TAP_CELL {x, y}` instead of a client-computed `PATH_STEPS`; the server resolves the intent in `game/hero_action.py` (SPD `Hero.handle` / `getCloser` / `act`) and sends a new `OPEN_ALCHEMY` event.
- Client BFS pathfinding and `MovementPredictor` removed; turn walk interrupts are keyed on mob ids.

## [1.6.2] - 2026-12-11

### Fixed
- **Mob Alert Icons**: Mobs no longer show a permanent "!" or "?" above their heads. Like in SPD, you only see a short "!" when a mob notices you, a "?" when it loses you, and "zZ" while it sleeps.
- **Mob Health Bars**: Mob health bars are now SPD-sized (twice as tall as before) and sit just above each mob, so tall mobs no longer cover them. The selected-enemy bar and the bars of shadow clones, light allies and mirror images match as well.
- **Mob Animations**: Idle, walking, attack and death animations were rebuilt from SPD's sprite data. The rat's attack no longer looks garbled, attacks play to the end, and the Fetid Rat, Great Crab, Gnoll Trickster, Wraith, Piranha, Bee, Bat, Statue, Mimic, Golem, Monk, Dwarf King, Evil Eye and elementals animate correctly. Mobs no longer borrow the gnoll's death animation or appear as a rat when unrecognised, stand on their tile like in SPD, and corpses fade out over 3 seconds.

### Internal
- New `rendering/mobAnimations.js` table transcribed from SPD `sprites/*Sprite.java` replaces the per-mob `getXxxFrame` functions in `rendering/mobs.js` / `draw/mobs.js` and the unused `mobSpriteAtlas.js`; attack durations in `net/events/combat.ts`, `boss.ts` and `yog.ts` come from it via `getMobAttackDuration`.
- `draw/charHealth.js` and `draw/targetHealthIndicator.js` follow SPD `CharHealthIndicator` / `TargetHealthIndicator` geometry; emo icons follow `EmoIcon.java` anchors and pulse.

## [1.6.1] - 2026-12-11

### Fixed
- **Explored Map**: Refreshing the page or reconnecting no longer wipes the map you have explored, and returning to a floor you already visited shows the rooms you explored there.

## [1.6.0] - 2026-12-11

### Changed
- **Smooth Fog of War**: The edges of your line of sight are now soft and rounded instead of blocky tile steps, and the fog fades in and out over a short moment as your view changes instead of snapping. Walls you have explored but can't see now darken like in SPD.

### Fixed
- **Frame Rate**: The game runs much more smoothly. Drawing the fog costs less than half as much per frame, and the interface no longer redraws itself on every server update when nothing on it changed.

### Internal
- Fog rendering moved to `rendering/draw/fog.js`: a cached, blurred 4-texels-per-tile alpha field, drawn as merged rectangles snapped to device pixels from CPU-backed canvases, with a 180 ms crossfade.
- Removed the unused per-frame `setCamera` state; `HeroStateSync` keeps the previous state object when the hero, inventory, equipment, quickslot or boss data didn't change.

## [1.5.0] - 2026-12-11

### Added
- **SPD Talents, Subclasses & Armor Abilities**: All six heroes (Warrior, Mage, Rogue, Huntress, Duelist and Cleric) now use SPD's own tier 1–4 talent trees, subclasses and armor abilities. The invented talents are gone, including the tier-3 talents that picked an armor ability: the King's Crown is now the only way to get one.
- **Subclass Mechanics (SPD ports)**: Berserk, Combo, Preparation, Momentum, the Cloak of Shadows, the Duelist's weapon charges, Monk energy and the Cleric's Holy Tome work as in SPD. New controls: the Freerunner's Momentum button, the Sniper's Mark button, the Assassin's prepared-strike button, the Cleric's spell cast bar, and a Primary / Secondary slot choice when a Champion equips a weapon.
- **New Armor Abilities**: Elemental Blast, Wild Magic and Warp Beacon (Mage), Spectral Blades and Spirit Hawk (Huntress), and Trinity and Power of Many (Cleric). All 18 SPD armor abilities are now in the game.
- **Metamorphosis & Divine Inspiration**: The Scroll of Metamorphosis swaps a talent for one from another class; talents that SPD changes for other classes use that changed version. The Potion of Divine Inspiration gives +2 talent points in a tier of your choice, once per tier.
- **Darts & Tipped Darts (SPD port)**: Darts and the 12 tipped darts, with Tip (use a seed on one dart or the whole stack) and Clean actions. Beneficial darts work on allies and other players. Shops sell a stack of tipped darts instead of two runestones.
- **Per-Hero Time in Turn-Based Rooms**: Every action costs the hero its own SPD time (attack delay, eating, abilities), so each hero acts at their own pace and the turn indicator shows how many turns you are busy. Abilities that are refused cost no time.

### Changed
- **SPD Time Rates**: Armor charge rises 0.2 per turn, starts at 50 after using the King's Crown and scales with the Ring of Energy. Heals and recharges tick once per SPD turn in both room modes (1 SPD turn = 1 second in real-time rooms). The Timekeeper's Hourglass freezes only mobs.
- **Wands**: Zaps always hit, ignore armor and are not attacks (no surprise hits, crits or weapon procs); Battlemage staff zaps use the wand's damage and procs hit every target. Wands identify through use, and the Scroll of Identify identifies them fully. Wand of Blast Wave, Frost, Transfusion and Wondrous Resin follow SPD. Zap is hidden for a wand known to be empty, zapping without enough charges fizzles, and Degrade lowers wand level.
- **Weapons & Thrown Weapons**: Thrown weapons wear out and break, identify after hits and can't be equipped; they have ×0.5 accuracy against adjacent targets and ×1.5 at range. Melee weapons have SPD accuracy factors, and Wayward divides accuracy by 5. Bows and thrown weapons roll their own damage and proc their own enchantment, and augments scale damage and attack speed. The Rogue's knives are SPD Throwing Knives. Every enchantment and curse procs as in SPD. Bare hands deal 1 to STR−8 damage. Degrade affects every item and no longer cuts damage by 15%.
- **Rings**: The Ring of Might raises max HP once (the shown max HP is now the total), the Ring of Force adds its armed bonus, and the Ring of Wealth uses SPD's drop generator, its 1.2^level drop chance and bonus chest drops.
- **Combat & Mobs**: Armor now applies after defense effects, shields are spent in SPD order and Vulnerable works. Warlock and Shaman bolts ignore armor, DM-200s and Newborn Elementals no longer deal direct damage, and the Skeleton's death burst goes through armor. Flying follows SPD (Fire Elementals fly; Succubi and Yog-Dzewa don't), and flying characters skip traps, plants and chasms. Knockback follows SPD's trajectories (Heroic Leap, Shockwave and Clobber keep their current geometry), and allies path like SPD mobs.
- **Multiplayer Rules**: Where SPD has a single hero, effects go to the hero who owns, killed or marked the target. Loot bonuses (Ring of Wealth, Bounty Hunter) come from the hero credited with the kill: an ally's owner, a bomb's thrower or whoever applied the damage over time. Ally kills drop loot, and kills by gases, fire and damage over time give XP to the credited hero. Talent drops in level generation are tracked per hero. Beneficial abilities can target other players, and damaging ones hit only enemies.
- **Warrior & Duelist**: The Broken Seal works per armor and activates as in SPD. Only the Champion can swap weapons, and the swap is free. Picking up items counts as resting for Patient Strike and Hold Fast.
- **Cleric in Multiplayer**: Power of Many can empower other players, Holy Lance passes through allies, and Smite can't target allies. Wall of Light doesn't block sight, and each caster keeps one set of walls and one Hallowed Ground.
- **Movement**: A levitating hero crosses chasms and falls if levitation ends over one. Flash and Warp Beacon need a cell you have visited or mapped.
- **Items, Traps & Wells**: The Cracked Spyglass, Shard of Oblivion, Chalice of Blood, Geyser trap, Aqua Brew, Potion of Storm Clouds, cursed-wand geyser and Well of Awareness follow SPD. Rock Armor reduces only attacks, and Earthroot blocks the full amount. The Mage starts in Cloth Armor.

### Fixed
- **Wands**: Cursed wands, the Wand of Corrosion and the Wand of Disintegration no longer crash the game, and the artifact recharge buff now works.
- **Item Comparison**: The item-comparison text is fixed.

### Internal
- Talents are `TalentType` hook classes with a per-hero `TalentList`; game code calls only `talents.fold/fire`, and `test_talent_dispatch_ratchet.py` blocks new talent-point reads outside the owning module. The legacy `TALENT_DEFS` / `TALENT_CLASS_REQ` layer is removed, and subclass mechanics are `BuffType`s.
- Turn-based rooms charge each hero's time with `spend_hero` / `refund_hero_turn` / `_advance_world`; the payload carries `my_time`, `busy_turns` and `due`.
- The Potion of Divine Inspiration is in the admin catalog.

## [1.4.0] - 2026-12-03

### Added
- **Amulet of Yendor & Victory (SPD port)**: Picking up the Amulet opens the SPD Amulet scene for its holder ("Let's call it a day" ends the run as a win, "I'm not done yet" keeps playing); the Amulet is always identified and gains an End action. One Amulet per run: the first victory — choosing to end, or carrying the Amulet up the Floor 1 stairs — ends the run for the whole room. Surviving players get the victory screen ("won" / "ascended", the holder's name and a full score breakdown); dead players see who won the run. Winners' items are identified, the room freezes, and the next player to join gets a fresh game.
- **Ascension Challenge**: On Floor 25, stepping on the entrance while holding the Amulet offers the Amulet's curse. Accepting curses the whole party with a shared Ascension stack counter: each new floor climbed adds stacks, clears the floor's enemies and spawns a stronger wanderer; enemies gain SPD's per-mob stat multipliers and speed up at stack thresholds; kills reduce stacks; shopkeepers flee below Floor 20.
- **Amulet Run Rules**: While carrying the Amulet, Lloyd's Beacon and Teleportation scrolls fail and teleport traps / Fadeleaf no longer change floors; Floor 1 respawns enemies again, the stairs arrow points up, and the music switches to SPD's tense theme (Floor 26 plays the finale until the Amulet is taken).
- **SPD Scoring & Badges**: Run score now uses SPD's formula (exploration, bosses, quests, gold collected). Victory, Champion, Happy End and Pacifist Ascent badges are announced as banners (not persisted).
- **SPD Buff Indicator**: Buff icons now use SPD's small and large icon sheets with tints, fade-out by remaining duration, level text and SPD layout, and no longer cap the number of buffs shown. Clicking a buff opens its SPD name and description; the hero window, mob info and boss bar (now up to 12 buffs) use the same icons. Full English and Russian buff texts.
- **Ported Buffs & Debuffs**: Barkskin, Cape of Thorns, Prismatic Guard, Rock Armor (Wand of Living Earth), Charm, Corrosion, Ooze, Gravity Chaos (cursed wand), Greater Haste, Pin Cushion (thrown weapons stick in the target and drop where it dies), Physical Empower, Challenge Arena, Cleanse, Nature's Power, Lost Inventory, Time Freeze, Foresight, Magical Sight and Vertigo now work as in SPD.

### Changed
- **Speed & Attack Delay**: Slow, Chill and attack delay now scale time as in SPD for both heroes and mobs.
- **Burning**: Duration is 8 turns for every source and extends when reapplied; fire-immune characters are no longer burned by fire.
- **Scrolls & Artifacts**: Scroll of Challenge builds an arena (67% damage taken for 100 turns); Prismatic Image summons a Prismatic Guard; Cape of Thorns charges from damage taken and radiates thorns for 10 + level turns; Talisman of Foresight warns about hidden traps within 3 tiles.
- **Talents & Wands**: Followup Strike marks the enemy for a bonus on the next melee hit; Shuriken's first throw every 20 turns is instant; Seer Shot, Sniper's Mark and Nature's Power bow speed added; Living Earth guardian HP is capped by its rock armor; Wand of Corrosion and Ooze durations follow SPD.
- **Mobs**: Succubus charms on a 1-in-3 chance for 5 turns (broken by the next hit) and gains a barrier; ooze hits apply the Ooze debuff.
- **Vision**: Magical Sight senses through walls within 12 tiles; blind sense radius follows SPD.

### Fixed
- **Drink Sounds**: Every potion, elixir, waterskin and well now plays the drink sound and effect for the drinker (harmful potions were silent), and wells no longer play it twice.
- **Mob Death Cleanup**: Killing a charming mob releases its charm; stuck thrown weapons drop on death.
- **Wand Durations**: Fire, ooze and Living Earth wands no longer use mismatched durations.

### Internal
- Buffs are now `BuffType` hook classes indexed by hook, replacing per-buff `has_buff` branches in combat; potion effects moved to a registry.
- `deploy.sh` refuses to deploy when the top `changelog.js` entry differs from `package.json` (`--allow-stale-changelog` to override); the in-game version comes from `package.json`.

## [1.3.0] - 2026-11-27

### Added
- **Yog-Dzewa Fight (SPD port)**: 1:1 port of Yog-Dzewa, its six fists and the Halls boss arena on Floor 25, running on the SPD act clock in both room modes. Includes telegraphed death-ray beams (more beams as Yog loses HP), the summon loop, invulnerability and HP-floor phases that add fists at the altar, and every fist's own abilities (Burning, Soiled, Rotting, Rusted, Bright and Dark Fist). Yog spawns when the arena seals; entering prompts other players on the floor to join, decliners are sent back to Floor 24 and late arrivals are locked in. The won arena resets in public rooms.
- **Yog-Dzewa Visuals & Audio**: SPD targeted-cell markers, death-ray beams, fist bolts and light rays, altar shadow bursts, spawn tweens, seal flames, Yog/fist/Ripper sprites and death animations, a boss bar that stays on Yog while fists live, silence on Floor 25 until Yog notices someone, and the finale theme after victory.
- **Eye, Scorpio & Ripper Demon (SPD ports)**: Evil Eyes charge their death gaze and fire along the aimed line, hitting everything in its path; Scorpios attack only from range and step back to keep their distance; Ripper Demons telegraph and perform their bleeding leap.
- **Rat King & Ratmogrify**: Talking to the Rat King wakes him; with the Dwarf King's crown and worn armor he offers to trade it for the **Ratmogrify** armor ability (with an option to read about it first). Ratmogrify turns an enemy into a rat for 6 turns (bosses, allies and rats are immune), with its Tier 4 talents Ratsistance, Ratlomacy and Ratforcements; Heroic Energy becomes Ratroic Energy. Rats seen by a Ratmogrify hero turn neutral.
- **Dwarf King Fight (SPD port completed)**: Phase 1 Life Link (multi-link damage sharing) and Teleport Subject with SPD positioning; phase 2 turn-by-turn summon waves (normal and Stronger Bosses), regenerating barrier, and KingDamager barrier damage (including overflow to HP and corrupted/charmed minions); phase 3 summons every turn with Viscosity deferred-damage bleed. Summon pedestals now telegraph inbound minions for the whole delay, and "invulnerable" / "deferred N" status text is shown.
- **Dwarf King Party Prompt**: Entering the throne room with other players on Floor 20 prompts them to join the fight; participants are teleported into the arena.
- **Dwarf King Idle Pacing (real-time)**: While the King is shielded and none of his minions are alive, his turn clock runs 4x faster, so players no longer stand around waiting for the next wave (turn-based mode is unchanged).
- **DM-300 Fidelity Pass**: SPD ability cooldowns, toxic gas cone line-of-sight, supercharged wall breaking, arena sealing displacement, and supercharge yell.
- **Tengu Boss Party Prompt & Teleport**: Unlocking Tengu's cell door on Floor 10 prompts all active players on the floor to join. The initiator can choose to start without decliners or wait. Participating players are teleported horizontally across row y=24 inside the cell (with trap clearance underfoot) while non-participating players remain spectators outside.

### Changed
- **World Systems Run on SPD Turns**: Fire, gases, pylon energy, hallowed ground, foliage, burning, poison, corrosion and ooze now advance once per SPD turn in both room modes (fire previously spread every tick in real time). Bleeding is a port of SPD's Bleeding, and Ooze uses SPD's depth-scaled damage.
- **Turn-Based Mob Timing**: Each mob is charged the SPD time its turn spent, so speed, attack delay and multi-turn actions now matter in turn-based rooms (a speed-2 mob acts twice per round).
- **Mob Melee & Casters**: Mobs melee only within reach (adjacent, Gnoll Exile 2); Warlocks, Shamans and DM-100s hold position while they have a target to zap instead of bump-attacking from range.
- **Light & Roots**: A hero with Light sees at least 6 tiles even on dark floors; rooting is handled uniformly, so Soiled Fist and Duelist roots now actually stop movement and rooted mobs can no longer step.
- **Random Distribution**: `NormalIntRange` now uses SPD's exact formula.

### Fixed
- **Melee Hit Sounds**: The attacker now hears the server's hit sound for every landed blow (with the weapon's own sound and pitch); misses play no hit sound, and surprise hits add SPD's strong-hit sound.
- **Viscosity Glyph**: The deferred part of the damage is now actually dealt over time (it previously worked as plain damage reduction) and is shown as a buff.
- **Evil Eye & Scorpio Loot**: Eyes drop dewdrops, a seed or a runestone, and Scorpios have a 50% chance to drop any potion except Healing and Strength, as in SPD.
- **Yog-Dzewa Awareness**: Yog is always hunting (no sleeping icon), and the boss bar appears only once Yog has seen a hero.
- **Turn-Based Boss Hazards**: Tengu's bombs now go off after 3 turns, DM-300's rockfall lands on the target's next action, and Tengu's blobs and bomb fuses advance correctly in turn-based rooms.
- **Dwarf King Barrier Stalls**: Phase 2 minions killed by allies, armor abilities, wands, or any other cause now always damage the King's barrier, so the next wave can no longer stall.
- **Dwarf King Turn-Based Pacing**: The King now acts once per round in turn-based mode (summons previously took hundreds of turns).
- **Dwarf King Bugs**: King's Crown no longer drops twice; re-entering the arena after victory no longer re-locks the door; a paralysed King no longer uses abilities; King minions no longer drop loot or grant XP; killing the King with deferred damage now grants XP.
- **Warlock Zap Effects**: Warlock bolts (and Wand of Corruption) now render as SPD's dark shadow-particle stream; `ZAP` plays the real zap sound once instead of a synthesized double beep; added the Degrade sound.
- **Turn-Based Diagonal Movement**: Fixed chorded diagonal key handling in turn-based mode to reliably dispatch diagonal steps without unintended cardinal splitting.
- **Generated Contract Types**: Generated entity types now mark every serialized field as required, so the regenerated `entities.ts` typechecks again.
- Cleaned up turn-based test suites and assertions.

## [1.2.0] - 2026-10-08

### Added
- **Turn-Based Game Mode**: Full server-authoritative turn-based mode (`turn_based`) alongside real-time mode. Powered by an SPD-accurate turn scheduler (`TurnScheduler`) that calculates fractional action costs for movement, attacks, item usage, wands, and waiting. Includes turn queue synchronization (`TURN_STATE`), input gating, room creation support, and the `TurnIndicator` HUD component.
- **Turn-Based Mob Brains & Ability Pacing**: Implemented a specialized mob actor hierarchy (`TurnMobActor`, `WallClockGatedMobActor`, `TickCounterMobActor`, `RangedMobActor`, and boss actors) translating real-time cooldowns into turn-based cadences so abilities like Shaman lightning, Goo pump-up, and DM-300 gas venting reliably recur across turns.
- **Boss Arena Layouts**: Overhauled dungeon generation for Caves (DM-300 with power pylons and wire connections), City (Dwarf King throne room with summon pillars), and Halls (Yog-Dzewa altar with elemental fists).
- **Boss Mechanics & Hazards**: Implemented DM-300 pylon supercharging and rockfall hazard indicators (`rockfallTargetedCells`), Dwarf King summon waves and final deferred-damage phase, and Yog-Dzewa fist battles with invulnerability phases.
- **Audio & Visual Effects**: Added `rocks.mp3` sound effect for rockfalls, spark particles, enhanced mob sprite atlas definitions, and refined game over screen.

### Changed
- Boss spawning now includes presence guards to prevent duplicate boss generation when players are present on boss floors.
- Mobs now have authoritative `floor_id` assignment across all spawn paths to ensure proper scheduling on deep floors.

## [1.1.0] - 2026-09-15

### Added
- **Cleric Hero Class**: Ported the Cleric class featuring the unique Holy Tome artifact, spell tier progression (Guiding Light, Sacred Fire, Radiant Radiance, Shield of Faith, Hallowed Ground, Sunray, Smite, Divine Intervention), dedicated talents across tiers 1–4, armor abilities, and class-specific UI.

## [1.0.4] - 2026-09-11

### Added
- **Seeds & Plants System**: Full port of SPD seeds and plants (Firebloom, Icecap, Earthroot, Sorrowmoss, Starflower, Fadeleaf, Rotberry, Sungrass, Blindweed, Stormvine, Dreamfoil, Blandfruit Bush). Plants grow on dungeon tiles, trigger upon being stepped on or hit by thrown items/seeds, creating elemental hazards, buffs, and status effects. Includes `PlantsSynchronizer`, plant inspection UI (`WndInfoPlant`), blooming particle effects, and `plant.mp3` audio.
- **Combat & Attack Cooldown Sync**: Synchronized attack cooldowns (`next_attack_in_ms`) between server and client for melee and ranged attacks with client-side readiness tracking (`isAttackReady`, `consumeAttackCooldown`), preventing desynchronized actions.
- **Instant Hit Effects**: Removed artificial timeout delays (`HIT_CONNECT_DELAY`, `missileDelay`) so hits, damage numbers, blood splatters, and particle effects trigger immediately upon receipt.
- **Choice Dialog Reliability**: Fixed delivery and reconnect re-emission of subclass (Tengu's Mask) and armor ability (King's Crown) choice dialogs over WebSockets.
- **Talent Upgrade Visuals**: Talent upgrade star-bursts are now handled directly by `VisualEffectsManager` upon `TALENT_UPGRADED` event, removing UI component state overhead. Added `TALENT` icon.
- **Audio**: Added dedicated `locked.mp3` sound effect for locked doors and chests.

### Changed
- Backend entity hierarchy cleanup across base entities, consumables, equip, union types, and scroll predicates.
- Wand of Regrowth and Wandmaker quest item integration updated for the new plant system.
- Simplified talent window and tier pane structures.

### Removed
- Legacy `speck_star.png` asset and obsolete tier star indicators in talent panes.
- Deprecated entity methods and redundant imports across backend modules.

## [1.0.2] - 2026-09-06

### Added
- **Backend — Talent System**: Complete talent system overhaul with a new registry-based architecture (`TalentEffectRegistry`, `EffectContext`). Handler modules for on_eat, on_kill, on_potion, on_step, passive stats, and rogue tick. New talents include Hearty Meal, Iron Stomach, Cashed Rations, Empowering Meal, Mystical Meal, Energizing Meal, Invigorating Meal, Cleave, Lethal Momentum, Soul Eater, and Deathly Durability.
- **Backend — Player Tick**: Major refactoring of `player_tick.py` with improved tick logic for player actions, movement validation, and interaction handling.
- **Backend — Movement & Chest**: Enhanced `MovementController` with better block resolution and tick-based movement logic. Complete rewrite of chest handling (`chest.py`) with proper open/close state management and animation support.
- **Backend — AI & Terrain**: Updated Eye and Tengu AI behaviors for improved pathfinding and targeting. Blob overrides (Web, Key Ward, Light Wall, Eternal Fire) now correctly applied during terrain changes.
- **Frontend — Event Dispatcher**: New `GameEventDispatcher` and `defaultEventDispatcher` for clean event-driven architecture replacing inline handlers. Events are now registered via factory functions (`createBossEventHandlers`, `createWorldEventHandlers`, etc.).
- **Frontend — Window Manager**: Complete rewrite of window management with new `WindowManager` class supporting registration, level-based ordering, escape handling with fallback, and subscription-based updates.
- **Frontend — Services & Sync**: New centralized services (`EntityManager`, `GameCallbacks`, `HeroStateSync`, `VisualEffectsManager`, `WorldManager`). Dedicated synchronizers for Environment, Items, Mobs, Players, SelfPlayer, Traps, and Vision replacing the monolithic sync state approach.
- **Frontend — Animation & Rendering**: New `ItemAnimationManager` for handling item animations with proper lifecycle management. Enhanced trap rendering system with new visual effects.
- **Frontend — Combat & Talents**: Major rewrite of combat events with proper state management. New talent query hooks (`useTalentData`, `useTalentUI`, `useTalents`) replacing the old `useTalentFlow` system.
- **Tests**: Added tests for universal spawns (magical sleep), talent registry, tick movement, audio events, bombs, boss pacing, crystal mimic runtime, rest regen, scrolls, sewers runtime, and domain services.

### Changed
- Merged the chore/optimizations PR: performance and code-quality improvements across the backend game engine and frontend, with expanded test coverage for audio events, bombs, boss pacing, crystal mimics, and talent mechanics.
- Audio manager now properly scoped to player movement commands on both frontend and backend.
- WebSocket sync loosened — connection manager and WS handlers updated for more flexible reconnection handling.

### Removed
- Obsolete `useTalentFlow` system replaced by new talent hooks (`useTalentData`, `useTalentUI`, `useTalents`).
- Redundant `onLogClick` handler in input hooks (clicks now pass through game log to canvas automatically).
- Stale collision/line-of-sight data after terrain changes — grid rebuilds immediately on wall destruction, plant growth, and cursed-wand effects.

## [1.0.1] - 2026-09-05

### Added
- **Frontend — Chat**: Fixed chat sizing and behavior (#114). Game log now properly doubles as the player chat panel with correct pointer-events and responsive layout.
- **Backend — Chat**: Fixed direct message echo verification for the origin player (#115) — DMs no longer incorrectly echo back to the sender.

### Changed
- Collected changelogs into a single location (#116). Translation files updated with bilingual (EN/RU) changelog entries.
- Removed hidden entrance doors on floors 1 & 2 for fresh games — doors are now always visible from the start, providing a cleaner first-room experience (#117).

## [1.0.0] - 2026-09-01

### Added
- **Backend — Networking**: Event-driven WebSocket architecture with `WebSocketConnectionManager` and `MessageDispatcher`, replacing the previous vibe-coded WS handling.
- **Backend — Game Engine**: OOP refactoring of game entities including `Player`, `ItemBase` (bombs, consumables, scrolls), and base entity classes into proper object-oriented structures.
- **Backend — Movement System**: Complete movement system overhaul with new `MovementController`, block resolution logic, chest handling, and tick-based player movement.
- **Backend — Serialization**: Enhanced serialization for players, inventory items, and full game state persistence.
- **Frontend — Input System**: New command-based input controller architecture with `KeyActionRegistry`, `DirectionalMoveCommand`, `InventoryToggleCommand`, `QuickslotCommand`, and more.
- **Frontend — Movement Prediction**: Client-side movement prediction with new `MovementPredictor` and `BlockerResolver` for smooth player movement.
- **Frontend — Combat**: Major rewrite of combat events with proper state management and event-driven architecture.
- **Frontend — Animation**: New `HeroAnimationPipeline` for smooth character animations.
- **Tests**: Comprehensive test coverage added for tick movement, inventory system, WS schemas, reconnect cleanup, no-echo events, per-player discovery, and admin tests.

### Changed
- Replaced direct canvas controls with a command-based input architecture on the frontend.
- Refactored all game entities from procedural code to OOP classes in the backend.
- Overhauled the movement system with proper block resolution and tick-based logic.

### Removed
- Obsolete frontend overlays: `AlchemyOverlay`, `DangerIndicator`, `VictoryScreen`, `GameLog`, `ToastOverlay`, `Toolbar`.
- Vibe-coded WebSocket handling flow on both frontend and backend.
- Direct canvas control input methods in favor of the new command system.
