import { useEffect, useState, memo } from 'react';
import Icon from '../menu/Icon';

function DangerIndicator({ visionRef, entitiesRef, myPlayerIdRef, onCycleEnemy }) {
  const [count, setCount] = useState(0);

  useEffect(() => {
    let raf;
    const tick = () => {
      const v = visionRef?.current?.visible;
      if (v) {
        const myId = myPlayerIdRef?.current;
        const myPlayer = myId ? entitiesRef?.current?.players?.[myId] : null;
        const myFaction = myPlayer?.faction || 'player';
        const mobs = entitiesRef?.current?.mobs || {};
        const players = entitiesRef?.current?.players || {};
        let c = 0;
        for (const m of Object.values(mobs)) {
          if (m.is_alive !== false && (m.faction || 'dungeon') !== myFaction && m.renderPos && v.has(`${Math.round(m.renderPos.x)},${Math.round(m.renderPos.y)}`)) {
            c++;
          }
        }
        for (const p of Object.values(players)) {
          if (p.id !== myId && p.is_alive !== false && !p.is_downed && (p.faction || 'player') !== myFaction && p.renderPos && v.has(`${Math.round(p.renderPos.x)},${Math.round(p.renderPos.y)}`)) {
            c++;
          }
        }
        setCount(c);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [visionRef, entitiesRef, myPlayerIdRef]);

  if (count === 0) return null;

  return (
    <div className="danger-indicator spd-tag spd-tag--danger" onClick={onCycleEnemy} title={`${count} visible enemy${count !== 1 ? 'ies' : 'y'}`}>
      <Icon name="SKULL" />
      <span className="danger-indicator__count">{count}</span>
    </div>
  );
}

export default memo(DangerIndicator);
