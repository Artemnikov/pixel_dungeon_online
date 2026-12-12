import { useEffect, useState, useCallback, useRef, memo } from 'react';
import useRegisterWindow from '../game/window/useRegisterWindow';
import { WindowLevel } from '../game/window/WindowTypes';
import Icon from '../menu/Icon';

import sewersSplash from '../assets/pixel-dungeon/splashes/sewers.jpg';
import prisonSplash from '../assets/pixel-dungeon/splashes/prison.jpg';
import cavesSplash from '../assets/pixel-dungeon/splashes/caves.jpg';
import citySplash from '../assets/pixel-dungeon/splashes/city.jpg';
import hallsSplash from '../assets/pixel-dungeon/splashes/halls.jpg';

const SPLASH = {
  0: sewersSplash,
  1: sewersSplash,
  6: prisonSplash,
  11: cavesSplash,
  16: citySplash,
  21: hallsSplash,
};

function LoreOverlay({ depth, body, onContinue }) {
  const [phase, setPhase] = useState('enter');
  const dismissed = useRef(false);
  const overlayRef = useRef(null);
  const onContinueRef = useRef(onContinue);

  useEffect(() => { onContinueRef.current = onContinue; });
  useEffect(() => {
    const raf = requestAnimationFrame(() => setPhase('visible'));
    return () => cancelAnimationFrame(raf);
  }, []);

  const handleDismiss = useCallback(() => {
    if (dismissed.current) return;
    dismissed.current = true;
    setPhase('exit');
  }, []);

  useRegisterWindow({
    id: 'lore-overlay',
    level: WindowLevel.SYSTEM,
    onClose: handleDismiss,
  });

  useEffect(() => {
    if (phase !== 'exit') return;
    const el = overlayRef.current;
    const handler = (e) => {
      if (e.propertyName === 'opacity') onContinueRef.current();
    };
    el?.addEventListener('transitionend', handler);
    return () => el?.removeEventListener('transitionend', handler);
  }, [phase]);

  useEffect(() => {
    const handler = (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        handleDismiss();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [handleDismiss]);

  const splashSrc = SPLASH[depth] || sewersSplash;
  const paragraphs = body.split('\n');

  return (
    <div
      ref={overlayRef}
      onClick={phase === 'enter' ? undefined : handleDismiss}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: WindowLevel.SYSTEM,
        opacity: phase === 'visible' ? 1 : 0,
        transition: 'opacity 0.5s ease-in-out',
        pointerEvents: phase === 'exit' ? 'none' : 'auto',
        background: '#000',
      }}
    >
      <img
        src={splashSrc}
        alt=""
        style={{
          position: 'absolute',
          inset: 0,
          width: '100%',
          height: '100%',
          objectFit: 'cover',
        }}
      />

      <div className="lore-dim" />

      <div style={{
        position: 'absolute',
        inset: 0,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        pointerEvents: 'none',
      }}>
        <div className="lore-card spd-window" onClick={(e) => e.stopPropagation()}>
          {paragraphs.map((p, i) => (
            <p key={i} className="lore-text spd-text">{p}</p>
          ))}

          <div className="lore-actions">
            <button className="lore-continue spd-btn" onClick={handleDismiss}>
              <Icon name="CHEVRON" style={{ transform: 'rotate(180deg)' }} /> Continue
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default memo(LoreOverlay);
