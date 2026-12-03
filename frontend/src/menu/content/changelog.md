## Summary

This release (v1.4.0) ports SPD's ending: the Amulet of Yendor scene, a room-wide victory flow with SPD scoring and badges, and the Ascension challenge (the Amulet's curse). It also replaces the buff system with SPD-style `BuffType` hooks and SPD's buff indicator, ports about 20 buffs and debuffs, aligns speed, Burning, scrolls, artifacts and several talents with SPD, and fixes the drink sound.

## Key Changes

### Backend
- **Amulet & Victory Flow** — The first Amulet pickup opens the Amulet scene for its holder (end the run or keep playing). There is one Amulet per run, and the first victory (End, or carrying the Amulet up the Floor 1 stairs) ends the run for the whole room. Survivors get `VICTORY` and fallen players get `RUN_ENDED`, both with a score breakdown. Winners' items are identified, the instance freezes (`run_over`), and the next joiner gets a fresh game.
- **Ascension Challenge** — `ASCEND_PROMPT` on the Floor 25 entrance. A party-wide `ascension` buff with a shared stack counter: each new floor climbed adds stacks, wipes hostile mobs and spawns a distant wanderer. Enemies get per-mob stat multipliers and speed up at stack thresholds, kills decay stacks, shopkeepers flee below Floor 20, and scaling depth is fixed at 26.
- **Amulet Run Rules** — Lloyd's Beacon and teleportation scrolls are blocked, and teleport traps and Fadeleaf stay on the current floor. Floor 1 respawns enemies again, and respawn cooldowns follow SPD's Amulet values.
- **SPD Scoring & Badges** — `run_score.py` ports SPD's `calculateScore` (explore percent, bosses, quests, gold collected). Victory, Champion, Happy End and Pacifist Ascent badges are announced through `BADGE_UNLOCKED` and are not persisted.
- **BuffType Refactor** — Buffs are `BuffType` hook classes indexed by hook (`buff_hooks` / `fold_buffs`), replacing `has_buff` ladders and `ATTACK_BUFF_PROCS`. Potion effects moved to the `potion_effects/` registry.
- **Ported Buffs** — Barkskin, Thorns, Prismatic Guard, Rock Armor, Charm, Corrosion, Ooze, Gravity Chaos, Greater Haste, Pin Cushion, Physical Empower, Challenge Arena, Cleanse, Nature's Power, Lost Inventory, Time Freeze, Foresight, Magical Sight and Vertigo. Bleeding, deferred damage and damage-over-time were reworked.
- **SPD Mechanics Alignment**
  - Combat and speed: `char_speed.py` applies SPD time scaling for Slow, Chill and attack delay. Burning lasts 8 turns from every source and stacks by extending, and fire-immune characters aren't burned.
  - Items: the Scroll of Challenge arena, Prismatic Image as Prismatic Guard, the Cape of Thorns rework, and Talisman of Foresight trap warnings.
  - Talents: the Followup Strike mark, instant Shuriken, Seer Shot and Sniper's Mark.
  - Other: Succubus charm, Magical Sight through walls, and the SPD blind-sense radius.
- **Drink Feedback** — `emit_drink` echoes `DRINK` to the drinker for every potion, elixir, waterskin and well, and the double well sound is removed.
- **Buff Icons & Locales** — Buff icon specs are sent to the client. `scripts/export_buff_locales.py` exports SPD buff names and descriptions to en/ru.

### Frontend
- **Victory UI** — `WndAmulet`, `WndAscend`, a reworked `VictoryScreen` (won / ascended, holder name, score breakdown), badge banners, and `victory.ts` event handlers.
- **SPD Buff Indicator** — `BuffIconView` uses the small and large SPD sheets, with tint, fade, level text and SPD layout. There is no longer a buff cap. `WndInfoBuff`, `WndHero`, `WndInfoMob` and `BossHealthBar` (up to 12 buffs) share it.
- **Amulet Music & Navigation** — After the Amulet is taken, the tense theme plays and the stairs arrow points to the entrance. Floor 26 plays the finale until the Amulet is taken.
- **Version** — The in-game version comes from `package.json` (`__APP_VERSION__`).

### Tooling
- **Deploy Guard** — `deploy.sh` aborts when the top `changelog.js` entry differs from `package.json`. Pass `--allow-stale-changelog` to deploy anyway.

## Release Version: 1.4.0
