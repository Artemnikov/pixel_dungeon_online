<p align="center">
  <img src="frontend/public/og-image.png" width="96" alt="Online Pixel Dungeon" />
</p>

<h1 align="center">Online Pixel Dungeon</h1>

<p align="center">
  A multiplayer roguelike dungeon crawler built on <b>Shattered Pixel Dungeon</b>.<br/>
  25 floors across 5 regions, all 6 hero classes, real-time or turn-based rooms — jump in from your browser.
</p>

<p align="center">
  <i>Developed using AI coding agents.</i>
</p>

<p align="center">
  <a href="https://github.com/Artemnikov/pixel_dungeon_online/releases/latest"><img src="https://img.shields.io/github/v/release/Artemnikov/pixel_dungeon_online" alt="Latest release"></a>
  <a href="LICENSE.txt"><img src="https://img.shields.io/badge/license-GPLv3-blue.svg" alt="License"></a>
</p>

<p align="center">
  <b>🎮 <a href="https://frontend-toqfublnha-ew.a.run.app">Play now — no download, no account</a></b>
</p>

## Features

- **Real-time & turn-based rooms** — play on a shared 40 Hz real-time server clock, or host an experimental turn-based room powered by an SPD-accurate turn scheduler with a configurable turn timer
- **Public or private rooms** — drop into the shared public dungeon, or create a named (optionally password-protected) group room with optional **Dungeon Faction (PvP)**
- **All 6 SPD hero classes** — Warrior, Mage, Rogue, Huntress, Duelist, and Cleric with subclasses, talent trees, and armor abilities (including Ratmogrify) — plus playable dungeon monsters (Gnoll Scout, Skeleton, Thief, Marsupial Rat, Necromancer) when PvP is enabled
- **Full 25-floor descent & Ascension** — Sewers → Prison → Caves → City → Halls, with bosses every 5th floor (Goo, Tengu, DM-300, Dwarf King, Yog-Dzewa), party boss-arena prompts, the Amulet of Yendor victory flow, and the optional Ascension Challenge back to Floor 1
- **Faithful SPD mechanics** — traps, alchemy, seeds & plants, wands, rings, artifacts, tipped darts, status effects, difficulty presets, and Stronger Bosses modeled closely on upstream SPD
- **Multiplayer survival** — Ankh resurrection, owner-only Lost Backpack recovery on death, in-game chat, and the Adventurer's Guide
- **Localized UI** — available in English and Russian

## Stack

- **Frontend:** React 19 + Vite, HTML5 Canvas rendering
- **Backend:** Python, FastAPI, WebSockets, 40 Hz real-time loop & SPD turn scheduler

## Running locally

```bash
docker compose up
```

- Frontend: http://localhost:3000
- Backend: http://localhost:8081

## Credits

Based on [Shattered Pixel Dungeon](https://github.com/00-Evan/shattered-pixel-dungeon)
by Evan Debenham, itself based on Pixel Dungeon by Oleg Dolya.
Licensed under GPLv3.
