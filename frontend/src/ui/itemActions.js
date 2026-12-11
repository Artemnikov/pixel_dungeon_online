export const ACTION_KEYS = {
  EQUIP: 'action.equip',
  UNEQUIP: 'action.unequip',
  DROP: 'action.drop',
  THROW: 'action.throw',
  PLANT: 'action.plant',
  DRINK: 'action.drink',
  READ: 'action.read',
  ZAP: 'action.zap',
  IMBUE: 'action.imbue',
  EAT: 'action.eat',
  OPEN: 'action.open',
  AFFIX: 'action.affix',
  DETACH_SEAL: 'action.detachSeal',
  STEALTH: 'action.stealth',
  GHOST_GEAR: 'action.ghostGear',
  SUMMON: 'action.summon',
  DIRECT: 'action.direct',
  WEAR: 'action.wear',
  INSCRIBE: 'action.inscribe',
  IDENTIFY: 'action.identify',
  TIP: 'action.tip',
  CLEAN: 'action.clean',
  UNLOCK: 'action.unlock',
  KEY_REVEAL: 'action.keyReveal',
  END: 'action.endGame',
};

export const actionLabel = (a, t) => {
  const key = ACTION_KEYS[a];
  return key ? t(key) : a;
};

export function orderedActions(item) {
  const actions = [...(item.actions || [])];
  const def = item.default_action;
  if (def && actions.includes(def)) {
    return [def, ...actions.filter(a => a !== def)];
  }
  return actions;
}

export function titleColor(item) {
  if (item.level_known && item.cursed_known && item.cursed) return '#555555';
  if (item.level_known && item.level > 0) return '#44ff44';
  if (item.level_known && item.level < 0) return '#ff4444';
  return '#f1c40f';
}
