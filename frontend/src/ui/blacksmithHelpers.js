const EQUIP_SLOTS = ['weapon', 'secondary_weapon', 'armor', 'artifact', 'misc', 'ring'];

function isBagContainer(item) {
  return Boolean(item && (item.type === 'bag' || item.is_bag || Array.isArray(item.items)));
}

function isWeapon(item) {
  return item?.type === 'weapon';
}

function isArmor(item) {
  return item?.type === 'wearable' || item?.type === 'armor';
}

function isDart(item) {
  if (!item) return false;
  const kind = item.kind || '';
  return kind === 'dart' || kind === 'tipped_dart' || kind.endsWith('_dart');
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

export function isIdentified(item) {
  if (!item) return false;
  if (item.identified === false) return false;
  if (item.level_known === false || item.cursed_known === false) return false;
  if (item.type === 'wand' && item.cur_charge_known === false) return false;
  if (item.identified === true) return true;
  if (!item.level_known) return false;
  if (item.cursed_known !== undefined && !item.cursed_known) return false;
  if (item.type === 'wand' && item.cur_charge_known !== undefined && !item.cur_charge_known) {
    return false;
  }
  return true;
}

export function isUpgradable(item) {
  if (!item) return false;
  if (item.upgradable === false) return false;
  if (item.type === 'artifact' || item.kind === 'artifact') return false;
  if (item.kind === 'spirit_bow') return false;
  if (isDart(item)) return false;
  if (item.kind === 'broken_seal') {
    return (item.level ?? 0) === 0;
  }
  return isWeapon(item) || isArmor(item) || item.type === 'wand' || item.type === 'ring';
}

export function isReforgeEligible(item, firstItem = null) {
  if (!item || !isIdentified(item) || item.cursed || !isUpgradable(item)) {
    return false;
  }
  if (!firstItem) return true;
  if (item.id === firstItem.id) return false;
  return (
    item.type === firstItem.type &&
    (item.kind ?? '') === (firstItem.kind ?? '') &&
    (item.name ?? '') === (firstItem.name ?? '')
  );
}

export function isHardenEligible(item) {
  if (!item || !isIdentified(item) || item.cursed || !isUpgradable(item)) {
    return false;
  }
  if (isWeapon(item)) return !item.enchant_hardened;
  if (isArmor(item)) return !item.glyph_hardened;
  return false;
}

export function isUpgradeEligible(item) {
  if (!item || !isIdentified(item) || item.cursed || !isUpgradable(item)) {
    return false;
  }
  return (item.level ?? 0) < 2;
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
