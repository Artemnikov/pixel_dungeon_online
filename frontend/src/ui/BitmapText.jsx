import { layoutText, FONT_HEIGHT } from './bitmapFont';

export default function BitmapText({ text, className = '', small = false }) {
  const { glyphs } = layoutText(text);
  return (
    <span
      className={`bmp ${small ? 'bmp--small' : ''} ${className}`.trim()}
      role="text"
      aria-label={String(text ?? '')}
      style={{ height: `calc(${FONT_HEIGHT} * var(--spd-px))` }}
    >
      {glyphs.map((g, i) => (
        <i
          key={i}
          className="bmp__g"
          aria-hidden="true"
          style={{
            width: `calc(${g.w} * var(--spd-px))`,
            '--gx': g.blank ? -9999 : g.x,
          }}
        />
      ))}
    </span>
  );
}
