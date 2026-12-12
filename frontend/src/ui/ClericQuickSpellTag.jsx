import { memo } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import { getClericSpell } from '../data/clericSpells';
import { getHeroIconIndex } from '../data/heroIcons';
import HeroIcon from './HeroIcon';

function ClericQuickSpellTag({ myStats, onCastSpell, setTargetingMode }) {
  const { t } = useTranslation();
  if (myStats?.classType !== 'cleric' || !myStats?.clericQuickSpell) {
    return null;
  }

  const spell = getClericSpell(myStats.clericQuickSpell);
  if (!spell) return null;

  const state = (myStats.clericSpells || []).find(sv => sv.id === spell.id);
  if (!state) return null;
  const targeting = state.targeting;
  const onCd = !state.can_cast;
  const label = t(`spells.${spell.id}.name`, { defaultValue: spell.label });
  const title = `${label} (Quick Cast)`;

  return (
    <div
      className={`side-tag side-tag--cleric side-tag--tinted spd-tag ${onCd ? 'on-cooldown' : 'ready'}`}
      style={{ '--tag-tint': onCd ? '#556677' : '#e0a924' }}
      onClick={() => {
        if (!onCd) {
          AudioManager.play('CLICK');
          if (targeting && targeting !== 'none' && targeting !== 'item' && targeting !== 'effect') {
            setTargetingMode?.({ clericSpell: spell.id });
          } else {
            onCastSpell?.(spell.id);
          }
        }
      }}
      title={title}
    >
      <span className="side-tag-icon"><HeroIcon index={getHeroIconIndex('cleric_spell', spell.id)} spd /></span>
    </div>
  );
}

export default memo(ClericQuickSpellTag);
