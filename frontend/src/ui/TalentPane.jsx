import { useState, useMemo, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import Icon from '../menu/Icon';
import TalentTierPane from './TalentTierPane';
import WndInfoTalent from './WndInfoTalent';
import { isMetamorphed } from '../game/talents/talentQueries';

const TIER_THRESHOLDS = [0, 2, 7, 13, 21, 31];
const MAX_TALENT_TIERS = 4;

function computeTiersAvailable(level, subclass, armorAbility) {
  let available = 1;
  while (available < MAX_TALENT_TIERS && level + 1 >= TIER_THRESHOLDS[available + 1]) {
    available++;
  }
  if (available > 2 && !subclass) available = 2;
  if (available > 3 && !armorAbility) available = 3;
  return available;
}

const BLOCKER_MESSAGES = {
  1: { level: 7, textKey: 'talent.blocker1' },
  2: { level: 13, textKey: 'talent.blocker2' },
  3: { level: 21, textKey: 'talent.blocker3' },
};

export default function TalentPane({
  talentDefs,
  talentTree,
  talentLevels,
  talentPoints,
  metamorphedTalents,
  level,
  subclass,
  armorAbility,
  effects,
  onUpgradeTalent,
  onClose,
  loading,
  error,
  isAdmin,
  onAdminLevelUp,
  embedded,
}) {
  const { t } = useTranslation();
  const [info, setInfo] = useState(null);

  const tierTalents = useMemo(() => {
    const defs = talentDefs?.talents || {};
    return Array.from({ length: MAX_TALENT_TIERS }, (_, i) =>
      (talentTree?.[i] || []).map(id => defs[id]).filter(Boolean));
  }, [talentDefs, talentTree]);

  const tiersAvailable = useMemo(() => {
    return computeTiersAvailable(level, subclass, armorAbility);
  }, [level, subclass, armorAbility]);

  const hasTalentPoints = useMemo(() => {
    return Object.values(talentPoints || {}).some(pts => pts > 0);
  }, [talentPoints]);

  const descMap = useMemo(() => {
    const m = {};
    for (const talents of tierTalents) {
      for (const t of talents) {
        m[t.id] = t.description || '';
      }
    }
    return m;
  }, [tierTalents]);

  const handleInfo = useCallback((talentId, name, currentLevel, maxPoints, canUpgrade) => {
    setInfo({ talentId, name, desc: descMap[talentId], currentLevel, maxPoints, canUpgrade });
  }, [descMap]);

  const blockerMsg = tiersAvailable < MAX_TALENT_TIERS
    ? BLOCKER_MESSAGES[tiersAvailable]
    : null;

  if (loading) {
    return embedded ? (
      <div className="talent-pane talent-pane--embedded">
        <div className="talent-header">
          <h2 className="talent-title">{t('talent.title')}</h2>
        </div>
        <div className="talent-loading">{t('talent.loading')}</div>
      </div>
    ) : (
      <div className="talent-overlay" onClick={onClose}>
        <div className="talent-pane spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="talent-header">
            <h2 className="talent-title">{t('talent.title')}</h2>
            <button className="talent-close" onClick={onClose} aria-label={t('menu.close')}><Icon name="CLOSE" /></button>
          </div>
          <div className="talent-loading">{t('talent.loading')}</div>
        </div>
      </div>
    );
  }

  if (error) {
    return embedded ? (
      <div className="talent-pane talent-pane--embedded">
        <div className="talent-header">
          <h2 className="talent-title">{t('talent.title')}</h2>
        </div>
        <div className="talent-error">{t('talent.error', { error })}</div>
      </div>
    ) : (
      <div className="talent-overlay" onClick={onClose}>
        <div className="talent-pane spd-window" onClick={(e) => e.stopPropagation()}>
          <div className="talent-header">
            <h2 className="talent-title">{t('talent.title')}</h2>
            <button className="talent-close" onClick={onClose} aria-label={t('menu.close')}><Icon name="CLOSE" /></button>
          </div>
          <div className="talent-error">{t('talent.error', { error })}</div>
        </div>
      </div>
    );
  }

  const pane = (
    <>
      <div className="talent-header">
        <h2 className="talent-title">{t('talent.title')}</h2>
        <span className="talent-level-badge">Lv.{level}</span>
        {isAdmin && (
          <button className="admin-level-btn spd-btn spd-btn--grey" onClick={onAdminLevelUp}>{t('talent.levelUpAdmin')}</button>
        )}
        {subclass && (
          <span className="talent-badge subclass-badge" title={subclass}>
            {subclass}
          </span>
        )}
        {armorAbility && (
          <span className="talent-badge ability-badge" title={armorAbility.replace(/_/g, ' ')}>
            {armorAbility.replace(/_/g, ' ')}
          </span>
        )}
        {hasTalentPoints && (
          <span className="talent-pts-badge">
            {Object.entries(talentPoints || {})
              .filter(([, pts]) => pts > 0)
              .map(([tier, pts]) => (
                <span key={tier} className="talent-tier-pts">{t('talent.tierPoints', { tier, pts })}</span>
              ))}
          </span>
        )}
        {!embedded && <button className="talent-close" onClick={onClose} aria-label={t('menu.close')}><Icon name="CLOSE" /></button>}
      </div>

      <div className="talent-body">
        {tierTalents.slice(0, tiersAvailable).map((talents, idx) => {
          if (talents.length === 0) return null;

          return (
            <div key={idx + 1}>
              {idx > 0 && <div className="tier-separator" />}
              <TalentTierPane
                tier={idx + 1}
                talents={talents}
                talentLevels={talentLevels}
                talentPoints={talentPoints}
                armorAbility={armorAbility}
                effects={effects}
                onUpgradeTalent={onUpgradeTalent}
                onInfo={handleInfo}
              />
            </div>
          );
        })}

        {blockerMsg && (
          <>
            <div className="tier-separator" />
            <div className="tier-pane-blocker">
              <div className="tier-pane-blocker-text">{t(blockerMsg.textKey)}</div>
            </div>
          </>
        )}
      </div>
    </>
  );

  return embedded ? (
    <>
      <div className="talent-pane talent-pane--embedded">{pane}</div>
      {info && (
        <WndInfoTalent
          talentId={info.talentId}
          name={info.name}
          armorAbility={armorAbility}
          desc={info.desc}
          metamorphed={isMetamorphed(metamorphedTalents, info.talentId)}
          currentLevel={info.currentLevel}
          maxPoints={info.maxPoints}
          canUpgrade={info.canUpgrade}
          onUpgrade={onUpgradeTalent}
          onClose={() => setInfo(null)}
        />
      )}
    </>
  ) : (
    <div className="talent-overlay" onClick={onClose}>
      <div className="talent-pane spd-window" onClick={(e) => e.stopPropagation()}>
        {pane}
      </div>

      {info && (
        <WndInfoTalent
          talentId={info.talentId}
          name={info.name}
          armorAbility={armorAbility}
          desc={info.desc}
          metamorphed={isMetamorphed(metamorphedTalents, info.talentId)}
          currentLevel={info.currentLevel}
          maxPoints={info.maxPoints}
          canUpgrade={info.canUpgrade}
          onUpgrade={onUpgradeTalent}
          onClose={() => setInfo(null)}
        />
      )}
    </div>
  );
}
