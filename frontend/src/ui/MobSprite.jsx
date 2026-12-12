import { useEffect, useState } from 'react';
import { getMobEntry, frameSourceRect } from '../rendering/mobAnimations';
import { mobSpriteUrl } from './mobSpriteSheets';

const sheetWidths = new Map();

function useSheetWidth(url) {
  const [, setLoaded] = useState(0);
  useEffect(() => {
    if (!url || sheetWidths.has(url)) return undefined;
    let live = true;
    const img = new Image();
    img.onload = () => {
      sheetWidths.set(url, img.naturalWidth);
      if (live) setLoaded((n) => n + 1);
    };
    img.src = url;
    return () => { live = false; };
  }, [url]);
  return url ? sheetWidths.get(url) ?? null : null;
}

export default function MobSprite({ mob, maxSize = 0, className = '' }) {
  const entry = getMobEntry(mob);
  const url = mobSpriteUrl(mob);
  const sheetWidth = useSheetWidth(url);
  if (!entry || !url || !sheetWidth) return null;
  const { sx, sy } = frameSourceRect(entry, entry.anims.idle?.frames?.[0] ?? 0, sheetWidth);
  const longest = Math.max(entry.fw, entry.fh);
  const k = maxSize > 0 && longest > maxSize ? maxSize / longest : 1;
  const u = (n) => `calc(${n * k} * var(--spd-px))`;
  return (
    <span
      className={`mob-sprite ${className}`}
      style={{
        display: 'inline-block',
        flexShrink: 0,
        width: u(entry.fw),
        height: u(entry.fh),
        backgroundImage: `url(${url})`,
        backgroundRepeat: 'no-repeat',
        backgroundPosition: `${u(-sx)} ${u(-sy)}`,
        backgroundSize: `${u(sheetWidth)} auto`,
        imageRendering: 'pixelated',
      }}
    />
  );
}
