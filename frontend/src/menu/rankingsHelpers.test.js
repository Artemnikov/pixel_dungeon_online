import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildLeaderboardUrl,
  formatRankDate,
  formatScore,
  getOutcomeKey,
} from './rankingsHelpers.js';

test('buildLeaderboardUrl builds URL with query parameters and strips trailing slashes', () => {
  assert.equal(
    buildLeaderboardUrl('https://api.example.com/', { period: 'week', difficulty: 'hard', limit: 25 }),
    'https://api.example.com/api/leaderboard?period=week&difficulty=hard&limit=25'
  );
  assert.equal(
    buildLeaderboardUrl('http://localhost:8080///', { period: 'all', difficulty: 'normal', limit: 50 }),
    'http://localhost:8080/api/leaderboard?period=all&difficulty=normal&limit=50'
  );
});

test('buildLeaderboardUrl applies default options when omitted', () => {
  assert.equal(
    buildLeaderboardUrl('https://api.example.com'),
    'https://api.example.com/api/leaderboard?period=all&difficulty=all&limit=50'
  );
  assert.equal(
    buildLeaderboardUrl(''),
    '/api/leaderboard?period=all&difficulty=all&limit=50'
  );
});

test('formatRankDate formats valid ISO dates and handles invalid or missing inputs gracefully', () => {
  const enFormatted = formatRankDate('2026-12-12T13:00:00Z', 'en-US');
  assert.match(enFormatted, /Dec/);
  assert.match(enFormatted, /2026/);

  const ruFormatted = formatRankDate('2026-12-12T13:00:00Z', 'ru-RU');
  assert.ok(ruFormatted.length > 0);
  assert.match(ruFormatted, /2026/);

  assert.equal(formatRankDate('', 'en-US'), '');
  assert.equal(formatRankDate(null, 'en-US'), '');
  assert.equal(formatRankDate(undefined, 'en-US'), '');
  assert.equal(formatRankDate('not-a-date', 'en-US'), '');
  assert.equal(formatRankDate(12345, 'en-US'), '');
});

test('formatScore formats integers with locale grouping and handles non-finite inputs', () => {
  assert.equal(formatScore(45200, 'en-US'), '45,200');
  assert.equal(formatScore(0, 'en-US'), '0');
  assert.equal(formatScore(1234.6, 'en-US'), '1,235');
  assert.equal(formatScore(null, 'en-US'), '0');
  assert.equal(formatScore(undefined, 'en-US'), '0');
  assert.equal(formatScore(Number.NaN, 'en-US'), '0');
  assert.equal(formatScore('invalid', 'en-US'), '0');
});

test('getOutcomeKey maps entry victory and death fields to outcome keys', () => {
  assert.equal(getOutcomeKey({ victory: true, victory_kind: 'ascended', death_cause: null }), 'ascended');
  assert.equal(getOutcomeKey({ victory: true, victory_kind: 'won', death_cause: null }), 'victory');
  assert.equal(getOutcomeKey({ victory: true, victory_kind: null, death_cause: null }), 'victory');
  assert.equal(getOutcomeKey({ victory: false, victory_kind: null, death_cause: 'fall' }), 'fell');
  assert.equal(getOutcomeKey({ victory: false, victory_kind: null, death_cause: 'Goo' }), 'defeated');
  assert.equal(getOutcomeKey({ victory: false, victory_kind: null, death_cause: null }), 'defeated');
  assert.equal(getOutcomeKey(null), 'defeated');
  assert.equal(getOutcomeKey({}), 'defeated');
});
