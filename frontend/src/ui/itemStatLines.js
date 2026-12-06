import { WeaponSkillRegistry } from '../data/weaponSkills';

export function statLines(item, t) {
  const lines = [];
  const wTypes = ['weapon', 'melee_weapon', 'staff', 'missile_weapon'];
  if (wTypes.includes(item.type) || wTypes.includes(item.kind)) {
    if (item.tier != null) lines.push(t('ui.tier', { tier: item.tier }));
    if (item.damage != null) lines.push(`${t('ui.damageStat')}: ${item.damage}`);
    if (item.strength_requirement != null)
      lines.push(t('ui.strengthReq', { str: item.strength_requirement }));
    if (WeaponSkillRegistry.isMeleeWeapon(item)) {
      const skill = WeaponSkillRegistry.getSkillForWeapon(item);
      if (skill) {
        const cost = skill.getChargeCost(item);
        const costText = cost === 0
          ? t('ui.weaponSkillCostFree', { defaultValue: '0 charges (Free)' })
          : t('ui.weaponSkillCostCharges', { defaultValue: `${cost} charge${cost !== 1 ? 's' : ''}`, count: cost });
        lines.push(`${t('ui.weaponSkill', { defaultValue: 'Weapon Skill' })}: ${t(`skills.${skill.id}.name`, { defaultValue: skill.name })} (${costText})`);
      }
    }
  }
  if (item.type === 'wearable' || item.kind === 'armor') {
    if (item.tier != null) lines.push(t('ui.tier', { tier: item.tier }));
    if (item.strength_requirement != null)
      lines.push(t('ui.strengthReq', { str: item.strength_requirement }));
    const bufLvl = item.level_known ? Math.max(0, item.level || 0) : 0;
    const drMin = bufLvl;
    const drMax = item.tier * (2 + bufLvl);
    lines.push(`${t('ui.defenseStat')}: ${drMin}-${drMax}`);
  }
  if (item.kind === 'ring' || item.type === 'ring') {
    if (item.level_known && item.level != null)
      lines.push(item.level >= 0 ? `+${item.level}` : `${item.level}`);
  }
  if (item.kind === 'artifact' || item.type === 'artifact') {
    if (item.charge != null && item.charge_cap != null)
      lines.push(t('ui.artifactCharge', { charge: item.charge, cap: item.charge_cap }));
  }
  if (item.kind === 'wand' || item.type === 'wand') {
    if (item.charges != null && item.max_charges != null)
      lines.push(t('ui.wandCharges', { charges: item.cur_charge_known === false ? '?' : item.charges, max: item.max_charges }));
  }
  if (item.cursed_known && item.cursed) lines.push(t('ui.cursed'));
  if (item.cursed_known === false && (wTypes.includes(item.type) || item.type === 'wearable'
      || item.kind === 'ring' || item.kind === 'artifact' || item.kind === 'wand'))
    lines.push(t('ui.cursedUnknown'));
  if (item.enchantment && item.enchantment.type && item.enchantment.type !== 'none') {
    const curseTypes = [
      'annoying', 'displacing', 'dazzling', 'explosive',
      'friendly', 'polarized', 'sacrificial', 'wayward',
      'anti_entropy', 'corrosion', 'displacement', 'metabolism',
      'multiplicity', 'stench', 'overgrowth', 'bulk',
    ];
    const isCurse = curseTypes.includes(item.enchantment.type) || item.cursed;
    if (!isCurse || item.level_known) {
      const glyphLabel = item.enchantment.type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
      const isWeapon = wTypes.includes(item.type) || wTypes.includes(item.kind);
      lines.push(isWeapon ? `Enchantment of ${glyphLabel}` : `Glyph of ${glyphLabel}`);
    }
  }
  if (item.explosive_heat) lines.push(t(`log.explosive_desc_${item.explosive_heat}`));
  return lines;
}
