import test from 'node:test';
import assert from 'node:assert/strict';
import {
  collectPlayerItems,
  isIdentified,
  isUpgradable,
  isReforgeEligible,
  isHardenEligible,
  isUpgradeEligible,
  resolveReforgeOrder,
} from './blacksmithHelpers';

test('collectPlayerItems collects equipped slots, backpack, and nested sub-bags without duplicates', () => {
  const sword = { id: 'w1', type: 'weapon', kind: 'melee_weapon', name: 'Longsword' };
  const offhand = { id: 'w2', type: 'weapon', kind: 'melee_weapon', name: 'Dagger' };
  const armor = { id: 'a1', type: 'wearable', kind: 'armor', name: 'Plate Armor' };
  const ring = { id: 'r1', type: 'ring', kind: 'ring_of_haste', name: 'Ring of Haste' };
  const artifact = { id: 'art1', type: 'artifact', kind: 'cloak_of_shadows', name: 'Cloak of Shadows' };
  const misc = { id: 'm1', type: 'ring', kind: 'ring_of_might', name: 'Ring of Might' };
  const wand = { id: 'wand1', type: 'wand', kind: 'wand_of_fireblast', name: 'Wand of Fireblast' };
  const potion = { id: 'pot1', type: 'potion', kind: 'health_potion', name: 'Potion of Healing' };

  const belongings = {
    weapon: sword,
    secondary_weapon: offhand,
    armor,
    ring,
    artifact,
    misc,
    backpack: {
      id: 'bag-root',
      type: 'bag',
      items: [
        sword,
        {
          id: 'bag-holster',
          type: 'bag',
          items: [wand],
        },
        {
          id: 'bag-bandolier',
          is_bag: true,
          items: [potion, wand],
        },
      ],
    },
  };

  const items = collectPlayerItems(belongings);
  const ids = items.map((i) => i.id);
  assert.deepEqual(ids, ['w1', 'w2', 'a1', 'art1', 'm1', 'r1', 'wand1', 'pot1']);
  assert.deepEqual(collectPlayerItems(null), []);
});

test('isIdentified matches backend identification rules for gear and wands', () => {
  assert.equal(isIdentified({ type: 'weapon', level_known: true, cursed_known: true }), true);
  assert.equal(isIdentified({ type: 'weapon', level_known: false, cursed_known: true }), false);
  assert.equal(isIdentified({ type: 'weapon', level_known: true, cursed_known: false }), false);
  assert.equal(isIdentified({ type: 'weapon', identified: true }), true);
  assert.equal(isIdentified({ type: 'weapon', identified: false, level_known: true, cursed_known: true }), false);

  assert.equal(
    isIdentified({ type: 'wand', level_known: true, cursed_known: true, cur_charge_known: true }),
    true,
  );
  assert.equal(
    isIdentified({ type: 'wand', level_known: true, cursed_known: true, cur_charge_known: false }),
    false,
  );
  assert.equal(isIdentified(null), false);
});

test('isUpgradable excludes artifacts, spirit bow, darts, consumables, and upgraded broken seal', () => {
  assert.equal(isUpgradable({ type: 'weapon', kind: 'melee_weapon', name: 'Longsword' }), true);
  assert.equal(isUpgradable({ type: 'wearable', kind: 'armor', name: 'Mail Armor' }), true);
  assert.equal(isUpgradable({ type: 'armor', kind: 'armor', name: 'Mail Armor' }), true);
  assert.equal(isUpgradable({ type: 'wand', kind: 'wand_of_lightning', name: 'Wand of Lightning' }), true);
  assert.equal(isUpgradable({ type: 'ring', kind: 'ring_of_haste', name: 'Ring of Haste' }), true);
  assert.equal(isUpgradable({ type: 'misc', kind: 'broken_seal', name: 'Broken Seal', level: 0 }), true);

  assert.equal(isUpgradable({ type: 'misc', kind: 'broken_seal', name: 'Broken Seal', level: 1 }), false);
  assert.equal(isUpgradable({ type: 'artifact', kind: 'cloak_of_shadows', name: 'Cloak of Shadows' }), false);
  assert.equal(isUpgradable({ type: 'weapon', kind: 'spirit_bow', name: 'Spirit Bow' }), false);
  assert.equal(isUpgradable({ type: 'weapon', kind: 'dart', name: 'Dart' }), false);
  assert.equal(isUpgradable({ type: 'weapon', kind: 'incendiary_dart', name: 'Incendiary Dart' }), false);
  assert.equal(isUpgradable({ type: 'potion', kind: 'health_potion', name: 'Potion of Healing' }), false);
  assert.equal(isUpgradable({ type: 'weapon', kind: 'melee_weapon', upgradable: false }), false);
});

test('isReforgeEligible enforces identification, uncursed, matching class/name, and distinct ids', () => {
  const sword1 = {
    id: 's1', type: 'weapon', kind: 'melee_weapon', name: 'Longsword',
    level: 2, level_known: true, cursed: false, cursed_known: true,
  };
  const sword2 = {
    id: 's2', type: 'weapon', kind: 'melee_weapon', name: 'Longsword',
    level: 0, level_known: true, cursed: false, cursed_known: true,
  };
  const axe = {
    id: 's3', type: 'weapon', kind: 'melee_weapon', name: 'Battle Axe',
    level: 0, level_known: true, cursed: false, cursed_known: true,
  };
  const cursedSword = { ...sword2, id: 's4', cursed: true };
  const unidSword = { ...sword2, id: 's5', level_known: false };

  assert.equal(isReforgeEligible(sword1), true);
  assert.equal(isReforgeEligible(cursedSword), false);
  assert.equal(isReforgeEligible(unidSword), false);

  assert.equal(isReforgeEligible(sword2, sword1), true);
  assert.equal(isReforgeEligible(sword1, sword1), false);
  assert.equal(isReforgeEligible(axe, sword1), false);
  assert.equal(isReforgeEligible(cursedSword, sword1), false);
  assert.equal(isReforgeEligible(unidSword, sword1), false);
});

test('resolveReforgeOrder upgrades higher level and keeps first item on a tie', () => {
  const low = { id: 'a', level: 1 };
  const high = { id: 'b', level: 3 };
  assert.deepEqual(resolveReforgeOrder(low, high), { upgraded: high, consumed: low });
  assert.deepEqual(resolveReforgeOrder(high, low), { upgraded: high, consumed: low });

  const tie1 = { id: 't1', level: 2 };
  const tie2 = { id: 't2', level: 2 };
  assert.deepEqual(resolveReforgeOrder(tie1, tie2), { upgraded: tie1, consumed: tie2 });
  assert.equal(resolveReforgeOrder(tie1, null), null);
});

test('isHardenEligible allows unhardened weapons and armor only', () => {
  const weapon = {
    id: 'w1', type: 'weapon', kind: 'melee_weapon', name: 'Glaive',
    level_known: true, cursed: false, cursed_known: true, enchant_hardened: false,
  };
  const hardenedWeapon = { ...weapon, id: 'w2', enchant_hardened: true };
  const armor = {
    id: 'a1', type: 'wearable', kind: 'armor', name: 'Scale Armor',
    level_known: true, cursed: false, cursed_known: true, glyph_hardened: false,
  };
  const hardenedArmor = { ...armor, id: 'a2', glyph_hardened: true };
  const ring = {
    id: 'r1', type: 'ring', kind: 'ring_of_might', name: 'Ring of Might',
    level_known: true, cursed: false, cursed_known: true,
  };
  const wand = {
    id: 'wd1', type: 'wand', kind: 'wand_of_frost', name: 'Wand of Frost',
    level_known: true, cursed: false, cursed_known: true, cur_charge_known: true,
  };
  const bow = {
    id: 'b1', type: 'weapon', kind: 'spirit_bow', name: 'Spirit Bow',
    level_known: true, cursed: false, cursed_known: true, enchant_hardened: false,
  };

  assert.equal(isHardenEligible(weapon), true);
  assert.equal(isHardenEligible(hardenedWeapon), false);
  assert.equal(isHardenEligible(armor), true);
  assert.equal(isHardenEligible(hardenedArmor), false);
  assert.equal(isHardenEligible({ ...weapon, cursed: true }), false);
  assert.equal(isHardenEligible({ ...armor, level_known: false }), false);
  assert.equal(isHardenEligible(ring), false);
  assert.equal(isHardenEligible(wand), false);
  assert.equal(isHardenEligible(bow), false);
});

test('isUpgradeEligible enforces level < 2 cap and excludes non-upgradable items', () => {
  const base = {
    id: 'w1', type: 'weapon', kind: 'melee_weapon', name: 'Longsword',
    level_known: true, cursed: false, cursed_known: true,
  };
  assert.equal(isUpgradeEligible({ ...base, level: 0 }), true);
  assert.equal(isUpgradeEligible({ ...base, level: 1 }), true);
  assert.equal(isUpgradeEligible({ ...base, level: 2 }), false);
  assert.equal(isUpgradeEligible({ ...base, level: 5 }), false);
  assert.equal(isUpgradeEligible({ ...base, level: 0, cursed: true }), false);
  assert.equal(isUpgradeEligible({ ...base, level: 0, level_known: false }), false);

  const ring = {
    id: 'r1', type: 'ring', kind: 'ring_of_haste', name: 'Ring of Haste',
    level: 1, level_known: true, cursed: false, cursed_known: true,
  };
  assert.equal(isUpgradeEligible(ring), true);
  assert.equal(isUpgradeEligible({ ...ring, level: 2 }), false);

  const seal0 = {
    id: 's0', type: 'misc', kind: 'broken_seal', name: 'Broken Seal',
    level: 0, level_known: true, cursed: false, cursed_known: true,
  };
  assert.equal(isUpgradeEligible(seal0), true);
  assert.equal(isUpgradeEligible({ ...seal0, level: 1 }), false);
});
