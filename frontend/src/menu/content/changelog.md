## Summary

This release (v1.6.2) makes mob visuals match Shattered Pixel Dungeon: SPD's short alert icons, SPD-sized health bars placed above each sprite, and animations rebuilt from SPD's sprite data.

## Key Changes

### Frontend
- **SPD Mob Animations** — new `rendering/mobAnimations.js` table transcribed from SPD `sprites/*Sprite.java` (absolute TextureFilm frames, fps, loop; SPD `worldToCamera` placement with perspectiveRaise) replaces the per-mob `getXxxFrame` functions and name chains in `rendering/mobs.js` / `draw/mobs.js` and the unused `mobSpriteAtlas.js`.
- **Attack Durations** — attack/zap durations in `net/events/combat.ts`, `boss.ts` and `yog.ts` come from the table via `getMobAttackDuration`.
- **Health Bars** — `draw/charHealth.js` and `draw/targetHealthIndicator.js` follow SPD `CharHealthIndicator` / `TargetHealthIndicator` geometry from `getMobSpriteRect`.
- **Emo Icons** — follow `EmoIcon.java` anchors and pulse; permanent "!" / "?" text is gone.

## Release Version: 1.6.2
