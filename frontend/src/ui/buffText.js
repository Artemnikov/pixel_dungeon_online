// SPD Buff.name() / desc() for a server Effect: names and desc pieces live in
// the `buffs.<key>.*` locale namespace (imported from SPD's message bundles).

// Strings keep SPD's java.util.Formatter syntax (%s, %d, %.2f, %1$s, %%) and
// are formatted here, like Messages.get(this, key, args...).

const SPEC = /%(?:(\d+)\$)?([-#+ 0,(]*)(\d+)?(?:\.(\d+))?([sdfn%])/g;

export function javaFormat(template, args = []) {
  let next = 0;
  return String(template).replace(SPEC, (m, pos, _flags, _width, prec, conv) => {
    if (conv === '%') return '%';
    if (conv === 'n') return '\n';
    const idx = pos ? Number(pos) - 1 : next++;
    const v = args[idx];
    if (v === undefined) return '';
    if (conv === 'd') return String(Math.trunc(Number(v)));
    if (conv === 'f') return Number(v).toFixed(prec != null ? Number(prec) : 6);
    return String(v);
  });
}

const raw = (t, key) => t(key, { defaultValue: '', interpolation: { skipOnVariables: true } });

export function buffName(eff, t) {
  const text = raw(t, `buffs.${eff.key}.${eff.name_key || 'name'}`);
  return text || eff.name || '';
}

export function buffDesc(eff, t) {
  return (eff.desc || []).map((part) => {
    const text = raw(t, `buffs.${eff.key}.${part.key}`);
    return text ? (part.sep || '') + javaFormat(text, part.args || []) : '';
  }).join('');
}

// RenderedTextBlock: text between underscores is highlighted.
export function splitHighlights(text) {
  return String(text || '').split('_').map((part, i) => ({ text: part, highlight: i % 2 === 1 }))
    .filter((p) => p.text !== '');
}
