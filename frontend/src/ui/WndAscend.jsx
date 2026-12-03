import { useTranslation } from 'react-i18next';
import WndOptions from './WndOptions';

const CONTINUE = 0;

/** SPD HallsBossLevel.activateTransition's WndOptions: start the ascension
 *  challenge with the Amulet, or stay on depth 25 for now. */
export default function WndAscend({ onChoose, onClose }) {
  const { t } = useTranslation();
  return (
    <WndOptions
      title={t('amulet.ascentTitle')}
      message={t('amulet.ascentDesc')}
      options={[t('amulet.ascentYes'), t('amulet.ascentNo')]}
      onSelect={(i) => onChoose(i === CONTINUE)}
      onClose={onClose}
    />
  );
}
