import { TILE_SIZE, ENTITY_LIFT } from '../constants';
import { getEntryDest } from './mobAnimations';
import { spawnForgeSpecks } from './draw/particles';
import AudioManager from '../audio/AudioManager';

// BlacksmithSprite.onComplete: Speck.FORGE x3 at (x + 7, y + 12), EVOKE at 0.2 / distance, rate 0.8.
const FORGE_OFFSET_X = 7;
const FORGE_OFFSET_Y = 12;
const FORGE_COUNT = 3;
const EVOKE_VOLUME = 0.2;
const EVOKE_RATE = 0.8;

const lastLoop = new Map();

export function forgetBlacksmithForge(id) {
  lastLoop.delete(id);
}

export function tickBlacksmithForge({ mob, sel, now, particlesRef, heroPos, entry, audio = AudioManager }) {
  const { fps, frames } = sel.anim;
  const loopIndex = Math.floor((now * fps) / 1000 / frames.length);
  const prev = lastLoop.get(mob.id);
  lastLoop.set(mob.id, loopIndex);
  if (prev === undefined || sel.kind !== 'idle' || loopIndex <= prev) return;

  const dest = getEntryDest(entry);
  const scale = dest.dw / entry.fw;
  const cx = mob.renderPos.x * TILE_SIZE + dest.dx + FORGE_OFFSET_X * scale;
  const cy = mob.renderPos.y * TILE_SIZE - ENTITY_LIFT - (mob.jumpLift || 0) + dest.dy + FORGE_OFFSET_Y * scale;
  spawnForgeSpecks(particlesRef, cx, cy, FORGE_COUNT);

  if (!heroPos) return;
  const distance = Math.max(1, Math.abs(mob.renderPos.x - heroPos.x), Math.abs(mob.renderPos.y - heroPos.y));
  audio.play('EVOKE', EVOKE_RATE, 0, EVOKE_VOLUME / distance);
}
