import test from 'node:test';
import assert from 'node:assert/strict';
import { glyphFor, layoutText, FONT_CHARS, SPACE_WIDTH } from './bitmapFont.js';

test('glyphs map to the sheet spans parsed from pixel_font.png', () => {
  assert.deepEqual(glyphFor('0'), { x: 83, w: 5, blank: false });
  assert.deepEqual(glyphFor('1'), { x: 89, w: 4, blank: false });
  assert.deepEqual(glyphFor('/'), { x: 78, w: 4, blank: false });
  assert.deepEqual(glyphFor('!'), { x: 3, w: 3, blank: false });
});

test('space is blank with the leading column width', () => {
  assert.equal(glyphFor(' ').blank, true);
  assert.equal(glyphFor(' ').w, SPACE_WIDTH);
});

test('unknown characters fall back to the question mark glyph', () => {
  assert.equal(glyphFor('✗'), glyphFor('?'));
});

test('every non-space char has a distinct, ordered span', () => {
  let prev = -1;
  for (const ch of FONT_CHARS) {
    if (ch === ' ') continue;
    const g = glyphFor(ch);
    assert.ok(g.x > prev, `${ch} out of order`);
    prev = g.x;
  }
});

test('layout applies -1 tracking between glyphs only', () => {
  const a = glyphFor('1').w;
  const b = glyphFor('0').w;
  assert.equal(layoutText('10').width, a + b - 1);
  assert.equal(layoutText('1').width, a);
  assert.equal(layoutText('').width, 0);
});
