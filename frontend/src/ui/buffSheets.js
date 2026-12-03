import buffsImg from '../assets/pixel-dungeon/interfaces/buffs.png';
import largeBuffsImg from '../assets/pixel-dungeon/interfaces/large_buffs.png';

// One decoded Image per SPD buff sheet, shared by the HUD loader
// (useAssetImages) and every BuffIconView, so tint caches are shared too.
const sheets = {};

export function buffSheet(large) {
  const key = large ? 'large' : 'small';
  if (!sheets[key]) {
    const img = new Image();
    img.src = large ? largeBuffsImg : buffsImg;
    sheets[key] = img;
  }
  return sheets[key];
}

export function whenSheetLoaded(img, onLoad) {
  if (img.complete && img.naturalWidth) {
    onLoad(img);
    return () => {};
  }
  const handler = () => onLoad(img);
  img.addEventListener('load', handler);
  return () => img.removeEventListener('load', handler);
}
