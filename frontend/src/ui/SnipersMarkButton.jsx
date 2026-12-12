import { useTranslation } from 'react-i18next';

export default function SnipersMarkButton({ action, onTriggerSnipersMark }) {
  const { t } = useTranslation();
  if (!action) return null;

  return (
    <div className="snipers-mark-btn-container">
      <button
        type="button"
        className="snipers-mark-btn spd-tag"
        onClick={() => onTriggerSnipersMark?.()}
        title={t('buffs.snipers_mark.name')}
      >
        <div className="snipers-mark-btn-label">{t(`buffs.snipers_mark.action_name_${action}`)}</div>
      </button>
    </div>
  );
}
