## Summary

This release (v1.6.3) makes tapping a far cell perform the SPD hero action on arrival and adds a "Your turn" badge for turn-based rooms.

## Key Changes

### Backend
- **Hero Actions** — new `game/hero_action.py` resolves a `TAP_CELL {x, y}` intent once (SPD `Hero.handle`), re-paths toward the target every step (`Hero.getCloser`) and performs it on arrival (`Hero.act`): NPC dialog, one attack on a hostile, ally swap/warp, alchemy window via the new `OPEN_ALCHEMY` event. Applies to realtime and turn rooms.
- **Turn Walk Interrupts** — turn-mode walk interrupts are keyed on mob ids, so a visible hostile moving no longer cancels a walk or chase.

### Frontend
- **TAP_CELL** — the client sends `TAP_CELL {x, y}` instead of a client-computed `PATH_STEPS`; client BFS pathfinding and `MovementPredictor` are removed.
- **Your Turn Badge** — desktop badge above the chat in turn-based rooms, shown only when the server waits for your input.

## Release Version: 1.6.3
