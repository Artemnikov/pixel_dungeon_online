import { memo, useEffect, useRef, useState } from 'react';
import { SIZE_LARGE, SIZE_SMALL, drawBuffIcon } from './buffIcon';
import { buffSheet, whenSheetLoaded } from './buffSheets';

// A single SPD BuffIcon drawn into its own canvas (WndInfoBuff, WndHero,
// WndInfoMob, boss bar).
function BuffIconView({ effect, large = false, scale = 2, className, title, onClick }) {
  const ref = useRef(null);
  const size = large ? SIZE_LARGE : SIZE_SMALL;
  const sheet = buffSheet(large);
  const [loaded, setLoaded] = useState(() => sheet.complete && sheet.naturalWidth > 0);

  useEffect(() => whenSheetLoaded(sheet, () => setLoaded(true)), [sheet]);

  const { icon, fade, text, kind } = effect;
  const t = effect.tint;
  const hasTint = !!t;
  const [rm, gm, bm, ra, ga, ba] = hasTint ? [t.rm, t.gm, t.bm, t.ra, t.ga, t.ba] : [];
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext('2d');
    if (!ctx || !loaded) return;
    const tint = hasTint ? { rm, gm, bm, ra, ga, ba } : null;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    drawBuffIcon(ctx, sheet, { icon, fade, text, kind, tint }, 0, 0, scale, { large });
  }, [sheet, loaded, icon, fade, text, kind, hasTint, rm, gm, bm, ra, ga, ba, scale, large]);

  return (
    <canvas
      ref={ref}
      width={size * scale}
      height={size * scale}
      className={className}
      title={title}
      onClick={onClick}
      style={{ width: size * scale, height: size * scale, imageRendering: 'pixelated', flexShrink: 0 }}
    />
  );
}

export default memo(BuffIconView);
