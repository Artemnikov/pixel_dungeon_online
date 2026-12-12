import '../styles/index.css';
import ItemIcon from '../ui/ItemIcon';

const ZOOMS = [2, 3, 4];

const COLORS = [
  ['positive', 'Positive'],
  ['negative', 'Negative'],
  ['warning', 'Warning'],
  ['neutral', 'Neutral'],
  ['upgraded', 'Upgraded'],
  ['degraded', 'Degraded'],
  ['enhanced', 'Enhanced'],
  ['faded', 'Faded'],
  ['energy', 'Energy'],
];

const SLOTS = [
  ['spd-slot', 'plain'],
  ['spd-slot spd-slot--equipped', 'equipped'],
  ['spd-slot spd-slot--cursed', 'cursed'],
  ['spd-slot spd-slot--unidentified-known', 'unid known'],
  ['spd-slot spd-slot--unidentified', 'unid'],
  ['spd-slot spd-slot--cursed spd-slot--equipped', 'cursed eq'],
];

function Section({ title, children }) {
  return (
    <div style={{ marginBottom: 'calc(8 * var(--spd-px))' }}>
      <div className="spd-text spd-c-faded" style={{ marginBottom: 'calc(2 * var(--spd-px))' }}>{title}</div>
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-start', gap: 'calc(4 * var(--spd-px))' }}>
        {children}
      </div>
    </div>
  );
}

function Column({ z }) {
  return (
    <div className="spd-zoom" style={{ '--z': z, padding: 16, flex: '0 0 auto', width: 'calc(130 * var(--spd-px))' }}>
      <div className="spd-text" style={{ marginBottom: 8, fontFamily: 'monospace', fontSize: 14 }}>--z: {z}</div>

      <Section title="window">
        <div className="spd-window" style={{ width: 'calc(120 * var(--spd-px) + 12 * var(--spd-px))' }}>
          <div style={{ padding: 'calc(2 * var(--spd-px))' }}>
            <h2 className="spd-title">Wand of Firebolt</h2>
            <div className="spd-divider" style={{ margin: 'calc(2 * var(--spd-px)) 0' }} />
            <p className="spd-text" style={{ margin: 0 }}>
              A <span className="spd-hl">crackling</span> wand. Добро пожаловать в подземелье
            </p>
            <div style={{ display: 'flex', gap: 'calc(1 * var(--spd-px))', marginTop: 'calc(3 * var(--spd-px))' }}>
              <button type="button" className="spd-btn" style={{ flex: 1 }}>Zap</button>
              <button type="button" className="spd-btn" style={{ flex: 1 }} disabled>Disabled</button>
            </div>
            <button type="button" className="spd-btn spd-btn--grey" style={{ width: '100%', marginTop: 'calc(1 * var(--spd-px))' }}>Назад</button>
          </div>
        </div>
      </Section>

      <Section title="window silver">
        <div className="spd-window spd-window--silver" style={{ width: 'calc(80 * var(--spd-px))' }}>
          <div className="spd-text" style={{ padding: 'calc(2 * var(--spd-px))' }}>Silver window</div>
        </div>
      </Section>

      <Section title="toast / opaque / pane">
        <div className="spd-toast">Toast text</div>
        <div className="spd-toast spd-toast--opaque">Opaque</div>
        <div className="spd-pane" style={{ width: 'calc(50 * var(--spd-px))', height: 'calc(24 * var(--spd-px))' }}>Pane</div>
      </Section>

      <Section title="tags">
        <div className="spd-tag">1</div>
        <div className="spd-tag spd-tag--danger">3</div>
        <div className="spd-tag spd-tag--resume">R</div>
        <div className="spd-tag spd-tag--loot">L</div>
      </Section>

      <Section title="tabs">
        <div className="spd-tabs" style={{ display: 'flex', alignItems: 'flex-end' }}>
          <button type="button" className="spd-tab spd-tab--selected" style={{ width: 'calc(30 * var(--spd-px))' }}>Main</button>
          <button type="button" className="spd-tab" style={{ width: 'calc(30 * var(--spd-px))' }}>Bag</button>
        </div>
      </Section>

      <Section title="slots">
        {SLOTS.map(([cls, label]) => (
          <button key={label} type="button" className={cls} title={label} style={{ width: 'calc(18 * var(--spd-px))', height: 'calc(24 * var(--spd-px))' }}>
            <ItemIcon coords={[0, 0]} size={16 * z} />
          </button>
        ))}
      </Section>

      <Section title="colors">
        <div className="spd-text">
          {COLORS.map(([k, label]) => (
            <div key={k} className={`spd-c-${k}`}>{label}</div>
          ))}
        </div>
      </Section>

      <Section title="scroll">
        <div className="spd-scroll spd-text" style={{ height: 'calc(30 * var(--spd-px))', width: 'calc(80 * var(--spd-px))', background: 'rgba(0,0,0,.3)' }}>
          {Array.from({ length: 12 }, (_, i) => <div key={i}>Line {i + 1} Добро пожаловать</div>)}
        </div>
      </Section>
    </div>
  );
}

export default function SpdUiPreview() {
  return (
    <div style={{ position: 'fixed', inset: 0, overflow: 'auto', background: '#3d4a38' }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', width: 'max-content' }}>
        {ZOOMS.map((z) => <Column key={z} z={z} />)}
      </div>
    </div>
  );
}
