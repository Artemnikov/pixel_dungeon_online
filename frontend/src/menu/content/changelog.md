## Summary

This release (v1.6.0) replaces the blocky fog of war with soft, rounded line-of-sight edges that fade as your view changes, and makes the game run much more smoothly.

## Key Changes

### Frontend
- **Smooth Fog** — New `rendering/draw/fog.js`: the fog is a cached alpha field at 4 texels per tile with a Gaussian blur and frontier dilation, keeping SPD's per-half wall darkness and clear camera-facing walls. It crossfades over 180 ms when vision changes. Remembered walls use SPD's 60% darkness.
- **Fog Performance** — The fog is drawn as merged rectangles (skipped where clear, nearest-filtered where flat, bilinear where it has a gradient, solid black where fully dark), snapped to device pixels so the result is pixel-identical to a single full draw, from CPU-backed canvases. Fog drawing cost per frame dropped by more than half.
- **Fewer React Re-renders** — Removed the unused `setCamera` state that re-rendered the app every frame. `HeroStateSync` keeps the previous state object when hero stats, inventory, equipment, belongings, quickslot or boss data didn't change, so the per-tick `self_player` updates (buff timers, `stationary_ticks`) no longer re-render the HUD. Dev-mode main-thread time per frame fell from ~19.4 ms to ~11.4 ms.

## Release Version: 1.6.0
