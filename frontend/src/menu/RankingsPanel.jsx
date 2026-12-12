import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Panel from './Panel';
import HeroAvatar from '../ui/HeroAvatar';
import AudioManager from '../audio/AudioManager';
import { getApiBaseUrl } from '../config/urls';
import {
  buildLeaderboardUrl,
  formatRankDate,
  formatScore,
  getOutcomeKey,
} from './rankingsHelpers';

const PERIODS = [
  { id: 'all', labelKey: 'rankings.periodAll' },
  { id: 'week', labelKey: 'rankings.periodWeek' },
];

const DIFFICULTIES = [
  { id: 'all', labelKey: 'rankings.diffAll' },
  { id: 'easy', labelKey: 'rankings.diffEasy' },
  { id: 'normal', labelKey: 'rankings.diffNormal' },
  { id: 'hard', labelKey: 'rankings.diffHard' },
];

const DIFFICULTY_LABEL_KEYS = {
  easy: 'rankings.diffEasy',
  normal: 'rankings.diffNormal',
  hard: 'rankings.diffHard',
};

function formatSubclass(subclass) {
  if (!subclass || typeof subclass !== 'string') return '';
  return subclass
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

export default function RankingsPanel({ onClose }) {
  const { t, i18n } = useTranslation();
  const [period, setPeriod] = useState('all');
  const [difficulty, setDifficulty] = useState('all');
  const [reloadCount, setReloadCount] = useState(0);
  const [expandedKey, setExpandedKey] = useState(null);
  const [fetchState, setFetchState] = useState({
    key: null,
    entries: [],
    error: false,
  });

  const requestKey = `${period}:${difficulty}:${reloadCount}`;
  const loading = fetchState.key !== requestKey;
  const entries = loading ? [] : fetchState.entries;
  const error = loading ? false : fetchState.error;

  useEffect(() => {
    const controller = new AbortController();
    const url = buildLeaderboardUrl(getApiBaseUrl(), {
      period,
      difficulty,
      limit: 50,
    });

    fetch(url, { signal: controller.signal })
      .then((res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return res.json();
      })
      .then((data) => {
        if (controller.signal.aborted) return;
        setFetchState({
          key: requestKey,
          entries: Array.isArray(data?.entries) ? data.entries : [],
          error: false,
        });
      })
      .catch((err) => {
        if (err?.name === 'AbortError' || controller.signal.aborted) return;
        setFetchState({
          key: requestKey,
          entries: [],
          error: true,
        });
      });

    return () => controller.abort();
  }, [period, difficulty, requestKey]);

  const handleSelectPeriod = (nextPeriod) => {
    if (nextPeriod === period) return;
    AudioManager.play('CLICK');
    setExpandedKey(null);
    setPeriod(nextPeriod);
  };

  const handleSelectDifficulty = (nextDifficulty) => {
    if (nextDifficulty === difficulty) return;
    AudioManager.play('CLICK');
    setExpandedKey(null);
    setDifficulty(nextDifficulty);
  };

  const handleRetry = () => {
    AudioManager.play('CLICK');
    setExpandedKey(null);
    setReloadCount((c) => c + 1);
  };

  const handleToggleRow = (rowKey) => {
    AudioManager.play('CLICK');
    setExpandedKey((prev) => (prev === rowKey ? null : rowKey));
  };

  return (
    <Panel title={t('panel.rankings')} icon="RANKINGS" onClose={onClose} wide>
      <div className="opd-rankings">
        <div className="opd-rankings-filters">
          <div className="opd-rankings-filter-group" role="tablist">
            {PERIODS.map((p) => (
              <button
                key={p.id}
                type="button"
                role="tab"
                aria-selected={period === p.id}
                className={`opd-rankings-filter-btn ${period === p.id ? 'active' : ''}`}
                onClick={() => handleSelectPeriod(p.id)}
              >
                {t(p.labelKey)}
              </button>
            ))}
          </div>

          <div className="opd-rankings-filter-group" role="tablist">
            {DIFFICULTIES.map((d) => (
              <button
                key={d.id}
                type="button"
                role="tab"
                aria-selected={difficulty === d.id}
                className={`opd-rankings-filter-btn ${difficulty === d.id ? 'active' : ''}`}
                onClick={() => handleSelectDifficulty(d.id)}
              >
                {t(d.labelKey)}
              </button>
            ))}
          </div>
        </div>

        {loading && (
          <div className="opd-empty">
            <p>{t('rankings.loading')}</p>
          </div>
        )}

        {!loading && error && (
          <div className="opd-empty">
            <p className="opd-rankings-error">{t('rankings.loadError')}</p>
            <button
              type="button"
              className="opd-menu-btn opd-rankings-retry"
              onClick={handleRetry}
            >
              {t('rankings.retry')}
            </button>
          </div>
        )}

        {!loading && !error && entries.length === 0 && (
          <div className="opd-empty">
            <p>{t('rankings.emptyTitle')}</p>
            <p className="opd-empty-sub">{t('rankings.emptyLiveSub')}</p>
          </div>
        )}

        {!loading && !error && entries.length > 0 && (
          <div className="opd-rankings-list">
            {entries.map((entry, idx) => {
              const rank = idx + 1;
              const rowKey = entry.id ?? `${idx}-${entry.player_name ?? ''}-${entry.created_at ?? ''}`;
              const isExpanded = expandedKey === rowKey;
              const outcomeKey = getOutcomeKey(entry);
              const className = entry.class_type
                ? t(`hero.classes.${entry.class_type}.name`, { defaultValue: entry.class_type })
                : '';
              const subclassLabel = formatSubclass(entry.subclass);
              const classLabel = subclassLabel ? `${className} · ${subclassLabel}` : className;
              const diffKey = DIFFICULTY_LABEL_KEYS[entry.difficulty];
              const diffLabel = diffKey ? t(diffKey) : entry.difficulty;
              const dateLabel = formatRankDate(entry.created_at, i18n.language);
              const outcomeLabel =
                outcomeKey === 'defeated' && entry.death_cause
                  ? `${t('rankings.defeated')} (${entry.death_cause})`
                  : t(`rankings.${outcomeKey}`);
              const gameModeLabel =
                entry.game_mode === 'turnbased'
                  ? t('rankings.modeTurnbased')
                  : t('rankings.modeRealtime');

              return (
                <div
                  key={rowKey}
                  className={`opd-rankings-row ${isExpanded ? 'expanded' : ''}`}
                >
                  <button
                    type="button"
                    className="opd-rankings-row-btn"
                    aria-expanded={isExpanded}
                    onClick={() => handleToggleRow(rowKey)}
                  >
                    <span className={`opd-rankings-rank ${rank <= 3 ? `rank-${rank}` : ''}`}>
                      #{rank}
                    </span>

                    <div className="opd-rankings-avatar">
                      <HeroAvatar
                        classType={entry.class_type}
                        armorTier={entry.armor_tier ?? 0}
                      />
                    </div>

                    <div className="opd-rankings-main">
                      <div className="opd-rankings-name-line">
                        <span className="opd-rankings-name">{entry.player_name}</span>
                        {entry.victory && (
                          <span className={`opd-rankings-badge opd-rankings-badge--${outcomeKey}`}>
                            {t(`rankings.${outcomeKey}`)}
                          </span>
                        )}
                      </div>

                      <div className="opd-rankings-meta">
                        {classLabel && (
                          <span className="opd-rankings-class">{classLabel}</span>
                        )}
                        {diffLabel && (
                          <span className={`opd-rankings-badge opd-rankings-badge--${entry.difficulty || 'normal'}`}>
                            {diffLabel}
                          </span>
                        )}
                        {entry.challenges > 0 && (
                          <span
                            className="opd-rankings-badge opd-rankings-badge--challenges"
                            title={t('rankings.challenges')}
                          >
                            ×{entry.challenges}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="opd-rankings-right">
                      <span className="opd-rankings-score">
                        {formatScore(entry.score, i18n.language)}
                      </span>
                      <span className="opd-rankings-depth">
                        {t('rankings.floorShort', { depth: entry.depth ?? 1 })} · {t('rankings.levelShort', { level: entry.level ?? 1 })}
                      </span>
                      {dateLabel && (
                        <span className="opd-rankings-date">{dateLabel}</span>
                      )}
                    </div>
                  </button>

                  {isExpanded && (
                    <div className="opd-rankings-details">
                      <div className={`opd-rankings-outcome outcome-${outcomeKey}`}>
                        {outcomeLabel}
                      </div>

                      <div className="opd-rankings-stats">
                        <div className="opd-rankings-stat">
                          <span className="opd-rankings-stat-label">{t('rankings.level')}</span>
                          <span className="opd-rankings-stat-val">{entry.level ?? 1}</span>
                        </div>
                        <div className="opd-rankings-stat">
                          <span className="opd-rankings-stat-label">{t('rankings.kills')}</span>
                          <span className="opd-rankings-stat-val">{entry.kills ?? 0}</span>
                        </div>
                        <div className="opd-rankings-stat">
                          <span className="opd-rankings-stat-label">{t('rankings.gold')}</span>
                          <span className="opd-rankings-stat-val">{formatScore(entry.gold ?? 0, i18n.language)}</span>
                        </div>
                        {entry.respawns_used > 0 && (
                          <div className="opd-rankings-stat">
                            <span className="opd-rankings-stat-label">{t('rankings.respawns')}</span>
                            <span className="opd-rankings-stat-val">{entry.respawns_used}</span>
                          </div>
                        )}
                        <div className="opd-rankings-stat">
                          <span className="opd-rankings-stat-label">{gameModeLabel}</span>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Panel>
  );
}
