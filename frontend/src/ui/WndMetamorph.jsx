import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import Icon from '../menu/Icon';
import ItemIcon from './ItemIcon';
import TalentButton from './TalentButton';
import WndInfoTalent from './WndInfoTalent';
import WndOptions from './WndOptions';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';
import { findTalentDef } from '../game/talents/talentQueries';

const METAMORPH_COORDS = [11, 20];

export default function WndMetamorph({
  state,
  talentDefs,
  talentLevels,
  armorAbility,
  onChoose,
  onReplace,
  onCancel,
}) {
  const { t } = useTranslation();
  const [info, setInfo] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const replacing = state.replacing;
  const rows = replacing
    ? [{ tier: state.tier, ids: state.options }]
    : state.choices.map((ids, i) => ({ tier: i + 1, ids }));

  const requestClose = () => {
    if (replacing) setConfirm('cancelWarn');
    else if (state.byId) setConfirm('idWarning');
    else onCancel();
  };

  return (
    <WndOverlay id="wnd-metamorph" level={WindowLevel.BASE} onClose={requestClose}>
      <div className="talent-pane spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="talent-header">
          <h2 className="talent-title">{t('item.scroll_of_metamorphosis', { defaultValue: 'Scroll of Metamorphosis' })}</h2>
          <button className="talent-close" onClick={requestClose} aria-label={t('menu.close')}><Icon name="CLOSE" /></button>
        </div>
        <div className="talent-body">
          <div className="wnd-options-msg">
            {replacing ? t('talent.metamorph.replaceDesc') : t('talent.metamorph.chooseDesc')}
          </div>
          {rows.map(({ tier, ids }) => (
            <div key={tier} className="tier-pane">
              <div className="tier-pane-header">
                <div className="tier-title">{t('talent.tier', { tier })}</div>
              </div>
              <div className="tier-buttons">
                {ids.map((id) => {
                  const def = findTalentDef(talentDefs, id);
                  const points = talentLevels?.[replacing || id] || 0;
                  return (
                    <TalentButton
                      key={id}
                      talentId={id}
                      name={def?.name || id}
                      armorAbility={armorAbility}
                      currentLevel={points}
                      maxPoints={def?.max_pts ?? 1}
                      pointsAvailable={0}
                      onInfo={() => setInfo({ id, name: def?.name || id, points, max: def?.max_pts ?? 1, desc: def?.description })}
                    />
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      {info && (
        <WndInfoTalent
          talentId={info.id}
          name={info.name}
          armorAbility={armorAbility}
          desc={info.desc}
          currentLevel={info.points}
          maxPoints={info.max}
          action={{
            label: t('talent.metamorph.action'),
            onSelect: () => (replacing ? onReplace(replacing, info.id) : onChoose(info.id)),
          }}
          onClose={() => setInfo(null)}
        />
      )}

      {confirm && (
        <WndOptions
          icon={<ItemIcon coords={METAMORPH_COORDS} spd />}
          title={t('item.scroll_of_metamorphosis', { defaultValue: 'Scroll of Metamorphosis' })}
          message={t(`talent.metamorph.${confirm}`)}
          options={[t('talent.metamorph.yes'), t('talent.metamorph.no')]}
          onSelect={(idx) => { if (idx === 0) onCancel(); }}
          onClose={() => setConfirm(null)}
        />
      )}
    </WndOverlay>
  );
}
