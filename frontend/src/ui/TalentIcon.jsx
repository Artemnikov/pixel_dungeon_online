import { getTalentIconIndex } from '../data/talentIcons';

const ICON_SIZE = 16;
const COLS = 32;
const SHEET_W = 512;
const SHEET_H = 128;

const units = (n) => `calc(${n} * var(--spd-px))`;

export default function TalentIcon({ talentId, iconIndex, className, alpha, classType, armorAbility }) {
  const idx = iconIndex ?? getTalentIconIndex(talentId, classType, armorAbility);
  const col = idx % COLS;
  const row = Math.floor(idx / COLS);

  return (
    <div
      className={`talent-icon ${className || ''}`}
      style={{
        width: units(ICON_SIZE),
        height: units(ICON_SIZE),
        backgroundImage: 'url(/assets/talent_icons.png)',
        backgroundPosition: `${units(-col * ICON_SIZE)} ${units(-row * ICON_SIZE)}`,
        backgroundSize: `${units(SHEET_W)} ${units(SHEET_H)}`,
        imageRendering: 'pixelated',
        opacity: alpha ?? 1,
        flexShrink: 0,
      }}
    />
  );
}
