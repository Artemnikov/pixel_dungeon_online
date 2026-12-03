import test from 'node:test';
import assert from 'node:assert/strict';
import {
  applyTint, createLayoutCache, createRemovalTracker, fadeHeight, layoutBuffs, showsText, textColor, titleCase,
} from './buffIcon.js';
import { buffDesc, buffName, javaFormat } from './buffText.js';

test('fadeHeight rounds up below half and down above (BuffButton.updateIcon)', () => {
  assert.equal(fadeHeight(0.1, 7, 2), 1);
  assert.equal(fadeHeight(0.7, 7, 2), 4.5);
  assert.equal(fadeHeight(0, 7, 2), 0);
  assert.equal(fadeHeight(2, 7, 1), 7);
});

test('large icons show text instead of the fade; small icons never show text', () => {
  assert.equal(showsText({ text: '5' }, true), true);
  assert.equal(showsText({ text: '' }, true), false);
  assert.equal(showsText({ text: '5' }, false), false);
  assert.equal(textColor('positive'), '#00ff00');
  assert.equal(textColor('negative'), '#ff0000');
});

test('applyTint is the noosa tex*m + a transform', () => {
  const px = applyTint(new Uint8ClampedArray([200, 100, 50, 255, 9, 9, 9, 0]),
    { rm: 0.5, gm: 2, bm: -1, ra: 0, ga: 0, ba: 1 });
  assert.deepEqual([...px], [100, 200, 205, 255, 9, 9, 9, 0]);
});

test('small hero indicator wraps to a second row after 7 icons', () => {
  const rects = layoutBuffs(9, { x: 31, y: 8, width: 55, height: 16, large: false });
  assert.deepEqual([rects[0].x, rects[0].y], [32, 10]);
  assert.deepEqual([rects[6].x, rects[6].y], [32 + 6 * 8, 10]);
  assert.deepEqual([rects[7].x, rects[7].y], [32, 18]);
  assert.ok(rects.every((r) => r.visible));
});

test('large hero indicator squishes one row and caps at 14', () => {
  const rects = layoutBuffs(15, { x: 31, y: 0, width: 142, height: 16, large: true });
  assert.equal(rects[14].visible, false);
  const visible = rects.filter((r) => r.visible);
  assert.equal(visible.length, 14);
  assert.ok(visible.every((r) => r.y === 0));
  assert.ok(visible[13].bx + visible[13].bw <= 31 + 142 + 1);
  assert.ok(visible[1].x - visible[0].x < 17);
});

test('titleCase follows Messages.titleCase', () => {
  assert.equal(titleCase("amulet's curse"), "Amulet's Curse");
  assert.equal(titleCase('imbued with frost'), 'Imbued With Frost');
  assert.equal(titleCase('floor is locked'), 'Floor Is Locked');
  assert.equal(titleCase('the mark of the hunter'), 'The Mark of the Hunter');
  assert.equal(titleCase('проклятие амулета', 'ru'), 'Проклятие амулета');
});

test('buffDesc joins SPD desc pieces with their separators, java-formatted', () => {
  const strings = {
    'buffs.berserk.angered': 'angered',
    'buffs.berserk.angered_desc': 'Rage: _%1$.0f%%_ +%2$.0f%% shield %3$d',
    'buffs.hunger.desc_intro_hungry': 'Hungry. ',
    'buffs.hunger.desc': 'Eat %s.',
  };
  const t = (key) => strings[key] ?? '';
  assert.equal(buffName({ key: 'berserk', name_key: 'angered', name: 'x' }, t), 'angered');
  assert.equal(buffName({ key: 'nope', name: 'fallback' }, t), 'fallback');
  assert.equal(buffDesc({ key: 'berserk', desc: [{ key: 'angered_desc', args: [45.4, 22.5, 7], sep: '' }] }, t),
    'Rage: _45%_ +23% shield 7');
  assert.equal(buffDesc({ key: 'hunger', desc: [
    { key: 'desc_intro_hungry', args: [], sep: '' }, { key: 'desc', args: [3], sep: '\n\n' }] }, t),
  'Hungry. \n\nEat 3.');
  assert.equal(javaFormat('%d turns, %s, %.2f', [5.7, 'x', 1]), '5 turns, x, 1.00');
});

test('removal tracker animates only effects that left, and is idle otherwise', () => {
  const tracker = createRemovalTracker();
  const a = { key: 'a' };
  const b = { key: 'b' };
  const rects = [{ visible: true, x: 1, y: 2 }, { visible: true, x: 9, y: 2 }];
  const idle = tracker.update([a, b], rects, 0);
  assert.equal(idle.length, 0);
  assert.equal(tracker.update([a, b], rects, 0.1), idle);
  const gone = tracker.update([a], rects, 0.2);
  assert.equal(gone.length, 1);
  assert.equal(gone[0].eff, b);
  assert.equal(gone[0].x, 9);
  assert.equal(tracker.update([a], rects, 1.0).length, 0);
});

test('layout cache reuses rects until the count or rect changes', () => {
  const layout = createLayoutCache();
  const rect = { x: 31, y: 8, width: 55, height: 16, large: false };
  const first = layout(3, rect);
  assert.equal(layout(3, rect), first);
  assert.deepEqual(first, layoutBuffs(3, rect));
  assert.notEqual(layout(4, rect), first);
});

test('text colour is looked up by kind', () => {
  assert.equal(textColor('positive'), '#00ff00');
  assert.equal(textColor('negative'), '#ff0000');
  assert.equal(textColor('neutral'), '#ffffff');
});
