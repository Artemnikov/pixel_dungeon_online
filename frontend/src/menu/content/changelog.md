## Summary

This release (v1.6.1) keeps your explored map when you refresh the page, reconnect, or return to a floor you already visited.

## Key Changes

### Backend
- **Explored Map in INIT** — `INIT` now carries `visited`: the hero's per-floor `FloorState.visited` packed as a row-major, LSB-first bitset in base64 (`pack_visited` in `game/visited_cells.py`), sent from both INIT paths in `connection_manager.py`.

### Frontend
- **Restored Fog** — `WorldManager.initFloor` seeds `discovered` from `visited` (`decodeVisited` in `net/services/visitedCells.ts`) instead of clearing it, and applies the same wall-shell expansion as live vision so restored walls render identically.

## Release Version: 1.6.1
