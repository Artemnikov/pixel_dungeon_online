import test from 'node:test';
import assert from 'node:assert/strict';
import {
  collectPlayerItems,
  itemsFromIds,
  isSameReforgeIdentity,
  reforgeCandidates,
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

test('itemsFromIds keeps only inventory items whose ids the server listed', () => {
  const items = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
  assert.deepEqual(itemsFromIds(items, ['c', 'a']), [{ id: 'a' }, { id: 'c' }]);
  assert.deepEqual(itemsFromIds(items, []), []);
  assert.deepEqual(itemsFromIds(items, undefined), []);
  assert.deepEqual(itemsFromIds(items, ['zzz']), []);
});

test('reforgeCandidates lists server ids, then pairs by identity with the first item', () => {
  const sword1 = { id: 's1', type: 'weapon', kind: 'melee_weapon', name: 'Longsword' };
  const sword2 = { id: 's2', type: 'weapon', kind: 'melee_weapon', name: 'Longsword' };
  const axe = { id: 'x1', type: 'weapon', kind: 'melee_weapon', name: 'Axe' };
  const unlisted = { id: 's3', type: 'weapon', kind: 'melee_weapon', name: 'Longsword' };
  const items = [sword1, sword2, axe, unlisted];
  const ids = ['s1', 's2', 'x1'];

  assert.deepEqual(reforgeCandidates(items, ids), [sword1, sword2, axe]);
  assert.deepEqual(reforgeCandidates(items, ids, sword1), [sword2]);
  assert.deepEqual(reforgeCandidates(items, ids, axe), []);
  assert.deepEqual(reforgeCandidates(items, undefined, sword1), []);
});

test('isSameReforgeIdentity compares type, kind and name', () => {
  const a = { type: 'weapon', kind: 'melee_weapon', name: 'Longsword' };
  assert.equal(isSameReforgeIdentity({ ...a }, a), true);
  assert.equal(isSameReforgeIdentity({ ...a, name: 'Axe' }, a), false);
  assert.equal(isSameReforgeIdentity({ ...a, type: 'wand' }, a), false);
  assert.equal(isSameReforgeIdentity({ ...a, kind: 'x' }, a), false);
});
