import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import Icon from '../menu/Icon';
import ItemIcon from './ItemIcon';
import WndOverlay from './WndOverlay';
import { WindowLevel } from '../game/window/WindowTypes';
import { MASTERY_COORDS } from '../data/classItems';

// SPD WndJournal.java port: tabbed journal with Guide, Catalog, and Story
// tabs. The Guide tab shows the Adventurer's Guide pages with progressive
// discovery — pages are "Missing" until found via floor pickups or
// first-visit grants.

const GUIDE_PAGE_IDS = [
  'Intro', 'Examining', 'Surprise_Attacks', 'Identifying',
  'Food', 'Alchemy', 'Dieing', 'Searching', 'Strength',
  'Upgrades', 'Looting', 'Levelling', 'Positioning', 'Magic',
  'Chat',
];

function GuideTab({ guidePages = [] }) {
  const { t } = useTranslation();
  const [openPage, setOpenPage] = useState(null);

  if (openPage) {
    return (
      <div className="wnd-journal-tab">
        <button
          className="wnd-journal-guide-back"
          onClick={() => setOpenPage(null)}
        >
          <Icon name="LEFTARROW" /> {t('ui.close')}
        </button>
        <h3 className="wnd-journal-guide-page-title">
          {t(`guide.pages.${openPage}.title`)}
        </h3>
        {t(`guide.pages.${openPage}.body`).split('\n\n').map((p, i) => (
          <p key={i} className="wnd-journal-guide-page-text">{p}</p>
        ))}
      </div>
    );
  }

  return (
    <div className="wnd-journal-tab">
      <div className="wnd-journal-guide-title">{t('guide.title')}</div>
      {GUIDE_PAGE_IDS.map((pageId) => {
        const found = guidePages.includes(pageId);
        return (
          <button
            key={pageId}
            className={`wnd-journal-guide-entry${found ? ' found' : ''}`}
            onClick={() => found && setOpenPage(pageId)}
            disabled={!found}
          >
            <span className="wnd-journal-guide-entry-title">
              {found ? t(`guide.pages.${pageId}.title`) : t('guide.missing')}
            </span>
          </button>
        );
      })}
    </div>
  );
}

function CatalogTab() {
  const { t } = useTranslation();
  return (
    <div className="wnd-journal-tab">
      <div className="wnd-info-desc">
        {t('journal.catalogEmpty', 'Item catalog tracking is not yet available in the online version.')}
      </div>
    </div>
  );
}

function StoryTab({ depth }) {
  const { t } = useTranslation();
  const regions = [
    { name: t('journal.sewers', 'Sewers'), desc: t('journal.sewersStory', 'The sewers beneath the city are infested with rats, gnolls, and slimes. Goo, a conglomerate of vile substances, guards the way down.') },
    { name: t('journal.prison', 'Prison'), desc: t('journal.prisonStory', 'The abandoned prison is home to skeletons, thieves, and guards. Tengu, the enigmatic assassin, awaits in the depths.') },
    { name: t('journal.caves', 'Caves'), desc: t('journal.cavesStory', 'The caves are filled with bats, gnoll brutes, and shamans. DM-300, an ancient dwarven defense machine, guards the passage.') },
    { name: t('journal.city', 'Dwarven City'), desc: t('journal.cityStory', 'The dwarven city is ruled by the undead King of Dwarves. Monks, golems, and warlocks patrol the halls.') },
    { name: t('journal.halls', 'Demon Halls'), desc: t('journal.hallsStory', 'The demon halls are the domain of Yog-Dzewa. Evil Eyes, scorpios, and ripper demons stalk the darkness.') },
  ];
  const currentRegion = Math.min(4, Math.floor((depth - 1) / 5));

  return (
    <div className="wnd-journal-tab">
      {regions.map((r, i) => (
        <div
          key={i}
          className={`wnd-journal-story-region${i <= currentRegion ? ' visited' : ''}`}
        >
          <div className="wnd-journal-story-name">{r.name}</div>
          <div className="wnd-journal-story-desc">{i <= currentRegion ? r.desc : '???'}</div>
        </div>
      ))}
    </div>
  );
}

export default function WndJournal({ depth, guidePages, onClose }) {
  const { t } = useTranslation();
  const [tab, setTab] = useState(0);

  const tabs = [
    { label: t('journal.guide', 'Guide'), icon: <ItemIcon coords={MASTERY_COORDS} spd /> },
    { label: t('journal.catalog', 'Catalog'), icon: <Icon name="CATALOG" /> },
    { label: t('journal.story', 'Story'), icon: <Icon name="JOURNAL" /> },
  ];

  return (
    <WndOverlay id="wnd-journal" level={WindowLevel.BASE} onClose={onClose}>
      <div className="wnd-hero spd-window" onClick={(e) => e.stopPropagation()}>
        <div className="wnd-hero-tabs">
          {tabs.map((tb, i) => (
            <button
              key={i}
              className={`wnd-hero-tab-btn spd-tab${tab === i ? ' spd-tab--selected active' : ''}`}
              onClick={() => setTab(i)}
            >
              <span className="wnd-hero-tab-icon">{tb.icon}</span>
              <span className="wnd-hero-tab-label">{tb.label}</span>
            </button>
          ))}
        </div>
        <div className="wnd-hero-content spd-scroll">
          {tab === 0 && <GuideTab guidePages={guidePages} />}
          {tab === 1 && <CatalogTab />}
          {tab === 2 && <StoryTab depth={depth} />}
        </div>
        <button className="wnd-close-btn spd-btn" onClick={onClose}>{t('ui.close')}</button>
      </div>
    </WndOverlay>
  );
}
