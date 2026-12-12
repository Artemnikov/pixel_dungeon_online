export const MASTERY_COORDS = [14, 3];

const CLASS_ITEM_COORDS = {
  warrior: [2, 3],
  mage: [5, 6],
  rogue: [0, 15],
  huntress: [0, 9],
  duelist: [3, 6],
  cleric: [7, 16],
};

const CLASS_ARMOR_COORDS = {
  warrior: [5, 11],
  mage: [6, 11],
  rogue: [7, 11],
  huntress: [8, 11],
  duelist: [9, 11],
  cleric: [10, 11],
};

export function getClassItemCoords(classType) {
  return CLASS_ITEM_COORDS[(classType || '').toLowerCase()] || null;
}

export function getClassArmorCoords(classType) {
  return CLASS_ARMOR_COORDS[(classType || '').toLowerCase()] || null;
}
