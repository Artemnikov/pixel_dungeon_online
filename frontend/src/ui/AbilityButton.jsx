import { useTranslation } from 'react-i18next';

export default function AbilityButton({
  armorAbility,
  armorCharge,
  armorCost,
  onUseAbility,
}) {
  const { t } = useTranslation();
  if (!armorAbility || armorCost == null) return null;

  const pct = armorCost > 0 ? Math.min(1, armorCharge / armorCost) : 1;
  const label = t(`ability.${armorAbility}.name`, { defaultValue: armorAbility });

  return (
    <div className="ability-btn-container">
      <button
        type="button"
        className={`ability-btn spd-tag ${pct >= 1 ? 'ability-btn-ready' : ''}`}
        onClick={() => onUseAbility?.(armorAbility)}
        title={t('combat.chargePct', { label, pct: Math.round(pct * 100) })}
      >
        <div className="ability-btn-label">{label}</div>
        <div className="ability-btn-charge-bar">
          <div className="ability-btn-charge-fill" style={{ width: `${pct * 100}%` }} />
        </div>
      </button>
    </div>
  );
}
