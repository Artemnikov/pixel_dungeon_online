export function buildLeaderboardUrl(baseUrl, { period = 'all', difficulty = 'all', limit = 50 } = {}) {
  const cleanBase = String(baseUrl || '').replace(/\/+$/, '');
  const params = new URLSearchParams({
    period: String(period || 'all'),
    difficulty: String(difficulty || 'all'),
    limit: String(limit ?? 50),
  });
  return `${cleanBase}/api/leaderboard?${params.toString()}`;
}

export function formatRankDate(isoString, locale) {
  if (!isoString || typeof isoString !== 'string') return '';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  const options = { month: 'short', day: 'numeric', year: 'numeric' };
  try {
    return new Intl.DateTimeFormat(locale || undefined, options).format(date);
  } catch {
    return new Intl.DateTimeFormat(undefined, options).format(date);
  }
}

export function formatScore(score, locale) {
  const num = Number(score);
  if (!Number.isFinite(num)) return '0';
  const rounded = Math.round(num);
  try {
    return rounded.toLocaleString(locale || undefined);
  } catch {
    return rounded.toLocaleString();
  }
}

export function getOutcomeKey(entry) {
  if (entry?.victory) {
    return entry.victory_kind === 'ascended' ? 'ascended' : 'victory';
  }
  if (entry?.death_cause === 'fall') {
    return 'fell';
  }
  return 'defeated';
}
