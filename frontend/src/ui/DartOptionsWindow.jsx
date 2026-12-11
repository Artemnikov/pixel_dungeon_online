import { useTranslation } from 'react-i18next';
import WndOptions from './WndOptions';

export default function DartOptionsWindow({ data, send, onClose }) {
  const { t } = useTranslation();
  const resultName = data.result_locale_key
    ? t(data.result_locale_key, { defaultValue: data.result_name })
    : data.result_name;

  if (data.mode === 'clean') {
    const many = data.dart_quantity > 1;
    const labels = many
      ? [t('ui.dartCleanAll'), t('ui.dartCleanOne'), t('ui.cancel')]
      : [t('ui.dartCleanOne'), t('ui.cancel')];
    return (
      <WndOptions
        title={t('ui.dartCleanTitle')}
        message={t('ui.dartCleanDesc')}
        options={labels}
        onSelect={(index) => {
          if (index >= labels.length - 1) return;
          send({ type: 'CLEAN_DARTS', dart_id: data.dart_id, all: index === 0 });
        }}
        onClose={onClose}
      />
    );
  }

  const single = data.single_darts === 1 ? t('ui.dartTipOne') : t('ui.dartTipTwo');
  const labels = data.can_tip_all
    ? [t('ui.dartTipAll', { darts: data.max_to_tip, seeds: data.max_seeds }), single, t('ui.cancel')]
    : [single, t('ui.cancel')];
  return (
    <WndOptions
      title={t('ui.dartTipTitle')}
      message={`${t('ui.dartTipDesc', { name: resultName })}\n\n${data.result_desc || ''}`}
      options={labels}
      onSelect={(index) => {
        if (index >= labels.length - 1) return;
        send({ type: 'TIP_DARTS', dart_id: data.dart_id, seed_id: data.seed_id, all: data.can_tip_all && index === 0 });
      }}
      onClose={onClose}
    />
  );
}
