import { memo } from 'react';
import Icon from '../menu/Icon';

function ResumeIndicator({ myStats, onResume }) {
  if (!myStats?.path_queue?.length) return null;
  return (
    <div className="side-tag side-tag--resume spd-tag spd-tag--resume" onClick={onResume} title="Resume path">
      <Icon name="ARROW" />
    </div>
  );
}

export default memo(ResumeIndicator);
