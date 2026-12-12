import warriorSheet from '../assets/pixel-dungeon/sprites/warrior.png';
import mageSheet from '../assets/pixel-dungeon/sprites/mage.png';
import rogueSheet from '../assets/pixel-dungeon/sprites/rogue.png';
import huntressSheet from '../assets/pixel-dungeon/sprites/huntress.png';
import duelistSheet from '../assets/pixel-dungeon/sprites/duelist.png';
import clericSheet from '../assets/pixel-dungeon/sprites/cleric.png';
import { getCharacterDescriptor, getAvatarCropRect } from '../rendering/characterDescriptors';

const HERO_SHEETS = {
  warrior: warriorSheet,
  mage: mageSheet,
  rogue: rogueSheet,
  huntress: huntressSheet,
  duelist: duelistSheet,
  cleric: clericSheet,
};

const SHEET_W = 256;
const SHEET_H = 128;

export default function HeroAvatar({ classType, armorTier }) {
  const desc = getCharacterDescriptor(classType);
  const sheet = HERO_SHEETS[desc.assetKey] || warriorSheet;
  const crop = getAvatarCropRect(classType, armorTier);
  return (
    <div
      style={{
        flexShrink: 0,
        width: `calc(${crop.sw} * var(--spd-px))`,
        height: `calc(${crop.sh} * var(--spd-px))`,
        backgroundImage: `url(${sheet})`,
        backgroundPosition: `calc(${-crop.sx} * var(--spd-px)) calc(${-crop.sy} * var(--spd-px))`,
        backgroundSize: `calc(${SHEET_W} * var(--spd-px)) calc(${SHEET_H} * var(--spd-px))`,
        imageRendering: 'pixelated',
      }}
    />
  );
}
