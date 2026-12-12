// Crops a single icon out of the shared icons.png sheet (256x128).
// Frame coordinates taken from core/.../ui/Icons.java.
import iconsUrl from '../assets/pixel-dungeon/interfaces/icons.png';

const ICON_FRAMES = {
  ENTER:    { x: 0,   y: 0,  w: 16, h: 16 },
  GOLD:     { x: 17,  y: 0,  w: 17, h: 16 },
  RANKINGS: { x: 34,  y: 0,  w: 17, h: 16 },
  NEWS:     { x: 68,  y: 0,  w: 16, h: 15 },
  CHANGES:  { x: 85,  y: 0,  w: 15, h: 15 },
  PREFS:    { x: 102, y: 0,  w: 14, h: 14 },
  SHPX:     { x: 119, y: 0,  w: 16, h: 16 },
  JOURNAL:  { x: 136, y: 0,  w: 17, h: 15 },
  CHEVRON:  { x: 240, y: 16, w: 13, h: 10 },
  AUDIO:    { x: 64,  y: 16, w: 14, h: 14 },
  DISPLAY:  { x: 32,  y: 16, w: 16, h: 12 },
  CLOSE:    { x: 80,  y: 32, w: 11, h: 11 },
  TALENT:   { x: 16,  y: 48, w: 13, h: 13 },
  SKULL:      { x: 0,   y: 80, w: 8,  h: 8  },
  BUSY:       { x: 8,   y: 80, w: 8,  h: 8  },
  ARROW:      { x: 128, y: 32, w: 11, h: 11 },
  REPEAT:     { x: 112, y: 32, w: 11, h: 11 },
  SHUFFLE:    { x: 240, y: 32, w: 15, h: 12 },
  EXIT:       { x: 0,   y: 16, w: 15, h: 11 },
  BUFFS:      { x: 64,  y: 48, w: 16, h: 15 },
  CATALOG:    { x: 80,  y: 48, w: 13, h: 16 },
  CHECKED:    { x: 64,  y: 32, w: 12, h: 12 },
  UNCHECKED:  { x: 48,  y: 32, w: 12, h: 12 },
  WARNING:    { x: 32,  y: 32, w: 14, h: 14 },
  INFO:       { x: 16,  y: 32, w: 14, h: 14 },
  LEFTARROW:  { x: 192, y: 16, w: 14, h: 9  },
  RIGHTARROW: { x: 208, y: 16, w: 14, h: 9  },
  ENERGY_SML: { x: 168, y: 88, w: 8,  h: 7  },
  COIN_SML:   { x: 168, y: 80, w: 7,  h: 7  },
  CALENDAR:   { x: 224, y: 16, w: 15, h: 12 },
  PLUS:       { x: 96,  y: 32, w: 11, h: 11 },
};

const SHEET_W = 256;
const SHEET_H = 128;

export default function Icon({ name, scale = 1, className = '', style = {} }) {
  const f = ICON_FRAMES[name];
  if (!f) return null;
  return (
    <span
      className={`opd-icon ${className}`}
      style={{
        display: 'inline-block',
        width: `calc(${f.w * scale} * var(--spd-px))`,
        height: `calc(${f.h * scale} * var(--spd-px))`,
        backgroundImage: `url(${iconsUrl})`,
        backgroundRepeat: 'no-repeat',
        backgroundSize: `calc(${SHEET_W * scale} * var(--spd-px)) calc(${SHEET_H * scale} * var(--spd-px))`,
        backgroundPosition: `calc(${-f.x * scale} * var(--spd-px)) calc(${-f.y * scale} * var(--spd-px))`,
        imageRendering: 'pixelated',
        ...style,
      }}
    />
  );
}
