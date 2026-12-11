export function getTalentLevel(talentLevels, id) {
  if (!talentLevels || !id) return 0;
  return talentLevels[id] || 0;
}

export function isTalentActive(talentLevels, id) {
  return getTalentLevel(talentLevels, id) > 0;
}

export function hasAvailablePoints(talentPoints) {
  if (!talentPoints) return false;
  return Object.values(talentPoints).some((pts) => typeof pts === 'number' && pts > 0);
}

export function findTalentDef(talentDefs, talentId) {
  if (!talentDefs?.talents || !talentId) return null;
  return talentDefs.talents[talentId] || null;
}

export function canUpgradeTalent(talentId, talentDefs, talentLevels, talentPoints) {
  const def = findTalentDef(talentDefs, talentId);
  if (!def) return false;
  const currentLvl = getTalentLevel(talentLevels, talentId);
  const maxPts = def.max_pts ?? 1;
  const tierPts = talentPoints?.[def.tier] || 0;
  return currentLvl < maxPts && tierPts > 0;
}

export function isMetamorphed(metamorphedTalents, talentId) {
  return !!talentId && Object.values(metamorphedTalents || {}).includes(talentId);
}
