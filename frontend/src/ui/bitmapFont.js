export const FONT_HEIGHT = 8;
export const FONT_BASELINE = 6;
export const FONT_TRACKING = -1;
export const FONT_SHEET_WIDTH = 1024;
export const SPACE_WIDTH = 3;

export const FONT_CHARS =
  ' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\u007F';

const GLYPH_SPANS = [
  3, 3, 7, 5, 13, 5, 19, 5, 25, 5, 31, 5, 37, 3, 41, 4, 46, 4, 51, 5,
  57, 5, 63, 4, 68, 5, 74, 3, 78, 4, 83, 5, 89, 4, 94, 5, 100, 5, 106, 5,
  112, 5, 118, 5, 124, 5, 130, 5, 136, 5, 142, 3, 146, 4, 151, 5, 157, 5, 163, 5,
  169, 5, 175, 5, 181, 5, 187, 5, 193, 5, 199, 5, 205, 5, 211, 5, 217, 5, 223, 5,
  229, 5, 235, 5, 241, 5, 247, 5, 253, 7, 261, 6, 268, 5, 274, 5, 280, 5, 286, 5,
  292, 5, 298, 5, 304, 5, 310, 5, 316, 7, 324, 5, 330, 5, 336, 5, 342, 4, 347, 5,
  353, 4, 358, 5, 364, 5, 370, 4, 375, 5, 381, 5, 387, 5, 393, 5, 399, 5, 405, 5,
  411, 5, 417, 5, 423, 3, 427, 4, 432, 5, 438, 5, 444, 7, 452, 5, 458, 5, 464, 5,
  470, 5, 476, 5, 482, 5, 488, 5, 494, 5, 500, 5, 506, 7, 514, 5, 520, 5, 526, 5,
  532, 5, 538, 3, 542, 5, 548, 5, 554, 5,
];

const GLYPHS = new Map();
{
  let span = 0;
  for (const ch of FONT_CHARS) {
    if (ch === ' ') {
      GLYPHS.set(ch, { x: 0, w: SPACE_WIDTH, blank: true });
    } else {
      GLYPHS.set(ch, { x: GLYPH_SPANS[span * 2], w: GLYPH_SPANS[span * 2 + 1], blank: false });
      span += 1;
    }
  }
}

export function glyphFor(ch) {
  return GLYPHS.get(ch) || GLYPHS.get('?');
}

export function layoutText(text) {
  const glyphs = [];
  let width = 0;
  for (const ch of String(text ?? '')) {
    const g = glyphFor(ch);
    glyphs.push({ ch, x: g.x, w: g.w, blank: g.blank });
    width += g.w + FONT_TRACKING;
  }
  if (glyphs.length) width -= FONT_TRACKING;
  return { glyphs, width };
}
