import { useTranslation } from 'react-i18next';
import IconTitle from './IconTitle';
import { mobDisplayName, mobDescriptionKey } from './mobText';
import BuffIconView from './BuffIconView';
import { MAX_BUFFS, titleCase } from './buffIcon';
import { buffName } from './buffText';

function MobSprite({ mob, size = 16 }) {
  const color = mob.faction === 'dungeon' ? '#a83a3a' : '#88a83a';
  return (
    <div style={{
      width: size, height: size, background: color,
      border: '1px solid #444', imageRendering: 'pixelated',
    }} />
  );
}

function BuffIcons({ effects }) {
  const { t, i18n } = useTranslation();
  if (!effects || effects.length === 0) return null;
  return (
    <div className="wnd-info-buffs">
      {effects.slice(0, MAX_BUFFS).map((eff) => (
        <BuffIconView key={eff.key} effect={eff} scale={2} className="wnd-info-buff"
          title={titleCase(buffName(eff, t), i18n.language)} />
      ))}
    </div>
  );
}

export default function WndInfoMob({ mob, heroArmorAbility }) {
  const { t } = useTranslation();
  if (!mob) return null;

  const name = mobDisplayName(t, mob);
  const totalShield = (mob.shields || []).reduce((sum, s) => sum + (s.amount || s || 0), mob.shield || 0);
  const hpPct = mob.max_hp > 0 ? Math.max(0, Math.min(1, mob.hp / mob.max_hp)) : 0;
  const shieldPct = mob.max_hp > 0 ? Math.max(0, Math.min(1, (mob.hp + totalShield) / mob.max_hp)) : 0;

  const descKey = mobDescriptionKey(mob, heroArmorAbility);
  const description = (descKey && t(descKey, { defaultValue: '' })) || mob.description || '';

  const stats = [
    `${t('ui.hpStat')}: ${mob.hp}/${mob.max_hp}`,
    `${t('ui.attackStat')}: ${mob.attack_skill}`,
    `${t('ui.defenseStat')}: ${mob.defense_skill}`,
    `${t('ui.damageStat')}: ${mob.damage_min}-${mob.damage_max}`,
    `${t('ui.drStat')}: ${mob.dr_min}-${mob.dr_max}`,
    `${t('ui.expStat')}: ${mob.exp}`,
  ];

  return (
    <div className="wnd-info-card">
      <IconTitle icon={<MobSprite mob={mob} />} title={name} />
      <div className="wnd-info-hpbar">
        <div className="wnd-info-hpbar-shield" style={{ width: `${shieldPct * 100}%` }} />
        <div className="wnd-info-hpbar-fill" style={{ width: `${hpPct * 100}%` }} />
        <span className="wnd-info-hpbar-label">{totalShield > 0 ? `${mob.hp}+${totalShield}/${mob.max_hp}` : `${mob.hp}/${mob.max_hp}`}</span>
      </div>
      {mob.effects && mob.effects.length > 0 && <BuffIcons effects={mob.effects} />}
      <div className="wnd-info-stats">
        {stats.map((s, i) => <div key={i} className="wnd-info-stat-row">{s}</div>)}
      </div>
      {description && <div className="wnd-info-desc">{description}</div>}
    </div>
  );
}
