import { setLightMode } from './blending';
import { TILE_SCALE, TILE_SIZE } from '../../constants';

const GRAVITY = 320;        // px/s^2
const SPREAD = Math.PI / 2; // total cone width (matches bloodBurstA)
const MIN_SPEED = 24;       // px/s
const MAX_SPEED = 96;       // px/s
const MIN_LIFE = 0.35;      // s
const MAX_LIFE = 0.6;       // s
const SPECK_SIZE = 8;

let lastNow = null;

// count is precomputed by the caller (damage-scaled). awayAngle points away
// from the attacker, in radians.
export function spawnBlood(particlesRef, cx, cy, awayAngle, count, color = '#bb0000') {
  for (let i = 0; i < count; i++) {
    const angle = awayAngle + (Math.random() - 0.5) * SPREAD;
    const speed = MIN_SPEED + Math.random() * (MAX_SPEED - MIN_SPEED);
    const life = MIN_LIFE + Math.random() * (MAX_LIFE - MIN_LIFE);
    particlesRef.current.push({
      x: cx,
      y: cy,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 1 + Math.floor(Math.random() * 2), // 1-2 px squares
      color,
      gravity: true,
    });
  }
}

// Healing sparkles, mirroring Speck.HEALING: green specks drifting straight up
// (~20 px/s) over ~1s, no gravity. Spawned spread across the sprite's width.
export function spawnHeal(particlesRef, cx, cy, count, color = '#2ecc71') {
  for (let i = 0; i < count; i++) {
    const life = 0.8 + Math.random() * 0.4;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 14,
      y: cy + (Math.random() - 0.5) * 6,
      vx: (Math.random() - 0.5) * 6,
      vy: -20,
      life,
      maxLife: life,
      size: 1 + Math.floor(Math.random() * 2),
      color,
      gravity: false,
    });
  }
}

// Dust puff, matching Trap's visual poof in the original game (WornDartTrap).
// Neutral gray-brown specks spreading outward with gravity, no directional bias.
export function spawnDust(particlesRef, cx, cy, count = 6, color = '#997a4d') {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 16 + Math.random() * 40;
    const life = 0.3 + Math.random() * 0.3;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 8,
      y: cy + (Math.random() - 0.5) * 8,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 20,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2),
      color,
      gravity: true,
    });
  }
}

// EarthParticle.FALLING (EarthParticle.java:81): small falling earth/dust specks
// raining down from the ceiling on threatened rockfall cells during telegraph.
const EARTH_COLORS = ['#444444', '#55554e', '#666658', '#777766'];
export function spawnFallingEarth(particlesRef, cx, cy, count = 2) {
  if (!particlesRef?.current) return;
  for (let i = 0; i < count; i++) {
    const color = EARTH_COLORS[Math.floor(Math.random() * EARTH_COLORS.length)];
    const life = 0.6 + Math.random() * 0.4;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * (TILE_SIZE * 0.7),
      y: cy - TILE_SIZE / 2 + (Math.random() - 0.5) * 6,
      vx: (Math.random() - 0.5) * 10,
      vy: -5,
      accY: 35,
      life,
      maxLife: life,
      size: 3 + Math.floor(Math.random() * 3),
      color,
      gravity: false,
      centered: true,
      shrink: true,
      angle: (Math.random() - 0.5) * Math.PI * 0.5,
      angularSpeed: (Math.random() - 0.5) * 3,
    });
  }
}

// Speck.ROCK (Speck.java:285 & DelayedRockFall.java:58): bursts of rock chunks
// from specks.png (frame 8) dropping rapidly onto the impacted cell.
export function spawnRockSpecks(particlesRef, cx, cy, count = 10) {
  if (!particlesRef?.current) return;
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const angularSpeed = (Math.random() - 0.5) * 8 * Math.PI;
    const scale = 1.0 + Math.random(); // 1.0 - 2.0 scale (Speck.ROCK scale)
    const lifespan = 0.2 + Math.random() * 0.1;
    const speedY = 120 + Math.random() * 40;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * (TILE_SIZE * 0.6),
      y: cy - (speedY * lifespan) + (Math.random() - 0.5) * 8,
      vx: (Math.random() - 0.5) * 20,
      vy: speedY,
      accY: 0,
      gravity: false,
      angle,
      angularSpeed,
      speckFrame: 8, // Speck.ROCK frame index in specks.png
      scale,
      life: lifespan,
      maxLife: lifespan,
      shrink: false,
    });
  }
}

// Golden crit sparkles, matching a more dramatic version of the original's
// Speck.POSITION effect: wider spread, faster, no gravity, golden color.
export function spawnCritSparkle(particlesRef, cx, cy, count = 12, color = '#ffcc00') {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 48 + Math.random() * 96;
    const life = 0.5 + Math.random() * 0.3;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 12,
      y: cy + (Math.random() - 0.5) * 12,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 30,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2), // 2-3 px squares
      color,
      gravity: false,
    });
  }
}

// Grim shadow burst, mirroring ShadowParticle.UP from the original: dark
// upward-floating specks (no gravity, slow upward drift, fade out).
export function spawnGrimShadow(particlesRef, cx, cy, count = 8, color = '#000000') {
  for (let i = 0; i < count; i++) {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI;
    const speed = 16 + Math.random() * 32;
    const life = 0.6 + Math.random() * 0.4;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 20,
      y: cy + (Math.random() - 0.5) * 20,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 10,
      life,
      maxLife: life,
      size: 3 + Math.floor(Math.random() * 3), // 3-5 px squares
      color,
      gravity: false,
    });
  }
}

// Musical notes floating upward — Speck.NOTE pattern for Scroll of Lullaby.
export function spawnNote(particlesRef, cx, cy, count = 8) {
  for (let i = 0; i < count; i++) {
    const life = 0.7 + Math.random() * 0.5;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 20,
      y: cy + (Math.random() - 0.5) * 8,
      vx: (Math.random() - 0.5) * 8,
      vy: -18 - Math.random() * 12,
      life,
      maxLife: life,
      size: 2,
      color: '#ffffaa',
      gravity: false,
    });
  }
}

// Speck.HEART (specks.png frame 11) rising from a befriended char — SPD's
// emitter().start(Speck.factory(Speck.HEART), 0.2f, 5): five hearts, one
// every 0.2s, drifting up for 1s while fading (am = 1 - p * p).
export function spawnHearts(particlesRef, cx, cy, count = 5) {
  if (!particlesRef?.current) return;
  for (let i = 0; i < count; i++) {
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 8,
      y: cy + (Math.random() - 0.5) * 8,
      vx: Math.random() * 20 - 10,
      vy: -40,
      gravity: false,
      angle: 0,
      angularSpeed: ((Math.random() * 90 - 45) * Math.PI) / 180,
      speckFrame: 11,
      quadraticFade: true,
      delay: i * 0.2,
      life: 1,
      maxLife: 1,
      shrink: false,
    });
  }
}

// Fast outward burst — Speck.SCREAM for Scroll of Rage.
export function spawnScream(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 60 + Math.random() * 80;
    const life = 0.25 + Math.random() * 0.2;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 10,
      y: cy + (Math.random() - 0.5) * 10,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2),
      color: '#ff4422',
      gravity: false,
    });
  }
}

// Upward energy sparkles — EnergyParticle.FACTORY for Scroll of Recharging.
export function spawnEnergy(particlesRef, cx, cy, count = 12) {
  for (let i = 0; i < count; i++) {
    const life = 0.5 + Math.random() * 0.4;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 16,
      y: cy + (Math.random() - 0.5) * 12,
      vx: (Math.random() - 0.5) * 20,
      vy: -30 - Math.random() * 40,
      life,
      maxLife: life,
      size: 1 + Math.floor(Math.random() * 2),
      color: Math.random() < 0.5 ? '#44ccff' : '#aaddff',
      gravity: false,
    });
  }
}

// Bright white specks that fade quickly — Speck.LIGHT for Scroll of Teleportation.
export function spawnLight(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 20 + Math.random() * 50;
    const life = 0.2 + Math.random() * 0.25;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 10,
      y: cy + (Math.random() - 0.5) * 10,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2),
      color: '#ffffff',
      gravity: false,
    });
  }
}

// Gold sparkles drifting upward — Identification effect for Scroll of Identify.
export function spawnIdentify(particlesRef, cx, cy, count = 8) {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 16 + Math.random() * 32;
    const life = 0.6 + Math.random() * 0.4;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 14,
      y: cy + (Math.random() - 0.5) * 14,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 20,
      life,
      maxLife: life,
      size: 2,
      color: '#ffdd44',
      gravity: false,
    });
  }
}

// Upward green specks — Speck.UP for Scroll of Upgrade.
export function spawnUp(particlesRef, cx, cy, count = 6) {
  for (let i = 0; i < count; i++) {
    const life = 0.5 + Math.random() * 0.3;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 14,
      y: cy + (Math.random() - 0.5) * 6,
      vx: (Math.random() - 0.5) * 10,
      vy: -28 - Math.random() * 20,
      life,
      maxLife: life,
      size: 2,
      color: '#55ff88',
      gravity: false,
    });
  }
}

// Purple/magenta sparkles — Speck.CHANGE for Scroll of Transmutation / Metamorphosis.
export function spawnChange(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 36 + Math.random() * 60;
    const life = 0.5 + Math.random() * 0.3;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 12,
      y: cy + (Math.random() - 0.5) * 12,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 15,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2),
      color: Math.random() < 0.5 ? '#cc44ff' : '#ff88ff',
      gravity: false,
    });
  }
}

// White burst — Flare(6, 32) white for Scroll of Remove Curse.
export function spawnCurse(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 30 + Math.random() * 50;
    const life = 0.35 + Math.random() * 0.25;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 8,
      y: cy + (Math.random() - 0.5) * 8,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2),
      color: '#ffffff',
      gravity: false,
    });
  }
}

// Gold outward sparkle burst — Speck.DISCOVER for Scroll of Magic Mapping (secret reveals).
export function spawnDiscover(particlesRef, cx, cy, count = 6) {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 20 + Math.random() * 40;
    const life = 0.3 + Math.random() * 0.3;
    particlesRef.current.push({
      x: cx,
      y: cy,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2,
      color: Math.random() < 0.5 ? '#ffdd44' : '#ffaa00',
      gravity: false,
    });
  }
}

// Dark purple upward smoke — ShadowParticle.UP for Scroll of Upgrade (cursed) / Remove Curse.
export function spawnShadowUp(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const life = 0.8 + Math.random() * 0.4;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 14,
      y: cy + (Math.random() - 0.5) * 6,
      vx: (Math.random() - 0.5) * 16,
      vy: -32 - Math.random() * 16,
      life,
      maxLife: life,
      size: 6,
      color: '#440044',
      gravity: false,
    });
  }
}

// ShadowParticle.MISSILE — trail poured by MagicMissile.SHADOW (Warlock bolt, Wand of Corruption).
export function spawnShadowMissileParticle(particlesRef, x, y) {
  const life = 0.5;
  particlesRef.current.push({
    x,
    y,
    vx: (Math.random() * 2 - 1) * 10,
    vy: (Math.random() * 2 - 1) * 10,
    life,
    maxLife: life,
    size: 12,
    color: '#440044',
    triangleAlphaScale: 2,
    gravity: false,
  });
}

// ShadowParticle.CURSE — dark motes converging on a cell (DK Warlock summon burst).
export function spawnShadowCurse(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const life = 0.5;
    const angle = Math.random() * Math.PI * 2;
    const speed = 32 + Math.random() * 32;
    const vx = Math.cos(angle) * speed;
    const vy = Math.sin(angle) * speed;
    particlesRef.current.push({
      x: cx - vx * life,
      y: cy - vy * life,
      vx,
      vy,
      life,
      maxLife: life,
      size: 16,
      color: '#440044',
      triangleAlphaScale: 2,
      gravity: false,
    });
  }
}

// Red outward burst — Flare(5, 32) red for Scroll of Terror.
export function spawnTerror(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 30 + Math.random() * 50;
    const life = 0.35 + Math.random() * 0.25;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 8,
      y: cy + (Math.random() - 0.5) * 8,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2),
      color: '#ff2200',
      gravity: false,
    });
  }
}

// White splash burst (upward fan with gravity, optional color tint).
export function spawnWhiteSplash(particlesRef, cx, cy, count = 3, color = '#ffffff') {
  for (let i = 0; i < count; i++) {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI;
    const speed = 40 + Math.random() * 40;
    const life = 0.3 + Math.random() * 0.15;
    particlesRef.current.push({
      x: cx, y: cy,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 3,
      color,
      gravity: true,
      additive: true,
    });
  }
}

// Dark-green splash burst — SewerLevel.destroy()'s Splash.at(pos, 0xFF507B5D, 10)
// fired when a REGION_DECO/REGION_DECO_ALT barrel burns.
export function spawnSewerBarrelBurst(particlesRef, cx, cy, count = 10) {
  for (let i = 0; i < count; i++) {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI;
    const speed = 40 + Math.random() * 40;
    const life = 0.3 + Math.random() * 0.15;
    particlesRef.current.push({
      x: cx, y: cy,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 3,
      color: '#507b5d',
      gravity: true,
    });
  }
}

// Green corrosion splash — hit effect for Wand of Corrosion / Staff of Corrosion
export function spawnCorrosionSplash(particlesRef, cx, cy, count = 5) {
  for (let i = 0; i < count; i++) {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI;
    const speed = 30 + Math.random() * 50;
    const life = 0.4 + Math.random() * 0.2;
    particlesRef.current.push({
      x: cx, y: cy,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2 + Math.random() * 2,
      color: Math.random() > 0.5 ? '#88CC00' : '#AADD44',
      gravity: true,
      additive: true,
    });
  }
}

// LeafParticle (effects/particles/LeafParticle.java): shrinking specks tossed
// up and to the side, colored by interpolating between a region's color1/color2
// (ColorMath.random == a single random factor applied uniformly to all 3
// channels, not per-channel). LEVEL_SPECIFIC bursts use the current region's
// pair; GENERAL (used outside any specific level context) uses the fixed
// 0x004400/0x88CC44 default declared on Level.java itself.
const LEAF_LIFESPAN = 1.2;
const LEAF_GENERAL_LO = [0x00, 0x44, 0x00];
const LEAF_GENERAL_HI = [0x88, 0xcc, 0x44];

// SewerLevel/PrisonLevel/CavesLevel/CityLevel/HallsLevel color1/color2 pairs.
export const REGION_LEAF_COLORS = {
  sewers: [[0x48, 0x76, 0x3c], [0x59, 0x99, 0x4a]],
  prison: [[0x6a, 0x72, 0x3d], [0x88, 0x92, 0x4c]],
  caves: [[0x53, 0x4f, 0x3e], [0xb9, 0xd6, 0x61]],
  city: [[0x4b, 0x66, 0x36], [0xf2, 0xf2, 0xf2]],
  halls: [[0x80, 0x15, 0x00], [0xa6, 0x85, 0x21]],
};

function randomLeafColor(lo, hi) {
  const t = Math.random();
  const c = lo.map((v, i) => Math.round(v + (hi[i] - v) * t));
  return `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
}

export function spawnLeaf(particlesRef, cx, cy, count = 4, colorLo = LEAF_GENERAL_LO, colorHi = LEAF_GENERAL_HI) {
  for (let i = 0; i < count; i++) {
    particlesRef.current.push({
      x: cx,
      y: cy,
      vx: (Math.random() - 0.5) * 16,
      vy: -20,
      life: LEAF_LIFESPAN,
      maxLife: LEAF_LIFESPAN,
      size: 2 + Math.random(),
      color: randomLeafColor(colorLo, colorHi),
      accY: 25,
    });
  }
}

// LEVEL_SPECIFIC factory — looks up the given region's color1/color2 pair.
export function spawnLeafForRegion(particlesRef, cx, cy, count, region) {
  const pair = REGION_LEAF_COLORS[region];
  const [lo, hi] = pair || [LEAF_GENERAL_LO, LEAF_GENERAL_HI];
  spawnLeaf(particlesRef, cx, cy, count, lo, hi);
}

// Bone rattle — Speck.RATTLE for Skeleton/Remains opening.
// Bone fragments shoot upward then fall with gravity.
export function spawnBoneRattle(particlesRef, cx, cy, count = 8) {
  for (let i = 0; i < count; i++) {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * 1.2;
    const speed = 40 + Math.random() * 40;
    const life = 0.4 + Math.random() * 0.2;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 8,
      y: cy + (Math.random() - 0.5) * 8,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2 + Math.floor(Math.random() * 2),
      color: '#bbaa88',
      gravity: true,
    });
  }
}

// Coin burst — Speck.COIN for gold drop visual.
// Golden coin specks tossed upward with gravity.
export function spawnCoin(particlesRef, cx, cy, count = 5) {
  for (let i = 0; i < count; i++) {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * 1.0;
    const speed = 40 + Math.random() * 40;
    const life = 0.5 + Math.random() * 0.25;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 6,
      y: cy + (Math.random() - 0.5) * 6,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size: 2,
      color: '#ffdd44',
      gravity: true,
    });
  }
}

// Bomb explosion burst, mirroring BlastParticle.FACTORY from the original: a
// radial spray of bright additive motes flung out from the blast that shrink and
// fade from a hot core color to a darker one. `color`/`colorEnd` tint the blast
// so enhanced bombs read differently (frost cyan, holy gold, arcane violet, ...).
export function spawnBombBlast(particlesRef, cx, cy, count = 24, color = '#FFDD66', colorEnd = '#992200') {
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = 30 + Math.random() * 80;
    const life = 0.3 + Math.random() * 0.35;
    const size = 3 + Math.floor(Math.random() * 3);
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 6,
      y: cy + (Math.random() - 0.5) * 6,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      life,
      maxLife: life,
      size,
      color,
      colorEnd,
      additive: true,
      gravity: false,
    });
  }
}

// ShaftParticle (effects/particles/ShaftParticle.java): upward drifting white light
// shafts with additive blending, expanding from 0 to 4 px wide and 16 to 32 px tall,
// fading in and out with peak alpha 0.5 at midpoint. Used for Sungrass activation,
// Well of Health, and holy/spirit effects.
export function spawnShaft(particlesRef, cx, cy, count = 3) {
  for (let i = 0; i < count; i++) {
    const life = 1.2;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * 8,
      y: cy + (Math.random() - 0.5) * 6,
      vx: 0,
      vy: -6,
      delay: i * 0.15,
      life,
      maxLife: life,
      color: '#ffffff',
      additive: true,
      gravity: false,
      shrink: false,
      isShaft: true,
    });
  }
}

// Tengu's Mask wearing particle effect (Speck.MASK in SPD)
export function spawnMaskSpecks(particlesRef, cx, cy) {
  const count = 20;
  const interval = 0.05;
  const speed = 50 * TILE_SCALE;
  for (let i = 0; i < count; i++) {
    const angleRad = (i * Math.PI) / 5;
    const vx = Math.cos(angleRad) * speed;
    const vy = Math.sin(angleRad) * speed;
    const life = 1.0;
    particlesRef.current.push({
      x: cx + (Math.random() - 0.5) * (4 * TILE_SCALE),
      y: cy - 4 * TILE_SCALE + (Math.random() - 0.5) * (4 * TILE_SCALE),
      vx,
      vy,
      accX: -vx,
      accY: -vy,
      delay: i * interval,
      life,
      maxLife: life,
      angle: angleRad,
      angularSpeed: 2 * Math.PI,
      gravity: false,
      speckFrame: 1,
      scale: TILE_SCALE,
      quadraticFade: true,
      shrink: false,
    });
  }
}

// Speck.FORGE (BlacksmithSprite idle burst): STAR frame thrown into the upper half-plane, pulled down by gravity
export function spawnForgeSpecks(particlesRef, cx, cy, count) {
  for (let i = 0; i < count; i++) {
    const dir = -Math.random() * Math.PI;
    const speed = Math.random() * 64 * TILE_SCALE;
    const life = 0.51;
    particlesRef.current.push({
      x: cx,
      y: cy,
      vx: Math.cos(dir) * speed,
      vy: Math.sin(dir) * speed,
      accX: 0,
      accY: 128 * TILE_SCALE,
      life,
      maxLife: life,
      angle: Math.random() * Math.PI * 2,
      angularSpeed: (Math.random() * 2 - 1) * 2 * Math.PI,
      gravity: false,
      speckFrame: 1,
      scale: TILE_SCALE,
      starFade: true,
      shrink: false,
    });
  }
}

export function advanceAndDrawParticles(ctx, { particlesRef, assetImages, visionRef }) {
  const now = performance.now();
  if (lastNow == null) lastNow = now;
  const dt = Math.min((now - lastNow) / 1000, 0.05);
  lastNow = now;

  const particles = particlesRef?.current;
  if (!particles || particles.length === 0) return;
  const specksImg = assetImages?.specks;
  const visible = visionRef?.current?.visible;

  for (let i = particles.length - 1; i >= 0; i--) {
    const p = particles[i];
    if (p.delay && p.delay > 0) {
      p.delay -= dt;
      continue;
    }
    p.life -= dt;
    if (p.life <= 0) {
      particles.splice(i, 1);
      continue;
    }
    if (p.accX !== undefined) {
      p.vx += p.accX * dt;
    }
    if (p.accY !== undefined) {
      p.vy += p.accY * dt;
    } else if (p.gravity !== false) {
      p.vy += GRAVITY * dt;
    }
    p.x += p.vx * dt;
    p.y += p.vy * dt;
    if (p.angularSpeed !== undefined) {
      p.angle = (p.angle || 0) + p.angularSpeed * dt;
    }
    if (p.jitter) {
      p.x += (Math.random() - 0.5) * p.jitter;
      p.y += (Math.random() - 0.5) * p.jitter;
    }

    const t = p.life / p.maxLife;
    const elapsed = 1 - t;
    let alpha = t;
    if (p.quadraticFade) {
      alpha = 1 - elapsed * elapsed;
    } else if (p.starFade) {
      alpha = elapsed < 0.2 ? elapsed * 5 : t * 1.25;
    } else if (p.isShaft) {
      alpha = t < 0.5 ? t : 1 - t;
    } else if (p.fadeIn) {
      alpha = t > 0.8 ? (1 - t) * 5 : 1;
    }
    const tri = t < 0.5 ? t : 1 - t;
    if (p.triangleAlpha) {
      alpha = Math.sqrt(tri * 0.5);
    }
    if (p.triangleAlphaScale !== undefined) {
      // Triangle in/out alpha peaked at the midpoint, scaled — matches
      // FlowParticle.java's alpha = (p < 0.5f ? p : 1 - p) * 0.6f.
      alpha = tri * p.triangleAlphaScale;
    }
    if (p.shrink !== false && !p.growWithAge && p.speckFrame === undefined) {
      if (p._startSize === undefined) p._startSize = p.size;
      p.size = Math.max(1, p._startSize * t);
    }
    if (p.growWithAge) {
      if (p._startSize === undefined) p._startSize = p.size;
      p.size = Math.max(1, p._startSize * (1 + t));
    }
    if (p.sizeOnAge !== undefined) {
      // Size swells linearly from 0 up to sizeOnAge as the particle ages —
      // matches FlowParticle.java's size((1 - p) * 4f), where p = left/lifespan.
      p.size = (1 - t) * p.sizeOnAge;
    }
    if (p.colorEnd) {
      const r1 = parseInt(p.color.slice(1,3), 16);
      const g1 = parseInt(p.color.slice(3,5), 16);
      const b1 = parseInt(p.color.slice(5,7), 16);
      const r2 = parseInt(p.colorEnd.slice(1,3), 16);
      const g2 = parseInt(p.colorEnd.slice(3,5), 16);
      const b2 = parseInt(p.colorEnd.slice(5,7), 16);
      const r = Math.round(r1 + (r2 - r1) * t);
      const g = Math.round(g1 + (g2 - g1) * t);
      const b = Math.round(b1 + (b2 - b1) * t);
      p.color = `#${r.toString(16).padStart(2,'0')}${g.toString(16).padStart(2,'0')}${b.toString(16).padStart(2,'0')}`;
    }

    // Ambient particles tagged with fovCell (water flow, drain drips) keep
    // advancing but are only drawn while their tile is in FOV — the remake
    // convention of never rendering brighter than the environment, mirroring
    // the original emitters' `visible = heroFOV[pos]`. They resume mid-life
    // if the tile re-enters FOV before they expire.
    if (p.fovCell && visible && !visible.has(p.fovCell)) continue;

    ctx.save();
    if (p.additive) setLightMode(ctx);
    ctx.globalAlpha = Math.max(0, Math.min(1, alpha));
    if (p.speckFrame !== undefined && specksImg) {
      const scale = (p.scale || 1) * (p.starFade ? t : 1);
      const destSize = SPECK_SIZE * scale;
      ctx.translate(Math.round(p.x), Math.round(p.y));
      if (p.angle) ctx.rotate(p.angle);
      ctx.drawImage(
        specksImg,
        p.speckFrame * SPECK_SIZE, 0, SPECK_SIZE, SPECK_SIZE,
        -destSize / 2, -destSize / 2, destSize, destSize
      );
    } else if (p.isShaft) {
      ctx.fillStyle = p.color;
      const width = Math.max(1, (1 - t) * 4);
      const height = 16 + (1 - t) * 16;
      ctx.fillRect(Math.round(p.x - width / 2), Math.round(p.y - height / 2), Math.round(width), Math.round(height));
    } else {
      ctx.fillStyle = p.color || '#ffffff';
      const ps = p.size ?? 2;
      if (p.centered) {
        // Centered pixel-square (PseudoPixel origin 0.5,0.5) with optional
        // rotation — used by FlowParticle's spinning specks.
        ctx.translate(Math.round(p.x), Math.round(p.y));
        if (p.angle) ctx.rotate(p.angle);
        ctx.fillRect(-ps / 2, -ps / 2, ps, ps);
      } else {
        ctx.fillRect(Math.round(p.x), Math.round(p.y), ps, ps);
      }
    }
    ctx.restore();
  }
}
