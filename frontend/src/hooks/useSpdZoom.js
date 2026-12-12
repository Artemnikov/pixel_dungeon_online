import { useEffect, useState } from 'react';

export const SPD_ZOOM_LARGE = 3;
export const SPD_ZOOM_SMALL = 2;

export default function useSpdZoom(interfaceSize) {
  const [baseDpr] = useState(() => window.devicePixelRatio || 1);
  const [dpr, setDpr] = useState(() => window.devicePixelRatio || 1);

  useEffect(() => {
    const onResize = () => setDpr(window.devicePixelRatio || 1);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const z = (interfaceSize > 0 ? SPD_ZOOM_LARGE : SPD_ZOOM_SMALL) * (baseDpr / dpr);

  useEffect(() => {
    document.documentElement.style.setProperty('--z', String(z));
  }, [z]);
}
