# Copyright (C) 2026 ArtemNikov
#
"""Module-level gameplay constants for the game engine.

Extracted from manager.py so the per-concern mixin modules can import them
without pulling in the whole GameInstance. manager.py re-exports these for
backward-compatible imports.
"""

import os

MAX_FLOOR_ID = 26
BRANCH_FLOOR_OFFSET = 1000
SEWERS_MAX_FLOOR = 4
PRISON_MAX_FLOOR = 9


def is_mining_floor(floor_id: int) -> bool:
    return floor_id > BRANCH_FLOOR_OFFSET


def floor_depth(floor_id: int) -> int:
    return floor_id % BRANCH_FLOOR_OFFSET if floor_id > BRANCH_FLOOR_OFFSET else floor_id


def floor_branch(floor_id: int) -> int:
    return floor_id // BRANCH_FLOOR_OFFSET if floor_id > BRANCH_FLOOR_OFFSET else 0


def mining_floor_id(depth: int) -> int:
    return BRANCH_FLOOR_OFFSET + depth

# Base server tick rate (Hz). Reads from env or defaults to 40.0 Hz.
GAME_LOOP_HZ: float = float(os.environ.get("GAME_LOOP_HZ", "40.0"))
TICK_DURATION: float = 1.0 / GAME_LOOP_HZ  # dt per tick in seconds (e.g. 0.025 at 40Hz)
TARGET_TICK_INTERVAL: float = TICK_DURATION

# Movement pacing derived from tick rate
AUTO_MOVE_INTERVAL = 0.15  # real seconds per tile at base speed
TURN_BASED_WALK_SPEED_MULTIPLIER = 2.0  # 2x walk animation speed in turn-based mode
BASE_STEP_TICKS = max(1, int(round(AUTO_MOVE_INTERVAL * GAME_LOOP_HZ)))  # ticks per step (e.g. 6 at 40Hz)
MAX_PLAYER_INPUT_QUEUE = 8
KEY_TIME_TO_UNLOCK = 0.5

# Real-time surprise-attack window: when a mob loses LOS on a player and the
# player then reappears in its FOV, the player's strikes count as surprise
# attacks (auto-hit + crit) for this long (SPD's stale-enemySeen window made
# explicit for the real-time loop).
SURPRISE_WINDOW_SECONDS = 2.0

# How many consecutive blocked steps a queued MOVE_TO path tolerates (a mob
# briefly standing on the next tile) before giving up on the route.
PATH_BLOCKED_GIVE_UP_TICKS = 6

GAME_TURN_TICKS = int(round(GAME_LOOP_HZ * 1.0))  # ticks per game turn (e.g. 40 at 40Hz)
HEAL_TICK_TURNS = 1.0
PASSIVE_REGEN_INTERVAL = max(1, int(round(0.5 * GAME_LOOP_HZ)))  # ~0.5s regen tick
# Real-time stand-in for SPD's idle turns passing as fast as the hero waits: while the
# shielded Dwarf King has no living minion, his turn clock runs this many times faster.
DK_IDLE_CLOCK_MULTIPLIER = 4

REST_HEAL_INTERVAL = 3.0                          # real seconds for rest healing
REST_STILL_TICKS = int(round(2.0 * GAME_LOOP_HZ)) # ticks of stillness before rest regen (~2s)
REST_ENEMY_RADIUS = 5

# Nourished buff (from eating any food): while active, rest healing is
# multiplied by NOURISHED_HEAL_BOOST, and healing also ticks during combat at
# NOURISHED_COMBAT_HEAL_FRACTION of the base rate. Duration scales with the
# food's energy value (seconds = energy * NOURISHED_DURATION_PER_ENERGY).
NOURISHED_HEAL_BOOST = 2.0
NOURISHED_COMBAT_HEAL_FRACTION = 0.5
NOURISHED_DURATION_PER_ENERGY = 0.2

# Scroll of Recharging aftereffect: each second the buff is active, every
# wand gains RECHARGE_BUFF_BONUS * min(1, buff.remaining) charge (SPD
# Wand.Charger.CHARGE_BUFF_BONUS * Recharging.remainder(), 30-turn buff).
RECHARGE_BUFF_BONUS = 0.25

# Caustic ooze (SPD Ooze): DURATION=20 turns, ~1 dmg/turn vs the depth-5 Goo,
# washed off by stepping into water. Ticks are throttled so the real-time loop
# applies roughly one point of damage per in-game "turn".
OOZE_DURATION = 20
OOZE_TICK_INTERVAL = GAME_TURN_TICKS              # ticks (~1s at 40Hz) between ooze damage applications

# Goo water-heal cadence: ticks between each +heal_inc while standing in water.
GOO_WATER_HEAL_INTERVAL = GAME_TURN_TICKS         # ~1s at 40Hz

# Respawn timer: scales with floor depth and tick rate.
RESPAWN_TURNS = int(round(2.5 * GAME_LOOP_HZ))   # base mob respawn (~2.5s)
RESPAWN_TURNS_FLOOR_SCALE = max(1, int(round(0.15 * GAME_LOOP_HZ)))  # extra ticks per floor depth
MOB_LIMIT_MAX = 12              # cap on per-floor mob limit
# Boss floors: only the boss respawns, no regular mobs/items/chests.
BOSS_FLOORS = {5, 10, 15, 20, 25}
# No respawns on floor 1 or boss floors.
NO_RESPAWN_FLOORS = {1} | BOSS_FLOORS

# In-place respawn (Easy and Medium difficulty): max resurrections per run,
# spawn-protection turns after each respawn (invulnerability window so a mob
# camping the stairs can't instantly re-kill the reborn hero).
RESPAWN_MAX_USES = 3
RESPAWN_SPAWN_PROTECTION_TURNS = 3

# Public-room-only: item replenishment and boss respawn.
PUBLIC_ROOM_ID = "public"
ITEM_RESPAWN_TURNS = int(round(5.0 * GAME_LOOP_HZ))        # ticks between item respawn waves (~5s)
ITEM_RESPAWN_BASE_COUNT = 2       # base items per wave
ITEM_RESPAWN_PLAYER_BONUS = 1     # extra items per active player
BOSS_RESPAWN_TICKS = int(round(30.0 * GAME_LOOP_HZ))       # ticks before a dead boss respawns (~30s)
CHEST_RESPAWN_TICKS = int(round(20.0 * GAME_LOOP_HZ))      # ticks before a looted chest respawns (~20s)
# Public room uses a faster mob respawn cadence.
PUBLIC_MOB_RESPAWN_SPEEDUP = 0.75  # multiplier on RESPAWN_TURNS (25% faster)

# Canvas seed size handed to the generator. The v2 generator resizes its canvas
# to fit the room layout, so each floor ends up a different size; these are only
# the starting bounds. Per-floor dimensions live on FloorState.width/height.
MAP_WIDTH = 60
MAP_HEIGHT = 40

# Party-size loot scaling (online-only, no SPD equivalent): potion/scroll
# drop rate scales linearly with co-op party size, from 1x solo to 3x at a
# 5-player party (+0.5x per player beyond the first).
PARTY_LOOT_MAX_PLAYERS = 5
PARTY_LOOT_STEP = 0.5


def party_loot_multiplier(player_count: int) -> float:
    n = max(1, min(PARTY_LOOT_MAX_PLAYERS, player_count))
    return 1.0 + PARTY_LOOT_STEP * (n - 1)


# Game loop runs at GAME_LOOP_HZ ticks/sec (see main.py::global_game_loop); several
# cooldowns are authored in turns and converted to ticks via this factor.
TICKS_PER_TURN = GAME_TURN_TICKS

# Gas/fog tick interval: one gas cloud update per game turn (~1s).
GAS_TICK_INTERVAL = GAME_TURN_TICKS

# Game modes and turn-based scheduler constants.
GAME_MODE_REALTIME = "realtime"
GAME_MODE_TURNBASED = "turnbased"
DEFAULT_TURN_TIMER_SECONDS = 60.0
# Upper bound on actor turns drained inside one 40Hz tick. A long mob cascade
# yields after this many steps so the tick can broadcast and give the event loop
# back; the next tick resumes from where it stopped.
MAX_TURN_STEPS_PER_TICK = 240
# How many upcoming actor ids ride along in the per-viewer turn payload.
TURN_ORDER_PREVIEW = 8

# SPD Actor.spendConstant rounds `time` to a whole number when it lands within
# this distance of one, absorbing float drift (Actor.java:64-67).
TURN_TIME_EPSILON = 0.001

# SPD actor scheduling priorities (Actor.java:45-50). Higher acts first on a
# time tie; positive is before the hero, negative after.
HERO_PRIO = 0
MOB_PRIO = -20

# --- SPD turn costs -------------------------------------------------------
# Action costs in SPD time units, ported from the Java source. One unit is one
# hero turn; a move costs 1/speed so a speed-1.3 mob acts twice per hero turn.

# Char.move(): `c.spend(1 / c.speed())` -- actors/Char.java:298
TIME_TO_MOVE_BASE = 1.0
TURN_MOVE_TIME_SCALE = 0.5
# Mob/Hero.onAttackComplete(): `spend(attackDelay())`, 1f, /1.5 under Adrenaline
# -- actors/mobs/Mob.java:678, actors/hero/Hero.java:2325
TIME_TO_ATTACK = 1.0
# Hero.TIME_TO_SEARCH -- actors/hero/Hero.java:204
TIME_TO_SEARCH = 2.0
# Hero.TIME_TO_REST -- actors/hero/Hero.java:203
TIME_TO_REST = 1.0
# Item.TIME_TO_PICK_UP / TIME_TO_DROP / TIME_TO_THROW -- items/Item.java:66-68
# EquipableItem.timeToEquip -- items/EquipableItem.java:118
TIME_TO_PICK_UP = 1.0
TIME_TO_DROP = 1.0
TIME_TO_EQUIP = 1.0
TIME_TO_THROW = 1.0
# Scroll.TIME_TO_READ -- items/scrolls/Scroll.java:71
TIME_TO_READ = 1.0
# Potion.TIME_TO_DRINK -- items/potions/Potion.java:88
TIME_TO_DRINK = 1.0
# Food.TIME_TO_EAT -- items/food/Food.java:47
TIME_TO_EAT = 3.0
# Wand.TIME_TO_ZAP -- items/wands/Wand.java:80
TIME_TO_ZAP = 1.0
# Key.TIME_TO_UNLOCK -- items/keys/Key.java:38
TIME_TO_UNLOCK = 1.0
# Torch.TIME_TO_LIGHT -- items/Torch.java:40
TIME_TO_LIGHT = 1.0
# Stylus.TIME_TO_INSCRIBE -- items/Stylus.java:43
TIME_TO_INSCRIBE = 2.0
# LloydsBeacon.TIME_TO_USE -- items/artifacts/LloydsBeacon.java:55
TIME_TO_ABILITY = 1.0
# Mob.TIME_TO_WAKE_UP -- actors/mobs/Mob.java:134
TIME_TO_WAKE_UP = 1.0
# Mob.TIME_TO_IDLE -- actors/mobs/Mob.java:133. Charged when a mob's act() has
# nothing to do: a sleeping mob, or one that can't reach its target this turn.
TIME_TO_IDLE = 1.0
# Port-only: SPD has no such constant -- burning a turn is Hero.rest() at
# TIME_TO_REST. Used for the turn-timer auto-wait and for the WAIT message.
TIME_TO_WAIT = TIME_TO_REST


# --- SPD act clock (game/spd_act_clock.py) ---------------------------------
# Most acts a ported mob may chain inside one real-time tick (SPD acts that
# spend 0, e.g. a Ripper Demon leap landing, continue straight into another).
SPD_ACT_LOOP_GUARD = 4
# Lower bound on the time a turn-room mob turn is charged, so a 0-cost act
# can't spin the dungeon phase forever.
MIN_MOB_TURN_COST = 0.05
# Upper bound on mob-act passes inside one dungeon phase round.
MAX_MOB_PASSES_PER_ROUND = 8

# --- LockedFloor (actors/buffs/LockedFloor.java) ---------------------------
LOCKED_FLOOR_DURATION = 50.0
LOCKED_FLOOR_DURATION_STRONG = 20.0

# --- Shared buff durations, SPD turns --------------------------------------
BLINDNESS_DURATION = 10.0        # Blindness.DURATION
CRIPPLE_DURATION = 10.0          # Cripple.DURATION
AWARENESS_DURATION = 2.0         # Awareness.DURATION
STORM_CLOUD_VOLUME = 120        # PotionOfStormClouds.shatter: Blob.seed volume per cell
GEYSER_WATER_RADIUS = 2          # GeyserTrap: distance-map limit of the flooding
GEYSER_KNOCKBACK_POWER = 2       # GeyserTrap: throwChar power
GEYSER_FIERY_DAMAGE_FACTOR = 0.67  # GeyserTrap: bomb damage `dmg *= 0.67f` to fiery neighbours
ROOTS_DURATION = 5.0             # Roots.DURATION
BURNING_DURATION = 8.0
GREATER_HASTE_SPEED = 1000.0       # GreaterHaste: a move costs no time
MAGICAL_SLEEP_DURATION = 1.0e9     # MagicalSleep has no timer; it ends at full HP           # Burning.DURATION
LIGHT_DISTANCE = 6               # Light.DISTANCE

# --- Yog-Dzewa (actors/mobs/YogDzewa.java) ---------------------------------
YOG_MIN_ABILITY_CD = 10.0
YOG_MAX_ABILITY_CD = 15.0
YOG_MIN_SUMMON_CD = 10.0
YOG_MAX_SUMMON_CD = 15.0
YOG_BEAM_HP_PER_EXTRA = 400
YOG_PHASE_HP_STEP = 300
YOG_FINAL_HP = 100
YOG_RAY_DMG = (20, 30)
YOG_RAY_DMG_STRONG = (30, 50)
YOG_RAY_SCORE_PENALTY = 500
YOG_PHASE_UP_MIN_CD = 5.0
YOG_PHASE5_ABILITY_CAP = 2.0
YOG_PHASE5_SUMMON_CAP = 3.0
YOG_FINAL_SUMMON_BURST = -15.0
YOG_CHARGE_SPEND_MIN = 1.0
YOG_CHARGE_SPEND_MAX = 3.0
YOG_DAMAGE_CD_DIVISOR = 10.0
YOG_LOCK_DIVISOR = 2.0
YOG_LOCK_DIVISOR_STRONG = 3.0
YOG_MINION_AGGRO_RADIUS = 4
YOG_VIEW_DISTANCE = 4
YOG_SCORE_BASE = 5000
YOG_SCORE_PER_SPAWNER = 1250
YOG_TARGETED_CELL_COLOR = 0xFF0000
YOG_TARGETED_CELL_FADE_MS = 2000
YOG_SUMMON_LOOP_GUARD = 32

# --- Yog fists (actors/mobs/YogFist.java) ----------------------------------
YOG_FIST_SPAWN_DELAY = 4.0
YOG_FIST_INVULN_RADIUS = 4
YOG_FIST_RANGED_CD = (8.0, 12.0)
YOG_FIST_ZAP_DMG = (10, 20)
YOG_FIST_LOCK_DIVISOR = 2.0
YOG_FIST_LOCK_DIVISOR_STRONG = 4.0
YOG_FIST_FIRE_VOLUME = 4
DM200_VENT_PATH_GAS = 20            # DM200.zap: toxic gas seeded on each cell of the vent line
DM200_VENT_TARGET_GAS = 100         # DM200.zap: toxic gas seeded where the line ends
NEWBORN_FIRE_CENTRE_VOLUME = 8      # NewbornFireElemental.zap: fire on each dry cell around the aimed cell
NEWBORN_FIRE_WATER_VOLUME = 2       # NewbornFireElemental.zap: fire on a water cell
YOG_FIST_ROTTING_GAS = 100
YOG_FIST_ROTTING_BLEED = 0.6
YOG_FIST_SOILED_ROOTS = 3.0
YOG_FIST_RUSTED_CRIPPLE = 4.0
YOG_FIST_BRIGHT_ZAP_BLIND = BLINDNESS_DURATION / 2.0
YOG_FIST_BRIGHT_TELEPORT_BLIND = BLINDNESS_DURATION * 1.5
YOG_FIST_BRIGHT_DEATH_BLIND = BLINDNESS_DURATION * 3.0
YOG_FIST_DARK_LIGHT_WEAKEN = 50.0
YOG_FIST_TELEPORT_TRIES = 2000

# --- City / Halls minions --------------------------------------------------
EYE_BEAM_CD = (4, 6)             # Eye.java: beamCooldown = Random.IntRange(4, 6)
EYE_GAZE_DMG = (30, 50)          # Eye.deathGaze NormalIntRange(30, 50)
RIPPER_LEAP_CD = (2, 4)          # RipperDemon: leapCooldown = Random.NormalIntRange(2, 4)
RIPPER_LEAP_MIN_DIST = 3
RIPPER_PREP_SPEND = (0.5, 1.5)
RIPPER_LEAP_BLEED = 0.75
SCORPIO_CRIPPLE_CHANCE = 0.5
# Indicator lifetime of the "bleeding" buff; the bleed itself ends when its
# decaying level rounds to 0 (game/bleeding.py), so this only has to outlast it.
BLEEDING_BUFF_DURATION = 1000.0
# Tengu bomb countdown (Tengu.BombAbility timer 3 -> 2 -> 1 -> boom): real-time
# ticks per countdown step. Turn rooms advance one step per turn.
TENGU_BOMB_STEP_TICKS = 20
# Indicator lifetime of the "deferred_damage" buff (Viscosity / Rusted Fist);
# the pool is what ends it (game/deferred_damage.py), refreshed every release.
DEFERRED_BUFF_DURATION = 1000.0

# Ratmogrify (SPD Ratmogrify.TransmogRat.timeLeft): turns before a
# ratmogrified enemy turns back.
TRANSMOG_RAT_DURATION: float = 6.0

# --- Ascension challenge (SPD AscensionChallenge / Amulet) -----------------
ASCENSION_BUFF = "ascension"
ASCENSION_BLOCKER_BUFF = "ascension_blocker"   # AscensionChallenge.AscensionBuffBlocker
PERMANENT_BUFF_DURATION = 999999.0
ASCENSION_START_DEPTH = 25
ASCENSION_SCALING_DEPTH = 26                    # Dungeon.scalingDepth() while ascending
ASCENSION_STACKS_PER_FLOOR = 2.0
ASCENSION_BECKON_STACKS = 2.0
ASCENSION_HASTE_STACKS = 4.0
ASCENSION_SLOW_STACKS = 6.0
ASCENSION_DAMAGE_STACKS = 8.0
ASCENSION_BECKON_DISTANCE = 8
ASCENSION_ENEMY_SPEED_MULT = 2.0
ASCENSION_SPAWN_DISTANCE = 12                   # Level.spawnMob(disLimit)
ASCENSION_SPAWN_TRIES = 30
ASCENSION_KILL_STACK_DECAY = 1.0
ASCENSION_KILL_STACK_DECAY_WEAK = 0.5           # Ghoul, RipperDemon
ASCENSION_MAX_LEVEL_XP_PER_STACK = 10
ASCENSION_SHOPKEEPER_FLEE_BELOW = 20
ASCENSION_DEMON_SPAWNER_COOLDOWN_CAP = 20
ASCENSION_BOSS_FLOOR_HEAL_FLAT = 20.0           # Healing.setHeal(HT, 0, 20)
ASCENSION_CORRUPT_RESIST = {"RipperDemon": 10, "Ghoul": 7}
ASCENSION_CORRUPT_RESIST_MIN = 13
# AscensionChallenge.modifiers, keyed by the port's class name; subclasses
# inherit their base entry (isinstance), as SPD's isAssignableFrom does.
ASCENSION_STAT_MODIFIERS = (
    ("SpdRat", 10.0), ("Snake", 9.0), ("Gnoll", 9.0), ("GnollExile", 9.0),
    ("Swarm", 8.5), ("Crab", 8.0), ("HermitCrab", 8.0), ("Slime", 8.0), ("CausticSlime", 8.0),
    ("Skeleton", 5.0), ("Thief", 5.0), ("DM100", 4.5), ("Guard", 4.0), ("Necromancer", 4.0),
    ("Bat", 2.5), ("Brute", 2.25), ("Shaman", 2.25), ("Spinner", 2.0), ("DM200", 2.0),
    ("Ghoul", 1.67), ("FireElemental", 1.67), ("Warlock", 1.5), ("Monk", 1.5),
    ("Golem", 1.33), ("RipperDemon", 1.2), ("Succubus", 1.2), ("Eye", 1.1), ("Scorpio", 1.1),
)
# SPD Level.respawnCooldown / RegularLevel.mobLimit once the Amulet is obtained.
# The port's respawn clock is tuned independently, so SPD's amulet cooldown is
# applied as a fraction of SPD's normal TIME_TO_RESPAWN.
SPD_TIME_TO_RESPAWN = 50.0
AMULET_DEPTH1_RESPAWN_PER_MOB = SPD_TIME_TO_RESPAWN / 25.0
AMULET_RESPAWN_PER_MOB = SPD_TIME_TO_RESPAWN / 10.0
AMULET_RESPAWN_MAX = SPD_TIME_TO_RESPAWN / 2.0
AMULET_DEPTH1_MOB_LIMIT = 10
# SPD Badges shown by the victory flow: name -> badges.png image index.
BADGE_IMAGES = {
    "victory": 82, "happy_end": 99, "champion_1": 111,
    "pacifist_ascent": 120, "champion_2": 126, "champion_3": 127,
}

# --- Talents (actors/hero/Talent.java and its call sites) -------------------
STRONGMAN_BASE_BONUS = 0.03
STRONGMAN_BONUS_PER_POINT = 0.05
HEARTY_MEAL_THRESHOLD = 0.334
HEARTY_MEAL_BASE_HEAL = 2
HEARTY_MEAL_HEAL_PER_LEVEL = 2
# Food.eatingTime with any meal talent: `TIME_TO_EAT - 2` (items/food/Food.java:101)
MEAL_TALENT_EATING_TIME_REDUCTION = 2.0
# Berry / SupplyRation base eatingTime (items/food/Berry.java:43, SupplyRation.java:44)
SHORT_FOOD_EATING_TIME = 1.0
SHORT_FOOD_KINDS = frozenset({"berry", "supply_ration"})
LIQUID_WILLPOWER_BASE_RATIO = 0.030
LIQUID_WILLPOWER_RATIO_PER_LEVEL = 0.035
LETHAL_MOMENTUM_BASE_CHANCE = 0.34
LETHAL_MOMENTUM_CHANCE_PER_POINT = 0.33
IMPROVISED_PROJECTILES_COOLDOWN = 50.0
PROVOKED_ANGER_DURATION = 5.0
ARMOR_GLYPH_LOSS_START = 4
BROKEN_SEAL_BASE_SHIELD = 3
BROKEN_SEAL_SHIELD_PER_ARMOR_TIER = 2
BROKEN_SEAL_COOLDOWN_START = 150
SEAL_SHIELD_PRIORITY = 2
SEAL_SHIELD = "broken_seal"
SEAL_ACTIVATION_PRIORITY = 100
BROKEN_SEAL_NO_ENEMY_TURNS = 5
# Order of `Char.attack`'s damage multipliers: Berserk, Fury, PowerOfMany, Endure
BERSERK_MULT_PRIORITY = 0
FURY_MULT_PRIORITY = 1
POWER_OF_MANY_MULT_PRIORITY = 2
POWER_OF_MANY_COST = 35
POWER_OF_MANY_DURATION = 100.0
POWER_OF_MANY_SHIELD = 25
POWER_OF_MANY_ATTACK_MULT = 1.25
POWER_OF_MANY_DAMAGE_TAKEN = 0.75
LIGHT_ALLY_HP = 80
LIGHT_ALLY_DAMAGE = (5, 30)
LIGHT_ALLY_DR = (1, 5)
LIGHT_ALLY_ATTACK_BONUS = 5
LIGHT_ALLY_DEFENSE_BONUS = 4
BEAMING_RAY_BOOST_DURATION = 10.0
BEAMING_RAY_BOOST_BASE = 1.3
BEAMING_RAY_BOOST_PER_POINT = 0.05
BEAMING_RAY_RANGE_PER_POINT = 4
BEAMING_RAY_ENEMY_RADIUS = 4
LIFE_LINK_COST = 2
LIFE_LINK_BASE_DURATION = 6.67
LIFE_LINK_DURATION_PER_POINT = 3.33
LIFE_LINK_ALLY_DAMAGE_BASE = 0.70
LIFE_LINK_ALLY_DAMAGE_PER_POINT = 0.05
STASIS_COST = 2
STASIS_BASE_DURATION = 30
STASIS_DURATION_PER_POINT = 30
ENDURE_MULT_PRIORITY = 3
HOLD_FAST_DECAY_FACTOR = (1.0, 0.5, 0.25, 0.0)
BLOCKING_SHIELD_TURNS = 5.0
BLOCKING_SHIELD_PRIORITY = 2
BARRIER_SHIELD_PRIORITY = 0
# Berserk (actors/buffs/Berserk.java)
BERSERK_LEVEL_RECOVER_START = 4.0
BERSERK_TURN_RECOVERY_START = 100
BERSERK_POWER_LOSS_BUFFER = 3
BERSERK_MAX_POWER_PER_ENDLESS_RAGE = 0.1667
BERSERK_SHIELD_DECAY_RATE = 0.025
BERSERK_DAMAGE_FACTOR_CAP = 1.5
BERSERK_BASE_SHIELD = 8
BERSERK_SHIELD_PER_ARMOR_LEVEL = 2
BERSERK_SHIELD_PRIORITY = -1
# Combo (actors/buffs/Combo.java)
COMBO_MIN_TIME = 5.0
COMBO_KILL_TIME = 15.0
COMBO_KILL_TIME_PER_CLEAVE = 15.0
COMBO_MOVE_COUNTS = {"clobber": 2, "slam": 4, "parry": 6, "crush": 8, "fury": 10}
# Heroic Energy: armor-ability charge multiplier per point (ArmorAbility.chargeUse)
ENDURE_DURATION = 12.0
ENDURE_TURNS = 3.0
HEROIC_ENERGY_CHARGE_MULT = (1.0, 0.88, 0.77, 0.68, 0.60)
# Rogue (actors/buffs/Momentum.java, Preparation.java, items/artifacts/CloakOfShadows.java, Talent.java)
MOMENTUM_MAX_STACKS = 10
MOMENTUM_SPEEDY_STEALTH_STACKS = 2
MOMENTUM_FREERUN_TURNS_PER_STACK = 2
MOMENTUM_COOLDOWN_BASE = 10
MOMENTUM_COOLDOWN_PER_STACK = 4
MOMENTUM_DECAY_RATIO = 0.667
MOMENTUM_FREERUN_SPEED_MULT = 2.0
MOMENTUM_ICON_RUN_TURNS = 20.0
MOMENTUM_ICON_COOLDOWN_TURNS = 30.0
MOMENTUM_BASE_PRIORITY = 1
CLOAK_TURNS_PER_CHARGE = 4
CLOAK_RECHARGE_BASE_TURNS = 45.0
CLOAK_EXP_PER_CHARGE = 10
CLOAK_EXP_PER_LEVEL = 50
CLOAK_LEVEL_CAP = 10
UNEQUIPPED_CLOAK_RECHARGE_BASE = 0.0
PROTECTIVE_SHADOWS_BARRIER_STEP = 0.5
SUCKER_PUNCH_MAX_BONUS = 2
CACHED_RATIONS_FIRST_FLOOR = 2
CACHED_RATIONS_BASE_COUNT = 2
CACHED_RATIONS_PER_POINT = 2
CACHED_RATIONS_LATE_COUNT = 4
CACHED_RATIONS_COUNT_STEP = 2
MYSTICAL_MEAL_BASE_TURNS = 1
MYSTICAL_MEAL_TURNS_PER_LEVEL = 2
INSCRIBED_STEALTH_BASE_TURNS = 1
INSCRIBED_STEALTH_TURNS_PER_LEVEL = 2
ENHANCED_RINGS_TURNS_PER_LEVEL = 3.0
THIEFS_INTUITION_RING_ID_FACTOR = 1.0
ROGUES_FORESIGHT_BASE_CHANCE = 2
ROGUES_FORESIGHT_ROLL_RANGE = 4
ROGUES_FORESIGHT_SEED_OFFSET = 1
BOUNTY_HUNTER_BASE_BONUS = 0.02
SILENT_STEPS_NOTICE_DISTANCE = 4
ROGUE_SEARCH_DISTANCE = 2
BASE_SEARCH_DISTANCE = 1
SMOKE_BOMB_RANGE = 6
SMOKE_BOMB_BLIND_FACTOR = 0.5
SHADOW_STEP_COST_FACTOR = 0.84
HASTY_RETREAT_BASE_TURNS = 0.67
DOUBLE_MARK_COST_FACTOR = 0.707
DOUBLE_MARK_WINDOW = 0.01
DEATH_MARK_DURATION = 5.0
DEATHLY_DURABILITY_RATIO = 0.125
FEAR_THE_REAPER_DURATION = 5.0
FEAR_THE_REAPER_RANGE = 3
NINJA_LOG_HP_PER_POINT = 20
SHADOW_CLONE_HP = 80
SHADOW_CLONE_DAMAGE = (10, 20)
SHADOW_BLADE_RATIO = 0.08
CLONED_ARMOR_RATIO = 0.12
PERFECT_COPY_RATIO = 0.1
EMPOWERING_MEAL_CHARGES = 3
ENERGIZING_MEAL_BASE_DURATION = 2.0
ENERGIZING_MEAL_DURATION_PER_LEVEL = 3.0
# Mage talents (actors/hero/Talent.java, items/wands/Wand.java, MagesStaff.java)
EMPOWERING_MEAL_BASE_DAMAGE = 1
ARCANE_VISION_BASE_DURATION = 5.0
ARCANE_VISION_DURATION_PER_LEVEL = 5.0
LINGERING_MAGIC_DURATION = 5.0
LINGERING_MAGIC_MAX_BONUS = 2
BACKUP_BARRIER_BASE_SHIELD = 1
BACKUP_BARRIER_SHIELD_PER_LEVEL = 2
SHIELD_BATTERY_HT_PER_CHARGE = 0.04
SHIELD_BATTERY_FULL_RANK_MULT = 1.5
SCROLL_EMPOWER_LEVEL_BONUS = 2
SCROLL_TALENT_FACTOR_DOUBLE = frozenset({
    "scroll_of_upgrade", "scroll_of_transmutation", "scroll_of_enchantment", "scroll_of_metamorphosis",
})
EMPOWERED_STRIKE_DURATION = 10.0
EMPOWERED_STRIKE_DAMAGE_PER_LEVEL = 1.0 / 6.0
EMPOWERED_STRIKE_PROC_PER_LEVEL = 0.5
MYSTICAL_CHARGE_TURNS_PER_LEVEL = 0.5
# Artifact.charge(Hero, amount): whole charges gained per charged turn
TOOLKIT_CHARGE_PER_TURN = 0.25
CAPE_CHARGE_PER_TURN = 4
CLOAK_CHARGE_PER_TURN = 0.25
ROSE_CHARGE_PER_TURN = 4
CHAINS_CHARGE_PER_TURN = 0.5
TOME_CHARGE_PER_TURN = 0.25
HORN_CHARGE_PER_TURN = 0.25
BEACON_CHARGE_PER_TURN = 0.25
ARMBAND_CHARGE_PER_TURN = 0.1
SANDALS_CHARGE_PER_TURN = 2
KEY_CHARGE_PER_TURN = 0.133
TALISMAN_CHARGE_PER_TURN = 2
HOURGLASS_CHARGE_PER_TURN = 0.25
SPELLBOOK_CHARGE_PER_TURN = 0.1
CHALICE_HEAL_DELAY_BASE = 10.0
CHALICE_HEAL_DELAY_REDUCTION = 1.33
CHALICE_HEAL_DELAY_REDUCTION_PER_LEVEL = 0.667
CHALICE_UPFRONT_HEAL_TURNS = 5.0
HUNGER_STARVING = 450.0
HUNGER_CAP = HUNGER_STARVING + 50.0
LIGHT_CLOAK_UNEQUIPPED_RECHARGE = 0.75
LIGHT_CLOAK_RANKS = 3
LIGHT_READING_UNEQUIPPED_RECHARGE = 0.75
LIGHT_READING_RANKS = 3
EXCESS_CHARGE_SHIELD_PER_LEVEL = 0.67
STAFF_MELEE_WAND_CHARGE = 0.5
# Warlock (actors/buffs/SoulMark.java, actors/mobs/Mob.java)
SOUL_MARK_DURATION = 10.0
SOUL_MARK_BASE_CHANCE = 0.92
SOUL_MARK_CHANCE_OFFSET = 0.07
SOUL_MARK_HEAL_FRACTION = 0.4
SOUL_SIPHON_RANKS = 3.0
SOUL_EATER_RANKS = 3.0
SOUL_EATER_LOOT_ROLLS = 10
SOUL_EATER_MAX_LEVEL_MARGIN = 2
NECROMANCERS_MINIONS_CHANCE = 0.4
NECROMANCERS_MINIONS_RANKS = 3.0
# Huntress (actors/hero/Talent.java, levels/Level.java, levels/features/HighGrass.java)
INVIGORATING_MEAL_BASE_HASTE = 0.67
FARSIGHT_VIEW_FACTOR_PER_LEVEL = 0.25
NATURES_BOUNTY_BERRIES_BASE = 2
NATURES_BOUNTY_BERRIES_PER_LEVEL = 2
NATURES_BOUNTY_FIRST_FLOOR_GAP = 2
NATURES_BOUNTY_LATE_FLOOR_GAP = 3
NATURES_BOUNTY_LATE_FLOOR_FROM = 5
NATURES_BOUNTY_ODDS_BEHIND = 10
NATURES_BOUNTY_ODDS_ON_PAGE = 30
NATURES_BOUNTY_ODDS_AHEAD = 90
NATURES_AID_BARKSKIN_LEVEL = 2
NATURES_AID_INTERVAL_BASE = 1
NATURES_AID_INTERVAL_PER_LEVEL = 2
REJUVENATING_STEPS_COOLDOWN_BASE = 15.0
REJUVENATING_STEPS_COOLDOWN_PER_LEVEL = 5.0
REJUVENATING_STEPS_FURROW_CAP = 200
REJUVENATING_STEPS_FURROW_BASE = 3
LIQUID_NATURE_CELLS_BASE = 2
LIQUID_NATURE_CELLS_PER_LEVEL = 2
HEIGHTENED_SENSES_RANGE_BASE = 1
SURVIVALISTS_INTUITION_ID_PER_LEVEL = 2.0
DURABLE_PROJECTILES_BASE = 1.25
DURABLE_PROJECTILES_PER_LEVEL = 0.25
MISSILE_ADJACENT_ACCURACY = 0.5
POINT_BLANK_ACCURACY_PER_LEVEL = 0.25
MISSILE_DISTANT_ACCURACY = 1.5
SEER_SHOT_TURNS_PER_LEVEL = 5.0
SEER_SHOT_COOLDOWN = 20.0
SHARED_ENCHANTMENT_ODDS = 3
PROJECTING_THROW_REACH = 4
SHARED_ENCHANTMENT_PROJECTING_REACH = PROJECTING_THROW_REACH
MISSILE_STR_REQ_DISCOUNT = 1
ENCUMBRANCE_DELAY_FACTOR = 1.2
SWORD_DANCE_SPEED_BONUS = 0.6
WAYWARD_DURATION = 10.0           # Wayward.WaywardBuff.DURATION
EXPLOSIVE_CURSE_DURABILITY = 100  # Explosive.durability
EXPLOSIVE_CURSE_WARM_DURABILITY = 50
EXPLOSIVE_CURSE_HOT_DURABILITY = 10
EXPLOSIVE_CURSE_WEAPON_DAMAGE = 9  # durabilityPerUse multiples a thrown weapon loses to its own explosion
THROWING_KNIFE_SURPRISE_FLOOR = 0.75
SHIELDING_DEW_SHIELD_PER_LEVEL = 0.2
DEW_HEAL_FRACTION = 0.05
SHARED_UPGRADES_LEVELS_PER_POINT = 2
SHARED_UPGRADES_DAMAGE_PER_LEVEL = 1.0 / 6.0
SNIPERS_MARK_DURATION = 4.0
FOLLOWUP_STRIKE_DURATION = 5.0
FOLLOWUP_STRIKE_BASE_DAMAGE = 1
BARKSKIN_TALENT_INTERVAL = 1
MISSILE_MAX_DURABILITY = 100.0
MISSILE_DEFAULT_BASE_USES = 8.0
MISSILE_BASE_USES = {"Throwing Knife": 5.0, "Throwing Spikes": 12.0, "Shuriken": 5.0, "Dart": 1000.0}
MISSILE_USES_LEVEL_FACTOR = 1.5
MISSILE_UNBREAKABLE_USES = 100.0
MISSILE_USES_TO_ID = 10
MISSILE_DURABILITY_EPSILON = 0.001
SNIPER_SPECIAL_FLURRY_ARROWS = 3
SNIPER_SPECIAL_NONE_DAMAGE = 0.667
SNIPER_SPECIAL_SPEED_DAMAGE = 0.5
SNIPER_SPECIAL_DAMAGE_BASE = 1.2
SNIPER_SPECIAL_DAMAGE_GROWTH = 1.125
SNIPER_SPECIAL_DAMAGE_CAP = 3.0
SNIPER_SPECIAL_DELAYS = {None: 0.0, "none": 0.0, "speed": 1.0, "damage": 2.0}
POTION_TALENT_CHANCE = {"aqua_brew": 1.0 / 8}
POTION_TALENT_FACTOR_DOUBLE = frozenset({
    "strength", "experience", "might", "divine_inspiration", "mastery",
})
SATIATED_SPELLS_BASE_SHIELD = 1
SATIATED_SPELLS_SHIELD_PER_LEVEL = 2
SATIATED_SPELLS_FOREIGN_DELAY = 10.0
BLINDNESS_DURATION_SUNRAY_WAND = 4.0
DIVINE_SENSE_CLERIC_RANGE = 4
DIVINE_SENSE_CLERIC_RANGE_PER_LEVEL = 4
DIVINE_SENSE_FOREIGN_RANGE = 1
DIVINE_SENSE_FOREIGN_RANGE_PER_LEVEL = 2
ENLIGHTENING_MEAL_CHARGE_BASE = 1
ENLIGHTENING_MEAL_DIVISOR = 3.0
HOLY_INTUITION_FOREIGN_BASE = 1
HOLY_INTUITION_FOREIGN_PER_LEVEL = 2
HOLY_INTUITION_FOREIGN_ROLL = 20
LIGHT_READING_RING_BONUS = 0.2
SEARING_LIGHT_BASE_BONUS = 1
SEARING_LIGHT_BONUS_PER_LEVEL = 2
SEARING_LIGHT_COOLDOWN = 20.0
SHIELD_OF_LIGHT_TURNS = 5.0
SHIELD_OF_LIGHT_CAST_TURNS = 4.0
SHIELD_OF_LIGHT_ALLY_TURNS = 3.0
SHIELD_OF_LIGHT_FOREIGN_CHANCE = 6
BLESS_FOREIGN_BASE = 0.01
BLESS_FOREIGN_PER_LEVEL = 0.02
DIVINE_SENSE_DURATION = 50.0
GUIDING_LIGHT_PRIEST_COOLDOWN = 50.0
GUIDING_LIGHT_DAMAGE = (2, 8)
HOLY_WEAPON_DURATION = 50.0
HOLY_WEAPON_DAMAGE = 2
HOLY_WEAPON_DAMAGE_PALADIN = 6
HOLY_WARD_BLOCK = 1
SKELETON_BURST_DAMAGE = (6, 12)
SKELETON_BURST_HOLY_ARM_BLOCK = 2
SKELETON_BURST_HOLY_ARM_BLOCK_PALADIN = 6
HOLY_WARD_BLOCK_PALADIN = 3
HOLY_AURA_MAX_TURNS = 100.0
HOLY_AURA_TURNS_PER_CHARGE = 10.0
PRIEST_ILLUMINATED_BASE_DAMAGE = 5
RECALL_INSCRIPTION_SHORT_TURNS = 10.0
RECALL_INSCRIPTION_LONG_TURNS = 300.0
RECALL_INSCRIPTION_REFUND_BASE = 1
RECALL_INSCRIPTION_REFUND_ROLL = 20
SUNRAY_DAMAGE = {1: (4, 8), 2: (6, 12)}
SUNRAY_WAND_CHANCE_BASE = 1
SUNRAY_WAND_CHANCE_PER_LEVEL = 2
SUNRAY_WAND_CHANCE_ROLL = 20
CLEANSE_FOREIGN_ROLL = 10
BLESS_FOREIGN_BASE = 0.01
BLESS_FOREIGN_PER_LEVEL = 0.02
TOME_RECHARGE_BASE_TURNS = 45.0
TOME_RECHARGE_LEVEL_THRESHOLD = 7
TOME_MAX_CHARGE = 10
AURA_OF_PROTECTION_DURATION = 20.0
WALL_OF_LIGHT_DURATION = 20.0
HALLOWED_GROUND_DURATION = 20.0
CLEANSE_COST = 2.0
CLEANSE_SHIELD_PER_POINT = 10
CLEANSE_IMMUNITY_PER_POINT = 2.0
RADIANCE_COST = 2.0
RADIANCE_LIGHT_DURATION = 100.0
RADIANCE_LIGHT_VIEW_THRESHOLD = 6
RADIANCE_PARALYSIS = 3.0
RADIANCE_BONUS_DAMAGE = 5
SMITE_COST = 2.0
SMITE_MIN_BASE = 5
SMITE_MAX_BASE = 10
SMITE_ENCHANT_BOOST = 3.0
LAY_ON_HANDS_BASE = 10
LAY_ON_HANDS_PER_POINT = 5
LAY_ON_HANDS_SHIELD_CAP_FACTOR = 3
AURA_OF_PROTECTION_COST = 2.0
AURA_OF_PROTECTION_DISTANCE = 2
AURA_OF_PROTECTION_REDUCTION_BASE = 0.9
AURA_OF_PROTECTION_REDUCTION_PER_POINT = 0.1
AURA_OF_PROTECTION_GLYPH_BASE = 0.25
AURA_OF_PROTECTION_GLYPH_PER_POINT = 0.25
WALL_OF_LIGHT_COST = 3.0
WALL_OF_LIGHT_VOLUME = 20
HOLY_LANCE_COST = 4.0
HOLY_LANCE_MIN_BASE = 15
HOLY_LANCE_MIN_PER_POINT = 15
HOLY_LANCE_MAX_BASE = 27.5
HOLY_LANCE_MAX_PER_POINT = 27.5
HOLY_LANCE_COOLDOWN = 30.0
HALLOWED_GROUND_COST = 2.0
HALLOWED_GROUND_VOLUME = 20
HALLOWED_GROUND_BARRIER = 15
HALLOWED_GROUND_BARRIER_CAP = 30
HALLOWED_GROUND_ROOTS = 2.0
HALLOWED_GROUND_CHANCE_BASE = 10
HALLOWED_GROUND_CHANCE_PER_POINT = 10
HALLOWED_FURROW_LIMIT = 100
HALLOWED_FURROW_PER_LEVEL = 100.0
MNEMONIC_PRAYER_COST = 1.0
MNEMONIC_PRAYER_BASE = 2

# --- Class armor (items/armor/ClassArmor.java, items/rings/RingOfEnergy.java)
ARMOR_CHARGE_MAX = 100.0
ARMOR_CHARGE_PER_TURN = ARMOR_CHARGE_MAX / 500
KINGS_CROWN_ARMOR_CHARGE = 50.0
ENERGY_ARMOR_CHARGE_BASE = 1.175

# actors/hero/abilities/mage/ElementalBlast.java
ELEMENTAL_BLAST_COST = 35
ELEMENTAL_BLAST_BASE_RADIUS = 4
ELEMENTAL_BLAST_DAMAGE_RANGE = (15, 25)
ELEMENTAL_BLAST_POWER_PER_LEVEL = 0.25
ELEMENTAL_BLAST_BARRIER_PER_CHAR = 2.5
ELEMENTAL_BLAST_BARRIER_BASE_CHARS = 4
ELEMENTAL_BLAST_DAMAGE_FACTORS = {
    "wand_magic_missile": 0.5,
    "wand_lightning": 1.0,
    "wand_disintegration": 1.0,
    "wand_fireblast": 1.0,
    "wand_corrosion": 0.0,
    "wand_blast_wave": 0.67,
    "wand_living_earth": 0.5,
    "wand_frost": 1.0,
    "wand_prismatic_light": 0.67,
    "wand_warding": 0.0,
    "wand_transfusion": 0.0,
    "wand_corruption": 0.0,
    "wand_regrowth": 0.0,
}
# Paralysis.DURATION / Frost.DURATION / Blindness.DURATION / Charm.DURATION /
# Roots.DURATION / Recharging.DURATION
PARALYSIS_DURATION = 10.0
FROST_DURATION = 10.0
WAND_FROST_CHILL_DAMAGE_FACTOR = 0.9333
WAND_FROST_CHILL_MAX_TURNS = 10
BLINDNESS_DURATION = 10.0
CHARM_DURATION = 10.0
ROOTS_DURATION = 5.0
RECHARGING_DURATION = 30.0
ELEMENTAL_BLAST_CORROSION_TURNS = 4
ELEMENTAL_BLAST_CORROSION_DAMAGE = 6
ELEMENTAL_BLAST_AMOK_DURATION = 5.0
ELEMENTAL_BLAST_TRANSFUSION_HEAL = 10
ELEMENTAL_BLAST_REGROWTH_CHANCE = 0.33
ELEMENTAL_BLAST_LIGHT_DURATION = 50.0
ELEMENTAL_BLAST_LIGHT_DURATION_DARKNESS = 10.0
ELEMENTAL_BLAST_EARTH_PER_CHAR = 5
ELEMENTAL_BLAST_FIRE_SEED = 4

# actors/hero/abilities/mage/WildMagic.java
WILD_MAGIC_COST = 25
WILD_MAGIC_BASE_WANDS = 4
WILD_MAGIC_SHOT_CHARGE = 0.5
WILD_MAGIC_CONSERVED_FACTOR = 0.67
WILD_MAGIC_BASE_LEVEL_BONUS = 4
WILD_MAGIC_BASE_MAX_LEVEL = 3

# actors/hero/abilities/mage/WarpBeacon.java
WARP_BEACON_COST = 35
WARP_BEACON_REMOTE_RANGE_PER_LEVEL = 4
WARP_BEACON_FLOOR_COST_BASE = 1.833
WARP_BEACON_FLOOR_COST_PER_LEVEL = 0.333
WARP_BEACON_TELEFRAG_SELF_DAMAGE = 5
WARP_BEACON_TELEFRAG_DAMAGE = (10, 15)
ACTOR_TICK = 1.0

DEATH_MARK_DAMAGE_MULTIPLIER = 1.25
PROJECTILE_MOMENTUM_ACCURACY_PER_POINT = 0.5
PROJECTILE_MOMENTUM_DAMAGE_PER_POINT = 0.15

# Shadow Clone (actors/hero/abilities/rogue/ShadowClone.java): `Random.Int(4) < points`
# gates the Shadow Blade weapon proc and the Cloned Armor glyph proc; the clone
# moves two tiles at a time while returning to its hero.
SHADOW_CLONE_PROC_SIDES = 4
SHADOW_CLONE_RETURN_SPEED = 2.0

# actors/hero/abilities/huntress/SpectralBlades.java
SPECTRAL_BLADES_COST = 25
SPECTRAL_BLADES_SPLASH_DAMAGE = 0.5
FAN_OF_BLADES_DEGREES_PER_POINT = 30
PROJECTING_BLADES_WALLS_PER_POINT = 2
PROJECTING_BLADES_ACCURACY_PER_POINT = 0.25
SPIRIT_BLADES_ODDS = 10
SPIRIT_BLADES_CHANCE_PER_POINT = 3
SPIRIT_BLADES_FULL_POWER_BONUS = 0.1
STRIKING_WAVE_FULL_POWER_BONUS = 0.2
SPIRIT_BLADES_MAX_POINTS = 4

# actors/hero/abilities/huntress/SpiritHawk.java
SPIRIT_HAWK_COST = 35
SPIRIT_HAWK_HP = 10
SPIRIT_HAWK_SKILL = 60
SPIRIT_HAWK_DAMAGE = (5, 10)
SPIRIT_HAWK_DURATION = 100.0
SPIRIT_HAWK_VIEW = 6
SPIRIT_HAWK_SPEED = 2.0
SWIFT_SPIRIT_SPEED_PER_POINT = 0.5
SWIFT_SPIRIT_DODGES_PER_POINT = 2
EAGLE_EYE_MIND_VISION_FROM = 3
GO_FOR_THE_EYES_BLINDNESS = {1: 2.0, 2: 5.0, 3: 5.0, 4: 5.0}
GO_FOR_THE_EYES_CRIPPLE = {3: 2.0, 4: 5.0}

# --- Duelist (actors/hero/Talent.java, items/weapon/melee/MeleeWeapon.java, actors/buffs/MonkEnergy.java)
CHARGER_START_CHARGES = 2
CHARGER_SLOWEST_TURNS_PER_CHARGE = 60.0
CHARGER_TURNS_PER_CHARGE_LOST_PER_MISSING = 1.5
CHARGER_CHAMPION_REGEN_FACTOR = 1.5
CHARGER_BRAWLERS_STANCE_REGEN_FACTOR = 0.5
CHARGER_CAP_BASE = 2
CHARGER_CAP_MAX = 8
CHAMPION_CHARGER_CAP_BASE = 4
CHAMPION_CHARGER_CAP_MAX = 10
CHARGER_CAP_LEVELS_PER_CHARGE = 3
WEAPON_RECHARGING_BASE_TURNS = 20.0
WEAPON_RECHARGING_TURNS_PER_POINT = 5.0
WEAPON_RECHARGING_DAMAGE_BASE = 1.025
WEAPON_RECHARGING_DAMAGE_PER_POINT = 0.025
AGGRESSIVE_BARRIER_COOLDOWN_TURNS = 50.0
AGGRESSIVE_BARRIER_HP_THRESHOLD = 0.5
LETHAL_HASTE_COOLDOWN_TURNS = 100.0
SWIFT_EQUIP_COOLDOWN_TURNS = 19.0
DEADLY_FOLLOWUP_DURATION = 5.0
DEADLY_FOLLOWUP_PER_POINT = 0.1
LIQUID_AGILITY_ACCURACY_DURATION = 5.0
LIQUID_AGILITY_TRIPLE = 3.0
PRECISE_ASSAULT_EXTRA_DURATION = 4.0
PRECISE_ASSAULT_ACCURACY = {1: 2.0, 2: 5.0}
PRECISE_ASSAULT_PASSIVE_PER_POINT = 0.1
VARIED_CHARGE_PER_POINT = 1.0 / 6.0
COMBINED_LETHALITY_HP_FRACTION = 0.4
COMBINED_ENERGY_WINDOW = 5.0
COUNTER_ABILITY_PER_POINT = 0.375
COUNTER_ABILITY_WINDOW = 3.0
FOCUSED_MEAL_DUELIST_CHARGE_DIVISOR = 3.0
STRENGTHENING_MEAL_DAMAGE = 3

MONK_ENERGY_CAP_MIN = 10
MONK_ENERGY_CAP_BASE = 5
MONK_ENERGY_BOSS = 5.0
MONK_ENERGY_MINIBOSS = 3.0
MONK_ENERGY_SMALL = 0.5
MONK_ENERGY_STANDARD = 1.0
MONK_ENERGY_COSTS = {"flurry": 1, "focus": 2, "dash": 3, "dragon_kick": 4, "meditate": 5}
MONK_FLURRY_STRIKES = 2
MONK_FLURRY_DAMAGE = 1.5
MONK_DRAGON_KICK_DAMAGE = 6.0
MONK_DRAGON_KICK_EMPOWERED_DAMAGE = 9.0
MONK_DRAGON_KICK_KNOCKBACK = 6
MONK_DASH_RANGE = 4
MONK_DASH_EMPOWERED_BONUS = 4
MONK_MEDITATE_TURNS = 5
MONK_MEDITATE_RECHARGE = 8.0
MONK_MEDITATE_RESISTANCE = 0.2
MONK_MEDITATE_HEAL_FRACTION = 0.2
MONK_EMPOWER_BASE = 1.2
MONK_EMPOWER_PER_POINT = 0.2
UNENCUMBERED_SPIRIT_TIER_BONUS = ((1, 3, 1.0), (2, 2, 0.75), (3, 1, 0.5))
BRAWLERS_STANCE_MIN_TURNS = 50

# --- Duelist melee weapon abilities (items/weapon/melee/*.java)
WEAPON_AUGMENT_DAMAGE_FACTOR = {"speed": 0.7, "damage": 1.5}
WEAPON_AUGMENT_DELAY_FACTOR = {"speed": 2 / 3, "damage": 5 / 3}
CLEAVE_TRACKER_DURATION = 4.0
CLEAVE_BOOST = {"Worn Shortsword": 3, "Shortsword": 4, "Sword": 5, "Longsword": 6, "Greatsword": 7}
SPIKE_BOOST = {"Spear": (9, 2.0), "Glaive": (12, 2.5)}
HEAVY_BLOW_BOOST = {"Cudgel": (3, 1.5), "Hand Axe": (4, 1.5), "Mace": (5, 1.5), "Battle Axe": (5, 1.5), "War Hammer": (6, 1.5)}
HEAVY_BLOW_DAZE = 5.0
COMBO_STRIKE_BOOST = {"Gloves": 3, "Sai": 4, "Gauntlet": 5}
COMBO_STRIKE_DURATION = 5.0
HARVEST_BLEED = {"Sickle": (15, 2.5), "War Scythe": (30, 4.5)}
LUNGE_BOOST = {"Rapier": (5, 1.5), "Katana": (8, 2.0)}
SNEAK_RANGE = {"Dagger": 5, "Dirk": 4, "Assassin's Blade": 3}
SNEAK_INVISIBILITY_BASE = 2
GUARD_DURATION = {"Round Shield": 5, "Greatshield": 3}
STANCE_DURATION_BASE = 3
GREATAXE_BOOST = 15
GREATAXE_BOOST_PER_LEVEL = 2
GREATAXE_HP_LIMIT = 0.5
RUNIC_SLASH_BOOST = 3.0
RUNIC_SLASH_BOOST_PER_LEVEL = 0.5
FLAIL_SPIN_BOOST = 8
FLAIL_SPIN_BOOST_PER_LEVEL = 2
FLAIL_MAX_SPINS = 3
FLAIL_SPIN_DURATION = 3.0
CROSSBOW_KNOCKBACK = 4

# --- Darts (items/weapon/missiles/darts/*.java, items/weapon/melee/Crossbow.java)
DART_BASE_MIN = 1
DART_BASE_MAX = 2
DART_DEFAULT_QUANTITY = 2
CROSSBOW_DART_MIN = 4
CROSSBOW_DART_MAX = 12
CROSSBOW_DART_MAX_PER_LEVEL = 3
CHARGED_SHOT_DART_BONUS = 4
CHARGED_SHOT_SPREAD_RADIUS = 3
CHARGED_SHOT_EXTRA_USES = 3
TIPPED_DART_TIER = 2
TIPPED_DART_BASE_USES = 1.0
TIPPED_DART_VALUE = 7.5
ROT_DART_USES = 5
ROT_DART_BOSS_DURATION = 5.0
ROT_DART_DURATION = 10.0
ADRENALINE_DURATION = 10.0
CRIPPLE_DART_DURATION = CRIPPLE_DURATION / 2
HEALING_DART_BASE = 30
HEALING_DART_HT_FACTOR = 0.5
HEALING_DART_PERCENT_PER_TICK = 0.25
CHILL_DURATION = 10.0
CHILLING_DART_DURATION = 6.0
POISON_DART_BASE = 3
PARALYTIC_DART_DURATION = 5.0
SHOCKING_DART_MIN = 5
SHOCKING_DART_MAX = 10
SHOCKING_DART_DEPTH_DIVISOR = 4
HOLY_DART_MIN = 10
HOLY_DART_MAX = 20
HOLY_DART_DEPTH_DIVISOR = 3
BLESS_DURATION = 30.0
DISPLACING_DART_MIN_DISTANCE = 8
DISPLACING_DART_MAX_DISTANCE = 10
DISPLACED_AWARENESS_TURNS = 5.0
CLEANSE_DART_ALLY_FACTOR = 2.0
TIME_TO_TIP_DARTS = 1.0
INCENDIARY_DART_FIRE_VOLUME = 4
PICKAXE_BOOST = 8
PICKAXE_BOOST_PER_LEVEL = 2
PICKAXE_VULNERABLE = 3.0
PICKAXE_ORGANIC_EXCEPTIONS = ("Swarm", "Bee", "Crab", "Spinner", "Scorpio")
SPIKE_KNOCKBACK = 1

# --- Duelist armor abilities (actors/hero/abilities/duelist/*.java)
CHALLENGE_COST = 35
ELEMENTAL_STRIKE_COST = 25
FEINT_COST = 50
DUEL_DURATION = 10
DUEL_DISTANCE = 5
ELIMINATION_MATCH_TRACKER_DURATION = 3.0
ELIMINATION_MATCH_COST_FACTOR = 0.84
INVIGORATING_VICTORY_BASE = 5
INVIGORATING_VICTORY_RETAINED = 0.707
ELEMENTAL_STRIKE_BASE_RANGE = 4
ELEMENTAL_STRIKE_BASE_ANGLE = 65
ELEMENTAL_STRIKE_ANGLE_PER_POINT = 10
STRIKING_FORCE_PER_POINT = 0.30
DIRECTED_POWER_PER_TARGET_POINT = 0.30
ELEMENTAL_STRIKE_BLOB_VOLUME = 8
ELEMENTAL_STRIKE_GRASS_CELLS = 8
ELEMENTAL_STRIKE_FURROW_CAP = 40
ELEMENTAL_STRIKE_FURROW_IDLE_STEP = 4
ELEMENTAL_STRIKE_KINETIC_FACTOR = 0.4
ELEMENTAL_STRIKE_LUCKY_CHANCE = 0.125
FEINT_HASTE_PER_POINT = 2.0
FEINT_VULNERABLE_PER_POINT = 2.0

# Mob.getCloser: a hunting mob takes the shortest route through other characters when going around them costs more than this multiple.
ALLY_HUNTING_DETOUR_FACTOR = 2

# Hero.getCloser: a re-planned route more than this multiple of the cached remaining route is treated as no route.
HERO_PATH_DETOUR_FACTOR = 2

# RingOfWealth.genConsumableDrop tier thresholds: a roll under LOW - 0.04 * level is a low-value drop, under
# MID - 0.02 * level a mid-value one, and anything above a high-value one.
WEALTH_DROP_CHANCE_BASE = 1.2
WEALTH_CONSUMABLE_LOW_CHANCE = 0.6
WEALTH_CONSUMABLE_LOW_CHANCE_PER_LEVEL = 0.04
WEALTH_CONSUMABLE_MID_THRESHOLD = 0.9
WEALTH_CONSUMABLE_MID_CHANCE_PER_LEVEL = 0.02


# Cleric: Ascended Form (AscendedForm.AscendBuff) and its T4 spells
ASCENDED_FORM_COST = 50
ASCENDED_FORM_DURATION = 10
ASCENDED_FORM_SHIELD = 30
ASCENDED_FORM_SHIELD_PRIORITY = 1
ASCENDED_FORM_SPELL_SHIELD_PER_CHARGE = 10
ASCENDED_FORM_WEAPON_REACH_BONUS = 2
ASCENDED_FORM_UNARMED_REACH = 3
DIVINE_INTERVENTION_CHARGE = 5
DIVINE_INTERVENTION_SHIELD_BASE = 100
DIVINE_INTERVENTION_SHIELD_PER_POINT = 50
DIVINE_INTERVENTION_EXTEND_BASE = 2
JUDGEMENT_CHARGE = 3
JUDGEMENT_DAMAGE_BASE = 5
JUDGEMENT_DAMAGE_PER_POINT = 5
JUDGEMENT_CASTS_DIVISOR = 3.0
FLASH_CHARGE = 2
FLASH_BASE_RANGE = 2

# --- Trinity (actors/hero/abilities/cleric/Trinity.java, spells/{Body,Mind,Spirit}Form.java)
TRINITY_COST = 25
TRINITY_DOUBLE_COST_FACTOR = 2.0
TRINITY_ARTIFACT_MID_COST_FACTOR = 1.4
BODY_FORM_CHARGE = 2
MIND_FORM_CHARGE = 3
SPIRIT_FORM_CHARGE = 4
BODY_FORM_BASE_DURATION = 13.33
BODY_FORM_DURATION_PER_POINT = 6.67
SPIRIT_FORM_DURATION = 20.0
MIND_FORM_BASE_LEVEL = 2
SPIRIT_FORM_ARTIFACT_BASE_LEVEL = 2
SPIRIT_FORM_ARTIFACT_LEVEL_PER_POINT = 2
TRINITY_WRAITH_BASE_HP = 20
TRINITY_WRAITH_HP_PER_LEVEL = 8

# SPD Hero.bonusTalentPoints / PotionOfDivineInspiration: bonus points per boosted tier.
DIVINE_INSPIRATION_BONUS_POINTS = 2

# SPD ScrollOfMetamorphosis.talentFactor.
METAMORPH_TALENT_FACTOR = 2.0

SAVED_ROOM_MIN_DEPTH = 2
SAVED_ROOM_TTL_DAYS = 14
SAVED_ROOM_TTL_SECONDS = SAVED_ROOM_TTL_DAYS * 24 * 60 * 60
ROOM_HIBERNATE_IDLE_SECONDS = 60.0
ROOM_AUTOSAVE_INTERVAL_SECONDS = 60.0
ROOM_SAVE_RETRY_BACKOFF_SECONDS = 15.0
ROOM_CLEANUP_SWEEP_INTERVAL_SECONDS = 3600.0

LEADERBOARD_MIN_LEVEL = 2

# --- Troll Blacksmith MiningLevel quest (MiningLevel.java, CrystalSpire.java, GnollGeomancer.java)
MINING_BASE_HUNGER = 1.0
MINING_WALL_EXTRA_HUNGER = 3.0
MINING_RESPAWN_MULTIPLIER = 3
CRYSTAL_SPIRE_ABILITY_CD = 15.0
CRYSTAL_SPIRE_TELEGRAPH_SECS = 1.0
GNOLL_ABILITY_TELEGRAPH_SECS = 1.0
TARGETED_CELLS_COLOR_RED = "#FF0000"

ALLOWED_WS_ORIGINS = frozenset({
    "https://spd.online",
    "https://frontend-toqfublnha-ew.a.run.app",
    "https://frontend-765991295854.europe-west1.run.app",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
})
