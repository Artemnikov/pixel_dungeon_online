const EQUIP_SLOTS = ['weapon', 'secondary_weapon', 'armor', 'artifact', 'misc', 'ring'];

function isBagContainer(item) {
  return Boolean(item && (item.type === 'bag' || item.is_bag || Array.isArray(item.items)));
}

export function collectPlayerItems(belongings) {
  if (!belongings) return [];
  const seen = new Set();
  const result = [];

  const pushItem = (item) => {
    if (!item || !item.id || seen.has(item.id)) return;
    seen.add(item.id);
    result.push(item);
  };

  for (const slot of EQUIP_SLOTS) {
    const equipped = belongings[slot];
    if (equipped && !isBagContainer(equipped)) {
      pushItem(equipped);
    }
  }

  const walkBag = (container) => {
    if (!container || !Array.isArray(container.items)) return;
    for (const child of container.items) {
      if (!child) continue;
      if (isBagContainer(child)) {
        walkBag(child);
      } else {
        pushItem(child);
      }
    }
  };

  walkBag(belongings.backpack);
  return result;
}

export function itemsFromIds(items, ids) {
  if (!Array.isArray(ids) || ids.length === 0) return [];
  const allowed = new Set(ids);
  return items.filter((item) => allowed.has(item.id));
}

export function isSameReforgeIdentity(item, firstItem) {
  return (
    item.type === firstItem.type &&
    (item.kind ?? '') === (firstItem.kind ?? '') &&
    (item.name ?? '') === (firstItem.name ?? '')
  );
}

export function reforgeCandidates(items, reforgeIds, firstItem = null) {
  const listed = itemsFromIds(items, reforgeIds);
  if (!firstItem) return listed;
  return listed.filter((item) => item.id !== firstItem.id && isSameReforgeIdentity(item, firstItem));
}

export function resolveReforgeOrder(item1, item2) {
  if (!item1 || !item2) return null;
  const lvl1 = item1.level ?? 0;
  const lvl2 = item2.level ?? 0;
  if (lvl1 >= lvl2) {
    return { upgraded: item1, consumed: item2 };
  }
  return { upgraded: item2, consumed: item1 };
}
