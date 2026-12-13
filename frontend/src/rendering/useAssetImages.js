import { useEffect, useState } from 'react';
import { buffSheet, whenSheetLoaded } from '../ui/buffSheets';

import sewerTiles from '../assets/pixel-dungeon/environment/tiles_sewers.png';
import prisonTiles from '../assets/pixel-dungeon/environment/tiles_prison.png';
import terrainFeatures from '../assets/pixel-dungeon/environment/terrain_features.png';
import cavesTiles from '../assets/pixel-dungeon/environment/tiles_caves.png';
import cavesCrystalTiles from '../assets/pixel-dungeon/environment/tiles_caves_crystal.png';
import cavesGnollTiles from '../assets/pixel-dungeon/environment/tiles_caves_gnoll.png';
import cityTiles from '../assets/pixel-dungeon/environment/tiles_city.png';
import hallsTiles from '../assets/pixel-dungeon/environment/tiles_halls.png';
import sewerBossTiles from '../assets/pixel-dungeon/environment/custom_tiles/sewer_boss.png';
import prisonExitTiles from '../assets/pixel-dungeon/environment/custom_tiles/prison_exit.png';
import cityBossTiles from '../assets/pixel-dungeon/environment/custom_tiles/city_boss.png';
import cavesBossTiles from '../assets/pixel-dungeon/environment/custom_tiles/caves_boss.png';
import cavesQuestTiles from '../assets/pixel-dungeon/environment/custom_tiles/caves_quest.png';
import hallsSpecialTiles from '../assets/pixel-dungeon/environment/custom_tiles/halls_special.png';
import water0 from '../assets/pixel-dungeon/environment/water0.png';
import water1 from '../assets/pixel-dungeon/environment/water1.png';
import water2 from '../assets/pixel-dungeon/environment/water2.png';
import water3 from '../assets/pixel-dungeon/environment/water3.png';
import water4 from '../assets/pixel-dungeon/environment/water4.png';
import warriorSprite from '../assets/pixel-dungeon/sprites/warrior.png';
import mageSprite from '../assets/pixel-dungeon/sprites/mage.png';
import rogueSprite from '../assets/pixel-dungeon/sprites/rogue.png';
import huntressSprite from '../assets/pixel-dungeon/sprites/huntress.png';
import duelistSprite from '../assets/pixel-dungeon/sprites/duelist.png';
import clericSprite from '../assets/pixel-dungeon/sprites/cleric.png';
import itemsSprite from '../assets/pixel-dungeon/sprites/items.png';
import ratSprite from '../assets/pixel-dungeon/sprites/rat.png';
import crabSprite from '../assets/pixel-dungeon/sprites/crab.png';
import slimeSprite from '../assets/pixel-dungeon/sprites/slime.png';
import snakeSprite from '../assets/pixel-dungeon/sprites/snake.png';
import batSprite from '../assets/pixel-dungeon/sprites/bat.png';
import hawkSprite from '../assets/pixel-dungeon/sprites/spirit_hawk.png';
import gnollSprite from '../assets/pixel-dungeon/sprites/gnoll.png';
import shopkeeperSprite from '../assets/pixel-dungeon/sprites/shopkeeper.png';
import impSprite from '../assets/pixel-dungeon/sprites/demon.png';
import wandmakerSprite from '../assets/pixel-dungeon/sprites/wandmaker.png';
import rotHeartSprite from '../assets/pixel-dungeon/sprites/rot_heart.png';
import rotLasherSprite from '../assets/pixel-dungeon/sprites/rot_lasher.png';
import elementalSprite from '../assets/pixel-dungeon/sprites/elemental.png';
import ratKingSprite from '../assets/pixel-dungeon/sprites/ratking.png';
import gooSprite from '../assets/pixel-dungeon/sprites/goo.png';
import scorpioSprite from '../assets/pixel-dungeon/sprites/scorpio.png';
import skeletonSprite from '../assets/pixel-dungeon/sprites/skeleton.png';
import thiefSprite from '../assets/pixel-dungeon/sprites/thief.png';
import dm100Sprite from '../assets/pixel-dungeon/sprites/dm100.png';
import guardSprite from '../assets/pixel-dungeon/sprites/guard.png';
import necromancerSprite from '../assets/pixel-dungeon/sprites/necromancer.png';
import wraithSprite from '../assets/pixel-dungeon/sprites/wraith.png';
import piranhaSprite from '../assets/pixel-dungeon/sprites/piranha.png';
import mimicSprite from '../assets/pixel-dungeon/sprites/mimic.png';
import statueSprite from '../assets/pixel-dungeon/sprites/statue.png';
import sentrySprite from '../assets/pixel-dungeon/sprites/red_sentry.png';
import beeSprite from '../assets/pixel-dungeon/sprites/bee.png';
import kingSprite from '../assets/pixel-dungeon/sprites/king.png';
import ghoulSprite from '../assets/pixel-dungeon/sprites/ghoul.png';
import monkSprite from '../assets/pixel-dungeon/sprites/monk.png';
import warlockSprite from '../assets/pixel-dungeon/sprites/warlock.png';
import golemSprite from '../assets/pixel-dungeon/sprites/golem.png';
import yogSprite from '../assets/pixel-dungeon/sprites/yog.png';
import fistsSprite from '../assets/pixel-dungeon/sprites/yog_fists.png';
import eyeSprite from '../assets/pixel-dungeon/sprites/eye.png';
import ripperSprite from '../assets/pixel-dungeon/sprites/ripper.png';
import spawnerSprite from '../assets/pixel-dungeon/sprites/spawner.png';
import larvaSprite from '../assets/pixel-dungeon/sprites/larva.png';
import succubusSprite from '../assets/pixel-dungeon/sprites/succubus.png';
import pylonSprite from '../assets/pixel-dungeon/sprites/pylon.png';
import tenguSprite from '../assets/pixel-dungeon/sprites/tengu.png';
import dm300Sprite from '../assets/pixel-dungeon/sprites/dm300.png';
import bruteSprite from '../assets/pixel-dungeon/sprites/brute.png';
import swarmSprite from '../assets/pixel-dungeon/sprites/swarm.png';
import ghostSprite from '../assets/pixel-dungeon/sprites/ghost.png';
import spinnerSprite from '../assets/pixel-dungeon/sprites/spinner.png';
import dm200Sprite from '../assets/pixel-dungeon/sprites/dm200.png';
import sheepSprite from '../assets/pixel-dungeon/sprites/sheep.png';
import shamanSprite from '../assets/pixel-dungeon/sprites/shaman.png';
import blacksmithSprite from '../assets/pixel-dungeon/sprites/blacksmith.png';
import crystalSpireSprite from '../assets/pixel-dungeon/sprites/crystal_spire.png';
import crystalWispSprite from '../assets/pixel-dungeon/sprites/crystal_wisp.png';
import crystalGuardianSprite from '../assets/pixel-dungeon/sprites/crystal_guardian.png';
import gnollGeomancerSprite from '../assets/pixel-dungeon/sprites/gnoll_geomancer.png';
import gnollGuardSprite from '../assets/pixel-dungeon/sprites/gnoll_guard.png';
import gnollSapperSprite from '../assets/pixel-dungeon/sprites/gnoll_sapper.png';
import iconsSprite from '../assets/pixel-dungeon/interfaces/icons.png';
import spellIconsSprite from '../assets/pixel-dungeon/effects/spell_icons.png';
import effectsSprite from '../assets/pixel-dungeon/effects/effects.png';
import specksSprite from '../assets/pixel-dungeon/effects/specks.png';
import fireballSprite from '../assets/pixel-dungeon/effects/fireball-short.png';
import statusPaneImg from '../assets/pixel-dungeon/interfaces/status_pane.png';
import bossHpImg from '../assets/pixel-dungeon/interfaces/boss_hp.png';
import toolbarImg from '../assets/pixel-dungeon/interfaces/toolbar.png';

export default function useAssetImages() {
  const [assetImages, setAssetImages] = useState({
    tiles: null,           // sewers (default + back-compat)
    tilesByRegion: {       // SPD-style atlas per biome
      sewers: null,
      prison: null,
      caves: null,
      caves_crystal: null,
      caves_gnoll: null,
      city: null,
      halls: null,
    },
    terrainFeatures: null,
    customTiles: { sewer_boss: null, prison_exit: null, city_boss: null, caves_boss: null, caves_quest: null, halls_special: null },
    waterFrames: [null, null, null, null, null],
    warrior: null,
    mage: null,
    rogue: null,
    huntress: null,
    duelist: null,
    cleric: null,
    items: null,
    rat: null,
    ghost: null,
    crab: null,
    slime: null,
    snake: null,
    bat: null,
    hawk: null,
    gnoll: null,
    shopkeeper: null,
    imp: null,
    wandmaker: null,
    rotHeart: null,
    rotLasher: null,
    elemental: null,
    ratking: null,
    goo: null,
    scorpio: null,
    skeleton: null,
    thief: null,
    dm100: null,
    guard: null,
    necromancer: null,
    wraith: null,
    piranha: null,
    mimic: null,
    statue: null,
    sentry: null,
    bee: null,
    king: null,
    ghoul: null,
    monk: null,
    warlock: null,
    golem: null,
    yog: null,
    fists: null,
    eye: null,
    ripper: null,
    spawner: null,
    larva: null,
    succubus: null,
    pylon: null,
    tengu: null,
    dm300: null,
    brute: null,
    spinner: null,
    dm200: null,
    shaman: null,
    sheep: null,
    swarm: null,
    blacksmith: null,
    crystal_spire: null,
    crystal_wisp: null,
    crystal_guardian: null,
    gnoll_geomancer: null,
    gnoll_guard: null,
    gnoll_sapper: null,
    icons: null,
    spellIcons: null,
    effects: null,
    specks: null,
    fireball: null,
    statusPane: null,
    buffs: null,
    largeBuffs: null,
    bossHp: null,
    toolbar: null,
  });

  useEffect(() => {
    const loadImage = (src, key, onLoad) => {
      const img = new Image();
      img.src = src;
      img.onload = () => {
        if (onLoad) {
          onLoad(img);
        } else {
          setAssetImages(prev => ({ ...prev, [key]: img }));
        }
      };
    };

    const loadWaterFrame = (src, frameIndex) => {
      loadImage(src, null, (img) => {
        setAssetImages(prev => {
          const nextFrames = prev.waterFrames.slice();
          nextFrames[frameIndex] = img;
          return { ...prev, waterFrames: nextFrames };
        });
      });
    };

    const loadRegionTiles = (src, regionKey) => {
      loadImage(src, null, (img) => {
        setAssetImages(prev => ({
          ...prev,
          tilesByRegion: { ...prev.tilesByRegion, [regionKey]: img },
          // Keep legacy `tiles` pointing at sewers so existing callers
          // that haven't migrated yet still work.
          ...(regionKey === 'sewers' ? { tiles: img } : {}),
        }));
      });
    };

    const loadCustomTile = (src, key) => {
      loadImage(src, null, (img) => {
        setAssetImages(prev => ({
          ...prev,
          customTiles: { ...prev.customTiles, [key]: img },
        }));
      });
    };

    loadRegionTiles(sewerTiles, 'sewers');
    loadRegionTiles(prisonTiles, 'prison');
    loadRegionTiles(cavesTiles, 'caves');
    loadRegionTiles(cavesCrystalTiles, 'caves_crystal');
    loadRegionTiles(cavesGnollTiles, 'caves_gnoll');
    loadRegionTiles(cityTiles, 'city');
    loadRegionTiles(hallsTiles, 'halls');
    loadImage(terrainFeatures, 'terrainFeatures');
    loadCustomTile(sewerBossTiles, 'sewer_boss');
    loadCustomTile(prisonExitTiles, 'prison_exit');
    loadCustomTile(cityBossTiles, 'city_boss');
    loadCustomTile(cavesBossTiles, 'caves_boss');
    loadCustomTile(cavesQuestTiles, 'caves_quest');
    loadCustomTile(hallsSpecialTiles, 'halls_special');
    loadWaterFrame(water0, 0);
    loadWaterFrame(water1, 1);
    loadWaterFrame(water2, 2);
    loadWaterFrame(water3, 3);
    loadWaterFrame(water4, 4);
    loadImage(warriorSprite, 'warrior');
    loadImage(mageSprite, 'mage');
    loadImage(rogueSprite, 'rogue');
    loadImage(huntressSprite, 'huntress');
    loadImage(duelistSprite, 'duelist');
    loadImage(clericSprite, 'cleric');
    loadImage(itemsSprite, 'items');
    loadImage(ratSprite, 'rat');
    loadImage(ghostSprite, 'ghost');
    loadImage(crabSprite, 'crab');
    loadImage(slimeSprite, 'slime');
    loadImage(snakeSprite, 'snake');
    loadImage(batSprite, 'bat');
    loadImage(hawkSprite, 'hawk');
    loadImage(gnollSprite, 'gnoll');
    loadImage(shopkeeperSprite, 'shopkeeper');
    loadImage(impSprite, 'imp');
    loadImage(wandmakerSprite, 'wandmaker');
    loadImage(rotHeartSprite, 'rotHeart');
    loadImage(rotLasherSprite, 'rotLasher');
    loadImage(elementalSprite, 'elemental');
    loadImage(ratKingSprite, 'ratking');
    loadImage(gooSprite, 'goo');
    loadImage(scorpioSprite, 'scorpio');
    loadImage(skeletonSprite, 'skeleton');
    loadImage(thiefSprite, 'thief');
    loadImage(dm100Sprite, 'dm100');
    loadImage(guardSprite, 'guard');
    loadImage(necromancerSprite, 'necromancer');
    loadImage(wraithSprite, 'wraith');
    loadImage(piranhaSprite, 'piranha');
    loadImage(mimicSprite, 'mimic');
    loadImage(statueSprite, 'statue');
    loadImage(sentrySprite, 'sentry');
    loadImage(beeSprite, 'bee');
    loadImage(kingSprite, 'king');
    loadImage(ghoulSprite, 'ghoul');
    loadImage(monkSprite, 'monk');
    loadImage(warlockSprite, 'warlock');
    loadImage(golemSprite, 'golem');
    loadImage(yogSprite, 'yog');
    loadImage(fistsSprite, 'fists');
    loadImage(eyeSprite, 'eye');
    loadImage(ripperSprite, 'ripper');
    loadImage(spawnerSprite, 'spawner');
    loadImage(larvaSprite, 'larva');
    loadImage(succubusSprite, 'succubus');
    loadImage(pylonSprite, 'pylon');
    loadImage(tenguSprite, 'tengu');
    loadImage(dm300Sprite, 'dm300');
    loadImage(bruteSprite, 'brute');
    loadImage(spinnerSprite, 'spinner');
    loadImage(dm200Sprite, 'dm200');
    loadImage(sheepSprite, 'sheep');
    loadImage(shamanSprite, 'shaman');
    loadImage(swarmSprite, 'swarm');
    loadImage(blacksmithSprite, 'blacksmith');
    loadImage(crystalSpireSprite, 'crystal_spire');
    loadImage(crystalWispSprite, 'crystal_wisp');
    loadImage(crystalGuardianSprite, 'crystal_guardian');
    loadImage(gnollGeomancerSprite, 'gnoll_geomancer');
    loadImage(gnollGuardSprite, 'gnoll_guard');
    loadImage(gnollSapperSprite, 'gnoll_sapper');
    loadImage(iconsSprite, 'icons');
    loadImage(spellIconsSprite, 'spellIcons');
    loadImage(effectsSprite, 'effects');
    loadImage(specksSprite, 'specks');
    loadImage(fireballSprite, 'fireball');
    loadImage(statusPaneImg, 'statusPane');
    whenSheetLoaded(buffSheet(false), (img) => setAssetImages(prev => ({ ...prev, buffs: img })));
    whenSheetLoaded(buffSheet(true), (img) => setAssetImages(prev => ({ ...prev, largeBuffs: img })));
    loadImage(bossHpImg, 'bossHp');
    loadImage(toolbarImg, 'toolbar');
  }, []);

  return assetImages;
}
