const tileKey = (pos) => `${Math.round(pos.x)},${Math.round(pos.y)}`;

const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

export function getVisibleHostiles({ mobs, players, visible, myId, myFaction }) {
  if (!visible) return [];
  const hostileMobs = Object.values(mobs || {}).filter(m =>
    m.is_alive !== false && (m.faction || 'dungeon') !== myFaction && m.renderPos && visible.has(tileKey(m.renderPos))
  );
  const hostilePlayers = Object.values(players || {}).filter(p =>
    p.id !== myId && p.is_alive !== false && !p.is_downed && (p.faction || 'player') !== myFaction && p.renderPos && visible.has(tileKey(p.renderPos))
  );
  return [...hostileMobs.sort(byId), ...hostilePlayers.sort(byId)];
}

export function nextCycleTarget(list, lastId) {
  if (!list || list.length === 0) return null;
  const idx = list.findIndex(e => e.id === lastId);
  if (idx === -1) return list[0];
  return list[(idx + 1) % list.length];
}
