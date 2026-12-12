import { memo } from 'react';

function ResumeIndicator({ myStats, onResume }) {
  if (!myStats?.path_queue?.length) return null;
  return (
    <div className="side-tag side-tag--resume spd-tag spd-tag--resume" onClick={onResume} title="Resume path">
      <span>▶</span>
    </div>
  );
}

export default memo(ResumeIndicator);
