import { useTranslation } from 'react-i18next';
import Panel from './Panel';

export { default as RankingsPanel } from './RankingsPanel';

export function NewsPanel({ onClose }) {
  const { t } = useTranslation();
  return (
    <Panel title={t('panel.news')} icon="NEWS" onClose={onClose}>
      <div className="opd-empty">
        <p>{t('rankings.newsEmptyTitle')}</p>
        <p className="opd-empty-sub">{t('rankings.newsEmptySub')}</p>
      </div>
    </Panel>
  );
}
