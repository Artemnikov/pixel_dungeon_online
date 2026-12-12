import { useTranslation } from 'react-i18next';

export default function MomentumButton({
  subclass,
  momentumStacks,
  onTriggerMomentum,
}) {
  const { t } = useTranslation();
  if (subclass !== 'freerunner' || !momentumStacks || momentumStacks <= 0) return null;

  return (
    <div className="momentum-btn-container">
      <button
        type="button"
        className="momentum-btn spd-tag"
        onClick={() => onTriggerMomentum?.()}
        title={t('combat.momentumTooltip', { stacks: momentumStacks })}
      >
        <div className="momentum-btn-label">{t('combat.momentum')} {momentumStacks}</div>
      </button>
    </div>
  );
}
