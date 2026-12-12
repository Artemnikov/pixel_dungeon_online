import { useState, useRef, useLayoutEffect, useMemo, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import AudioManager from '../audio/AudioManager';
import Icon from '../menu/Icon';
import { getClericSpell } from '../data/clericSpells';
import { getHeroIconIndex } from '../data/heroIcons';
import HeroIcon from './HeroIcon';
import ItemIcon from './ItemIcon';
import { getPopupPos, getSpellLabel, getSpellTitle } from './clericPickerUtils';
import useRegisterWindow from '../game/window/useRegisterWindow';
import { WindowLevel, WindowBackdrop } from '../game/window/WindowTypes';

const BAR_MAX_WIDTH = 820;
const TOME_COORDS = [7, 16];

export default function WndClericCastBar({
  anchor = null,
  onCastSpell,
  onClose,
  myStats = {},
  belongings = {},
  setTargetingMode,
  onSetQuickSpell,
}) {
  const { t } = useTranslation();
  const barRef = useRef(null);
  const [barPos, setBarPos] = useState(() => getPopupPos(anchor, BAR_MAX_WIDTH));

  useLayoutEffect(() => {
    const updatePos = () => {
      const width = barRef.current?.offsetWidth || BAR_MAX_WIDTH;
      setBarPos(getPopupPos(anchor, width));
    };
    updatePos();
    window.addEventListener('resize', updatePos);
    return () => window.removeEventListener('resize', updatePos);
  }, [anchor]);

  const tome = useMemo(() => {
    if (belongings?.artifact?.kind === 'holy_tome') return belongings.artifact;
    if (belongings?.misc?.kind === 'holy_tome') return belongings.misc;
    if (belongings?.backpack?.items) {
      return belongings.backpack.items.find(it => it.kind === 'holy_tome') || null;
    }
    return null;
  }, [belongings]);

  const tomeCharge = tome?.charge ?? 3;
  const tomeChargeCap = tome?.charge_cap ?? 3;
  const [pickingFor, setPickingFor] = useState(null);

  const unlockedSpells = useMemo(() => (myStats?.clericSpells || []).map(sv => ({
    ...(getClericSpell(sv.id) || { id: sv.id, label: sv.id, desc: '' }),
    tier: sv.tier,
    targeting: sv.targeting,
    cost: sv.charge_use,
    canCast: sv.can_cast,
  })), [myStats]);

  const pickableItems = useMemo(() => {
    const equipped = ['weapon', 'secondary_weapon', 'armor', 'artifact', 'misc', 'ring'].map(k => belongings?.[k]).filter(Boolean);
    return [...equipped, ...(belongings?.backpack?.items || [])].filter(it => it && it.id);
  }, [belongings]);

  const handleSpellClick = useCallback((spell) => {
    if (!spell.canCast) return;

    AudioManager.play('CLICK');
    if (spell.targeting === 'item') {
      setPickingFor(spell);
      return;
    }
    onClose?.();

    if (spell.targeting && spell.targeting !== 'none' && spell.targeting !== 'effect') {
      setTargetingMode?.({ clericSpell: spell.id });
    } else {
      onCastSpell?.(spell.id);
    }
  }, [onClose, setTargetingMode, onCastSpell]);

  const digitActions = useMemo(() => {
    return unlockedSpells.map(spell => () => handleSpellClick(spell));
  }, [unlockedSpells, handleSpellClick]);

  useRegisterWindow({
    id: 'wnd-cleric-castbar',
    level: WindowLevel.SECONDARY,
    onClose,
    closeOnEscape: true,
    closeOnBackdrop: false,
    backdrop: WindowBackdrop.NONE,
    modal: false,
    digitActions,
  });

  const handleContextMenu = (e, spell) => {
    e.preventDefault();
    AudioManager.play('CLICK');
    onSetQuickSpell?.(spell.id);
  };

  return (
    <div
      ref={barRef}
      className="wnd-cleric-castbar wnd-cleric-surface spd-pane"
      style={{
        position: 'fixed',
        left: `${barPos.left}px`,
        bottom: `${barPos.bottom}px`,
      }}
      onClick={(e) => e.stopPropagation()}
    >
      <div className="wnd-cleric-header">
        <span className="wnd-cleric-header-tag"><ItemIcon coords={TOME_COORDS} spd />Holy Tome</span>
        <div className="wnd-cleric-header-right">
          <span className="wnd-cleric-header-tag"><Icon name="ENERGY_SML" />{tomeCharge} / {tomeChargeCap}</span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="wnd-cleric-close-btn"
          >
            <Icon name="CLOSE" />
          </button>
        </div>
      </div>

      {pickingFor && (
        <div className="wnd-cleric-spells">
          {pickableItems.map(item => (
            <button
              key={item.id}
              type="button"
              className="wnd-cleric-cast-btn spd-btn spd-btn--grey ready"
              onClick={() => { onClose?.(); onCastSpell?.(pickingFor.id, item.id); }}
            >
              <span className="wnd-cleric-cast-name">{item.name || item.kind}</span>
            </button>
          ))}
        </div>
      )}

      <div className="wnd-cleric-spells">
        {unlockedSpells.map((spell, idx) => {
          const onCd = !spell.canCast;
          const isQuick = myStats?.clericQuickSpell === spell.id;
          const label = getSpellLabel(t, spell);
          const keyNumber = idx < 9 ? idx + 1 : null;

          return (
            <button
              key={spell.id}
              type="button"
              className={`wnd-cleric-cast-btn spd-btn spd-btn--grey ${onCd ? 'on-cooldown' : 'ready'} ${isQuick ? 'is-quick-spell' : ''}`}
              onClick={() => handleSpellClick(spell)}
              onContextMenu={(e) => handleContextMenu(e, spell)}
              title={`${getSpellTitle(t, spell, 0)} (Cost: ⚡${spell.cost})${keyNumber ? ` [Key: ${keyNumber}]` : ''} - Right-click to set Quick-Cast`}
             
            >
              {keyNumber && <span className="wnd-cleric-cast-key">{keyNumber}</span>}
              <span className="wnd-cleric-cast-icon"><HeroIcon index={getHeroIconIndex('cleric_spell', spell.id)} spd /></span>
              <span className="wnd-cleric-cast-name">{label}</span>
              <span className="wnd-cleric-cast-cost"><Icon name="ENERGY_SML" />{spell.cost}</span>
              {isQuick && <span className="wnd-cleric-cast-star"><Icon name="TALENT" /></span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}
