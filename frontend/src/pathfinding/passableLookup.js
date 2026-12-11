import { getTileDescriptor } from '../constants';

export const CHASM_TILE = 33;

export function isLevitating(player) {
  return Boolean(player?.buffs?.some((b) => b.type === 'levitation'));
}

export function isPassable(tileId) {
  return getTileDescriptor(tileId).passable === true;
}
