export function isLevitating(player) {
  return Boolean(player?.buffs?.some((b) => b.type === 'levitation'));
}
