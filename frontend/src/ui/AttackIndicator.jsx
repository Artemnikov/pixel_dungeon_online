import { memo } from 'react';
import Icon from '../menu/Icon';
import MobSprite from './MobSprite';
import { hasMobSprite } from './mobSpriteSheets';

function AttackIndicator({ myStats, onAttack, canAct = true }) {
  const target = myStats?.attack_target;
  if (!target) return null;
  // Attacking costs a turn, so in a turn room the offer disappears until the
  // room is waiting on this player again -- the server would drop it otherwise.
  if (!canAct) return null;
  return (
    <div className="side-tag side-tag--attack spd-tag spd-tag--danger" onClick={() => onAttack(target.id)} title={`Attack ${target.name}`}>
      {hasMobSprite({ name: target.name }) ? <MobSprite mob={{ name: target.name }} maxSize={20} /> : <Icon name="SKULL" />}
      <span className="side-tag__label">{target.name}</span>
    </div>
  );
}

export default memo(AttackIndicator);
