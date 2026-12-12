import { useEffect, useState, memo } from 'react';
import Icon from '../menu/Icon';
import { getVisibleHostiles } from '../game/visibleEnemies';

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
        const c = getVisibleHostiles({
          mobs: entitiesRef?.current?.mobs,
          players: entitiesRef?.current?.players,
          visible: v,
          myId,
          myFaction,
        }).length;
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
