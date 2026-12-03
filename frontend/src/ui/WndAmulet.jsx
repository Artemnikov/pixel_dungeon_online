import { useTranslation } from 'react-i18next';
import WndOptions from './WndOptions';

const EXIT = 0;

/** SPD AmuletScene: "Let's call it a day" ends the run (party victory), "I'm not
 *  done yet" keeps playing. The text only shows on the first pickup. */
export default function WndAmulet({ showText, onChoose, onClose }) {
  const { t } = useTranslation();
  return (
    <WndOptions
      title={t('item.amulet')}
      message={showText ? t('amulet.sceneText') : null}
      options={[t('amulet.exit'), t('amulet.stay')]}
      onSelect={(i) => onChoose(i === EXIT)}
      onClose={onClose}
    />
  );
}
