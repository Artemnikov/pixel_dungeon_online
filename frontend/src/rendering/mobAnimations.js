import { TILE_SIZE, TILE_SCALE, ENTITY_LIFT } from '../constants';

// Every mob sprite animation, transcribed from the SPD *Sprite.java classes
// (sprites/ + the nested sprite classes in levels/rooms and actors/). Frame
// indices are absolute in TextureFilm row-major order: cols = floor(sheetWidth / fw).
// fps/loop mirror MovieClip.Animation. `raise` is CharSprite.perspectiveRaise in
// native pixels (default 6, i.e. 6/16 of a tile = ENTITY_LIFT at 2x).

const DEFAULT_RAISE = 6;
const DEFAULT_ATTACK_MS = 250;

const loop = (fps, frames) => ({ fps, frames, loop: true });
const once = (fps, frames) => ({ fps, frames, loop: false });
const shift = (a, c) => ({ ...a, frames: a.frames.map((f) => f + c) });
const shiftAll = (anims, c) => Object.fromEntries(Object.entries(anims).map(([k, a]) => [k, shift(a, c)]));
const rep = (frame, n) => Array(n).fill(frame);

const sprite = (sheet, fw, fh, anims, extra = {}) => ({ sheet, fw, fh, raise: DEFAULT_RAISE, anims, ...extra });

const withZap = (anims) => ({ ...anims, zap: anims.attack });

const RAT = {
  idle: loop(2, [0, 0, 0, 1]),
  run: loop(10, [6, 7, 8, 9, 10]),
  attack: once(15, [2, 3, 4, 5, 0]),
  die: once(10, [11, 12, 13, 14]),
};
const ALBINO = {
  idle: loop(2, [16, 16, 16, 17]),
  run: loop(10, [22, 23, 24, 25, 26]),
  attack: once(15, [18, 19, 20, 21]),
  die: once(10, [27, 28, 29, 30]),
};
const FETID_RAT = {
  idle: loop(2, [32, 32, 32, 33]),
  run: loop(10, [38, 39, 40, 41, 42]),
  attack: once(15, [34, 35, 36, 37, 32]),
  die: once(10, [43, 44, 45, 46]),
};

const SNAKE = {
  idle: loop(10, [...rep(0, 15), ...rep(1, 10), 2, 3, 2, 1, 1]),
  run: loop(8, [4, 5, 6, 7]),
  attack: once(15, [8, 9, 10, 9, 0]),
  die: once(10, [11, 12, 13]),
};

const GNOLL = {
  idle: loop(2, [0, 0, 0, 1, 0, 0, 1, 1]),
  run: loop(12, [4, 5, 6, 7]),
  attack: once(12, [2, 3, 0]),
  die: once(12, [8, 9, 10]),
};

const SWARM = {
  idle: loop(15, [0, 1, 2, 3, 4, 5]),
  run: loop(15, [0, 1, 2, 3, 4, 5]),
  attack: once(20, [6, 7, 8, 9]),
  die: once(15, [10, 11, 12, 13, 14]),
};

const CRAB = {
  idle: loop(5, [0, 1, 0, 2]),
  run: loop(15, [3, 4, 5, 6]),
  attack: once(12, [7, 8, 9]),
  die: once(12, [10, 11, 12, 13]),
};
const SLOW_CRAB = (c) => ({ ...shiftAll(CRAB, c), run: loop(10, [3, 4, 5, 6].map((f) => f + c)) });

const SLIME = {
  idle: loop(3, [0, 1, 1, 0]),
  run: loop(10, [0, 2, 3, 3, 2, 0]),
  attack: once(15, [2, 3, 4, 6, 5]),
  die: once(10, [0, 5, 6, 7]),
};

const GOO = {
  idle: loop(10, [2, 1, 0, 0, 1]),
  run: loop(15, [3, 2, 1, 2]),
  pump: loop(20, [4, 3, 2, 1, 0]),
  pumpAttack: once(20, [4, 3, 2, 1, 0, 7]),
  attack: once(10, [8, 9, 10]),
  die: once(10, [5, 6, 7]),
};

const SKELETON = {
  idle: loop(12, [...rep(0, 13), 1, 2, 3]),
  run: loop(15, [4, 5, 6, 7, 8, 9]),
  attack: once(15, [14, 15, 16]),
  die: once(12, [10, 11, 12, 13]),
};

const THIEF = {
  idle: loop(1, [0, 0, 0, 1, 0, 0, 0, 0, 1]),
  run: loop(15, [0, 0, 2, 3, 3, 4]),
  attack: once(12, [10, 11, 12, 0]),
  die: once(10, [5, 6, 7, 8, 9]),
};
const BANDIT = {
  idle: loop(1, [21, 21, 21, 22, 21, 21, 21, 21, 22]),
  run: loop(15, [21, 21, 23, 24, 24, 25]),
  attack: once(12, [31, 32, 33]),
  die: once(10, [25, 27, 28, 29, 30]),
};

const DM100 = {
  idle: loop(1, [0, 1]),
  run: loop(12, [6, 7, 8, 9]),
  attack: once(12, [2, 3, 4, 0]),
  zap: once(8, [5, 5, 1]),
  die: once(12, [10, 11, 12, 13, 14, 15]),
};

const GUARD = {
  idle: loop(2, [0, 0, 0, 1, 0, 0, 1, 1]),
  run: loop(15, [2, 3, 4, 5, 6, 7]),
  attack: once(12, [8, 9, 10]),
  die: once(8, [11, 12, 13, 14]),
};

const necromancer = (c) => {
  const zap = once(10, [5, 6, 7, 8].map((f) => f + c));
  return {
    idle: loop(1, [0, 0, 0, 1, 0, 0, 0, 0, 1].map((f) => f + c)),
    run: loop(8, [0, 0, 0, 2, 3, 4].map((f) => f + c)),
    zap,
    attack: zap,
    charge: loop(5, [7, 8].map((f) => f + c)),
    die: once(10, [9, 10, 11, 12].map((f) => f + c)),
  };
};

const BAT = {
  idle: loop(8, [0, 1]),
  run: loop(12, [0, 1]),
  attack: once(12, [2, 3, 0, 1]),
  die: once(12, [4, 5, 6]),
};

const BRUTE = {
  idle: loop(2, [0, 0, 0, 1, 0, 0, 1, 1]),
  run: loop(12, [4, 5, 6, 7]),
  attack: once(12, [2, 3, 0]),
  die: once(12, [8, 9, 10]),
};
const ARMORED_BRUTE = {
  idle: loop(2, [21, 21, 21, 22, 21, 21, 22, 22]),
  run: loop(12, [25, 26, 27, 28]),
  attack: once(12, [23, 24]),
  die: once(12, [29, 30, 31]),
};

const TENGU = {
  idle: loop(2, [0, 0, 0, 1]),
  run: loop(15, [2, 3, 4, 5, 0]),
  attack: once(15, [6, 7, 7, 0]),
  zap: once(15, [6, 7, 7, 0]),
  die: once(8, [8, 9, 10, 10, 10, 10, 10, 10]),
};

const WRAITH = {
  idle: loop(5, [0, 1]),
  run: loop(10, [0, 1]),
  attack: once(10, [0, 2, 3]),
  die: once(8, [0, 4, 5, 6, 7]),
};

const PIRANHA = {
  idle: loop(8, [0, 1, 2, 1]),
  run: loop(20, [0, 1, 2, 1]),
  attack: once(20, [3, 4, 5, 6, 7, 8, 9, 10, 11]),
  die: once(4, [12, 13, 14]),
};

const MIMIC = {
  advancedHiding: loop(1, [0]),
  hiding: loop(1, [1, 1, 1, 1, 1, 2]),
  idle: loop(5, [3, 3, 3, 4, 4]),
  run: loop(10, [3, 4, 5, 6, 6, 5, 4]),
  attack: once(10, [3, 7, 8, 9]),
  die: once(5, [10, 11, 12]),
};

const STATUE = {
  idle: loop(2, [0, 0, 0, 0, 0, 1, 1]),
  run: loop(15, [2, 3, 4, 5, 6, 7]),
  attack: once(12, [8, 9, 10]),
  die: once(5, [11, 12, 13, 14, 15, 15]),
};
const STATUE_TIER_FRAMES = [0, 21, 32, 43, 54, 65];
const STATUE_TIER_VARIANTS = Object.fromEntries(STATUE_TIER_FRAMES.map((c, tier) => [
  `tier${tier}`,
  { idle: shift(STATUE.idle, c), run: shift(STATUE.run, c), attack: shift(STATUE.attack, c) },
]));
const statueTier = (mob) => Math.max(0, Math.min(5, Math.trunc(mob.armor_tier ?? 1)));

const BEE = {
  idle: loop(12, [0, 1, 1, 0, 2, 2]),
  run: loop(15, [0, 1, 1, 0, 2, 2]),
  attack: once(20, [3, 4, 5, 6]),
  die: once(20, [7, 8, 9, 10]),
};

const SENTRY = {
  idle: loop(1, [0]),
  run: loop(1, [0]),
  attack: loop(1, [0]),
  zap: loop(1, [0]),
  charge: loop(1, [0]),
  die: loop(1, [0]),
};

const DM200 = {
  idle: loop(10, [0, 1]),
  run: loop(10, [2, 3]),
  attack: once(15, [4, 5, 6]),
  zap: once(15, [7, 8, 8, 7]),
  die: once(8, [9, 10, 11]),
};
const DM201 = {
  idle: loop(2, [12, 13]),
  run: loop(2, [12, 13]),
  attack: once(15, [16, 17, 18]),
  zap: once(15, [19, 20, 20, 19]),
  die: once(8, [21, 22, 23]),
};

const SPINNER = {
  idle: loop(10, [0, 0, 0, 0, 0, 1, 0, 1]),
  run: loop(15, [0, 2, 0, 3]),
  attack: once(12, [0, 4, 5, 0]),
  zap: once(12, [0, 4, 5, 0]),
  die: once(12, [6, 7, 8, 9]),
};

const GHOUL = {
  idle: loop(2, [0, 0, 0, 1]),
  run: loop(12, [2, 3, 4, 5, 6, 7]),
  attack: once(12, [0, 8, 9]),
  die: once(15, [0, 10, 11, 12, 13]),
};

const elemental = (c) => {
  const attack = once(15, [4, 5, 6].map((f) => f + c));
  return {
    idle: loop(10, [0, 1, 2].map((f) => f + c)),
    run: loop(12, [0, 1, 3].map((f) => f + c)),
    attack,
    zap: attack,
    die: once(15, [7, 8, 9, 10, 11, 12, 13, 12].map((f) => f + c)),
  };
};

const WARLOCK = {
  idle: loop(2, [0, 0, 0, 1, 0, 0, 1, 1]),
  run: loop(15, [0, 2, 3, 4]),
  attack: once(12, [0, 5, 6]),
  zap: once(12, [0, 5, 6]),
  die: once(15, [0, 7, 8, 8, 9, 10]),
};

const MONK = {
  idle: loop(6, [1, 0, 1, 2]),
  run: loop(15, [11, 12, 13, 14, 15, 16]),
  attack: once(12, [3, 4, 3, 4]),
  kick: once(10, [5, 6, 5]),
  die: once(15, [1, 7, 8, 8, 9, 10]),
};
const SENIOR = {
  idle: loop(6, [18, 17, 18, 19]),
  run: loop(15, [28, 29, 30, 31, 32, 33]),
  attack: once(12, [20, 21, 20, 21]),
  kick: once(10, [22, 23, 22]),
  die: once(15, [18, 24, 25, 25, 26, 27]),
};

const GOLEM = {
  idle: loop(4, [0, 1]),
  run: loop(12, [2, 3, 4, 5]),
  attack: once(10, [6, 7, 8]),
  zap: once(10, [6, 7, 8]),
  die: once(15, [9, 10, 11, 12, 13]),
};

const DM300 = {
  idle: loop(10, [0, 1]),
  run: loop(10, [0, 2]),
  attack: once(15, [3, 4, 5]),
  zap: once(15, [6, 7, 7, 6]),
  charge: loop(4, [0, 10]),
  die: once(20, [0, 10, 0, 10, 0, 10, 0, 10, 0, 10, 0, 10, 0, 10, 0, 10, 0, 10, 0, 10]),
};
const DM300_ENRAGED = {
  idle: loop(15, [10, 11]),
  run: loop(15, [10, 12]),
  attack: once(15, [13, 14, 15]),
};

const SUCCUBUS = {
  idle: loop(8, [...rep(0, 14), 1, 2, 2, 2, 2, 1]),
  run: loop(15, [3, 4, 5, 6, 7, 8]),
  attack: once(12, [9, 10, 11]),
  die: once(10, [12]),
};

const EYE = {
  idle: loop(8, [0, 1, 2]),
  charge: loop(12, [3, 4]),
  run: loop(12, [5, 6]),
  attack: once(8, [4, 3]),
  zap: once(8, [4, 3]),
  die: once(8, [7, 8, 9]),
};

const SCORPIO = {
  idle: loop(12, [...rep(0, 8), 1, 2, 1, 2, 1, 2]),
  run: loop(8, [5, 5, 6, 6]),
  attack: once(15, [0, 3, 4]),
  zap: once(15, [0, 3, 4]),
  die: once(12, [0, 7, 8, 9, 10]),
};
const ACIDIC = {
  idle: loop(12, [...rep(15, 8), 16, 17, 16, 17, 16, 17]),
  run: loop(4, [20, 21]),
  attack: once(15, [15, 18, 19]),
  zap: once(15, [15, 18, 19]),
  die: once(12, [15, 22, 23, 24, 25]),
};

const RIPPER = {
  idle: loop(4, [1, 0, 1, 2]),
  run: loop(15, [3, 4, 5, 6, 7, 8]),
  attack: once(12, [0, 9, 10, 9]),
  stab: once(12, [0, 9, 11, 9]),
  prep: loop(1, [9]),
  leap: loop(1, [12]),
  die: once(15, [1, 13, 14, 15, 16]),
};

const KING = {
  idle: loop(12, [...rep(0, 12), 1, 2]),
  run: loop(15, [3, 4, 5, 6, 7, 8]),
  attack: once(15, [9, 10, 11]),
  die: once(8, [12, 13, 14, 15]),
};

const SPAWNER_FRAMES = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15];
const SPAWNER = {
  idle: loop(8, SPAWNER_FRAMES),
  run: loop(8, SPAWNER_FRAMES),
  attack: once(8, SPAWNER_FRAMES),
  die: once(8, SPAWNER_FRAMES),
};

const PYLON = {
  idle: once(1, [0]),
  run: once(1, [0]),
  attack: once(1, [0]),
  die: once(1, [2]),
};
const PYLON_ACTIVE = {
  idle: once(1, [1]),
  run: once(1, [1]),
  attack: once(1, [1]),
};

const YOG = {
  idle: loop(10, [0, 1, 2, 2, 1, 0, 3, 4, 4, 3, 0, 5, 6, 6, 5]),
  run: loop(12, [0]),
  attack: once(12, [0]),
  die: once(10, [0, 7, 8, 9]),
};

const fist = (c) => ({
  idle: loop(2, [c, c, c + 1]),
  run: loop(3, [c, c + 1]),
  attack: once(3, [c]),
  zap: once(8, [c, c + 5, c + 6]),
  die: once(10, [c, c + 2, c + 3, c + 4]),
});

const LARVA = {
  idle: loop(5, [4, 4, 4, 4, 4, 5, 5]),
  run: loop(12, [0, 1, 2, 3]),
  attack: once(15, [6, 5, 7]),
  die: once(10, [8]),
};

const RATKING = {
  idle: loop(2, [0, 0, 0, 1]),
  run: loop(10, [2, 3, 4, 5, 6]),
  attack: once(15, [0]),
  die: once(10, [0]),
};

const SHOPKEEPER_IDLE = loop(10, [1, 1, 1, 1, 1, 0, 0, 0, 0]);
const SHOPKEEPER = {
  idle: SHOPKEEPER_IDLE,
  run: SHOPKEEPER_IDLE,
  attack: SHOPKEEPER_IDLE,
  die: once(20, [0]),
};

const IMP = {
  idle: loop(10, [
    0, 1, 2, 3, 0, 1, 2, 3, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4,
    0, 1, 2, 3, 0, 1, 2, 3, 0, 1, 3, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4,
  ]),
  run: loop(20, [0]),
  die: once(10, [0, 3, 2, 1, 0, 3, 2, 1, 0]),
};

const GHOST = {
  idle: loop(5, [0, 1]),
  run: loop(10, [0, 1]),
  attack: once(10, [0, 2, 3]),
  die: once(8, [0, 4, 5, 6, 7]),
};

const WANDMAKER = {
  idle: loop(10, [...rep(0, 14), 1, 2, 3, 3, 3, 3, 3, 3, 2, 1]),
  run: loop(20, [0]),
  die: once(20, [0]),
};

const BLACKSMITH = {
  idle: loop(15, [0, 0, 0, 0, 0, 0, 0, 1, 2, 2, 2, 3]),
  run: loop(20, [0]),
  die: once(20, [0]),
};

const crystalSpireVariant = (c, stage) => {
  const idle = loop(1, [c + stage]);
  return { idle, run: idle, attack: idle, zap: idle, die: once(1, [c + 4]) };
};
const CRYSTAL_SPIRE_VARIANTS = {};
for (let color = 0; color < 3; color++) {
  for (let stage = 0; stage < 4; stage++) {
    CRYSTAL_SPIRE_VARIANTS[`c${color}_s${stage}`] = crystalSpireVariant(color * 5, stage);
  }
}
const crystalSpireVariantKey = (mob) => {
  const color = Math.max(0, Math.min(2, Math.trunc(mob.color_variant ?? 0)));
  const maxHp = mob.max_hp || 300;
  const hpPct = (mob.hp ?? maxHp) / maxHp;
  const stage = hpPct > 0.9 ? 0 : hpPct > 0.67 ? 1 : hpPct > 0.33 ? 2 : 3;
  return `c${color}_s${stage}`;
};

const crystalWisp = (c) => {
  const attack = once(16, [c + 2, c + 3, c + 4, c + 5]);
  return {
    idle: loop(1, [c + 0]),
    run: loop(12, [c + 0, c + 0, c + 0, c + 1]),
    attack,
    zap: attack,
    die: once(15, [c + 6, c + 7, c + 8, c + 9, c + 10, c + 11, c + 12, c + 11]),
  };
};
const CRYSTAL_WISP_VARIANTS = {
  c0: crystalWisp(0),
  c1: crystalWisp(13),
  c2: crystalWisp(26),
};

const crystalGuardian = (c) => ({
  idle: loop(2, [c + 0, c + 0, c + 0, c + 0, c + 0, c + 1, c + 1]),
  run: loop(15, [c + 2, c + 3, c + 4, c + 5, c + 6, c + 7]),
  attack: once(12, [c + 8, c + 9, c + 10]),
  die: once(5, [c + 11, c + 12, c + 13, c + 14, c + 15, c + 15]),
  crumple: loop(1, [c + 15]),
});
const CRYSTAL_GUARDIAN_VARIANTS = {
  c0: crystalGuardian(0),
  c1: crystalGuardian(21),
  c2: crystalGuardian(42),
};

const colorVariantKey = (mob) => `c${Math.max(0, Math.min(2, Math.trunc(mob.color_variant ?? 0)))}`;

const gnollGeomancer = (ofs, isStatue) => {
  const attack = once(12, [ofs + 2, ofs + 3, ofs + 0]);
  return {
    idle: loop(isStatue ? 1 : 2, [ofs + 0, ofs + 0, ofs + 0, ofs + 1, ofs + 0, ofs + 0, ofs + 1, ofs + 1]),
    run: loop(12, [ofs + 4, ofs + 5, ofs + 6, ofs + 7]),
    attack,
    zap: attack,
    die: once(12, [ofs + 8, ofs + 9, ofs + 10]),
  };
};

const SHEEP_IDLE = loop(8, [...rep(0, 12), 1, 2, 3, 0]);
const SHEEP = {
  idle: SHEEP_IDLE,
  run: SHEEP_IDLE,
  attack: SHEEP_IDLE,
  die: once(20, [0]),
};

const ROT_HEART = {
  idle: loop(1, [0]),
  run: loop(1, [0]),
  attack: once(1, [0]),
  die: once(8, [1, 2, 3, 4, 5, 6, 7, 7, 7]),
};
const ROT_LASHER = {
  idle: loop(0, [0]),
  run: loop(0, [0]),
  attack: once(24, [0, 1, 2, 2, 1]),
  die: once(12, [3, 4, 5, 6]),
};

const HAWK = {
  idle: loop(6, [0, 1]),
  run: loop(8, [0, 1]),
  attack: once(12, [2, 3, 0, 1]),
  die: once(12, [4, 5, 6]),
};

const shaman = (c) => {
  const attack = once(12, [c + 2, c + 3, c + 0]);
  return {
    idle: loop(2, [0, 0, 0, 1, 0, 0, 1, 1].map((f) => f + c)),
    run: loop(12, [4, 5, 6, 7].map((f) => f + c)),
    attack,
    zap: attack,
    die: once(12, [8, 9, 10].map((f) => f + c)),
  };
};

const fistSplash = (color) => ({ count: 10, color });

const ENTRY_LIST = {
  Rat: sprite('rat', 16, 15, RAT),
  'Albino Rat': sprite('rat', 16, 15, ALBINO),
  'Fetid Rat': sprite('rat', 16, 15, FETID_RAT),
  Snake: sprite('snake', 12, 11, SNAKE),
  Gnoll: sprite('gnoll', 12, 15, GNOLL),
  'Gnoll Exile': sprite('gnoll', 12, 15, shiftAll(GNOLL, 21)),
  'Gnoll Trickster': sprite('gnoll', 12, 15, withZap(shiftAll(GNOLL, 42))),
  'Red Shaman': sprite('shaman', 12, 15, shaman(0)),
  'Blue Shaman': sprite('shaman', 12, 15, shaman(21)),
  'Purple Shaman': sprite('shaman', 12, 15, shaman(42)),
  Swarm: sprite('swarm', 16, 16, SWARM),
  Crab: sprite('crab', 16, 16, CRAB),
  'Hermit Crab': sprite('crab', 16, 16, SLOW_CRAB(16)),
  'Great Crab': sprite('crab', 16, 16, SLOW_CRAB(32)),
  Slime: sprite('slime', 14, 12, SLIME),
  'Caustic Slime': sprite('slime', 14, 12, shiftAll(SLIME, 9)),
  Goo: sprite('goo', 20, 14, GOO),

  Skeleton: sprite('skeleton', 12, 15, SKELETON),
  NecroSkeleton: sprite('skeleton', 12, 15, SKELETON, { brightness: 0.75 }),
  Thief: sprite('thief', 12, 13, THIEF),
  Bandit: sprite('thief', 12, 13, BANDIT),
  'DM-100': sprite('dm100', 16, 14, DM100),
  Guard: sprite('guard', 12, 16, GUARD),
  Necromancer: sprite('necromancer', 16, 16, necromancer(0)),
  'Spectral Necromancer': sprite('necromancer', 16, 16, necromancer(16)),
  Bat: sprite('bat', 15, 15, BAT),
  'Spirit Hawk': sprite('hawk', 15, 15, HAWK),
  Brute: sprite('brute', 12, 16, BRUTE),
  'Armored Brute': sprite('brute', 12, 16, ARMORED_BRUTE),
  Tengu: sprite('tengu', 14, 16, TENGU),

  Wraith: sprite('wraith', 14, 15, WRAITH),
  'Tormented Spirit': sprite('wraith', 14, 15, shiftAll(WRAITH, 9)),
  Piranha: sprite('piranha', 12, 16, PIRANHA, { raise: 3.2 }),
  'Phantom Piranha': sprite('piranha', 12, 16, shiftAll(PIRANHA, 21), { raise: 3.2 }),
  Mimic: sprite('mimic', 16, 16, MIMIC, { raise: 5 }),
  'Golden Mimic': sprite('mimic', 16, 16, shiftAll(MIMIC, 16), { raise: 5 }),
  'Crystal Mimic': sprite('mimic', 16, 16, shiftAll(MIMIC, 32), { raise: 5 }),
  'Ebony Mimic': sprite('mimic', 16, 16, shiftAll(MIMIC, 48), { raise: 5, hidingAlpha: 0.2 }),
  Statue: sprite('statue', 12, 15, STATUE),
  'Armored Statue': sprite('statue', 12, 15, STATUE, {
    variant: (mob) => `tier${statueTier(mob)}`,
    variants: STATUE_TIER_VARIANTS,
  }),
  Bee: sprite('bee', 16, 16, BEE),
  Sentry: sprite('sentry', 8, 15, SENTRY),

  'DM-200': sprite('dm200', 21, 18, DM200),
  'DM-201': sprite('dm200', 21, 18, DM201),
  Spinner: sprite('spinner', 16, 16, SPINNER, { raise: 0 }),
  Ghoul: sprite('ghoul', 12, 14, GHOUL),
  'Fire Elemental': sprite('elemental', 12, 14, elemental(0)),
  'Newborn Fire Elemental': sprite('elemental', 12, 14, elemental(14)),
  'Frost Elemental': sprite('elemental', 12, 14, elemental(28)),
  'Shock Elemental': sprite('elemental', 12, 14, elemental(42)),
  'Chaos Elemental': sprite('elemental', 12, 14, elemental(56)),
  Warlock: sprite('warlock', 12, 15, WARLOCK),
  Monk: sprite('monk', 15, 14, MONK, { attackAlt: { kind: 'kick', chance: 0.5 } }),
  Senior: sprite('monk', 15, 14, SENIOR, { attackAlt: { kind: 'kick', chance: 0.3 } }),
  Golem: sprite('golem', 17, 19, GOLEM),
  'DM-300': sprite('dm300', 25, 22, DM300, {
    noFade: true,
    variant: (mob) => (mob.supercharged ? 'enraged' : null),
    variants: { enraged: DM300_ENRAGED },
  }),

  Succubus: sprite('succubus', 12, 15, SUCCUBUS),
  'Evil Eye': sprite('eye', 16, 18, EYE),
  Scorpio: sprite('scorpio', 17, 17, SCORPIO),
  'Acidic Scorpio': sprite('scorpio', 17, 17, ACIDIC),
  'Ripper Demon': sprite('ripper', 15, 14, RIPPER, { attackAlt: { kind: 'stab', alternate: true } }),
  'Dwarf King': sprite('king', 16, 16, KING),
  'Demon Spawner': sprite('spawner', 16, 16, SPAWNER, { raise: 8, noFade: true, deathMs: 0 }),
  Pylon: sprite('pylon', 10, 20, PYLON, {
    raise: 5,
    variant: (mob) => (mob.activated ? 'active' : null),
    variants: { active: PYLON_ACTIVE },
  }),

  'Yog-Dzewa': sprite('yog', 20, 19, YOG, { raise: 5, deathSplash: { count: 12, color: '#bb0000' } }),
  'Burning Fist': sprite('fists', 24, 17, fist(0), { fist: true, deathSplash: fistSplash('#ffdd34') }),
  'Soiled Fist': sprite('fists', 24, 17, fist(10), { fist: true, deathSplash: fistSplash('#7f5424') }),
  'Rotting Fist': sprite('fists', 24, 17, fist(20), { fist: true, deathSplash: fistSplash('#b8bba1') }),
  'Rusted Fist': sprite('fists', 24, 17, fist(30), { fist: true, deathSplash: fistSplash('#7f7f7f') }),
  'Bright Fist': sprite('fists', 24, 17, fist(40), { fist: true, deathSplash: fistSplash('#ffffff') }),
  'Dark Fist': sprite('fists', 24, 17, fist(50), { fist: true, deathSplash: fistSplash('#4a2f53') }),
  Larva: sprite('larva', 12, 8, LARVA, { deathSplash: { count: 10, color: '#bbcc66' } }),

  'Rat King': sprite('ratking', 16, 17, RATKING, {
    variant: (mob, opts) => (opts.ratmogrify ? 'crowned' : null),
    variants: { crowned: shiftAll(RATKING, 24) },
  }),
  Shopkeeper: sprite('shopkeeper', 14, 14, SHOPKEEPER),
  Imp: sprite('imp', 12, 14, IMP, { noFade: true }),
  Ghost: sprite('ghost', 14, 15, GHOST, { blend: 'lighter', blendAlpha: 0.85 }),
  Wandmaker: sprite('wandmaker', 12, 14, WANDMAKER),
  'Troll Blacksmith': sprite('blacksmith', 13, 16, BLACKSMITH),
  'Crystal Spire': sprite('crystal_spire', 24, 41, crystalSpireVariant(0, 0), {
    raise: 7,
    noFlip: true,
    variant: crystalSpireVariantKey,
    variants: CRYSTAL_SPIRE_VARIANTS,
  }),
  'Crystal Wisp': sprite('crystal_wisp', 12, 14, crystalWisp(0), {
    noFlip: true,
    variant: colorVariantKey,
    variants: CRYSTAL_WISP_VARIANTS,
  }),
  'Crystal Guardian': sprite('crystal_guardian', 12, 15, crystalGuardian(0), {
    scale: 1.25,
    variant: colorVariantKey,
    variants: CRYSTAL_GUARDIAN_VARIANTS,
  }),
  'Gnoll Geomancer': sprite('gnoll_geomancer', 12, 16, gnollGeomancer(0, false), {
    scale: 1.25,
    variant: (mob) => ((mob.rock_armor ?? 0) > 0 ? 'statue' : null),
    variants: { statue: gnollGeomancer(21, true) },
  }),
  'Gnoll Guard': sprite('gnoll_guard', 12, 16, GNOLL),
  'Gnoll Sapper': sprite('gnoll_sapper', 12, 15, withZap(GNOLL)),
  Sheep: sprite('sheep', 16, 15, SHEEP),
  'Rot Heart': sprite('rotHeart', 16, 16, ROT_HEART, { raise: 3.2, noFlip: true }),
  'Rot Lasher': sprite('rotLasher', 12, 16, ROT_LASHER),
};

const ALIASES = {
  Shaman: 'Red Shaman',
  'Dust Wraith': 'Wraith',
  Guardian: 'Statue',
  'DK Ghoul': 'Ghoul',
  'DK Monk': 'Monk',
  'DK Warlock': 'Warlock',
  'DK Golem': 'Golem',
  'Yog Eye': 'Evil Eye',
  'Yog Scorpio': 'Scorpio',
  'Yog Ripper': 'Ripper Demon',
  'Ghost Hero': 'Ghost',
  Blacksmith: 'Troll Blacksmith',
};

const ENTRIES = new Map(Object.entries(ENTRY_LIST).map(([id, entry]) => [id, { ...entry, id }]));

export const MOB_SHEET_FILES = {
  rat: 'rat.png',
  snake: 'snake.png',
  gnoll: 'gnoll.png',
  shaman: 'shaman.png',
  swarm: 'swarm.png',
  crab: 'crab.png',
  slime: 'slime.png',
  goo: 'goo.png',
  skeleton: 'skeleton.png',
  thief: 'thief.png',
  dm100: 'dm100.png',
  guard: 'guard.png',
  necromancer: 'necromancer.png',
  bat: 'bat.png',
  hawk: 'spirit_hawk.png',
  brute: 'brute.png',
  tengu: 'tengu.png',
  wraith: 'wraith.png',
  piranha: 'piranha.png',
  mimic: 'mimic.png',
  statue: 'statue.png',
  bee: 'bee.png',
  sentry: 'red_sentry.png',
  dm200: 'dm200.png',
  spinner: 'spinner.png',
  ghoul: 'ghoul.png',
  elemental: 'elemental.png',
  warlock: 'warlock.png',
  monk: 'monk.png',
  golem: 'golem.png',
  dm300: 'dm300.png',
  succubus: 'succubus.png',
  eye: 'eye.png',
  scorpio: 'scorpio.png',
  ripper: 'ripper.png',
  king: 'king.png',
  spawner: 'spawner.png',
  pylon: 'pylon.png',
  yog: 'yog.png',
  fists: 'yog_fists.png',
  larva: 'larva.png',
  ratking: 'ratking.png',
  shopkeeper: 'shopkeeper.png',
  imp: 'demon.png',
  ghost: 'ghost.png',
  wandmaker: 'wandmaker.png',
  blacksmith: 'blacksmith.png',
  crystal_spire: 'crystal_spire.png',
  crystal_wisp: 'crystal_wisp.png',
  crystal_guardian: 'crystal_guardian.png',
  gnoll_geomancer: 'gnoll_geomancer.png',
  gnoll_guard: 'gnoll_guard.png',
  gnoll_sapper: 'gnoll_sapper.png',
  sheep: 'sheep.png',
  rotHeart: 'rot_heart.png',
  rotLasher: 'rot_lasher.png',
};

export const MOB_ANIMATION_ENTRIES = ENTRIES;

export function getMobEntry(mob) {
  if (!mob) return null;
  if (mob.mob_type === 'transmog_rat') return ENTRIES.get('Rat');
  return ENTRIES.get(ALIASES[mob.name] ?? mob.name) ?? null;
}

const variantCache = new Map();

export function getMobAnimations(entry, mob, opts = {}) {
  const key = entry.variant ? entry.variant(mob, opts) : null;
  if (!key) return entry.anims;
  const cacheKey = `${entry.id}:${key}`;
  let merged = variantCache.get(cacheKey);
  if (!merged) {
    merged = { ...entry.anims, ...entry.variants[key] };
    variantCache.set(cacheKey, merged);
  }
  return merged;
}

export const animationDuration = (anim) => (anim.fps > 0 ? (anim.frames.length / anim.fps) * 1000 : 0);

export function frameAt(anim, elapsedMs) {
  const n = anim.frames.length;
  if (n <= 1 || !(anim.fps > 0)) return anim.frames[0];
  const i = Math.max(0, Math.floor((elapsedMs * anim.fps) / 1000));
  return anim.frames[anim.loop ? i % n : Math.min(i, n - 1)];
}

export const isMobMoving = (mob) =>
  !!mob.targetPos &&
  !!mob.renderPos &&
  (Math.abs(mob.targetPos.x - mob.renderPos.x) > 0.05 ||
    Math.abs(mob.targetPos.y - mob.renderPos.y) > 0.05);

const active = (until, now) => !!until && now < until;

export function selectMobAnimation(mob, mobAnim, now, opts = {}) {
  const entry = getMobEntry(mob);
  if (!entry) return null;
  const anims = getMobAnimations(entry, mob, opts);
  const state = mobAnim?.[mob.id] || {};

  let kind = 'idle';
  let startedAt = 0;
  if (anims.hiding && mob.disguised) {
    kind = mob.stealthy ? 'advancedHiding' : 'hiding';
  } else if (anims.crumple && mob.recovering) {
    kind = 'crumple';
  } else if (anims.leap && (mob.jumpLift > 0 || active(state.leapUntil, now))) {
    kind = 'leap';
  } else if (active(state.zapUntil, now)) {
    kind = anims.zap ? 'zap' : 'attack';
    startedAt = state.zapUntil - animationDuration(anims[kind] ?? anims.idle);
  } else if (active(state.attackUntil, now)) {
    const wanted = state.attackKind ?? 'attack';
    kind = anims[wanted] ? wanted : 'attack';
    startedAt = state.attackUntil - animationDuration(anims[kind] ?? anims.idle);
  } else if (anims.charge && active(state.chargeUntil, now)) {
    kind = 'charge';
  } else if (anims.prep && active(state.prepUntil, now)) {
    kind = 'prep';
  } else if (anims.pump && active(state.pumpUntil, now)) {
    kind = 'pump';
  } else if (isMobMoving(mob)) {
    kind = 'run';
  }

  const anim = anims[kind] ?? anims.idle;
  const frame = frameAt(anim, now - startedAt);
  const alpha = kind === 'advancedHiding' && entry.hidingAlpha ? entry.hidingAlpha : 1;
  return { entry, kind, anim, frame, alpha };
}

export function getMobFrame(mob, mobAnim, now, opts = {}) {
  return selectMobAnimation(mob, mobAnim, now, opts)?.frame ?? 0;
}

export function getMobDeathDuration(mob) {
  const entry = getMobEntry(mob);
  if (!entry) return 0;
  if (entry.deathMs != null) return entry.deathMs;
  return animationDuration(getMobAnimations(entry, mob).die);
}

export function getMobDeathFrame(mob, elapsedMs) {
  const entry = getMobEntry(mob);
  if (!entry) return 0;
  return frameAt(getMobAnimations(entry, mob).die, elapsedMs);
}

export function getMobAttackDuration(mob, kind = 'attack') {
  const entry = getMobEntry(mob);
  if (!entry) return DEFAULT_ATTACK_MS;
  const anims = getMobAnimations(entry, mob);
  const anim = anims[kind] ?? anims.attack;
  if (!anim) return DEFAULT_ATTACK_MS;
  return animationDuration(anim) || DEFAULT_ATTACK_MS;
}

export function pickAttackKind(mob, previousKind = 'attack') {
  const alt = getMobEntry(mob)?.attackAlt;
  if (!alt) return 'attack';
  if (alt.alternate) return previousKind === alt.kind ? 'attack' : alt.kind;
  return Math.random() < alt.chance ? alt.kind : 'attack';
}

export function hasMobZap(mob) {
  const entry = getMobEntry(mob);
  return !!entry && !!getMobAnimations(entry, mob).zap;
}

const destCache = new WeakMap();

export function getEntryDest(entry) {
  let dest = destCache.get(entry);
  if (!dest) {
    const scale = entry.scale ?? 1;
    const dw = entry.fw * TILE_SCALE * scale;
    const dh = entry.fh * TILE_SCALE * scale;
    dest = {
      dx: (TILE_SIZE - dw) / 2,
      dy: Math.round(TILE_SIZE - dh + (DEFAULT_RAISE - entry.raise) * TILE_SCALE),
      dw,
      dh,
    };
    destCache.set(entry, dest);
  }
  return dest;
}

export function frameSourceRect(entry, frame, sheetWidth) {
  const cols = Math.max(1, Math.floor(sheetWidth / entry.fw));
  return { sx: (frame % cols) * entry.fw, sy: Math.floor(frame / cols) * entry.fh };
}

export function getMobSpriteRect(mob) {
  const entry = getMobEntry(mob);
  const dest = entry ? getEntryDest(entry) : { dx: 0, dy: 0, dw: TILE_SIZE, dh: TILE_SIZE };
  const pos = mob.renderPos || mob.pos || { x: 0, y: 0 };
  return {
    x: pos.x * TILE_SIZE + dest.dx,
    y: pos.y * TILE_SIZE - ENTITY_LIFT - (mob.jumpLift || 0) + dest.dy,
    w: dest.dw,
    h: dest.dh,
  };
}
