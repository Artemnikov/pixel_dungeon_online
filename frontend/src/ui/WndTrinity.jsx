import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';

const FORMS = ['body', 'mind', 'spirit'];

function describeUse(t, use) {
  return t(`trinity.use.${use.key}`, { level: use.level, charge: Number(use.charge.toFixed(2)), defaultValue: '' });
}

export default function WndTrinity({ data, onUseForm, onSelectEffect, onClose }) {
  const { t } = useTranslation();
  const [picked, setPicked] = useState(null);
  const formOfSpell = data.mode === 'select' ? data.spell.replace('_form', '') : null;

  return (
    <WndOverlay id="wnd-trinity" level={WindowLevel.SECONDARY} onClose={onClose}>
      <div className="window choose-enchant-window spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="window-title">{t('trinity.title')}</div>
        <div className="window-content">
          {data.mode === 'use' && (
            <>
              <p className="choose-enchant-desc">{t('trinity.useText')}</p>
              {FORMS.filter((form) => data.forms[form]).map((form) => {
                const info = data.forms[form];
                return (
                  <button
                    key={form}
                    className="choose-enchant-btn spd-btn"
                    disabled={!info.enabled}
                    onClick={() => { onUseForm(form, info); onClose(); }}
                  >
                    {t(`trinity.${form}`, { name: info.name })} {describeUse(t, info.use)}
                  </button>
                );
              })}
            </>
          )}
          {data.mode === 'select' && !picked && (
            <>
              <p className="choose-enchant-desc">{t('trinity.selectText')}</p>
              {data.options.length === 0 && <p>{t('trinity.noOptions')}</p>}
              {data.options.map((option) => (
                <button key={option.id} className="choose-enchant-btn spd-btn" onClick={() => setPicked(option)}>
                  {option.name}
                </button>
              ))}
            </>
          )}
          {data.mode === 'select' && picked && (
            <>
              <p className="choose-enchant-desc">{picked.name}: {describeUse(t, picked.use)}</p>
              <button
                className="choose-enchant-btn spd-btn"
                onClick={() => { onSelectEffect(data.spell, picked.id); onClose(); }}
              >
                {t(`trinity.assign.${formOfSpell}`)}
              </button>
            </>
          )}
          <button className="choose-enchant-cancel spd-btn spd-btn--grey" onClick={onClose}>{t('trinity.cancel')}</button>
        </div>
      </div>
    </WndOverlay>
  );
}
