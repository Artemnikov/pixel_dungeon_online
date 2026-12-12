import { getMobEntry, MOB_SHEET_FILES } from '../rendering/mobAnimations';

const SHEET_URLS = import.meta.glob('../assets/pixel-dungeon/sprites/*.png', { eager: true, query: '?url', import: 'default' });

export function mobSpriteUrl(mob) {
  const entry = getMobEntry(mob);
  return entry ? SHEET_URLS[`../assets/pixel-dungeon/sprites/${MOB_SHEET_FILES[entry.sheet]}`] ?? null : null;
}

export function hasMobSprite(mob) {
  return mobSpriteUrl(mob) !== null;
}
