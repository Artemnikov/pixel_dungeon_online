import { useTranslation, Trans } from 'react-i18next';
import Panel from './Panel';
import { APP_VERSION } from './content/changelog';

const FEATURE_KEYS = ['modes', 'rooms', 'classes', 'descent', 'mechanics'];

export default function AboutPanel({ onClose }) {
  const { t } = useTranslation();
  return (
    <Panel title={t('panel.about')} icon="INFO" onClose={onClose} wide>
      <div className="opd-about">
        <div className="opd-about-header">
          <p className="opd-about-title">{t('about.heading')}</p>
          <p className="opd-about-version">v{APP_VERSION}</p>
          <p className="opd-about-lead">
            <Trans i18nKey="about.intro" components={{ 1: <strong /> }} />
          </p>
        </div>

        <div className="opd-about-section">
          <h3 className="opd-section-title">{t('about.featuresTitle')}</h3>
          <ul>
            {FEATURE_KEYS.map((key) => (
              <li key={key}>
                <strong>{t(`about.features.${key}.title`)}:</strong> {t(`about.features.${key}.desc`)}
              </li>
            ))}
          </ul>
        </div>

        <div className="opd-about-section">
          <h3 className="opd-section-title">{t('about.creditsTitle')}</h3>
          <p>
            <Trans i18nKey="about.p1" components={{ 1: <strong />, 5: <strong /> }} />
          </p>
          <p>{t('about.p2')}</p>
        </div>

        <div className="opd-about-footer">
          <p className="opd-about-links">
            <a href="https://shatteredpixel.com" target="_blank" rel="noreferrer">{t('about.linkShattered')}</a>
            {' · '}
            <a href="https://patreon.com/ShatteredPixel" target="_blank" rel="noreferrer">{t('about.linkPatreon')}</a>
            {' · '}
            <a href="https://github.com/00-Evan/shattered-pixel-dungeon" target="_blank" rel="noreferrer">{t('about.linkSource')}</a>
          </p>
          <p className="opd-about-copy">
            <Trans i18nKey="about.copyright" components={{ 1: <a href="https://github.com/Artemnikov/pixel_dungeon_online" target="_blank" rel="noreferrer" /> }} />
          </p>
        </div>
      </div>
    </Panel>
  );
}
