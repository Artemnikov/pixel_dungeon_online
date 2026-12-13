import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import {
  MOB_ANIMATION_ENTRIES,
  MOB_SHEET_FILES,
  animationDuration,
  getMobAnimations,
  getMobAttackDuration,
  getMobDeathDuration,
  getMobDeathFrame,
  getMobEntry,
  getMobFrame,
  getMobSpriteRect,
  pickAttackKind,
  selectMobAnimation,
} from './mobAnimations';
import { ENTITY_LIFT, TILE_SIZE } from '../constants';

const SPRITES_DIR = join(dirname(fileURLToPath(import.meta.url)), '../assets/pixel-dungeon/sprites');

const pngSize = (file) => {
  const header = readFileSync(join(SPRITES_DIR, file)).subarray(0, 24);
  return { w: header.readUInt32BE(16), h: header.readUInt32BE(20) };
};

const mob = (name, extra = {}) => ({ id: 'm', name, renderPos: { x: 3, y: 4 }, ...extra });

test('every entry maps to a sheet and its frame indices fit the TextureFilm grid', () => {
  assert.ok(MOB_ANIMATION_ENTRIES.size > 60);
  for (const entry of MOB_ANIMATION_ENTRIES.values()) {
    const file = MOB_SHEET_FILES[entry.sheet];
    assert.ok(file, `${entry.id}: no sheet file for ${entry.sheet}`);
    const { w, h } = pngSize(file);
    const cells = Math.floor(w / entry.fw) * Math.floor(h / entry.fh);
    const sets = [entry.anims, ...Object.values(entry.variants || {})];
    for (const anims of sets) {
      for (const [name, anim] of Object.entries(anims)) {
        assert.ok(anim.frames.length > 0, `${entry.id}.${name} has no frames`);
        for (const f of anim.frames) {
          assert.ok(Number.isInteger(f) && f >= 0 && f < cells, `${entry.id}.${name} frame ${f} outside ${cells} cells of ${file}`);
        }
      }
    }
    for (const required of ['idle', 'run', 'die']) {
      assert.ok(entry.anims[required], `${entry.id} lacks ${required}`);
    }
  }
});

test('Rat slices 16x15 frames from rat.png', () => {
  const rat = getMobEntry(mob('Rat'));
  assert.equal(rat.fw, 16);
  assert.equal(rat.fh, 15);
  assert.deepEqual(pngSize('rat.png'), { w: 256, h: 64 });
  assert.deepEqual(rat.anims.attack.frames, [2, 3, 4, 5, 0]);
  assert.equal(getMobEntry(mob('Ratmogrified Mob', { mob_type: 'transmog_rat' })).id, 'Rat');
});

test('column offset families follow the SPD constructors', () => {
  assert.deepEqual(getMobEntry(mob('Fetid Rat')).anims.idle.frames, [32, 32, 32, 33]);
  assert.deepEqual(getMobEntry(mob('Great Crab')).anims.attack.frames, [39, 40, 41]);
  assert.equal(getMobEntry(mob('Great Crab')).anims.run.fps, 10);
  assert.deepEqual(getMobEntry(mob('Gnoll Trickster')).anims.run.frames, [46, 47, 48, 49]);
  assert.deepEqual(getMobEntry(mob('Frost Elemental')).anims.idle.frames, [28, 29, 30]);
  assert.deepEqual(getMobEntry(mob('Senior')).anims.run.frames, [28, 29, 30, 31, 32, 33]);
});

test('attack duration is frames / fps', () => {
  for (const entry of MOB_ANIMATION_ENTRIES.values()) {
    const m = mob(entry.id);
    for (const kind of ['attack', 'zap', 'kick', 'stab']) {
      const anim = getMobAnimations(entry, m)[kind];
      if (!anim || !(anim.fps > 0)) continue;
      assert.equal(getMobAttackDuration(m, kind), (anim.frames.length / anim.fps) * 1000);
    }
  }
  assert.equal(Math.round(getMobAttackDuration(mob('Rat'))), 333);
  assert.equal(getMobAttackDuration(mob('Gnoll')), 250);
  assert.equal(Math.round(getMobAttackDuration(mob('DM-300'), 'zap')), 267);
});

test('selector priority: attack beats run beats idle', () => {
  const now = 5000;
  const moving = mob('Gnoll', { targetPos: { x: 4, y: 4 } });
  assert.equal(selectMobAnimation(mob('Gnoll'), {}, now).kind, 'idle');
  assert.equal(selectMobAnimation(moving, {}, now).kind, 'run');
  const attacking = { m: { attackUntil: now + 100 } };
  assert.equal(selectMobAnimation(moving, attacking, now).kind, 'attack');
  assert.equal(selectMobAnimation(moving, { m: { attackUntil: now - 1 } }, now).kind, 'run');
  assert.equal(selectMobAnimation(moving, { m: { zapUntil: now + 100, attackUntil: now + 100 } }, now).kind, 'attack');
  assert.equal(selectMobAnimation(mob('DM-100', { targetPos: { x: 4, y: 4 } }), { m: { zapUntil: now + 100 } }, now).kind, 'zap');
});

test('attack plays once from its first frame and holds the last', () => {
  const now = 10_000;
  const rat = mob('Rat');
  const dur = getMobAttackDuration(rat);
  const state = { m: { attackUntil: now + dur } };
  assert.equal(getMobFrame(rat, state, now), 2);
  assert.equal(getMobFrame(rat, state, now + dur * 0.5), 4);
  assert.equal(getMobFrame(rat, state, now + dur - 1), 0);
});

test('idle and run loop at their SPD frame rates', () => {
  const rat = mob('Rat');
  assert.deepEqual([0, 500, 1000, 1500, 2000].map((t) => getMobFrame(rat, {}, t + 1)), [0, 0, 0, 1, 0]);
  const running = mob('Rat', { targetPos: { x: 4, y: 4 } });
  assert.deepEqual([0, 100, 200, 300, 400, 500].map((t) => getMobFrame(running, {}, t + 1)), [6, 7, 8, 9, 10, 6]);
});

test('die holds its last frame', () => {
  for (const entry of MOB_ANIMATION_ENTRIES.values()) {
    const m = mob(entry.id);
    const die = getMobAnimations(entry, m).die;
    const last = die.frames[die.frames.length - 1];
    const dur = getMobDeathDuration(m);
    assert.equal(getMobDeathFrame(m, 0), die.frames[0]);
    assert.equal(getMobDeathFrame(m, dur + 5000), last);
  }
  assert.equal(getMobDeathDuration(mob('Rat')), 400);
  assert.deepEqual([0, 100, 200, 300, 900].map((t) => getMobDeathFrame(mob('Rat'), t)), [11, 12, 13, 14, 14]);
});

test('variants: DM-300 enraged, Armored Statue tier, Rat King crown, Pylon activation', () => {
  assert.deepEqual(getMobAnimations(getMobEntry(mob('DM-300')), mob('DM-300', { supercharged: true })).idle.frames, [10, 11]);
  assert.deepEqual(getMobAnimations(getMobEntry(mob('DM-300')), mob('DM-300')).idle.frames, [0, 1]);
  const statue = getMobEntry(mob('Armored Statue'));
  assert.deepEqual(getMobAnimations(statue, mob('Armored Statue', { armor_tier: 3 })).run.frames, [45, 46, 47, 48, 49, 50]);
  assert.deepEqual(getMobAnimations(statue, mob('Armored Statue', { armor_tier: 3 })).die.frames, [11, 12, 13, 14, 15, 15]);
  const king = getMobEntry(mob('Rat King'));
  assert.deepEqual(getMobAnimations(king, mob('Rat King'), { ratmogrify: true }).idle.frames, [24, 24, 24, 25]);
  assert.deepEqual(getMobAnimations(getMobEntry(mob('Pylon')), mob('Pylon', { activated: true })).idle.frames, [1]);
});

test('mimic hides until revealed; Ebony hides translucent when stealthy', () => {
  const hidden = selectMobAnimation(mob('Mimic', { disguised: true }), {}, 0);
  assert.equal(hidden.kind, 'hiding');
  assert.equal(selectMobAnimation(mob('Mimic', { disguised: false }), {}, 0).kind, 'idle');
  const ebony = selectMobAnimation(mob('Ebony Mimic', { disguised: true, stealthy: true }), {}, 0);
  assert.equal(ebony.kind, 'advancedHiding');
  assert.equal(ebony.alpha, 0.2);
});

test('charge, pump and leap states come from the table', () => {
  const now = 1000;
  assert.equal(selectMobAnimation(mob('DM-300'), { m: { chargeUntil: now + 50 } }, now).kind, 'charge');
  assert.equal(selectMobAnimation(mob('Goo'), { m: { pumpUntil: now + 50 } }, now).kind, 'pump');
  assert.equal(selectMobAnimation(mob('Ripper Demon', { jumpLift: 4 }), {}, now).frame, 12);
  assert.equal(selectMobAnimation(mob('Evil Eye'), { m: { chargeUntil: now + 50, attackUntil: now + 50 } }, now).kind, 'attack');
});

test('attack alternatives: ripper alternates, monk kicks by chance', () => {
  const rip = mob('Ripper Demon');
  assert.equal(pickAttackKind(rip, 'attack'), 'stab');
  assert.equal(pickAttackKind(rip, 'stab'), 'attack');
  assert.equal(pickAttackKind(mob('Gnoll'), 'attack'), 'attack');
  const origRandom = Math.random;
  try {
    Math.random = () => 0.1;
    assert.equal(pickAttackKind(mob('Monk')), 'kick');
    Math.random = () => 0.9;
    assert.equal(pickAttackKind(mob('Monk')), 'attack');
  } finally {
    Math.random = origRandom;
  }
  const stab = selectMobAnimation(rip, { m: { attackUntil: 1100, attackKind: 'stab' } }, 1000);
  assert.deepEqual(stab.anim.frames, [0, 9, 11, 9]);
});

test('sprites are centred and bottom-aligned like CharSprite.worldToCamera', () => {
  const rat = getMobSpriteRect(mob('Rat'));
  assert.deepEqual(rat, { x: 3 * TILE_SIZE, y: 4 * TILE_SIZE - ENTITY_LIFT + 2, w: 32, h: 30 });
  const gnoll = getMobSpriteRect(mob('Gnoll'));
  assert.deepEqual(gnoll, { x: 3 * TILE_SIZE + 4, y: 4 * TILE_SIZE - ENTITY_LIFT + 2, w: 24, h: 30 });
  const spinner = getMobSpriteRect(mob('Spinner'));
  assert.equal(spinner.y, 4 * TILE_SIZE - ENTITY_LIFT + 12);
  const lifted = getMobSpriteRect(mob('Rat', { jumpLift: 5 }));
  assert.equal(lifted.y, rat.y - 5);
  for (const entry of MOB_ANIMATION_ENTRIES.values()) {
    const r = getMobSpriteRect(mob(entry.id));
    assert.equal(r.x + r.w / 2, 3 * TILE_SIZE + TILE_SIZE / 2, `${entry.id} is horizontally centred`);
  }
});

test('animationDuration ignores fps-less animations', () => {
  assert.equal(animationDuration({ fps: 0, frames: [0], loop: true }), 0);
  assert.equal(animationDuration({ fps: 10, frames: [0, 1, 2], loop: false }), 300);
});

test('Blacksmith quest mobs: variants, HP degradation, recovering crumple, rock armor, scale', () => {
  assert.equal(getMobEntry(mob('Blacksmith')).id, 'Troll Blacksmith');
  assert.deepEqual(getMobEntry(mob('Troll Blacksmith')).anims.idle.frames, [0, 0, 0, 0, 0, 0, 0, 1, 2, 2, 2, 3]);

  const spireEntry = getMobEntry(mob('Crystal Spire'));
  assert.equal(spireEntry.raise, 7);
  assert.equal(spireEntry.noFlip, true);
  assert.deepEqual(getMobAnimations(spireEntry, mob('Crystal Spire', { color_variant: 0, hp: 300, max_hp: 300 })).idle.frames, [0]);
  assert.deepEqual(getMobAnimations(spireEntry, mob('Crystal Spire', { color_variant: 1, hp: 210, max_hp: 300 })).idle.frames, [6]);
  assert.deepEqual(getMobAnimations(spireEntry, mob('Crystal Spire', { color_variant: 2, hp: 120, max_hp: 300 })).idle.frames, [12]);
  assert.deepEqual(getMobAnimations(spireEntry, mob('Crystal Spire', { color_variant: 2, hp: 50, max_hp: 300 })).idle.frames, [13]);
  assert.deepEqual(getMobAnimations(spireEntry, mob('Crystal Spire', { color_variant: 2, hp: 50, max_hp: 300 })).die.frames, [14]);

  const wispEntry = getMobEntry(mob('Crystal Wisp'));
  assert.equal(wispEntry.noFlip, true);
  assert.deepEqual(getMobAnimations(wispEntry, mob('Crystal Wisp', { color_variant: 0 })).idle.frames, [0]);
  assert.deepEqual(getMobAnimations(wispEntry, mob('Crystal Wisp', { color_variant: 1 })).idle.frames, [13]);
  assert.deepEqual(getMobAnimations(wispEntry, mob('Crystal Wisp', { color_variant: 2 })).idle.frames, [26]);

  const guardianEntry = getMobEntry(mob('Crystal Guardian'));
  assert.equal(guardianEntry.scale, 1.25);
  assert.deepEqual(getMobAnimations(guardianEntry, mob('Crystal Guardian', { color_variant: 1 })).idle.frames, [21, 21, 21, 21, 21, 22, 22]);
  assert.deepEqual(getMobAnimations(guardianEntry, mob('Crystal Guardian', { color_variant: 2 })).idle.frames, [42, 42, 42, 42, 42, 43, 43]);
  const crumpled = selectMobAnimation(mob('Crystal Guardian', { color_variant: 1, recovering: true }), {}, 5000);
  assert.equal(crumpled.kind, 'crumple');
  assert.equal(crumpled.frame, 36);

  const geoEntry = getMobEntry(mob('Gnoll Geomancer'));
  assert.equal(geoEntry.scale, 1.25);
  assert.deepEqual(getMobAnimations(geoEntry, mob('Gnoll Geomancer', { rock_armor: 0 })).idle.frames, [0, 0, 0, 1, 0, 0, 1, 1]);
  assert.deepEqual(getMobAnimations(geoEntry, mob('Gnoll Geomancer', { rock_armor: 50 })).idle.frames, [21, 21, 21, 22, 21, 21, 22, 22]);
  assert.equal(getMobAnimations(geoEntry, mob('Gnoll Geomancer', { rock_armor: 50 })).idle.fps, 1);

  assert.equal(getMobEntry(mob('Gnoll Guard')).fh, 16);
  assert.equal(getMobEntry(mob('Gnoll Sapper')).fh, 15);
  assert.ok(getMobEntry(mob('Gnoll Sapper')).anims.zap);
});
